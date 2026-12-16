"""Signed provenance for tickets created by this site, scoped to configured routing."""

import json
import re
from hmac import digest, compare_digest

PREFIX = 'kon-support-created/v1/'
REFERENCE = re.compile(re.escape(PREFIX) + r'([a-f0-9]{32})/([a-f0-9]{64})$')


def routing_groups(cfg, workspace_id: str) -> list[str]:
    if not cfg.created_ticket_routing_enabled:
        return []
    groups = cfg.created_ticket_operator_groups.get(workspace_id, [])
    tenant = workspace_id.split(':')[2:4]
    if (not groups or len(cfg.created_ticket_signing_key.get_secret_value()) < 32
            or cfg.created_ticket_operator_role.split(':')[2:4] != tenant
            or not re.fullmatch(r'don:identity:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:role/[A-Za-z0-9_-]+', cfg.created_ticket_operator_role)
            or any(g not in cfg.page_groups.get('operator', []) or g.split(':')[2:4] != tenant for g in groups)):
        return []
    return sorted(set(groups))


def signed_reference(cfg, account_id: str, reporter: str, workspace_id: str, submission: str) -> str:
    payload = json.dumps([account_id, reporter, workspace_id, cfg.customer_create_part,
                          cfg.customer_create_owner, routing_groups(cfg, workspace_id),
                          cfg.created_ticket_operator_role, submission], separators=(',', ':'))
    signature = digest(cfg.created_ticket_signing_key.get_secret_value().encode(),
                       b'support-created-ticket/v1\0' + payload.encode(), 'sha256').hex()
    return PREFIX + submission + '/' + signature


def is_created_ticket(cfg, work: dict) -> bool:
    try:
        workspace_id = work['rev_org']['id']
        groups = routing_groups(cfg, workspace_id)
        reference = work.get('external_ref')
        match = REFERENCE.fullmatch(reference) if isinstance(reference, str) else None
        reporters = work['reported_by']
        owners = work['owned_by']
        tenant = workspace_id.split(':')[2:4]
        from .tickets import token_subject
        if (not groups or not match or work['type'] != 'ticket'
                or work['visibility']['label'] != 'external'
                or not re.fullmatch(r'don:core:dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:ticket/[A-Za-z0-9]+', work['id'])
                or work['id'].split(':')[2:4] != tenant
                or len(reporters) != 1 or len(owners) != 1
                or reporters[0]['id'].split(':')[2:4] != tenant
                or ':revu/' not in reporters[0]['id']
                or work['account']['id'].split(':')[2:4] != tenant
                or owners[0]['id'] != cfg.customer_create_owner
                or work['applies_to_part']['id'] != cfg.customer_create_part
                or work['created_by']['id'] != token_subject(cfg.customer_create_token.get_secret_value())):
            return False
        expected = signed_reference(cfg, work['account']['id'], reporters[0]['id'], workspace_id, match[1])
        return compare_digest(reference, expected)
    except (KeyError, TypeError, IndexError, AttributeError):
        return False
