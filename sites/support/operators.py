"""Read shared Rev operator tickets without broadening customer/reporter access."""

import re
from dataclasses import replace

import httpx
from fastapi import HTTPException

from .config import PreviewAccount, SupportSettings
from .portal import PortalWorkspace, workspace_session_context
from .tickets import PreviewTickets, TICKET_DISPLAY_ID, project, refs
from .ticket_attributes import ticket_attributes
from .created_tickets import is_created_ticket, routing_groups


class OperatorTickets(PreviewTickets):
    def __init__(self, cfg: SupportSettings, api: httpx.Client, account: PreviewAccount, workspace: PortalWorkspace):
        if (not cfg.production_read_only or account.role != "rev"
                or workspace.devrev_id not in cfg.operator_workspace_access.get(account.devrev_user_id, [])):
            raise HTTPException(403, "対応範囲外のワークスペースです。")
        super().__init__(cfg, api)
        self.reply_targets = set(cfg.operator_reply_tickets) if cfg.operator_replies_enabled and cfg.operator_ticket_reads_enabled else set()
        self.account = account
        self.cfg = cfg
        self.authorized_metadata = {}
        self.workspace = workspace
        self.groups = set()
        # Membership is specific to the selected Workspace; page membership alone is insufficient.
        for group in cfg.page_groups.get("operator", []):
            if (group.split(":")[2:4] != account.devrev_user_id.split(":")[2:4]
                    or not re.fullmatch(r"don:(?:identity|core):dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:group/[A-Za-z0-9_-]+", group)):
                continue
            if any((item.get("member") or {}).get("id") == account.devrev_user_id
                   and (item.get("member_rev_org") or {}).get("id") == workspace.devrev_id
                   for item in self.pages("groups.members.list", "members", group=group, page_limit=None)):
                self.groups.add(group)
        try:
            context = workspace_session_context(api, workspace)
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
            raise HTTPException(502, "既存のワークスペース情報を確認できませんでした。") from None
        self.session = self.rev_session(account, workspace=context)

    def matches_scope(self, work: dict, display_id: str, *, rev_response: bool = False) -> bool:
        tenant = ":".join(self.account.devrev_user_id.split(":")[2:4])
        return (
            bool(TICKET_DISPLAY_ID.fullmatch(display_id)) and work.get("display_id") == display_id
            and work.get("type") == "ticket"
            and bool(re.fullmatch(rf"don:core:{re.escape(tenant)}:ticket/[A-Za-z0-9]+", work.get("id", "")))
            and isinstance(work.get("rev_org"), dict)
            and work["rev_org"].get("id") == self.workspace.devrev_id
            # Rev projections omit visibility. Only the verified Rev response may omit it;
            # the independent current metadata must always declare external visibility.
            and ((rev_response and "visibility" not in work)
                 or (isinstance(work.get("visibility"), dict) and work["visibility"].get("label") == "external"))
        )

    def shared(self, work: dict) -> bool:
        shares = work.get("shared_with")
        if not isinstance(shares, list):
            return False
        permitted = self.groups | {self.account.devrev_user_id}
        return any(isinstance(share, dict) and isinstance(share.get("member"), dict)
                   and share["member"].get("id") in permitted for share in shares)

    def authorized_work(self, display_id: str) -> dict:
        if not TICKET_DISPLAY_ID.fullmatch(display_id):
            raise HTTPException(404, "チケットが見つかりません。")
        # The current share metadata stops revoked access even if Rev permission propagation lags.
        metadata = self.read("internal/works.get", id=display_id).get("work")
        if not isinstance(metadata, dict) or not self.matches_scope(metadata, display_id) or not self.shared(metadata):
            raise HTTPException(404, "チケットが見つかりません。")
        visible = self.read("internal/works.get", id=metadata["id"], rev_token=self.session).get("work")
        if (not isinstance(visible, dict) or not self.matches_scope(visible, display_id, rev_response=True)
                or visible.get("id") != metadata["id"]):
            raise HTTPException(404, "チケットが見つかりません。")
        self.authorized_metadata[visible['id']] = metadata
        return visible

    def listing(self):
        result = {}
        for work in self.pages("internal/works.list", "works", rev_token=self.session, page_limit=None,
                               type=["ticket"]):
            display_id = work.get("display_id")
            if not isinstance(display_id, str) or not self.matches_scope(work, display_id, rev_response=True):
                continue
            try:
                visible = self.authorized_work(display_id)
            except HTTPException as exc:
                if exc.status_code == 404:
                    continue
                raise
            result[display_id] = project(visible, self.account)
        return list(result.values())

    def detail(self, display_id: str):
        work = self.authorized_work(display_id)
        replies = [self.operator_comment(entry, refs(work.get("reported_by")))
                   for entry in self.pages("internal/timeline-entries.list", "timeline_entries",
                                           rev_token=self.session, page_limit=None,
                                           object=work["id"], visibility=["external"])
                   if entry.get("type") == "timeline_comment" and entry.get("visibility") == "external"
                   and entry.get("object") == work["id"] and isinstance(entry.get("body"), str)]
        return replace(project(work, self.account), object_id=work["id"],
                       attributes=ticket_attributes(work),
                       reply_allowed=self.reply_enabled(work["id"])), replies


    def operator_comment(self, entry: dict, reporters: set[str]):
        comment = self.comment(entry, reporters)
        if self.is_rev_author(entry, self.account):
            return replace(comment, author="自分")
        if (entry.get("created_by") or {}).get("type") == "rev_user":
            return replace(comment, author="お問い合わせ者" if (entry["created_by"].get("id") in reporters) else "参加者")
        return comment


    def reply_enabled(self, ticket_id: str) -> bool:
        if ticket_id in self.reply_targets:
            return True
        if not self.cfg.operator_replies_enabled or not self.cfg.operator_ticket_reads_enabled:
            return False
        work = self.authorized_metadata.get(ticket_id, {})
        if not is_created_ticket(self.cfg, work):
            return False
        groups = set(routing_groups(self.cfg, self.workspace.devrev_id)) & self.groups
        return any(s.get('member', {}).get('id') in groups
                   and s.get('role', {}).get('id') == self.cfg.created_ticket_operator_role
                   for s in work.get('shared_with', []))

    def reply_to_shared(self, display_id: str, message: str, submission: str) -> None:
        if not re.fullmatch(r"[a-f0-9]{32}", submission) or not message.strip() or len(message) > 4000:
            raise HTTPException(422, "回答内容と送信IDをご確認ください。")
        work = self.authorized_work(display_id)
        if not self.reply_enabled(work["id"]):
            raise HTTPException(403, "このチケットの回答送信は有効になっていません。")
        reference = f"kon-support-operator/{self.account.devrev_user_id}/{submission}"

        self.save_public_reply(work, self.account, self.session, message, reference)
