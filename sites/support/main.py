"""Independent support UI with server-side identity and ticket access checks."""

import secrets
from hmac import digest
from pathlib import Path
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Form, HTTPException, Request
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
from .config import PreviewAccount, settings
from .conversations import ConversationHistory
from .store import Account, Reply, Ticket, Turn, allowed_tickets, complete_turn, now_ms, refresh_pending, visible_replies

from .tickets import PreviewTickets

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
        source = cfg.preview_session_key if cfg.uses_configured_accounts else resolved_secret_key()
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
    return response


@app.exception_handler(RequestValidationError)
async def invalid_form(_request: Request, _exc: RequestValidationError):
    return JSONResponse({"detail": "入力内容をご確認ください。"}, status_code=422)


def enabled() -> None:
    if not settings().enabled:
        raise HTTPException(503, "サポートサイトは準備中です。")


def account_for(request: Request, db: Db, _: Annotated[None, Depends(enabled)]) -> SupportAccount | None:
    account_id = request.session.get("account_id")
    if not account_id:
        return None
    cfg = settings()
    if cfg.uses_configured_accounts:
        return next((account for account in cfg.preview_accounts if account.id == account_id), None)
    return db.get(Account, account_id)


OptionalAccount = Annotated[SupportAccount | None, Depends(account_for)]


def require_account(account: OptionalAccount) -> SupportAccount:
    if account is None:
        raise HTTPException(401, "ログインしてください。")
    return account


SignedIn = Annotated[SupportAccount, Depends(require_account)]


def render(request: Request, template: str, *, status_code: int = 200, **context):
    if "csrf" not in request.session:
        request.session["csrf"] = secrets.token_urlsafe(32)
    cfg = settings()
    return templates.TemplateResponse(
        request,
        template,
        {"csrf": request.session["csrf"], "demo": cfg.mode == "demo",
         "tickets_enabled": cfg.tickets_enabled, "ticket_local": cfg.mode == "ticket-local", **context},
        status_code=status_code,
    )


def csrf_guard(request: Request, csrf: Annotated[str, Form(max_length=128)]) -> None:
    if not matches(csrf, request.session.get("csrf", "")):
        raise HTTPException(403, "フォームを開き直してください。")


@app.get("/", response_class=HTMLResponse)
def home(request: Request, account: OptionalAccount):
    if account and settings().mode == "ticket-local":
        return RedirectResponse("/support/tickets", status_code=303)
    return render(request, "chat.html" if account else "login.html", account=account)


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
        account = next((item for item in cfg.preview_accounts if item.username == name), None)
    else:
        account = db.scalar(select(Account).where(Account.username == name))
    valid = check_password_hash(account.password_hash if account else DUMMY_HASH, password)
    if account is None or not valid:
        return render(request, "login.html", account=None, status_code=401, error="ユーザー名またはパスワードをご確認ください。")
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


@app.get("/chat", dependencies=[Depends(chat_enabled)])
def chat_history(account: SignedIn, db: Db):
    cfg = settings()
    if isinstance(account, PreviewAccount):
        with ConversationHistory(cfg.conversation_token, account.conversation_id) as history:
            return history.turns()
    mode = cfg.mode
    refresh_pending(db, account.id, mode)
    turns = db.scalars(
        select(Turn).where(Turn.account_id == account.id, Turn.mode == mode)
        .order_by(Turn.created_at.desc(), Turn.id.desc()).limit(100)
    ).all()
    return [
        {"message": turn.message, "state": turn.state, "answer": turn.answer}
        for turn in reversed(turns)
    ]


@app.post("/chat", dependencies=[Depends(chat_enabled), Depends(enabled), Depends(csrf_guard)], status_code=202)
def send_message(account: SignedIn, db: Db, message: Annotated[str, Form(max_length=4000)]):
    message = clean_message(message)
    cfg = settings()
    account_id = account.id
    if isinstance(account, PreviewAccount):
        if not cfg.webhook_id or not cfg.agent_id or not cfg.agent_token or not cfg.webhook_secret:
            raise HTTPException(503, "エージェントの接続準備中です。")
        with ConversationHistory(cfg.conversation_token, account.conversation_id) as history:
            if any(turn["state"] == "pending" for turn in history.turns()):
                raise HTTPException(409, "返答を待ってから送信してください。")
            turn_id = uuid4().hex
            history.write(turn_id, "input", message)
            try:
                execute(cfg, account_id=account_id, turn_id=turn_id, message=message)
            except (httpx.HTTPStatusError, ValueError):
                history.finish(turn_id, FAILURE, failed=True)
            except httpx.RequestError:
                # The request may still have been accepted.
                pass
        return {"accepted": True}
    refresh_pending(db, account_id, cfg.mode)
    turn = Turn(account_id=account_id, message=message, mode=cfg.mode, created_at=now_ms())
    db.add(turn)
    try:
        db.flush()
        turn_id = turn.id
        db.commit()
    except IntegrityError:
        db.rollback()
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
def tickets(request: Request, account: OptionalAccount, db: Db):
    if account is None:
        return RedirectResponse("/support/", status_code=303)
    cfg = settings()
    if not cfg.tickets_enabled:
        raise HTTPException(404)
    if cfg.mode == "demo":
        items = db.scalars(allowed_tickets(account).order_by(Ticket.id)).all()
    else:
        with ticket_client(cfg.ticket_token) as api:
            items = PreviewTickets(cfg, api).list_for(account)
    return render(request, "tickets.html", account=account, tickets=items)


def ticket_for(ticket_id: str, account: Account, db: Session) -> Ticket:
    ticket = db.scalar(allowed_tickets(account).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(404, "チケットが見つかりません。")
    return ticket


def ticket_client(token: str) -> httpx.Client:
    return httpx.Client(
        base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"}, timeout=5,
    )


@app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
def ticket_detail(request: Request, account: OptionalAccount, db: Db, ticket_id: str):
    if account is None:
        return RedirectResponse("/support/", status_code=303)
    cfg = settings()
    if not cfg.tickets_enabled:
        raise HTTPException(404)
    if cfg.mode == "demo":
        ticket = ticket_for(ticket_id, account, db)
        replies = visible_replies(db, ticket, account)
    else:
        with ticket_client(cfg.ticket_token) as api:
            ticket, replies = PreviewTickets(cfg, api).detail_for(ticket_id, account)
    return render(
        request, "ticket.html", account=account, ticket=ticket,
        replies=replies,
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
