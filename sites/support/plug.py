"""Customer-only PLuG authentication using the existing AAT, never a PAT."""

import base64
import binascii
import re

import httpx
from fastapi import HTTPException

from .config import KON_JP_TENANT, PreviewAccount, SupportSettings
from .tickets import PreviewTickets

TENANT = re.compile(r'don:(?:core|identity):(dvrv-[a-z]+-[0-9]+):devo/([A-Za-z0-9]+):')


def customer_plug_app_id(cfg: SupportSettings) -> str:
    app_id = cfg.customer_plug_app_id
    candidates = [app_id]
    for chunk in re.findall(r'ZG9u[A-Za-z0-9+/=_-]+', app_id):
        try:
            chunk = chunk.split('=', 1)[0]
            candidates.append(base64.urlsafe_b64decode(chunk + '=' * (-len(chunk) % 4)).decode())
        except (ValueError, binascii.Error, UnicodeDecodeError):
            continue
    for candidate in candidates:
        match = TENANT.search(candidate)
        if match and [match[1], 'devo/' + match[2]] == KON_JP_TENANT:
            return app_id
    return ''


def issue_customer_plug_session(cfg: SupportSettings, account: PreviewAccount) -> str:
    if (not cfg.customer_plug_enabled or not customer_plug_app_id(cfg)
            or not isinstance(account, PreviewAccount) or account.role != 'rev'
            or account.devrev_user_id.split(':')[2:4] != KON_JP_TENANT):
        raise HTTPException(503, 'チャットの設定をご確認ください。')
    with httpx.Client(base_url='https://api.devrev.ai', timeout=15, trust_env=False) as api:
        return PreviewTickets(cfg, api).rev_session(account)
