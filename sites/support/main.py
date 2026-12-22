"""Independent support UI with server-side identity and ticket access checks."""

import secrets
from dataclasses import replace
from hashlib import sha256
from hmac import digest
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from werkzeug.security import check_password_hash, generate_password_hash

from shared.config_store import resolved_secret_key
from shared.database import get_db

from .agent import FAILURE, execute, matches, router as agent_router
from .config import PreviewAccount, SupportSettings, settings
from .conversations import ConversationHistory
from .portal import CUSTOMER_PORTAL, PortalWorkspace, load_portal_workspaces, load_group_pages, load_staff_workspaces
from .store import Account, Reply, Ticket, Turn, allowed_tickets, complete_turn, now_ms, refresh_pending, visible_replies

from .articles import ArticleReader
from .customers import CustomerTickets
from .staff import StaffTickets, create_staff_session
from .operators import OperatorTickets
from .tickets import PreviewTickets, token_subject
from .plug import customer_plug_app_id, issue_customer_plug_session
from .member_identity import account_role_label

ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=ROOT / "templates")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="support-static")
app.include_router(agent_router)


def support_db():
    if settings().uses_configured_accounts:
        yield None
    else:
        yield from get_db()


Db = Annotated[Session | None, Depends(support_db)]
SupportAccount = Account | PreviewAccount
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32), method="pbkdf2:sha256")


class SupportSessionMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        cfg = settings()
        if not cfg.enabled:
            return await self.app(scope, receive, send)
        local_tickets = cfg.mode == "ticket-local"
        if local_tickets and scope["type"] == "http":
            client = scope.get("client")
            if not client or client[0] not in {"127.0.0.1", "::1"}:
                return await JSONResponse({"detail": "ローカル端末から開いてください。"}, 403)(scope, receive, send)
        source = cfg.preview_session_key if cfg.uses_configured_accounts and not cfg.production_read_only else resolved_secret_key()
        key = digest(source.encode(), b"support-session", "sha256").hex()
        middleware = SessionMiddleware(
            self.app,
            secret_key=key,
            session_cookie="support_session",
            path="/support",
            max_age=8 * 3600,
            same_site="lax",
            https_only=cfg.mode not in {"demo", "ticket-local"},
        )
        if local_tickets:
            middleware = TrustedHostMiddleware(middleware, allowed_hosts=["127.0.0.1", "localhost"])
        return await middleware(scope, receive, send)


app.add_middleware(SupportSessionMiddleware)


@app.middleware("http")
async def prevent_caching(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    if settings().customer_plug_enabled and request.url.path.startswith('/support/customer/'):
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; "
            "script-src 'self' https://plug-platform.devrev.ai; "
            "style-src 'self' 'unsafe-inline'; "
            "connect-src 'self' https://*.devrev.ai wss://*.devrev.ai; "
            "frame-src https://plug-platform.devrev.ai https://plug.devrev.ai; "
            "img-src 'self' data: blob: https://*.devrev.ai; worker-src 'self' blob:"
        )
    return response


@app.exception_handler(RequestValidationError)
async def invalid_form(_request: Request, _exc: RequestValidationError):
    return JSONResponse({"detail": "入力内容をご確認ください。"}, status_code=422)


def enabled() -> None:
    if not settings().enabled:
        raise HTTPException(503, "サポートサイトは準備中です。")


def restaurant_member(account: PreviewAccount):
    from helpsite.database import SessionLocal
    from helpsite.models import User

    with SessionLocal() as db:
        return db.execute(
            select(User.email, User.password_hash).where(
                User.username == account.username, User.devrev_revuser_id == account.devrev_user_id,
            )
        ).one_or_none()


def account_for(request: Request, db: Db, _: Annotated[None, Depends(enabled)]) -> SupportAccount | None:
    account_id = request.session.get("account_id")
    if not account_id:
        return None
    cfg = settings()
    if cfg.uses_configured_accounts:
        account = next((account for account in cfg.configured_accounts if account.id == account_id), None)
        if account and cfg.production_read_only:
            if account.role == "dev":
                return account if cfg.staff_enabled else None
            member = restaurant_member(account)
            return account.model_copy(update={"rev_user_ref": member.email}) if member else None
        return account
    return db.get(Account, account_id)


OptionalAccount = Annotated[SupportAccount | None, Depends(account_for)]


def require_account(account: OptionalAccount) -> SupportAccount:
    if account is None:
        raise HTTPException(401, "ログインしてください。")
    return account


SignedIn = Annotated[SupportAccount, Depends(require_account)]


def page_shells_for(cfg: SupportSettings, account: SupportAccount | None, request: Request | None = None) -> tuple[str, ...]:
    if not cfg.page_shells_enabled or account is None:
        return ()
    if cfg.page_groups:
        memberships = None
        if request is not None:
            if not hasattr(request.state, "support_memberships"):
                request.state.support_memberships = {}
            memberships = request.state.support_memberships
        pages = load_group_pages(account.devrev_user_id, cfg.page_groups, cfg.portal_directory_token.get_secret_value(),
                                 memberships=memberships)
        return tuple(page for page in pages if account.role != "dev" or not cfg.production_read_only or page == "operator")
    if account.devrev_user_id in cfg.page_shell_access:
        return tuple(cfg.page_shell_access[account.devrev_user_id])
    if cfg.mode == "demo":
        return ("customer",) if account.role == "rev" else ("operator",)
    return ()


