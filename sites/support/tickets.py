"""Ticket access for signed-in Rev users and explicitly selected preview fixtures."""

import base64
import binascii
import json
import re
from time import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from itertools import count
from typing import Literal

import httpx
from fastapi import HTTPException

from .config import PreviewAccount, SupportSettings
from .portal import PortalWorkspace, WorkspaceSessionContext
from .store import Account
from .ticket_attributes import TicketAttribute

TicketAccount = Account | PreviewAccount
REV_REPLY_REFERENCE = "kon-support-reply/rev/"
REV_REPLY_PREFIX = "【依頼者（Rev）からの返信・サポートサイト経由】\n"
REV_REPLY_LABEL = "kon-support-source-rev"
REV_READ_SESSION_MINUTES = 5
TICKET_DISPLAY_ID = re.compile(r"TKT-[0-9]+")
JAPAN_TIME = timezone(timedelta(hours=9))


@dataclass(frozen=True)
class PreviewTicket:
    id: str
    title: str
    description: str
    status: str
    assignee: str
    team: str
    reply_allowed: bool = False
    customer_details: tuple[tuple[str, str], ...] = ()
    object_id: str = ""
    attributes: tuple[TicketAttribute, ...] = ()


@dataclass(frozen=True)
class PreviewComment:
    author: str
    body: str
    visibility: str
    posted_at: str = ""


def display_datetime(value: object) -> str:
    if not isinstance(value, str):
        return ""
    try:
        timestamp = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        return ""
    return timestamp.astimezone(JAPAN_TIME).strftime("%Y/%m/%d %H:%M JST") if timestamp.tzinfo else ""


def customer_ticket_details(work: dict) -> tuple[tuple[str, str], ...]:
    stage = work.get("stage") or {}
    owners = ", ".join(owner["display_name"] for owner in work.get("owned_by") or []
                       if isinstance(owner, dict) and isinstance(owner.get("display_name"), str)
                       and owner["display_name"].strip())
    fields = (
        ("ステージ", stage.get("name") or (stage.get("stage") or {}).get("name")),
        ("担当者", owners),
        ("作成日時", display_datetime(work.get("created_date"))),
    )
    return tuple((label, value) for label, value in fields if isinstance(value, str) and value.strip())


def token_claims(token: str) -> dict:
    try:
        header, payload, signature = token.split(".")
        if not header or not signature:
            return {}
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return claims if isinstance(claims, dict) else {}
    except (ValueError, binascii.Error):
        return {}


def token_subject(token: str) -> str:
    subject = token_claims(token).get("sub")
    return subject if isinstance(subject, str) else ""


def select_rev_aat(primary: str, successor: str, switch_before: int) -> str:
    expiration = token_claims(primary).get("exp")
    replacement_expiration = token_claims(successor).get("exp")
    now = time()
    if (
        type(expiration) is int and expiration <= now + switch_before
        and type(replacement_expiration) is int and replacement_expiration > max(now, expiration)
        and token_subject(primary) and token_subject(primary) == token_subject(successor)
    ):
        return successor
    return primary


def matches_rev_subject(subject: str, user_id: str) -> bool:
    if subject == user_id:
        return True
    parts = subject.split(":")
    expected = user_id.split(":")
    return (
        len(parts) == 6 and len(expected) == 5 and parts[:4] == expected[:4]
        and bool(re.fullmatch(r"revo/[A-Za-z0-9_-]+", parts[4])) and parts[5] == expected[4]
    )


def refs(values: list[dict] | None) -> set[str]:
    return {value["id"] for value in values or [] if value.get("id")}


def permitted(work: dict, account: TicketAccount, team: str | None) -> bool:
    visibility = (work.get("visibility") or {}).get("label")
    if account.role == "rev":
        return visibility == "external" and account.devrev_user_id in refs(work.get("reported_by"))
    return visibility in {"external", "internal"} and (
        account.devrev_user_id in refs(work.get("owned_by"))
        or bool(team and (work.get("group") or {}).get("id") == team)
    )


def project(work: dict, account: TicketAccount, *, reply_allowed: bool = False) -> PreviewTicket:
    is_staff = account.role == "dev"
    owners = work.get("owned_by") or []
    group = work.get("group") or {}
    return PreviewTicket(
        id=work["display_id"],
        title=work.get("title") or "無題",
        description=work.get("body") or "",
        status=work.get("state_display_name") or "—",
        assignee=", ".join(owner.get("display_name") or owner.get("display_id") or "—" for owner in owners)
        if is_staff else "",
        team=(group.get("name") or group.get("display_name") or group.get("display_id") or "—")
        if is_staff else "",
        reply_allowed=reply_allowed,
    )


