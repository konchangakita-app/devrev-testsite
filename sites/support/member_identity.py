"""Display-only business identity; never grants page or data access."""

from typing import TYPE_CHECKING

import httpx

from .portal import group_scopes

if TYPE_CHECKING:
    from .config import PreviewAccount, SupportSettings
    from .store import Account


GROUP_ROLE_LABELS = {
    "REV_EndUsers": "エンドユーザー",
    "REV_Partners": "代理問い合わせ担当",
    "REV_Operators": "サポート担当",
}
DEMO_ROLE_LABELS = {
    "demo-rev-a": "エンドユーザー",
    "demo-rev-b": "代理問い合わせ担当",
    "demo-rev-long": "エンドユーザー",
    "demo-rev-partner": "代理問い合わせ担当",
    "demo-rev-op": "サポート担当",
}


def member_role_labels(api: httpx.Client, user_id: str, page_groups: dict[str, list[str]], *,
                       memberships: dict[str, bool] | None = None) -> tuple[str, ...]:
    # Check every configured business group, including multiple customer groups.
    groups = {group: [group] for ids in page_groups.values() for group in ids}
    member_groups = group_scopes(api, user_id, groups, memberships=memberships)
    labels = set()
    for group_id in member_groups:
        response = api.get("/groups.get", params={"id": group_id})
        response.raise_for_status()
        group = response.json()["group"]
        if group.get("id") != group_id:
            raise ValueError("DevRev returned a different member group")
        label = GROUP_ROLE_LABELS.get(group.get("name"))
        if label:
            labels.add(label)
    return tuple(label for label in GROUP_ROLE_LABELS.values() if label in labels)


def account_role_label(cfg: "SupportSettings", account: "Account | PreviewAccount | None", *,
                       memberships: dict[str, bool] | None = None) -> str:
    if account is None:
        return ""
    if account.role == "dev":
        return "サポート担当"
    if cfg.mode == "demo":
        return DEMO_ROLE_LABELS.get(account.devrev_user_id, "立場未確認")
    token = cfg.portal_directory_token.get_secret_value()
    if not token or not cfg.page_groups:
        return "立場未確認"
    try:
        with httpx.Client(base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"}, timeout=3) as api:
            labels = member_role_labels(api, account.devrev_user_id, cfg.page_groups, memberships=memberships)
        return "・".join(labels) if labels else "立場未確認"
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        return "立場未確認"