def render(request: Request, template: str, *, status_code: int = 200, **context):
    if "csrf" not in request.session:
        request.session["csrf"] = secrets.token_urlsafe(32)
    cfg = settings()
    current = context.get("account")
    pages = context["page_shells"] if "page_shells" in context else page_shells_for(cfg, current, request)
    staff_view = cfg.production_read_only and ((current is not None and current.role == "dev")
                  or (current is None and not any(a.role == "rev" for a in cfg.configured_accounts)))
    return templates.TemplateResponse(
        request,
        template,
        {"csrf": request.session["csrf"], "demo": cfg.mode == "demo",
         "member_role_label": account_role_label(cfg, current, memberships=getattr(request.state, "support_memberships", None)),
         "portal_url": f"{CUSTOMER_PORTAL}/directories" if cfg.production_read_only and not staff_view else None,
         "staff_production": staff_view,
         "chat_read_only": cfg.production_read_only and not cfg.production_chat_enabled,
         "conversation_creation_enabled": cfg.mode == "conversation-preview" or cfg.production_chat_enabled,
         "page_shells": pages,
         "tickets_enabled": False if staff_view else cfg.tickets_enabled,
         "ticket_local": cfg.mode == "ticket-local",
         "customer_plug_app_id": (customer_plug_app_id(cfg) if cfg.production_read_only
             and cfg.customer_plug_enabled and context.get('shell_page') == 'customer'
             and current and current.role == 'rev' else ''), **context},
        status_code=status_code,
    )


def csrf_guard(request: Request, csrf: Annotated[str, Form(max_length=128)]) -> None:
    enabled()
    if not matches(csrf, request.session.get("csrf", "")):
        raise HTTPException(403, "フォームを開き直してください。")


def available_workspaces(cfg: SupportSettings, account: SupportAccount) -> list[PortalWorkspace]:
    if not cfg.production_read_only or not isinstance(account, PreviewAccount) or account.role != "rev":
        return []
    return load_portal_workspaces(account.devrev_user_id, cfg.portal_directory_token.get_secret_value())


def find_workspace(choices: list[PortalWorkspace], display_id: str) -> PortalWorkspace:
    for choice in choices:
        if choice.id == display_id:
            return choice
    raise HTTPException(404, "ワークスペースが見つかりません。")


@app.get("/", response_class=HTMLResponse)
def home(
    request: Request, account: OptionalAccount, conversation: str | None = None,
    portal_workspace: str | None = None,
):
    cfg = settings()
    if account and cfg.production_read_only and account.role == "dev":
        return RedirectResponse("/support/operator/", status_code=303)
    if account and cfg.mode == "ticket-local":
        return RedirectResponse("/support/tickets", status_code=303)
    if account and portal_workspace is not None:
        return RedirectResponse(find_workspace(available_workspaces(cfg, account), portal_workspace).url, status_code=303)
    if account and conversation is not None:
        return RedirectResponse("/support/conversations?" + urlencode({"conversation": conversation}), status_code=303)
    return render(request, "home.html" if account else "login.html", account=account)


def operator_workspaces(cfg: SupportSettings, account: SupportAccount) -> list[PortalWorkspace]:
    if isinstance(account, PreviewAccount) and account.role == "dev":
        if (not cfg.production_read_only or not cfg.staff_enabled or not cfg.staff_ticket_reads_enabled
                or not cfg.page_groups.get("operator") or not cfg.page_workspaces_enabled):
            raise HTTPException(503, "社内担当者の設定をご確認ください。")
        return load_staff_workspaces(account.devrev_user_id, cfg.staff_workspace_access.get(account.devrev_user_id, []),
                                     cfg.portal_directory_token.get_secret_value())
    if (not cfg.production_read_only or not isinstance(account, PreviewAccount) or account.role != "rev"
            or not cfg.page_groups.get("operator") or not cfg.page_workspaces_enabled
            or not cfg.operator_ticket_reads_enabled or not cfg.portal_directory_token.get_secret_value()):
        raise HTTPException(503, "オペレーターの設定をご確認ください。")
    assigned = cfg.operator_workspace_access.get(account.devrev_user_id, [])
    return [choice for choice in load_portal_workspaces(account.devrev_user_id, cfg.portal_directory_token.get_secret_value())
            if choice.devrev_id in assigned]


def operator_service(cfg: SupportSettings, api: httpx.Client, account: PreviewAccount, workspace: PortalWorkspace):
    return StaffTickets(cfg, api, account, workspace) if account.role == "dev" else OperatorTickets(cfg, api, account, workspace)


