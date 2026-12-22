"""Member labels describe identity, independently of page permissions."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from sites.support.member_identity import account_role_label, member_role_labels


TENANT = "dvrv-jp-1:devo/test"
USER = f"don:identity:{TENANT}:revu/member"
GROUPS = [f"don:identity:{TENANT}:group/{i}" for i in range(3)]
NAMES = ["REV_EndUsers", "REV_Partners", "REV_Operators"]


class MemberIdentityTest(unittest.TestCase):
    def resolve(self, memberships, *, unavailable=False, wrong_group=False, unknown_group=False, cache=None):
        def transport(request):
            if unavailable:
                return httpx.Response(503)
            group = request.url.params.get("group") or request.url.params["id"]
            if request.url.path == "/groups.members.list":
                return httpx.Response(200, json={"members": [
                    {"member": {"id": USER if group in memberships else USER + "-other"}}
                ]})
            self.assertEqual(request.url.path, "/groups.get")
            return httpx.Response(200, json={"group": {
                "id": GROUPS[0] + "-wrong" if wrong_group else group,
                "name": "Unrelated" if unknown_group else NAMES[GROUPS.index(group)],
            }})

        with httpx.Client(base_url="https://api.devrev.ai", transport=httpx.MockTransport(transport)) as api:
            return member_role_labels(api, USER, {"customer": GROUPS[:2], "operator": GROUPS[2:]}, memberships=cache)

    def test_each_business_group_labels_the_member(self):
        for group, label in zip(GROUPS, ("エンドユーザー", "代理問い合わせ担当", "サポート担当")):
            with self.subTest(label=label):
                self.assertEqual(self.resolve({group}), (label,))

    def test_multiple_memberships_remain_visible(self):
        self.assertEqual(self.resolve(set(GROUPS)), ("エンドユーザー", "代理問い合わせ担当", "サポート担当"))

    def test_other_members_do_not_determine_identity(self):
        self.assertEqual(self.resolve(set()), ())

    def test_unrecognized_group_name_is_not_guessed(self):
        self.assertEqual(self.resolve({GROUPS[0]}, unknown_group=True), ())

    def test_reuses_request_memberships_but_does_not_persist_them(self):
        self.assertEqual(self.resolve(set(), cache={GROUPS[0]: True}), ("エンドユーザー",))
        self.assertEqual(self.resolve(set()), ())

    def test_wrong_group_response_is_rejected(self):
        with self.assertRaises(ValueError):
            self.resolve({GROUPS[0]}, wrong_group=True)

    def test_demo_and_staff_labels_do_not_depend_on_page(self):
        cfg = SimpleNamespace(mode="demo")
        for user_id, role, expected in (
            ("demo-rev-a", "rev", "エンドユーザー"),
            ("demo-rev-b", "rev", "代理問い合わせ担当"),
            ("demo-rev-op", "rev", "サポート担当"),
            ("demo-dev-a", "dev", "サポート担当"),
        ):
            account = SimpleNamespace(devrev_user_id=user_id, role=role)
            self.assertEqual(account_role_label(cfg, account), expected)

    def test_unavailable_or_unknown_identity_is_not_guessed(self):
        account = SimpleNamespace(devrev_user_id=USER, role="rev")
        cfg = SimpleNamespace(mode="conversation-production", page_groups={"customer": GROUPS},
                              portal_directory_token=SecretStr("directory-test"))
        with patch("sites.support.member_identity.member_role_labels", return_value=()):
            self.assertEqual(account_role_label(cfg, account), "立場未確認")
        with patch("sites.support.member_identity.member_role_labels", side_effect=httpx.ConnectError("offline")):
            self.assertEqual(account_role_label(cfg, account), "立場未確認")
        cfg.portal_directory_token = SecretStr("")
        self.assertEqual(account_role_label(cfg, account), "立場未確認")

    def test_multiple_roles_are_all_displayed(self):
        cfg = SimpleNamespace(mode="conversation-production", page_groups={"customer": GROUPS},
                              portal_directory_token=SecretStr("directory-test"))
        account = SimpleNamespace(devrev_user_id=USER, role="rev")
        with patch("sites.support.member_identity.member_role_labels", return_value=("代理問い合わせ担当", "サポート担当")):
            self.assertEqual(account_role_label(cfg, account), "代理問い合わせ担当・サポート担当")


if __name__ == "__main__":
    unittest.main()
