"""Look up the signed-in Rev user's customer portal destinations."""

import re
from dataclasses import dataclass

import httpx

CUSTOMER_PORTAL = "https://support.devrev.ai/en-US/kon-jp"
WORKSPACE_DISPLAY_ID = re.compile(r"REV-[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class PortalWorkspace:
    id: str
    devrev_id: str
    name: str
    account_name: str

    @property
    def url(self) -> str:
        return f"{CUSTOMER_PORTAL}/{self.id.lower()}/tickets"


def entries(api: httpx.Client, path: str, field: str, **filters):
    params = {"limit": 100, **filters}
    seen_cursors = set()
    while True:
        response = api.get(path, params=params)
        response.raise_for_status()
        page = response.json()
        yield from page[field]
        cursor = page.get("next_cursor")
        if not cursor:
            return
        if cursor in seen_cursors:
            raise ValueError("Repeated DevRev directory cursor")
        seen_cursors.add(cursor)
        params["cursor"] = cursor


def portal_workspaces(api: httpx.Client, rev_user_id: str) -> list[PortalWorkspace]:
    tenant = ":".join(rev_user_id.split(":")[:4])
    associations = {
        item["associated_to"]["id"]: item["associated_to"]
        for item in entries(api, "/rev-users.associations.list", "associations", rev_user_id=rev_user_id)
    }
    workspaces = []
    workspace_accounts = set()
    for entity_id, associated in associations.items():
        if associated.get("type") != "rev_org" or not entity_id.startswith(f"{tenant}:revo/"):
            continue
        response = api.get("/rev-orgs.get", params={"id": entity_id})
        response.raise_for_status()
        workspace = response.json()["rev_org"]
        if workspace.get("id") != entity_id:
            raise ValueError("DevRev returned a different workspace")
        workspaces.append(workspace)
        workspace_accounts.add((workspace.get("account") or {}).get("id"))

    # An account-only association uses the default workspace created for that account.
    for entity_id, associated in associations.items():
        if (associated.get("type") != "account" or not entity_id.startswith(f"{tenant}:account/")
                or entity_id in workspace_accounts):
            continue
        workspaces.extend(
            workspace for workspace in entries(
                api, "/rev-orgs.list", "rev_orgs", account=entity_id, external_ref=entity_id,
            )
            if workspace.get("external_ref") == entity_id
            and (workspace.get("account") or {}).get("id") == entity_id
        )

    choices = {}
    for workspace in workspaces:
        display_id = workspace.get("display_id", "")
        if not workspace["id"].startswith(f"{tenant}:revo/") or not WORKSPACE_DISPLAY_ID.fullmatch(display_id):
            continue
        account_name = (workspace.get("account") or {}).get("display_name", "")
        choices[display_id] = PortalWorkspace(display_id, workspace["id"], workspace["display_name"], account_name)
    return sorted(choices.values(), key=lambda workspace: (workspace.account_name.casefold(), workspace.name.casefold()))


def load_portal_workspaces(rev_user_id: str, token: str) -> list[PortalWorkspace]:
    if not token:
        return []
    with httpx.Client(
        base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"}, timeout=3,
    ) as api:
        try:
            return portal_workspaces(api, rev_user_id)
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
            return []