def customer_workspaces(cfg: SupportSettings, account: SupportAccount) -> list[PortalWorkspace]:
    if (not cfg.production_read_only or not isinstance(account, PreviewAccount) or account.role != "rev"
            or not cfg.page_groups.get("customer") or not cfg.page_workspaces_enabled
            or not cfg.customer_ticket_reads_enabled or not cfg.portal_directory_token.get_secret_value()):
        raise HTTPException(503, "問い合わせの設定をご確認ください。")
    return load_portal_workspaces(account.devrev_user_id, cfg.portal_directory_token.get_secret_value())


def article_workspaces(cfg: SupportSettings, account: SupportAccount, page: str) -> list[PortalWorkspace]:
    if not cfg.production_read_only or not cfg.page_workspaces_enabled or not isinstance(account, PreviewAccount):
        raise HTTPException(503, "記事の設定をご確認ください。")
    if account.role == "dev":
        if page != "operator" or not cfg.staff_enabled:
            raise HTTPException(403, "記事を閲覧する権限がありません。")
        return load_staff_workspaces(account.devrev_user_id, cfg.staff_workspace_access.get(account.devrev_user_id, []),
                                     cfg.portal_directory_token.get_secret_value())
    choices = load_portal_workspaces(account.devrev_user_id, cfg.portal_directory_token.get_secret_value())
    if page == "operator":
        choices = [choice for choice in choices if choice.devrev_id in cfg.operator_workspace_access.get(account.devrev_user_id, [])]
    return choices


def issue_support_form(request: Request, bucket: str, account: SupportAccount, workspace: str, target: str) -> str:
    submission = uuid4().hex
    forms = dict(request.session.get(bucket, {}))
    forms[submission] = [account.devrev_user_id, workspace, target]
    while len(forms) > 5:
        del forms[next(iter(forms))]
    request.session[bucket] = forms
    return submission


def render_page_shell(request: Request, account: SupportAccount | None, page: str, workspace: str = "", ticket: str = ""):
    cfg = settings()
    if not cfg.page_shells_enabled:
        raise HTTPException(404)
    if account is None:
        return RedirectResponse("/support/", status_code=303)
    allowed_pages = page_shells_for(cfg, account, request)
    if page not in allowed_pages:
        raise HTTPException(403, "このページを開く権限がありません。")
    workspaces = []
    if cfg.page_workspaces_enabled and account.role == "rev" and not ((page == "operator" and cfg.operator_ticket_reads_enabled) or (page == "customer" and cfg.customer_ticket_reads_enabled)):
        workspaces = load_portal_workspaces(account.devrev_user_id, cfg.portal_directory_token.get_secret_value())
    operator_reads = page == "operator" and (cfg.staff_ticket_reads_enabled if account.role == "dev" else cfg.operator_ticket_reads_enabled)
    if operator_reads:
        workspaces = operator_workspaces(cfg, account)
    if page == "customer" and cfg.customer_ticket_reads_enabled:
        workspaces = customer_workspaces(cfg, account)
    if cfg.articles_enabled and not operator_reads and not (page == "customer" and cfg.customer_ticket_reads_enabled):
        workspaces = article_workspaces(cfg, account, page)
    selected = find_workspace(workspaces, workspace) if workspace else (workspaces[0] if len(workspaces) == 1 else None)
    items, selected_ticket, replies = [], None, []
    operator_reply_enabled, submission = False, ""
    customer_create_enabled, customer_reply_enabled = False, False
    customer_create_submission, customer_reply_submission = "", ""
    reads_enabled = page == "customer" and cfg.customer_ticket_reads_enabled
    if reads_enabled:
        if ticket and selected is None:
            raise HTTPException(404, "ワークスペースを選択してください。")
        if selected:
            with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
                reader = PreviewTickets(cfg, api)
                items = reader.list_for(account, workspace_id=selected.devrev_id)
                if ticket:
                    selected_ticket, replies = reader.detail_for(ticket, account, workspace_id=selected.devrev_id)
                    customer = CustomerTickets(cfg, api, account, selected)
                    selected_ticket = replace(selected_ticket, attributes=customer.attributes_for(ticket))
                if selected.devrev_id in cfg.customer_write_workspaces and (cfg.customer_creates_enabled or cfg.customer_replies_enabled):
                    writer = customer if ticket else CustomerTickets(cfg, api, account, selected)
                    customer_create_enabled = writer.can_create()
                    customer_reply_enabled = bool(selected_ticket and writer.can_reply_to(selected_ticket.object_id))
                    if customer_create_enabled:
                        customer_create_submission = issue_support_form(request, "customer_forms", account, selected.id, "new")
                    if customer_reply_enabled:
                        customer_reply_submission = issue_support_form(request, "customer_forms", account, selected.id, ticket)
    elif operator_reads:
        if ticket and selected is None:
            raise HTTPException(404, "ワークスペースを選択してください。")
        if selected:
            with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
                reader = operator_service(cfg, api, account, selected)
                items = reader.listing()
                if ticket:
                    selected_ticket, replies = reader.detail(ticket)
                    operator_reply_enabled = selected_ticket.reply_allowed
                    if operator_reply_enabled:
                        submission = issue_support_form(request, "operator_forms", account, selected.id, ticket)
    elif ticket:
        raise HTTPException(404, "チケットが見つかりません。")
    article_items, article_error = [], False
    if cfg.articles_enabled and selected:
        try:
            with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
                article_items = ArticleReader(cfg, api, account, selected, page).listing()[:3]
        except HTTPException as exc:
            if exc.status_code not in {502, 503}:
                raise
            article_error = True
    return render(request, f"{page}_shell.html", account=account, shell_page=page,
                  page_shells=allowed_pages, shell_workspaces=workspaces, selected_workspace=selected,
                  shell_tickets=items, shell_ticket=selected_ticket, shell_replies=replies,
                  shell_reads_enabled=reads_enabled or operator_reads,
                  operator_reply_enabled=operator_reply_enabled, operator_submission=submission,
                  customer_create_enabled=customer_create_enabled, customer_reply_enabled=customer_reply_enabled,
                  customer_create_submission=customer_create_submission, customer_reply_submission=customer_reply_submission,
                  articles_enabled=cfg.articles_enabled, article_items=article_items, article_error=article_error)


