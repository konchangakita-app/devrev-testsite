"""Customer creation and follow-up: server-bound reporter and verified Workspace."""

import re

import httpx
from fastapi import HTTPException

from .config import PreviewAccount, SupportSettings
from .portal import PortalWorkspace, workspace_session_context
from .tickets import PreviewTickets, TICKET_DISPLAY_ID, refs, token_subject
from .ticket_attributes import ticket_attributes
from .created_tickets import is_created_ticket, routing_groups, signed_reference


class CustomerTickets(PreviewTickets):
    def __init__(self, cfg: SupportSettings, api: httpx.Client, account: PreviewAccount, workspace: PortalWorkspace):
        if not cfg.production_read_only or not cfg.customer_ticket_reads_enabled or account.role != "rev":
            raise HTTPException(403, "問い合わせを操作する権限がありません。")
        super().__init__(cfg, api)
        self.account, self.workspace, self.cfg = account, workspace, cfg
        self.authorized_metadata = {}
        if workspace.devrev_id.split(":")[:4] != account.devrev_user_id.split(":")[:4]:
            raise HTTPException(403, "ワークスペースの組織が一致しません。")
        try:
            self.context = workspace_session_context(api, workspace)
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
            raise HTTPException(502, "既存のワークスペース情報を確認できませんでした。") from None
        self.session = self.rev_session(account, workspace=self.context)

    def writable(self) -> bool:
        return self.workspace.devrev_id in self.cfg.customer_write_workspaces

    def can_create(self) -> bool:
        tenant = self.account.devrev_user_id.split(":")[2:4]
        subject = token_subject(self.cfg.customer_create_token.get_secret_value()).split(":")
        return bool(self.cfg.customer_creates_enabled and self.writable()
                    and (not self.cfg.created_ticket_routing_enabled or routing_groups(self.cfg, self.workspace.devrev_id))
                    and self.cfg.customer_create_part and self.cfg.customer_create_owner
                    and self.cfg.customer_create_part.split(":")[2:4] == tenant
                    and self.cfg.customer_create_owner.split(":")[2:4] == tenant
                    and len(subject) == 5 and subject[2:4] == tenant
                    and subject[4].split("/")[0] in {"devu", "svcacc"})

    def authorized_work(self, display_id: str) -> dict:
        metadata = self.work_for(display_id, self.account, workspace_id=self.workspace.devrev_id)
        visible = self.read("internal/works.get", id=metadata["id"], rev_token=self.session).get("work")
        if (not isinstance(visible, dict) or not self.rev_work_matches(visible, display_id, self.account)
                or visible.get("id") != metadata["id"]
                or not isinstance(visible.get("rev_org"), dict)
                or visible["rev_org"].get("id") != self.workspace.devrev_id):
            raise HTTPException(404, "チケットが見つかりません。")
        self.authorized_metadata[visible['id']] = metadata
        return visible

    def attributes_for(self, display_id: str):
        return ticket_attributes(self.authorized_work(display_id))

    def can_reply_to(self, ticket_id: str) -> bool:
        return bool(self.cfg.customer_replies_enabled and self.writable()
                    and (ticket_id in self.cfg.customer_reply_tickets
                         or is_created_ticket(self.cfg, self.authorized_metadata.get(ticket_id, {}))))

    def reply(self, display_id: str, message: str, submission: str) -> None:
        if not self.cfg.customer_replies_enabled or not self.writable():
            raise HTTPException(403, "追加メッセージの送信は有効になっていません。")
        if not re.fullmatch(r"[a-f0-9]{32}", submission) or not message.strip() or len(message) > 4000:
            raise HTTPException(422, "メッセージと送信IDをご確認ください。")
        work = self.authorized_work(display_id)
        if not self.can_reply_to(work['id']):
            raise HTTPException(403, "このチケットへの追加メッセージは有効になっていません。")
        reference = f"kon-support-customer-reply/{self.account.devrev_user_id}/{submission}"
        self.save_public_reply(work, self.account, self.session, message, reference)

    def create(self, writer: httpx.Client, title: str, body: str, submission: str) -> str:
        if not self.can_create():
            raise HTTPException(403, "問い合わせの作成は有効になっていません。")
        if (not re.fullmatch(r"[a-f0-9]{32}", submission) or not title.strip() or not body.strip()
                or len(title) > 160 or len(body) > 4000):
            raise HTTPException(422, "件名・本文と送信IDをご確認ください。")
        reference = f"kon-support-customer/{self.account.devrev_user_id}/{self.workspace.id}/{submission}"
        if self.cfg.created_ticket_routing_enabled:
            reference = signed_reference(self.cfg, self.context.account_id, self.account.devrev_user_id,
                                         self.workspace.devrev_id, submission)

        def verified(work: dict) -> bool:
            if not isinstance(work, dict) or not all(isinstance(work.get(key), dict) for key in ("account", "rev_org", "applies_to_part")):
                return False
            if not all(isinstance(work.get(key), list) and all(isinstance(item, dict) and isinstance(item.get("id"), str)
                       for item in work[key]) for key in ("reported_by", "owned_by")):
                return False
            display_id = work.get("display_id")
            return (isinstance(display_id, str) and bool(TICKET_DISPLAY_ID.fullmatch(display_id))
                    and self.rev_work_matches(work, display_id, self.account)
                    and self.workspace_work_matches(work, self.workspace.devrev_id)
                    and (work.get("account") or {}).get("id") == self.context.account_id
                    and refs(work.get("reported_by")) == {self.account.devrev_user_id}
                    and refs(work.get("owned_by")) == {self.cfg.customer_create_owner}
                    and (work.get("applies_to_part") or {}).get("id") == self.cfg.customer_create_part
                    and work.get("external_ref") == reference and work.get("title") == title
                    and work.get("body") == body)

        def existing():
            for work in self.pages("works.list", "works", page_limit=None, type="ticket", external_ref=reference):
                if work.get("external_ref") != reference:
                    continue
                if not verified(work):
                    raise HTTPException(409, "同じ送信IDで別の問い合わせが保存されています。")
                return work
            return None

        work = existing()
        if work is None:
            try:
                response = writer.post("/works.create", json={
                    "type": "ticket", "title": title, "body": body,
                    "reported_by": [self.account.devrev_user_id], "owned_by": [self.cfg.customer_create_owner],
                    "applies_to_part": self.cfg.customer_create_part, "account": self.context.account_id,
                    "rev_org": self.workspace.devrev_id, "external_ref": reference,
                })
                response.raise_for_status()
                work = response.json().get("work") or {}
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in {400, 409}:
                    work = existing()
                if work is None:
                    raise HTTPException(502, "問い合わせを作成できませんでした。履歴をご確認ください。") from None
            except (httpx.RequestError, ValueError):
                raise HTTPException(502, "作成結果を取得できませんでした。履歴をご確認ください。") from None
        if not verified(work):
            raise HTTPException(502, "作成した問い合わせの依頼者・公開範囲・対象を確認できませんでした。")
        if self.cfg.created_ticket_routing_enabled:
            self.route_created_ticket(writer, work)
        return work["display_id"]

    def route_created_ticket(self, writer: httpx.Client, work: dict) -> None:
        if not is_created_ticket(self.cfg, work):
            raise HTTPException(502, "作成したお問い合わせの送信先を確認できませんでした。")
        groups = routing_groups(self.cfg, self.workspace.devrev_id)
        role = self.cfg.created_ticket_operator_role
        try:
            response = writer.get('/internal/works.get', params={'id': work['id']})
            response.raise_for_status()
            current = response.json()['work']
            if not is_created_ticket(self.cfg, current) or current['id'] != work['id']:
                raise ValueError('Created ticket identity changed')
            shares = {s['member']['id']: s['role']['id'] for s in current.get('shared_with', [])}
            if any(shares.get(group) != role for group in groups):
                shares.update({group: role for group in groups})
                response = writer.post('/internal/works.update', json={
                    'id': work['id'], 'type': 'ticket', 'shared_with': {
                        'set': [{'member': member, 'role': share_role} for member, share_role in shares.items()]},
                })
                response.raise_for_status()
            response = writer.get('/internal/works.get', params={'id': work['id']})
            response.raise_for_status()
            saved = response.json()['work']
            shares = {s['member']['id']: s['role']['id'] for s in saved.get('shared_with', [])}
            if (saved['id'] != work['id'] or not is_created_ticket(self.cfg, saved)
                    or any(shares.get(group) != role for group in groups)):
                raise ValueError('Routing was not saved')
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise HTTPException(502, "お問い合わせは保存されました。受付先を確認中のため、同じフォームから再度お試しください。") from None