class PreviewTickets:
    def __init__(self, cfg: SupportSettings, api: httpx.Client):
        self.api = api
        self.production_read_only = cfg.production_read_only
        self.create_part = cfg.preview_ticket_create_part if cfg.ticket_creation_enabled else ""
        self.create_owner = cfg.preview_ticket_create_owner if cfg.ticket_creation_enabled else ""
        self.reply_fixture = cfg.ticket_reply_fixture if cfg.ticket_replies_enabled else ""
        self.notes_enabled = cfg.ticket_notes_enabled
        local_rev_replies = cfg.mode == "ticket-local" and cfg.local_rev_replies
        preview_rev_aat = cfg.preview_rev_aat if cfg.uses_devrev_conversations and cfg.enabled else ""
        self.rev_aat = cfg.production_rev_token if cfg.production_read_only else cfg.local_rev_aat if local_rev_replies else select_rev_aat(
            preview_rev_aat, cfg.preview_rev_next_aat, cfg.rev_aat_switch_before_seconds,
        )
        self.rev_replies = local_rev_replies or bool(preview_rev_aat)
        self.fixtures = {}
        fixture_pairs = () if self.production_read_only else cfg.ticket_fixtures.split(",")
        for pair in fixture_pairs:
            if not pair.strip():
                continue
            display_id, _, object_id = pair.strip().partition("=")
            if not TICKET_DISPLAY_ID.fullmatch(display_id) or not re.fullmatch(
                r"don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:ticket/[A-Za-z0-9]+", object_id
            ):
                raise HTTPException(503, "プレビュー用チケットの設定をご確認ください。")
            self.fixtures[display_id] = object_id

    def read(self, method: str, *, rev_token: str = "", payload: dict | None = None, **params) -> dict:
        try:
            auth = {"headers": {"Authorization": f"Bearer {rev_token}"}} if rev_token else {}
            if payload is None:
                response = self.api.get(f"/{method}", params=params, **auth)
            else:
                response = self.api.post(f"/{method}", json=payload, **auth)
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("Invalid DevRev response")
            return data
        except httpx.HTTPStatusError as exc:
            if method in {"works.get", "internal/works.get"} and exc.response.status_code in {403, 404}:
                raise HTTPException(404, "チケットが見つかりません。") from None
            raise HTTPException(502, "チケットの取得に失敗しました。") from None
        except (httpx.RequestError, ValueError):
            raise HTTPException(502, "チケットの取得に失敗しました。") from None

    def pages(
        self, method: str, field: str, *, rev_token: str = "", page_limit: int | None = 5, **params,
    ) -> Iterator[dict]:
        cursor = None
        seen_cursors: set[str] = set()
        page_numbers = count() if page_limit is None else range(page_limit)
        for _ in page_numbers:
            query = {"limit": 100, **params}
            if cursor:
                query["cursor"] = cursor
            if rev_token:
                data = self.read(method, rev_token=rev_token, payload=query)
            else:
                data = self.read(method, **query)
            items = data.get(field)
            if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
                raise HTTPException(502, "チケットの取得に失敗しました。")
            yield from items
            next_cursor = data.get("next_cursor")
            if not next_cursor:
                return
            if not isinstance(next_cursor, str) or next_cursor in seen_cursors:
                if page_limit is None:
                    raise HTTPException(502, "チケット一覧を最後まで取得できませんでした。")
                return
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    def team_for(self, account: TicketAccount) -> str | None:
        if account.role != "dev" or not account.team:
            return None
        if any(
            (item.get("member") or {}).get("id") == account.devrev_user_id
            for item in self.pages("groups.members.list", "members", group=account.team)
        ):
            return account.team
        return None

    def created_for(self, work: dict, account: TicketAccount) -> bool:
        if not self.create_part or account.role != "rev":
            return False
        reference = work.get("external_ref") or ""
        prefix = f"support-created-preview/{account.devrev_user_id}/"
        return (
            reference.startswith(prefix) and bool(re.fullmatch(r"[a-f0-9]{32}", reference[len(prefix):]))
            and (work.get("applies_to_part") or {}).get("id") == self.create_part
            and work.get("type") == "ticket"
            and refs(work.get("reported_by")) == {account.devrev_user_id}
        )

    def create_for(self, account: PreviewAccount, title: str, body: str, submission: str) -> str:
        if (
            not self.create_part or account.role != "rev"
            or self.create_part.split(":")[2:4] != account.devrev_user_id.split(":")[2:4]
            or self.create_owner.split(":")[2:4] != account.devrev_user_id.split(":")[2:4]
        ):
            raise HTTPException(403, "チケットを作成する権限がありません。")
        reference = f"support-created-preview/{account.devrev_user_id}/{submission}"

        def saved_ticket():
            for work in self.pages("works.list", "works", type="ticket", reported_by=account.devrev_user_id):
                if work.get("external_ref") == reference:
                    if not self.created_for(work, account) or work.get("title") != title or work.get("body") != body:
                        raise HTTPException(409, "同じ送信IDで別のチケットが保存されています。")
                    return work
            return None

        work = saved_ticket()
        if work is None:
            try:
                response = self.api.post("/works.create", json={
                    "type": "ticket", "title": title, "body": body, "applies_to_part": self.create_part,
                    "reported_by": [account.devrev_user_id], "owned_by": [self.create_owner], "external_ref": reference,
                })
                response.raise_for_status()
                work = response.json().get("work") or {}
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in {400, 409}:
                    work = saved_ticket()
                if work is None:
                    raise HTTPException(502, "DevRevにチケットを作成できませんでした。") from None
            except (httpx.RequestError, ValueError):
                raise HTTPException(502, "作成結果を取得できませんでした。チケット一覧をご確認ください。") from None
        display_id = work.get("display_id")
        if not self.created_for(work, account) or not isinstance(display_id, str) or not TICKET_DISPLAY_ID.fullmatch(display_id) or not permitted(work, account, None):
            raise HTTPException(502, "作成したチケットの依頼者と公開範囲を確認できませんでした。")
        return display_id

    def list_for(self, account: TicketAccount, *, workspace_id: str | None = None) -> list[PreviewTicket]:
        if self.production_read_only:
            if workspace_id:
                items = self.pages(
                    "works.list", "works", page_limit=None, type="ticket", reported_by=account.devrev_user_id,
                    **{"ticket.rev_org": workspace_id},
                )
            else:
                items = self.pages(
                    "internal/works.list", "works", rev_token=self.rev_session(account), page_limit=None,
                    type=["ticket"], reported_by=[account.devrev_user_id],
                )
            result = {
                work["display_id"]: project(work, account)
                for work in items
                if self.rev_work_matches(work, work.get("display_id"), account)
                and (not workspace_id or self.workspace_work_matches(work, workspace_id))
            }
            return list(result.values())

        team = self.team_for(account)
        filters = [{"reported_by": account.devrev_user_id}] if account.role == "rev" else [
            {"owned_by": account.devrev_user_id}
        ]
        if team:
            filters.append({"ticket.group": team})
        result = {}
        for query in filters:
            for work in self.pages("works.list", "works", type="ticket", **query):
                display_id = work.get("display_id")
                if (
                    ((display_id in self.fixtures and work.get("id") == self.fixtures[display_id])
                     or self.created_for(work, account))
                    and work.get("type") == "ticket" and permitted(work, account, team)
                ):
                    result[display_id] = project(work, account)
        return list(result.values())

    @staticmethod
    def rev_work_matches(work: dict, display_id: str | None, account: TicketAccount) -> bool:
        visibility = work.get("visibility")
        # DevRev scopes this response to the verified Rev session and can omit visibility.
        customer_visible = "visibility" not in work or (
            isinstance(visibility, dict) and visibility.get("label") == "external"
        )
        object_id = work.get("id")
        tenant = ":".join(account.devrev_user_id.split(":")[2:4])
        return (
            account.role == "rev"
            and isinstance(display_id, str)
            and bool(TICKET_DISPLAY_ID.fullmatch(display_id))
            and isinstance(object_id, str)
            and bool(re.fullmatch(rf"don:core:{re.escape(tenant)}:ticket/[A-Za-z0-9]+", object_id))
            and work.get("display_id") == display_id
            and work.get("type") == "ticket"
            and account.devrev_user_id in refs(work.get("reported_by"))
            and customer_visible
        )

    @staticmethod
    def workspace_work_matches(work: dict, workspace_id: str) -> bool:
        # The server credential can read beyond the customer scope, so require explicit metadata.
        workspace = work.get("rev_org")
        visibility = work.get("visibility")
        return (
            isinstance(workspace, dict) and workspace.get("id") == workspace_id
            and isinstance(visibility, dict) and visibility.get("label") == "external"
        )

    def work_for(
        self, display_id: str, account: TicketAccount, *, rev_token: str = "", workspace_id: str | None = None,
    ) -> dict:
        if self.production_read_only:
            if workspace_id:
                work = self.read("works.get", id=display_id).get("work")
            elif rev_token:
                work = self.read("internal/works.get", id=display_id, rev_token=rev_token).get("work")
            else:
                raise HTTPException(404, "チケットが見つかりません。")
            if (not isinstance(work, dict) or not self.rev_work_matches(work, display_id, account)
                    or (workspace_id and not self.workspace_work_matches(work, workspace_id))):
                raise HTTPException(404, "チケットが見つかりません。")
            return work

        object_id = self.fixtures.get(display_id)
        if not object_id and not (self.create_part and account.role == "rev" and TICKET_DISPLAY_ID.fullmatch(display_id)):
            raise HTTPException(404, "チケットが見つかりません。")
        work = self.read("works.get", id=object_id or display_id).get("work") or {}
        selected = work.get("id") == object_id if object_id else self.created_for(work, account)
        if (
            not selected or work.get("display_id") != display_id
            or work.get("type") != "ticket" or not permitted(work, account, self.team_for(account))
        ):
            raise HTTPException(404, "チケットが見つかりません。")

        return work

    def can_reply(self, work: dict, account: TicketAccount) -> bool:
        reference = work.get("external_ref") or ""
        reporters = refs(work.get("reported_by"))
        created_ticket = bool(
            self.create_part and len(reporters) == 1
            and (work.get("applies_to_part") or {}).get("id") == self.create_part
            and any(re.fullmatch(
                re.escape(f"support-created-preview/{reporter}/") + r"[a-f0-9]{32}", reference,
            ) for reporter in reporters)
        )
        if (
            not self.reply_fixture or work["id"] != self.reply_fixture
            or (work.get("visibility") or {}).get("label") != "external"
            or not (reference.startswith("support-reply-preview-") or created_ticket)
        ):
            return False
        if account.role == "rev":
            return (
                self.rev_replies and account.devrev_user_id in refs(work.get("reported_by"))
                and (not self.rev_aat or (isinstance(account, PreviewAccount) and bool(account.rev_user_ref)))
            )
        return account.devrev_user_id in refs(work.get("owned_by"))

    @staticmethod
    def comment(entry: dict, reporters: set[str]) -> PreviewComment:
        body = entry["body"]
        author = entry.get("created_by") or {}
        posted_at = display_datetime(entry.get("created_date"))
        if entry["visibility"] == "external" and author.get("type") == "rev_user":
            label = "依頼者（Rev）" if author.get("id") in reporters else "Revユーザー"
            return PreviewComment(author=label, body=body, visibility="external", posted_at=posted_at)
        if (
            entry["visibility"] == "external"
            and (entry.get("external_ref") or "").startswith(REV_REPLY_REFERENCE)
            and REV_REPLY_LABEL in (entry.get("labels") or [])
            and body.startswith(REV_REPLY_PREFIX)
        ):
            return PreviewComment(author="依頼者（Rev）", body=body.removeprefix(REV_REPLY_PREFIX),
                                  visibility="external", posted_at=posted_at)
        return PreviewComment(author="サポート", body=body, visibility=entry["visibility"], posted_at=posted_at)

    def detail_for(
        self, display_id: str, account: TicketAccount, *, workspace_id: str | None = None,
    ) -> tuple[PreviewTicket, list[PreviewComment]]:
        if self.production_read_only and not TICKET_DISPLAY_ID.fullmatch(display_id):
            raise HTTPException(404, "チケットが見つかりません。")
        rev_token = self.rev_session(account) if self.production_read_only and not workspace_id else ""
        work = self.work_for(display_id, account, rev_token=rev_token, workspace_id=workspace_id)
        visibility = ["external", "internal"] if account.role == "dev" else ["external"]
        timeline = "internal/timeline-entries.list" if rev_token else "timeline-entries.list"
        reporters = refs(work.get("reported_by"))
        replies = [
            self.comment(entry, reporters)
            for entry in self.pages(timeline, "timeline_entries", rev_token=rev_token,
                                    object=work["id"], visibility=visibility)
            if entry.get("type") == "timeline_comment"
            and entry.get("visibility") in visibility and isinstance(entry.get("body"), str)
            and (not workspace_id or entry.get("object") == work["id"])
        ]
        ticket = project(work, account, reply_allowed=self.can_reply(work, account))
        if self.production_read_only:
            fields = customer_ticket_details(work)
            last_reply = max((reply.posted_at for reply in replies), default="")
            if last_reply:
                fields += (("最終公開返信日時", last_reply),)
            ticket = replace(ticket, customer_details=fields, object_id=work["id"])
        return ticket, replies

    def enrich_customer_details(
        self, ticket: PreviewTicket, account: TicketAccount, workspaces: list[PortalWorkspace],
    ) -> PreviewTicket:
        try:
            work = self.read("works.get", id=ticket.id).get("work")
        except HTTPException as exc:
            if exc.status_code in {404, 502}:
                return ticket
            raise
        if (not isinstance(work, dict) or work.get("id") != ticket.object_id
                or not self.rev_work_matches(work, ticket.id, account)):
            return ticket
        workspace = next((item for item in workspaces if self.workspace_work_matches(work, item.devrev_id)), None)
        if workspace is None:
            return ticket
        fields = dict(ticket.customer_details)
        fields.update(customer_ticket_details(work))
        return replace(ticket, customer_details=(
            ("アカウント", workspace.account_name),
            ("ワークスペース", workspace.name),
            *fields.items(),
        ))

    def rev_session(self, account: TicketAccount, *, workspace: WorkspaceSessionContext | None = None,
                    surface_id: str | None = None) -> str:
        if not isinstance(account, PreviewAccount) or account.role != "rev":
            raise HTTPException(403, "Revユーザーとしてログインしてください。")
        expected = account.devrev_user_id.split(":")
        aat_subject = token_subject(self.rev_aat).split(":")
        if (
            len(aat_subject) != 5 or aat_subject[:4] != expected[:4]
            or not aat_subject[4].startswith("svcacc/") or not account.rev_user_ref
        ):
            raise HTTPException(503, "Rev認証の設定をご確認ください。")

        request = {"rev_info": {"user_ref": account.rev_user_ref}}
        if surface_id:
            tenant = ':'.join(expected[2:4])
            if not re.fullmatch(rf'don:core:{re.escape(tenant)}:plug_setting/[A-Za-z0-9]+', surface_id):
                raise HTTPException(503, "チャットの組織が一致しません。")
            request["rev_info"]["surface_id"] = surface_id
        if workspace:
            if workspace.workspace_id.split(":")[:4] != expected[:4]:
                raise HTTPException(503, "ワークスペースの組織が一致しません。")
            request["rev_info"].update(account_ref=workspace.account_ref, workspace_ref=workspace.workspace_ref)
        if self.production_read_only:
            request["expires_in_mins"] = REV_READ_SESSION_MINUTES
            request["requested_token_type"] = "urn:devrev:params:oauth:token-type:session"

        try:
            response = self.api.post(
                "/internal/auth-tokens.create" if surface_id else "/auth-tokens.create",
                headers={"Authorization": f"Bearer {self.rev_aat}"},
                json=request,
            )
            response.raise_for_status()
            data = response.json()
            token = data.get("access_token") if isinstance(data, dict) else None
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "DevRevのRev認証に失敗しました。") from None
        if not isinstance(token, str) or not matches_rev_subject(token_subject(token), account.devrev_user_id):
            raise HTTPException(502, "DevRevでRevユーザー本人を確認できませんでした。")
        if workspace and token_subject(token) not in {account.devrev_user_id, f"{workspace.workspace_id}:{expected[-1]}"}:
            raise HTTPException(502, "Revセッションのワークスペースを確認できませんでした。")
        if self.production_read_only:
            expiration = token_claims(token).get("exp")
            if type(expiration) is not int or not 0 < expiration - time() <= REV_READ_SESSION_MINUTES * 60 + 30:
                raise HTTPException(502, "DevRevのRevセッションの有効期限を確認できませんでした。")
        return token

    def save_public_reply(self, work: dict, account: PreviewAccount, rev_token: str,
                          message: str, reference: str) -> None:
        def existing() -> bool:
            # Read server metadata only after current authorization. Rev projections may omit external_ref.
            for entry in self.pages("timeline-entries.list", "timeline_entries", page_limit=None,
                                    object=work["id"], visibility="external"):
                if entry.get("external_ref") != reference:
                    continue
                if (entry.get("object") == work["id"] and entry.get("type") == "timeline_comment"
                        and entry.get("visibility") == "external" and entry.get("body") == message
                        and self.is_public_author(entry, account)):
                    return True
                raise HTTPException(409, "同じ送信IDで別の回答が保存されています。")
            return False

        if existing():
            return
        try:
            response = self.api.post("/timeline-entries.create", headers={"Authorization": f"Bearer {rev_token}"},
                                     json={"object": work["id"], "type": "timeline_comment", "body": message,
                                           "body_type": "text", "visibility": "external", "external_ref": reference})
            response.raise_for_status()
            entry = response.json().get("timeline_entry") or {}
            if (entry.get("object") != work["id"] or entry.get("type") != "timeline_comment"
                    or entry.get("visibility") != "external" or entry.get("body") != message
                    or not self.is_public_author(entry, account)):
                raise HTTPException(502, "保存結果の公開範囲と投稿者を確認できませんでした。履歴をご確認ください。")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {400, 409} and existing():
                return
            raise HTTPException(502, "回答を保存できませんでした。履歴をご確認ください。") from None
        except (httpx.RequestError, ValueError):
            raise HTTPException(502, "回答の保存結果を取得できませんでした。履歴をご確認ください。") from None

    def reply_to(
        self, display_id: str, account: PreviewAccount, writer: httpx.Client, message: str, submission: str,
        *, visibility: Literal["external", "internal"] = "external",
    ) -> None:
        internal = visibility == "internal"
        if internal and not self.notes_enabled:
            raise HTTPException(404, "チケットが見つかりません。")
        if internal and account.role != "dev":
            raise HTTPException(403, "社内メモを追加する権限がありません。")
        if not self.reply_fixture or self.fixtures.get(display_id) != self.reply_fixture:
            raise HTTPException(404, "チケットが見つかりません。")
        work = self.work_for(display_id, account)
        if not self.can_reply(work, account):
            raise HTTPException(403, "このチケットには返信できません。")

        prefix = REV_REPLY_REFERENCE if account.role == "rev" else "kon-support-reply/"
        if internal:
            prefix = "kon-support-note/"
        reference = f"{prefix}{account.id}/{submission}"
        rev_native = account.role == "rev" and bool(self.rev_aat)
        rev_proxy = account.role == "rev" and not rev_native
        body = REV_REPLY_PREFIX + message if rev_proxy else message
        payload = {
            "object": work["id"], "type": "timeline_comment", "body": body,
            "body_type": "text", "visibility": visibility, "external_ref": reference,
        }
        if rev_proxy:
            payload["labels"] = [REV_REPLY_LABEL]
        headers = {"Authorization": f"Bearer {self.rev_session(account)}"} if rev_native else None
        try:
            response = writer.post("/timeline-entries.create", json=payload, headers=headers)
            response.raise_for_status()
            if internal or rev_native:
                entry = response.json().get("timeline_entry") or {}
                if internal and entry.get("visibility") != "internal":
                    raise HTTPException(502, "DevRevで社内メモの公開範囲を確認できませんでした。")
                if rev_native and not self.is_rev_author(entry, account):
                    raise HTTPException(502, "返信は保存されましたが、DevRevの投稿者をご確認ください。")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {400, 409}:
                for entry in self.pages("timeline-entries.list", "timeline_entries",
                                        object=work["id"], visibility=visibility):
                    if entry.get("external_ref") == reference:
                        if (
                            entry.get("object") == work["id"] and entry.get("visibility") == visibility
                            and entry.get("type") == "timeline_comment" and entry.get("body") == body
                            and (not rev_native or self.is_rev_author(entry, account))
                        ):
                            return
                        raise HTTPException(409, "同じ送信IDで別の返信が保存されています。") from None
            raise HTTPException(502, "DevRevに返信を保存できませんでした。") from None
        except httpx.RequestError:
            raise HTTPException(502, "返信の結果を取得できませんでした。履歴をご確認ください。") from None
        except ValueError:
            raise HTTPException(502, "保存結果を確認できませんでした。履歴をご確認ください。") from None


    @staticmethod
    def is_rev_author(entry: dict, account: PreviewAccount) -> bool:
        author = entry.get("created_by") or {}
        user_id = author.get("id")
        return (
            author.get("type") == "rev_user" and isinstance(user_id, str)
            and matches_rev_subject(user_id, account.devrev_user_id)
        )


    @staticmethod
    def is_public_author(entry: dict, account: PreviewAccount) -> bool:
        if account.role == "rev":
            return PreviewTickets.is_rev_author(entry, account)
        author = entry.get("created_by") or {}
        return author.get("type") == "dev_user" and author.get("id") == account.devrev_user_id