@app.get("/customer/", response_class=HTMLResponse)
def customer_page_shell(request: Request, account: OptionalAccount, workspace: str = "", ticket: str = ""):
    return render_page_shell(request, account, "customer", workspace, ticket)


@app.get("/operator/", response_class=HTMLResponse)
def operator_page_shell(request: Request, account: OptionalAccount, workspace: str = "", ticket: str = ""):
    return render_page_shell(request, account, "operator", workspace, ticket)


@app.post('/customer/plug/session-token', dependencies=[Depends(csrf_guard)])
def customer_plug_session(account: SignedIn):
    cfg = settings()
    if not cfg.production_read_only or not cfg.page_shells_enabled or not cfg.customer_plug_enabled:
        raise HTTPException(404)
    if account.role != 'rev' or 'customer' not in page_shells_for(cfg, account):
        raise HTTPException(403, 'チャットを開く権限がありません。')
    return JSONResponse({'access_token': issue_customer_plug_session(cfg, account)})


@app.post("/operator/tickets/{ticket_id}/replies", dependencies=[Depends(csrf_guard)])
def operator_reply(
    request: Request, account: SignedIn, ticket_id: str,
    workspace: Annotated[str, Form(max_length=80)], message: Annotated[str, Form(max_length=4000)],
    submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")],
):
    cfg = settings()
    if not cfg.page_shells_enabled or not (cfg.staff_replies_enabled if account.role == "dev" else cfg.operator_replies_enabled):
        raise HTTPException(404)
    if "operator" not in page_shells_for(cfg, account):
        raise HTTPException(403, "回答ページを開く権限がありません。")
    if request.session.get("operator_forms", {}).get(submission) != [account.devrev_user_id, workspace, ticket_id]:
        raise HTTPException(403, "回答フォームを開き直してください。")
    selected = find_workspace(operator_workspaces(cfg, account), workspace)
    message = clean_message(message)
    with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
        operator_service(cfg, api, account, selected).reply_to_shared(ticket_id, message, submission)
    return RedirectResponse("/support/operator/?" + urlencode({"workspace": workspace, "ticket": ticket_id}), status_code=303)


def customer_write_context(request: Request, cfg: SupportSettings, account: SupportAccount,
                           workspace: str, target: str, submission: str) -> PortalWorkspace:
    if "customer" not in page_shells_for(cfg, account):
        raise HTTPException(403, "問い合わせページを開く権限がありません。")
    if request.session.get("customer_forms", {}).get(submission) != [account.devrev_user_id, workspace, target]:
        raise HTTPException(403, "問い合わせフォームを開き直してください。")
    return find_workspace(customer_workspaces(cfg, account), workspace)


@app.post("/customer/tickets/new", dependencies=[Depends(csrf_guard)])
def customer_create(
    request: Request, account: SignedIn, workspace: Annotated[str, Form(max_length=80)],
    title: Annotated[str, Form(max_length=160)], body: Annotated[str, Form(max_length=4000)],
    submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")],
):
    cfg = settings()
    if not cfg.page_shells_enabled or not cfg.customer_creates_enabled:
        raise HTTPException(404)
    selected = customer_write_context(request, cfg, account, workspace, "new", submission)
    title, body = clean_message(title), clean_message(body)
    with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
        service = CustomerTickets(cfg, api, account, selected)
        if not service.can_create():
            raise HTTPException(403, "問い合わせの作成は有効になっていません。")
        with ticket_client(cfg.customer_create_token.get_secret_value()) as writer:
            ticket_id = service.create(writer, title, body, submission)
    return RedirectResponse("/support/customer/?" + urlencode({"workspace": workspace, "ticket": ticket_id}), status_code=303)


