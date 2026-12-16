"""Dev staff authentication and ticket access with explicit assignment and ownership."""

import re
from dataclasses import replace
from time import time

import httpx
from fastapi import HTTPException

from .config import PreviewAccount, SupportSettings
from .portal import PortalWorkspace
from .tickets import PreviewTickets, project, refs, token_claims, token_subject, TICKET_DISPLAY_ID
from .ticket_attributes import ticket_attributes


def create_staff_session(cfg: SupportSettings, api: httpx.Client, account: PreviewAccount) -> str:
    """Mint a delegated session, or verify an explicitly configured credential of the same Dev."""
    expected = account.devrev_user_id.split(":")
    if not cfg.staff_enabled or account.role != "dev":
        raise HTTPException(503, "社内担当者の認証設定をご確認ください。")
    if cfg.staff_auth_mode == 'self-token':
        configured = cfg.staff_self_tokens.get(account.devrev_user_id)
        token = configured.get_secret_value() if configured else ''
        if token_subject(token) != account.devrev_user_id:
            raise HTTPException(503, "社内担当者の認証設定をご確認ください。")
    else:
        issuer = cfg.staff_identity_token.get_secret_value()
        subject = token_subject(issuer).split(":")
        if (len(subject) != 5 or subject[:4] != expected[:4] or not subject[-1].startswith("svcacc/")):
            raise HTTPException(503, "社内担当者の認証設定をご確認ください。")
    try:
        if cfg.staff_auth_mode == 'delegated':
            response = api.post('/auth-tokens.create', headers={'Authorization': f'Bearer {issuer}'}, json={
                'act_as': account.devrev_user_id, 'expires_in_mins': 5,
                'requested_token_type': 'urn:devrev:params:oauth:token-type:session:dev',
            })
            response.raise_for_status()
            data = response.json()
            token = data.get('access_token') if isinstance(data, dict) else None
        if not isinstance(token, str) or token_subject(token) != account.devrev_user_id:
            raise ValueError('Identity mismatch')
        expiration = token_claims(token).get('exp')
        if (type(expiration) is not int or expiration <= time()
                or (cfg.staff_auth_mode == 'delegated' and expiration-time() > 330)):
            raise ValueError('Invalid lifetime')
        response = api.get('/dev-users.self', headers={'Authorization': f'Bearer {token}'})
        response.raise_for_status()
        user = response.json()['dev_user']
        if user.get('id') != account.devrev_user_id or user.get('state') != 'active':
            raise ValueError('Inactive or mismatched identity')
        return token
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(502, "DevRevで社内担当者本人を確認できませんでした。") from None


class StaffTickets(PreviewTickets):
    def __init__(self, cfg: SupportSettings, api: httpx.Client, account: PreviewAccount, workspace: PortalWorkspace):
        if (not cfg.production_read_only or not cfg.staff_enabled or not cfg.staff_ticket_reads_enabled
                or account.role != 'dev' or not cfg.page_groups.get('operator')
                or workspace.devrev_id not in cfg.staff_workspace_access.get(account.devrev_user_id, [])
                or workspace.devrev_id.split(':')[:4] != account.devrev_user_id.split(':')[:4]):
            raise HTTPException(403, '担当範囲外のワークスペースです。')
        self.api = api  # Dev access never resolves a Rev AAT or customer credential.
        self.account, self.workspace = account, workspace
        self.session = create_staff_session(cfg, api, account)
        self.reply_targets = set(cfg.operator_reply_tickets) if cfg.staff_replies_enabled else set()
        self.groups = set()
        for group in cfg.page_groups.get('operator', []):
            if (group.split(':')[2:4] != account.devrev_user_id.split(':')[2:4]
                    or not re.fullmatch(r'don:(?:identity|core):dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:group/[A-Za-z0-9_-]+', group)):
                continue
            if any((item.get('member') or {}).get('id') == account.devrev_user_id
                   for item in self.pages('groups.members.list', 'members', page_limit=None, group=group)):
                self.groups.add(group)
        if not self.groups:
            raise HTTPException(403, 'サポート担当グループへの所属を確認できませんでした。')

    def read(self, method: str, *, rev_token: str = '', payload: dict | None = None, **params) -> dict:
        # All data calls use the verified Dev session. Never retry with directory credentials.
        return super().read(method, rev_token=self.session, payload=payload, **params)

    def permitted(self, work: dict, display_id: str) -> bool:
        tenant = ':'.join(self.account.devrev_user_id.split(':')[2:4])
        return (bool(TICKET_DISPLAY_ID.fullmatch(display_id)) and work.get('display_id') == display_id
                and work.get('type') == 'ticket'
                and bool(re.fullmatch(rf'don:core:{re.escape(tenant)}:ticket/[A-Za-z0-9]+', work.get('id', '')))
                and self.workspace_work_matches(work, self.workspace.devrev_id)
                and (self.account.devrev_user_id in refs(work.get('owned_by'))
                     or (work.get('group') or {}).get('id') in self.groups))

    def authorized_work(self, display_id: str):
        if not TICKET_DISPLAY_ID.fullmatch(display_id):
            raise HTTPException(404, 'チケットが見つかりません。')
        work = self.read('works.get', id=display_id).get('work')
        if not isinstance(work, dict) or not self.permitted(work, display_id):
            raise HTTPException(404, 'チケットが見つかりません。')
        return work

    def listing(self):
        result = {}
        filters = [{'owned_by': self.account.devrev_user_id}]
        filters.extend({'ticket.group': group} for group in sorted(self.groups))
        for query in filters:
            for work in self.pages('works.list', 'works', page_limit=None, type='ticket', **query):
                display_id = work.get('display_id')
                if isinstance(display_id, str) and self.permitted(work, display_id):
                    result[display_id] = project(work, self.account)
        return list(result.values())

    def detail(self, display_id: str):
        work = self.authorized_work(display_id)
        replies = [self.comment(entry, refs(work.get('reported_by')))
                   for entry in self.pages('timeline-entries.list', 'timeline_entries', page_limit=None,
                                           object=work['id'], visibility='external')
                   if entry.get('object') == work['id'] and entry.get('type') == 'timeline_comment'
                   and entry.get('visibility') == 'external' and isinstance(entry.get('body'), str)]
        return replace(project(work, self.account), object_id=work['id'],
                       attributes=ticket_attributes(work),
                       reply_allowed=work['id'] in self.reply_targets), replies

    def reply_to_shared(self, display_id: str, message: str, submission: str):
        if not re.fullmatch(r'[a-f0-9]{32}', submission) or not message.strip() or len(message) > 4000:
            raise HTTPException(422, '回答内容と送信IDをご確認ください。')
        work = self.authorized_work(display_id)
        if work['id'] not in self.reply_targets:
            raise HTTPException(403, 'このチケットの回答送信は有効になっていません。')
        self.save_public_reply(work, self.account, self.session, message,
                               f'kon-support-staff/{self.account.devrev_user_id}/{submission}')
