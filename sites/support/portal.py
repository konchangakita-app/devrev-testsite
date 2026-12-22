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


def group_scopes(api: httpx.Client, user_id: str, groups: dict[str, list[str]], *,
                 memberships: dict[str, bool] | None = None) -> tuple[str, ...]:
    """Direct group membership only; callers decide the meaning of each scope."""
    allowed = []
    for scope, ids in groups.items():
        for group_id in ids:
            if (group_id.split(":")[2:4] != user_id.split(":")[2:4]
                    or not re.fullmatch(r"don:(?:identity|core):dvrv-[a-z]+-[0-9]+:devo/[A-Za-z0-9]+:group/[A-Za-z0-9_-]+", group_id)):
                continue
            if memberships is not None and group_id in memberships:
                member = memberships[group_id]
            else:
                member = any((item.get("member") or {}).get("id") == user_id
                             for item in entries(api, "/groups.members.list", "members", group=group_id))
                if memberships is not None:
                    memberships[group_id] = member
            if member:
                allowed.append(scope)
                break
    return tuple(allowed)


def load_group_pages(user_id: str, groups: dict[str, list[str]], token: str, *,
                     memberships: dict[str, bool] | None = None) -> tuple[str, ...]:
    """Resolve direct membership on each request; never retain partial grants on errors."""
    if not token:
        return ()
    try:
        with httpx.Client(base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"}, timeout=3) as api:
            return group_scopes(api, user_id, groups, memberships=memberships)
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        if memberships is not None:
            memberships.clear()
        return ()


@dataclass(frozen=True)
class WorkspaceSessionContext:
    workspace_id: str
    account_ref: str
    workspace_ref: str
    account_id: str = ""


def workspace_session_context(api: httpx.Client, workspace: PortalWorkspace) -> WorkspaceSessionContext:
    """Resolve existing references only, after membership and assignment checks."""
    response = api.get("/rev-orgs.get", params={"id": workspace.devrev_id})
    response.raise_for_status()
    data = response.json()["rev_org"]
    account_id = (data.get("account") or {}).get("id", "")
    tenant = ":".join(workspace.devrev_id.split(":")[:4])
    if data.get("id") != workspace.devrev_id or not account_id.startswith(f"{tenant}:account/"):
        raise ValueError("Workspace account mismatch")
    response = api.get("/accounts.get", params={"id": account_id})
    response.raise_for_status()
    account = response.json()["account"]
    account_refs = account.get("external_refs")
    if not isinstance(account_refs, list):
        raise ValueError("Existing account references are required")
    refs = sorted(ref for ref in account_refs if isinstance(ref, str) and ref.strip())
    account_ref, workspace_ref = refs[0] if refs else None, data.get("external_ref")
    if account.get("id") != account_id or not all(isinstance(ref, str) and ref.strip() for ref in (account_ref, workspace_ref)):
        raise ValueError("Existing workspace references are required")
    return WorkspaceSessionContext(workspace.devrev_id, account_ref, workspace_ref, account_id)


def load_staff_workspaces(user_id: str, assigned: list[str], token: str) -> list[PortalWorkspace]:
    """Dev scope comes from explicit assignment, never an org-wide directory listing."""
    if not token:
        return []
    tenant = ":".join(user_id.split(":")[:4])
    result = []
    try:
        with httpx.Client(base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"}, timeout=3) as api:
            for ident in dict.fromkeys(assigned):
                if not ident.startswith(f"{tenant}:revo/"):
                    continue
                response = api.get("/rev-orgs.get", params={"id": ident})
                response.raise_for_status()
                ws = response.json()["rev_org"]
                account = ws.get("account") or {}
                if (ws.get("id") != ident or not WORKSPACE_DISPLAY_ID.fullmatch(ws.get("display_id", ""))
                        or not account.get("id", "").startswith(f"{tenant}:account/")):
                    raise ValueError("Workspace mismatch")
                result.append(PortalWorkspace(ws["display_id"], ident, ws["display_name"], account.get("display_name", "")))
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        return []
    return result