@app.post("/customer/tickets/{ticket_id}/replies", dependencies=[Depends(csrf_guard)])
def customer_reply(
    request: Request, account: SignedIn, ticket_id: str, workspace: Annotated[str, Form(max_length=80)],
    message: Annotated[str, Form(max_length=4000)], submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")],
):
    cfg = settings()
    if not cfg.page_shells_enabled or not cfg.customer_replies_enabled:
        raise HTTPException(404)
    selected = customer_write_context(request, cfg, account, workspace, ticket_id, submission)
    message = clean_message(message)
    with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
        CustomerTickets(cfg, api, account, selected).reply(ticket_id, message, submission)
    return RedirectResponse("/support/customer/?" + urlencode({"workspace": workspace, "ticket": ticket_id}), status_code=303)


def article_page_context(cfg: SupportSettings, account: SupportAccount | None, page: str, workspace: str):
    if page not in {"customer", "operator"} or not cfg.page_shells_enabled or not cfg.articles_enabled:
        raise HTTPException(404)
    if account is None:
        raise HTTPException(401, "ログインしてください。")
    if page not in page_shells_for(cfg, account):
        raise HTTPException(403, "記事ページを開く権限がありません。")
    choices = article_workspaces(cfg, account, page)
    selected = find_workspace(choices, workspace) if workspace else (choices[0] if len(choices) == 1 else None)
    if selected is None:
        raise HTTPException(404, "企業・ワークスペースを選択してください。")
    return choices, selected


@app.get("/{page}/articles", response_class=HTMLResponse)
def article_listing(request: Request, account: OptionalAccount, page: str,
                    workspace: str = "", q: str = Query(default="", max_length=120)):
    cfg = settings()
    choices, selected = article_page_context(cfg, account, page, workspace)
    with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
        items = ArticleReader(cfg, api, account, selected, page).listing(q)
    return render(request, "articles.html", account=account, shell_page=page, shell_workspaces=choices,
                  selected_workspace=selected, articles=items, query=q)


@app.get("/{page}/articles/view", response_class=HTMLResponse)
def article_detail(request: Request, account: OptionalAccount, page: str,
                   id: str = Query(max_length=255), workspace: str = ""):
    cfg = settings()
    choices, selected = article_page_context(cfg, account, page, workspace)
    with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
        item = ArticleReader(cfg, api, account, selected, page).read(id)
    return render(request, "article.html", account=account, shell_page=page, shell_workspaces=choices,
                  selected_workspace=selected, article=item)


@app.get("/conversations", response_class=HTMLResponse)
def conversations(request: Request, account: OptionalAccount, conversation: str | None = None):
    if account is None:
        return RedirectResponse("/support/", status_code=303)
    cfg = settings()
    if cfg.production_read_only and account.role == "dev":
        raise HTTPException(403, "社内担当者はサポート対応ページをご利用ください。")
    if cfg.mode == "ticket-local":
        return RedirectResponse("/support/tickets", status_code=303)
    sessions = []
    selected = None
    if isinstance(account, PreviewAccount):
        sessions = [account.conversation_id]
        if not cfg.production_read_only or cfg.production_chat_enabled:
            with ConversationHistory(cfg.conversation_token, account.conversation_id) as history:
                sessions = history.sessions(account, include_configured=not cfg.production_read_only)
        selected = conversation or (account.conversation_id if cfg.production_read_only else sessions[0])
        if selected not in sessions:
            raise HTTPException(404, "会話が見つかりません。")
    return render(request, "chat.html", account=account, conversations=sessions,
                  selected_conversation=selected, new_conversation_submission=uuid4().hex)


@app.post("/conversations", dependencies=[Depends(enabled), Depends(csrf_guard)])
def new_conversation(account: SignedIn, submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")]):
    cfg = settings()
    if (not isinstance(account, PreviewAccount) or account.role != "rev"
            or not (cfg.mode == "conversation-preview" or cfg.production_chat_enabled)):
        raise HTTPException(403, "会話を作成する権限がありません。")
    author_token = None
    if cfg.production_chat_enabled or cfg.preview_rev_aat:
        with ticket_client(cfg.conversation_token) as api:
            author_token = PreviewTickets(cfg, api).rev_session(account)
    with ConversationHistory(cfg.conversation_token, account.conversation_id) as history:
        conversation = history.create_session(
            account, submission, author_token=author_token, trusted_registry=cfg.production_read_only,
        )
    return RedirectResponse("/support/conversations?" + urlencode({"conversation": conversation}), status_code=303)


def authorized_conversation(account, conversation):
    if settings().production_read_only and account.role == "dev":
        raise HTTPException(403, "サポート対応ページをご利用ください。")
    selected = conversation or account.conversation_id
    if selected == account.conversation_id:
        return selected
    cfg = settings()
    if cfg.production_read_only and not cfg.production_chat_enabled:
        raise HTTPException(404, "会話が見つかりません。")
    with ConversationHistory(cfg.conversation_token, account.conversation_id) as history:
        if selected not in history.sessions(account, include_configured=not cfg.production_read_only):
            raise HTTPException(404, "会話が見つかりません。")
    return selected


@app.post("/login", dependencies=[Depends(enabled), Depends(csrf_guard)])
def login(
    request: Request,
    db: Db,
    username: Annotated[str, Form(max_length=80)],
    password: Annotated[str, Form(max_length=128)],
):
    cfg = settings()
    name = username.strip()
    if cfg.uses_configured_accounts:
        account = next((item for item in cfg.configured_accounts if item.username == name), None)
    else:
        account = db.scalar(select(Account).where(Account.username == name))
    password_hash = account.password_hash if account else None
    if account and cfg.production_read_only and account.role == "rev":
        member = restaurant_member(account)
        password_hash = member.password_hash if member else None
    valid = check_password_hash(password_hash or DUMMY_HASH, password)
    if account is None or not valid:
        return render(request, "login.html", account=None, status_code=401, error="ユーザー名またはパスワードをご確認ください。")
    if cfg.production_read_only and account.role == "dev":
        with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
            create_staff_session(cfg, api, account)
    request.session.clear()
    request.session["account_id"] = account.id
    return RedirectResponse("/support/", status_code=303)


@app.post("/logout", dependencies=[Depends(enabled), Depends(csrf_guard)])
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/support/", status_code=303)


def chat_enabled() -> None:
    if settings().mode == "ticket-local":
        raise HTTPException(404)


def chat_submission(account_id: str, mode: str, latest: str = "") -> str:
    return sha256(f"support-chat/{mode}/{account_id}/{latest}".encode()).hexdigest()[:32]


def accepted_chat_retry(saved: str, submitted: str) -> dict:
    if saved != submitted:
        raise HTTPException(409, "別のメッセージが先に送信されました。")
    return {"accepted": True}


@app.get("/chat", dependencies=[Depends(chat_enabled)])
def chat_history(account: SignedIn, db: Db, conversation: str | None = None):
    cfg = settings()
    if isinstance(account, PreviewAccount):
        selected = authorized_conversation(account, conversation)
        token = cfg.conversation_token
        if cfg.production_read_only:
            with ticket_client("") as api:
                token = PreviewTickets(cfg, api).rev_session(account)
        with ConversationHistory(token, selected) as history:
            inputs, results = history.history()
            latest = max(inputs, key=lambda key: (inputs[key]["created_date"], key), default="")
            records = history.turns(inputs, results)
    else:
        refresh_pending(db, account.id, cfg.mode)
        turns = db.scalars(chat_turns(account.id, cfg.mode).limit(100)).all()
        latest = turns[0].id if turns else ""
        records = [
            {"message": turn.message, "state": turn.state, "answer": turn.answer}
            for turn in reversed(turns)
        ]
    return JSONResponse(records, headers={"X-Support-Chat-Submission": chat_submission(account.id, cfg.mode + (selected if isinstance(account, PreviewAccount) and selected != account.conversation_id else ""), latest)})


def chat_turns(account_id: str, mode: str):
    return select(Turn).where(Turn.account_id == account_id, Turn.mode == mode).order_by(
        Turn.created_at.desc(), Turn.id.desc()
    )


def require_chat_submission(submission: str, account_id: str, mode: str, latest: str, pending: bool) -> None:
    if pending:
        raise HTTPException(409, "返答を待ってから送信してください。")
    if submission != chat_submission(account_id, mode, latest):
        raise HTTPException(409, "会話が更新されました。履歴を確認してもう一度送信してください。")


@app.post("/chat", dependencies=[Depends(chat_enabled), Depends(enabled), Depends(csrf_guard)], status_code=202)
def send_message(
    account: SignedIn, db: Db, message: Annotated[str, Form(max_length=4000)],
    submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")],
    conversation: Annotated[str | None, Form()] = None,
):
    cfg = settings()
    if cfg.production_read_only and not cfg.production_chat_enabled:
        raise HTTPException(403, "この画面では会話履歴を閲覧できます。")
    message = clean_message(message)
    account_id = account.id
    turn_id = submission
    if isinstance(account, PreviewAccount):
        if not cfg.webhook_id or not cfg.agent_id or not cfg.agent_token or not cfg.webhook_secret:
            raise HTTPException(503, "エージェントの接続準備中です。")
        selected = authorized_conversation(account, conversation)
        session_mode = cfg.mode + (selected if selected != account.conversation_id else "")
        native_rev = account.role == "rev" and bool(cfg.production_read_only or cfg.preview_rev_aat)
        with ConversationHistory(cfg.conversation_token, selected) as history:
            inputs, results = history.history()
            if turn_id in inputs:
                if native_rev and not PreviewTickets.is_rev_author(inputs[turn_id], account):
                    raise HTTPException(409, "この送信IDの投稿者を確認できませんでした。")
                return accepted_chat_retry(inputs[turn_id]["body"], message)
            latest = max(inputs, key=lambda key: (inputs[key]["created_date"], key), default="")
            pending = any(key not in results and history.age(item) < 180 for key, item in inputs.items())
            require_chat_submission(submission, account_id, session_mode, latest, pending)
            author_token = None
            private_to = None
            if native_rev:
                private_to = token_subject(cfg.conversation_token)
                if not private_to or ":devu/" not in private_to:
                    raise HTTPException(503, "会話履歴の閲覧者設定をご確認ください。")
                with ticket_client(cfg.conversation_token) as api:
                    author_token = PreviewTickets(cfg, api).rev_session(account)
            # DevRev enforces external-reference uniqueness within the conversation.
            try:
                if native_rev:
                    saved = history.write(
                        turn_id, "input", message, author_token=author_token, private_to=private_to,
                    ).get("timeline_entry") or {}
                    if saved.get("visibility") != "private" or not PreviewTickets.is_rev_author(saved, account):
                        raise HTTPException(502, "メッセージは保存されましたが、DevRevの投稿者をご確認ください。")
                else:
                    history.write(turn_id, "input", message)
            except HTTPException as exc:
                if exc.status_code != 409:
                    raise
                inputs, _ = history.history()
                if turn_id not in inputs:
                    raise
                if native_rev and not PreviewTickets.is_rev_author(inputs[turn_id], account):
                    raise HTTPException(409, "この送信IDの投稿者を確認できませんでした。") from None
                return accepted_chat_retry(inputs[turn_id]["body"], message)
            try:
                execute(cfg, account_id=account_id, turn_id=turn_id, message=message, conversation_id=selected if selected != account.conversation_id else None)
            except (httpx.HTTPStatusError, ValueError):
                history.finish(turn_id, FAILURE, failed=True,
                               private_to=account.devrev_user_id if cfg.production_read_only else None)
            except httpx.RequestError:
                # The request may still have been accepted.
                pass
        return {"accepted": True}
    refresh_pending(db, account_id, cfg.mode)
    turns = chat_turns(account_id, cfg.mode)
    existing = db.scalar(turns.where(Turn.id == turn_id))
    if existing is not None:
        return accepted_chat_retry(existing.message, message)
    latest = db.scalar(turns.limit(1))
    require_chat_submission(submission, account_id, cfg.mode, latest.id if latest else "", bool(
        latest and latest.state == "pending"
    ))
    db.add(Turn(id=turn_id, account_id=account_id, message=message, mode=cfg.mode, created_at=now_ms()))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(turns.where(Turn.id == turn_id))
        if existing is not None:
            return accepted_chat_retry(existing.message, message)
        raise HTTPException(409, "返答を待ってから送信してください。") from None
    if cfg.mode == "agent-preview":
        try:
            execute(cfg, account_id=account_id, turn_id=turn_id, message=message)
        except (httpx.HTTPStatusError, ValueError):
            complete_turn(db, turn_id, account_id, cfg.mode, "failed", FAILURE)
        except httpx.RequestError:
            # An accepted request can still produce a callback after a transport timeout.
            pass
    return {"accepted": True}


def clean_message(message: str) -> str:
    message = message.strip()
    if not message or "\x00" in message:
        raise HTTPException(422, "メッセージを入力してください。")
    return message


def reply_enabled() -> None:
    cfg = settings()
    if cfg.mode != "demo" and not cfg.ticket_replies_enabled:
        raise HTTPException(404)


def note_enabled() -> None:
    if not settings().ticket_notes_enabled:
        raise HTTPException(404)


@app.get("/tickets", response_class=HTMLResponse)
def tickets(request: Request, account: OptionalAccount, db: Db, workspace: str = ""):
    if account is None:
        return RedirectResponse("/support/", status_code=303)
    cfg = settings()
    if cfg.production_read_only and account.role == "dev":
        raise HTTPException(403, "社内担当者はサポート対応ページをご利用ください。")
    if not cfg.tickets_enabled:
        raise HTTPException(404)
    workspaces = available_workspaces(cfg, account)
    selected_workspace = find_workspace(workspaces, workspace) if workspace else None
    if cfg.mode == "demo":
        items = db.scalars(allowed_tickets(account).order_by(Ticket.id)).all()
    else:
        with ticket_client(ticket_read_token(cfg, selected_workspace)) as api:
            workspace_id = selected_workspace.devrev_id if selected_workspace else None
            items = PreviewTickets(cfg, api).list_for(account, workspace_id=workspace_id)
    return render(request, "tickets.html", account=account, tickets=items,
                  workspaces=workspaces, selected_workspace=selected_workspace,
                  create_enabled=cfg.ticket_creation_enabled and isinstance(account, PreviewAccount) and account.role == "rev")


def ticket_for(ticket_id: str, account: Account, db: Session) -> Ticket:
    ticket = db.scalar(allowed_tickets(account).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(404, "チケットが見つかりません。")
    return ticket


def ticket_client(token: str) -> httpx.Client:
    return httpx.Client(
        base_url="https://api.devrev.ai",
        headers={"Authorization": f"Bearer {token}"} if token else None,
        timeout=5,
    )


def ticket_read_token(cfg: SupportSettings, workspace: PortalWorkspace | None) -> str:
    if workspace:
        return cfg.portal_directory_token.get_secret_value()
    return "" if cfg.production_read_only else cfg.ticket_token


def require_ticket_creation(account: SignedIn) -> PreviewAccount:
    if not settings().ticket_creation_enabled or not isinstance(account, PreviewAccount) or account.role != "rev":
        raise HTTPException(403, "チケットを作成する権限がありません。")
    return account


TicketCreator = Annotated[PreviewAccount, Depends(require_ticket_creation)]


@app.get("/tickets/new", response_class=HTMLResponse)
def new_ticket(request: Request, account: TicketCreator):
    return render(request, "ticket_new.html", account=account, submission=uuid4().hex)


@app.post("/tickets/new", dependencies=[Depends(enabled), Depends(csrf_guard)])
def create_ticket(
    account: TicketCreator,
    title: Annotated[str, Form(max_length=160)],
    body: Annotated[str, Form(max_length=4000)],
    submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")],
):
    title, body = clean_message(title), clean_message(body)
    cfg = settings()
    with ticket_client(cfg.ticket_token) as api:
        display_id = PreviewTickets(cfg, api).create_for(account, title, body, submission)
    return RedirectResponse(f"/support/tickets/{display_id}", status_code=303)


@app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
def ticket_detail(request: Request, account: OptionalAccount, db: Db, ticket_id: str, workspace: str = ""):
    if account is None:
        return RedirectResponse("/support/", status_code=303)
    cfg = settings()
    if cfg.production_read_only and account.role == "dev":
        raise HTTPException(403, "社内担当者はサポート対応ページをご利用ください。")
    if not cfg.tickets_enabled:
        raise HTTPException(404)
    selected_workspace = find_workspace(available_workspaces(cfg, account), workspace) if workspace else None
    if cfg.mode == "demo":
        ticket = ticket_for(ticket_id, account, db)
        replies = visible_replies(db, ticket, account)
    else:
        with ticket_client(ticket_read_token(cfg, selected_workspace)) as api:
            workspace_id = selected_workspace.devrev_id if selected_workspace else None
            ticket, replies = PreviewTickets(cfg, api).detail_for(ticket_id, account, workspace_id=workspace_id)
        if cfg.production_read_only and selected_workspace is None and cfg.portal_directory_token.get_secret_value():
            workspaces = available_workspaces(cfg, account)
            if workspaces:
                with ticket_client(cfg.portal_directory_token.get_secret_value()) as api:
                    ticket = PreviewTickets(cfg, api).enrich_customer_details(ticket, account, workspaces)
    return render(
        request, "ticket.html", account=account, ticket=ticket,
        replies=replies, selected_workspace=selected_workspace,
        reply_enabled=cfg.mode == "demo" or ticket.reply_allowed,
        note_enabled=cfg.ticket_notes_enabled and account.role == "dev" and ticket.reply_allowed,
        submission=uuid4().hex,
    )


@app.post("/tickets/{ticket_id}/replies", dependencies=[Depends(reply_enabled), Depends(enabled), Depends(csrf_guard)])
def reply(
    account: SignedIn, db: Db, ticket_id: str, message: Annotated[str, Form(max_length=4000)],
    submission: Annotated[str | None, Form(pattern=r"^[a-f0-9]{32}$")] = None,
):
    message = clean_message(message)
    if isinstance(account, PreviewAccount):
        if submission is None:
            raise HTTPException(422, "フォームを開き直してください。")
        cfg = settings()
        with ticket_client(cfg.ticket_token) as reader, ticket_client(cfg.ticket_reply_token) as writer:
            PreviewTickets(cfg, reader).reply_to(ticket_id, account, writer, message, submission)
        return RedirectResponse(f"/support/tickets/{ticket_id}", status_code=303)

    ticket = ticket_for(ticket_id, account, db)
    db.add(Reply(ticket_id=ticket.id, author=account.username if account.role == "rev" else "サポート担当",
                 body=message, visibility="external"))
    db.commit()
    return RedirectResponse(f"/support/tickets/{ticket.id}", status_code=303)


@app.post("/tickets/{ticket_id}/notes", dependencies=[Depends(note_enabled), Depends(csrf_guard)])
def add_ticket_note(
    account: SignedIn, ticket_id: str, message: Annotated[str, Form(max_length=4000)],
    submission: Annotated[str, Form(pattern=r"^[a-f0-9]{32}$")],
):
    if not isinstance(account, PreviewAccount):
        raise HTTPException(404)
    cfg = settings()
    message = clean_message(message)
    with ticket_client(cfg.ticket_token) as reader, ticket_client(cfg.ticket_reply_token) as writer:
        PreviewTickets(cfg, reader).reply_to(ticket_id, account, writer, message, submission, visibility="internal")
    return RedirectResponse(f"/support/tickets/{ticket_id}", status_code=303)


preview_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
preview_app.mount("/support", app)
