"""Use an isolated SQLite database and simulate the DevRev transport."""

import base64
import json
import os
import re
import tempfile
import time
import unittest
from datetime import datetime, timezone
from hmac import digest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from werkzeug.security import generate_password_hash

TEMP = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(TEMP.name) / 'support.db'}"
os.environ["DEMO_GATE_ENABLED"] = "false"
os.environ["SUPPORT_MODE"] = "demo"

from app.main import app  # noqa: E402
from sites.support.config import settings  # noqa: E402
from sites.support.main import preview_app  # noqa: E402
from sites.support.portal import PortalWorkspace  # noqa: E402
from sites.support.setup import seed_demo  # noqa: E402


def csrf(response):
    return re.search(r'name="csrf" value="([^"]+)"', response.text)[1]


def login(client, username):
    token = csrf(client.get("/support/"))
    result = client.post(
        "/support/login",
        data={"csrf": token, "username": username, "password": "support-demo-2026"},
        follow_redirects=False,
    )
    assert result.status_code == 303, result.text
    return csrf(client.get("/support/"))


def send_chat(client, csrf_token, message, submission=None):
    if submission is None:
        submission = client.get("/support/chat").headers["X-Support-Chat-Submission"]
    return client.post("/support/chat", data={"csrf": csrf_token, "message": message, "submission": submission})


class SupportPageShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_demo()

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "SUPPORT_PAGE_SHELLS_ENABLED": "true", "SUPPORT_PAGE_SHELL_ACCESS": "{}",
        })
        self.env.start()
        settings.cache_clear()
        self.client = TestClient(app, base_url="https://testserver")

    def tearDown(self):
        self.client.close()
        self.env.stop()
        settings.cache_clear()

    def test_shells_require_login_and_can_be_disabled(self):
        for path in ("/support/customer/", "/support/operator/"):
            response = self.client.get(path, follow_redirects=False)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response.headers["location"], "/support/")
        login(self.client, "customer-a")
        with patch.dict(os.environ, {"SUPPORT_PAGE_SHELLS_ENABLED": "false"}):
            settings.cache_clear()
            self.assertNotIn("/support/customer/", self.client.get("/support/").text)
            for path in ("/support/customer/", "/support/operator/"):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_demo_roles_have_separate_pages(self):
        login(self.client, "customer-a")
        customer = self.client.get("/support/customer/")
        self.assertEqual(customer.status_code, 200)
        self.assertIn("新しいお問い合わせ", customer.text)
        self.assertNotIn("/support/operator/", customer.text)
        self.assertEqual(self.client.get("/support/operator/").status_code, 403)
        with TestClient(app, base_url="https://testserver") as staff:
            login(staff, "staff-a")
            response = staff.get("/support/operator/")
            self.assertEqual(response.status_code, 200)
            self.assertIn("チケットの詳細・回答", response.text)
            self.assertNotIn("/support/customer/", response.text)
            self.assertEqual(staff.get("/support/customer/").status_code, 403)

    def test_member_label_is_stable_across_pages(self):
        for username, label, page in (
            ("customer-a", "エンドユーザー", "customer"),
            ("customer-b", "代理問い合わせ担当", "customer"),
            ("staff-a", "サポート担当", "operator"),
        ):
            with self.subTest(username=username), TestClient(app, base_url="https://testserver") as client:
                login(client, username)
                for path in ("/support/", "/support/tickets", f"/support/{page}/"):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(f'<span class="account-role">{label}</span>', response.text)
                    self.assertNotIn('<span class="account-role">お問い合わせ窓口</span>', response.text)

    def test_rev_can_be_explicitly_assigned_operator_shell(self):
        with patch.dict(os.environ, {
            "SUPPORT_PAGE_SHELL_ACCESS": json.dumps({"demo-rev-a": ["operator"]}),
        }):
            settings.cache_clear()
            login(self.client, "customer-a")
            response = self.client.get("/support/operator/")
            self.assertEqual(response.status_code, 200)
            self.assertIn('<span class="account-role">エンドユーザー</span>', response.text)
            self.assertNotIn("Rev（お客様）", response.text)
            self.assertEqual(self.client.get("/support/customer/").status_code, 403)

    def test_workspace_selection_rejects_unrelated_workspace(self):
        login(self.client, "customer-a")
        choices = [PortalWorkspace("REV-A", "workspace-a", "Support A", "Company A"),
                   PortalWorkspace("REV-B", "workspace-b", "Support B", "Company B")]
        with patch.dict(os.environ, {"SUPPORT_PAGE_WORKSPACES_ENABLED": "true"}), \
             patch("sites.support.main.load_portal_workspaces", return_value=choices):
            settings.cache_clear()
            response = self.client.get("/support/customer/?workspace=REV-B")
            self.assertEqual(response.status_code, 200)
            self.assertIn("選択中：Company B ／ Support B", response.text)
            self.assertEqual(self.client.get("/support/customer/?workspace=REV-Other").status_code, 404)

    def test_group_policy_overrides_individual_shell_grants(self):
        login(self.client, "customer-a")
        with patch.dict(os.environ, {"SUPPORT_PAGE_GROUPS": '{"operator":["group"]}'}), \
             patch("sites.support.main.load_group_pages", return_value=("operator",)) as resolver:
            settings.cache_clear()
            self.assertEqual(self.client.get("/support/customer/").status_code, 403)
            self.assertEqual(self.client.get("/support/operator/").status_code, 200)
            self.assertTrue(resolver.called)
        with patch.dict(os.environ, {"SUPPORT_PAGE_GROUPS": '{"operator":["group"]}'}), \
             patch("sites.support.main.load_group_pages", return_value=()):
            settings.cache_clear()
            self.assertEqual(self.client.get("/support/operator/").status_code, 403)

    def test_customer_reads_reject_unsupported_mode(self):
        login(self.client, "customer-a")
        with patch.dict(os.environ, {"SUPPORT_CUSTOMER_TICKET_READS_ENABLED": "true"}), \
             patch("sites.support.main.ticket_client", side_effect=AssertionError("No unsupported reads")):
            settings.cache_clear()
            self.assertEqual(self.client.get("/support/customer/").status_code, 503)

    def test_shells_do_not_fetch_or_submit_business_data(self):
        with patch.dict(os.environ, {
            "SUPPORT_PAGE_SHELL_ACCESS": json.dumps({"demo-rev-a": ["customer", "operator"]}),
        }):
            settings.cache_clear()
            login(self.client, "customer-a")
            with patch("sites.support.main.ticket_client", side_effect=AssertionError("No ticket API")), \
                 patch("sites.support.main.load_portal_workspaces", side_effect=AssertionError("No directory API")):
                for path in ("/support/customer/", "/support/operator/"):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("no-store", response.headers["cache-control"])
                    self.assertIn("準備中", response.text)
                    self.assertNotIn("DEMO-101", response.text)
                    self.assertNotIn('type="submit">回答', response.text)
                    self.assertEqual(self.client.post(path, data={"message": "送信不可"}).status_code, 405)


class SupportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seed_demo()

    def setUp(self):
        self.client = TestClient(app, base_url="https://testserver")

    def tearDown(self):
        self.client.close()

    def test_mounts_and_assets(self):
        for path in ("/", "/health", "/restaurant/health", "/employee/health", "/support/", "/support/static/chat.js"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_login_csrf_logout_and_anonymous_permissions(self):
        self.assertEqual(self.client.get("/support/chat").status_code, 401)
        self.assertEqual(self.client.get("/support/tickets", follow_redirects=False).status_code, 303)
        form = {"username": "customer-a", "password": "wrong-password"}
        self.assertEqual(self.client.post("/support/login", data={**form, "csrf": "wrong"}).status_code, 403)
        response = self.client.post("/support/login", data={**form, "csrf": csrf(self.client.get("/support/"))})
        self.assertEqual(response.status_code, 401)
        token = login(self.client, "customer-a")
        self.assertNotIn('id="composer"', self.client.get("/support/").text)
        self.assertIn('id="composer"', self.client.get("/support/conversations").text)
        self.assertEqual(self.client.post("/support/logout", data={"csrf": token}).status_code, 200)
        self.assertEqual(self.client.get("/support/chat").status_code, 401)

    def test_rev_tickets_and_replies_are_scoped(self):
        token = login(self.client, "customer-a")
        listing = self.client.get("/support/tickets").text
        self.assertIn("DEMO-101", listing)
        for ticket in ("DEMO-102", "DEMO-103", "DEMO-104"):
            self.assertNotIn(ticket, listing)
            self.assertEqual(self.client.get(f"/support/tickets/{ticket}").status_code, 404)
            response = self.client.post(f"/support/tickets/{ticket}/replies", data={"csrf": token, "message": "拒否確認"})
            self.assertEqual(response.status_code, 404)
        detail = self.client.get("/support/tickets/DEMO-101")
        self.assertNotIn("社内メモ", detail.text)
        self.assertNotIn("demo-dev-a", detail.text)
        self.assertIn("no-store", detail.headers["cache-control"])
        path = "/support/tickets/DEMO-101/replies"
        self.assertEqual(self.client.post(path, data={"csrf": "wrong", "message": "拒否確認"}).status_code, 403)
        result = self.client.post(path, data={"csrf": token, "message": "<b>返信テスト</b>", "visibility": "internal"})
        self.assertIn("&lt;b&gt;返信テスト&lt;/b&gt;", result.text)
        self.assertNotIn("<b>返信テスト</b>", result.text)

    def test_dev_ticket_permissions_cover_assignment_and_team(self):
        token = login(self.client, "staff-a")
        listing = self.client.get("/support/tickets").text
        for ticket in ("DEMO-101", "DEMO-103", "DEMO-104"):
            self.assertIn(ticket, listing)
            self.assertEqual(self.client.get(f"/support/tickets/{ticket}").status_code, 200)
        self.assertNotIn("DEMO-102", listing)
        self.assertEqual(self.client.get("/support/tickets/DEMO-102").status_code, 404)
        self.assertEqual(self.client.post(
            "/support/tickets/DEMO-102/replies", data={"csrf": token, "message": "拒否確認"}
        ).status_code, 404)
        detail = self.client.get("/support/tickets/DEMO-103").text
        for text in ("社内メモ", "demo-dev-b", "窓口"):
            self.assertIn(text, detail)

    def test_chat_state_and_isolation(self):
        token = login(self.client, "customer-a")
        with patch("sites.support.store.time") as store_clock:
            store_clock.time.return_value = 1000
            self.assertEqual(send_chat(self.client, token, "予約の相談").status_code, 202)
            self.assertEqual(self.client.get("/support/chat").json()[-1]["state"], "pending")
            self.assertEqual(send_chat(self.client, token, "重複送信").status_code, 409)
        with patch("sites.support.store.time") as store_clock:
            store_clock.time.return_value = 1003
            self.assertEqual(self.client.get("/support/chat").json()[-1]["state"], "answered")
            self.assertEqual(send_chat(self.client, token, "失敗テスト").status_code, 202)
        with patch("sites.support.store.time") as store_clock:
            store_clock.time.return_value = 1006
            self.assertEqual(self.client.get("/support/chat").json()[-1]["state"], "failed")
        with TestClient(app, base_url="https://testserver") as other:
            login(other, "customer-b")
            self.assertEqual(other.get("/support/chat").json(), [])

    def test_agent_transport_progress_terminal_and_signed_webhook(self):
        with patch.dict(os.environ, {
            "SUPPORT_MODE": "agent-preview",
            "SUPPORT_AGENT_ID": "demo-agent",
            "SUPPORT_AGENT_TOKEN": "test-token",
            "SUPPORT_WEBHOOK_ID": "demo-webhook",
            "SUPPORT_WEBHOOK_SECRET": base64.b64encode(b"test-secret").decode(),
        }), patch("sites.support.config.is_sqlite_database", return_value=False), patch(
            "sites.support.agent.httpx.post"
        ) as outbound:
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            token = login(self.client, "customer-a")
            self.assertEqual(send_chat(self.client, token, "接続試験").status_code, 202)
            request = outbound.call_args.kwargs
            self.assertEqual(request["headers"]["Authorization"], "Bearer test-token")
            self.assertEqual(request["json"]["event"]["input_message"]["message"], "接続試験")
            self.assertEqual(request["json"]["webhook_target"]["webhook"], "demo-webhook")
            path = "/support/webhooks/devrev"
            event = {
                "webhook_id": "demo-webhook",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "payload": {"type": "ai_agent_response", "ai_agent_response": {
                    "agent": "demo-agent",
                    "agent_response": "progress",
                    "session_object": request["json"]["session_object"],
                    "client_metadata": request["json"]["client_metadata"],
                }},
            }

            def deliver():
                raw = json.dumps(event).encode()
                signature = base64.b64encode(digest(b"test-secret", raw, "sha256")).decode()
                with patch.dict(os.environ, {"DEMO_GATE_ENABLED": "true"}):
                    return self.client.post(path, content=raw, headers={"X-DevRev-Signature": signature})

            self.assertEqual(self.client.post(path, json=event).status_code, 403)
            self.assertEqual(deliver().status_code, 200)
            self.assertEqual(self.client.get("/support/chat").json()[-1]["state"], "pending")
            data = event["payload"]["ai_agent_response"]
            data.update(agent_response="message", message="テスト応答")
            self.assertEqual(deliver().status_code, 200)
            data["message"] = "二重配信による上書き"
            self.assertEqual(deliver().status_code, 200)
            data.update(agent_response="suggestions", suggestions=["別の質問"])
            self.assertEqual(deliver().status_code, 200)
            self.assertEqual(self.client.get("/support/chat").json()[-1]["answer"], "テスト応答")
            event["timestamp"] = "2000-01-01T00:00:00Z"
            self.assertEqual(deliver().status_code, 400)
            self.assertEqual(send_chat(self.client, token, "応答待ち").status_code, 202)
            self.assertEqual(outbound.call_args.kwargs["json"]["session_object"], request["json"]["session_object"])
            after_timeout = time.time() + 181
            with patch("sites.support.store.time") as store_clock:
                store_clock.time.return_value = after_timeout
                self.assertEqual(self.client.get("/support/chat").json()[-1]["state"], "failed")

    def test_preview_tickets_use_read_only_identity_filters(self):
        with patch.dict(os.environ, {
            "SUPPORT_MODE": "agent-preview",
            "SUPPORT_TICKET_TOKEN": "test-read-token",
            "SUPPORT_TICKET_FIXTURES": "TKT-12=don:core:dvrv-jp-1:devo/test:ticket/12",
        }), patch("sites.support.config.is_sqlite_database", return_value=False), patch(
            "sites.support.main.ticket_client"
        ) as ticket_api:
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            object_id = "don:core:dvrv-jp-1:devo/test:ticket/12"
            work = {
                "id": object_id, "display_id": "TKT-12", "type": "ticket", "title": "テストチケット",
                "visibility": {"label": "external"}, "reported_by": [{"id": "demo-rev-a"}],
                "owned_by": [{"id": "demo-dev-a", "display_name": "内部担当者"}],
            }

            def read(path, params):
                if path == "/works.list":
                    payload = {"works": [work]}
                elif path == "/works.get":
                    payload = {"work": work}
                elif path == "/groups.members.list":
                    members = {"窓口": "demo-dev-a", "運用": "demo-dev-b"}
                    payload = {"members": [{"member": {"id": members[params["group"]]}}]}
                elif path == "/timeline-entries.list":
                    payload = {"timeline_entries": [
                        {"type": "timeline_comment", "body": "公開返信", "visibility": "external"},
                        {"type": "timeline_comment", "body": "内部の記録", "visibility": "internal"},
                        {"type": "timeline_comment", "body": "非公開の記録", "visibility": "private"},
                    ]}
                else:
                    self.fail(f"Unexpected request {path}")
                return httpx.Response(200, json=payload, request=httpx.Request("GET", "https://api.devrev.ai" + path))

            api = ticket_api.return_value.__enter__.return_value
            api.get.side_effect = read
            token = login(self.client, "customer-a")
            self.assertIn("TKT-12", self.client.get("/support/tickets").text)
            self.assertEqual(api.get.call_args.kwargs["params"]["reported_by"], "demo-rev-a")
            detail = self.client.get("/support/tickets/TKT-12")
            self.assertIn("公開返信", detail.text)
            self.assertNotIn("内部の記録", detail.text)
            self.assertNotIn("内部担当者", detail.text)
            self.assertNotIn("返信する", detail.text)
            self.assertEqual(api.get.call_args.kwargs["params"]["visibility"], ["external"])
            self.assertEqual(self.client.post("/support/tickets/TKT-12/replies", data={
                "csrf": token, "message": "拒否される返信",
            }).status_code, 404)
            login(self.client, "customer-b")
            self.assertNotIn("TKT-12", self.client.get("/support/tickets").text)
            self.assertEqual(self.client.get("/support/tickets/TKT-12").status_code, 404)
            login(self.client, "staff-a")
            detail = self.client.get("/support/tickets/TKT-12").text
            self.assertIn("内部の記録", detail)
            self.assertIn("内部担当者", detail)
            self.assertNotIn("非公開の記録", detail)
            work["owned_by"] = [{"id": "other-owner", "display_name": "別の担当者"}]
            work["group"] = {"id": "窓口", "name": "窓口"}
            self.assertIn("TKT-12", self.client.get("/support/tickets").text)
            self.assertEqual(self.client.get("/support/tickets/TKT-12").status_code, 200)
            login(self.client, "staff-b")
            self.assertEqual(self.client.get("/support/tickets/TKT-12").status_code, 404)
            api.post.assert_not_called()

    def test_db_free_preview_persists_and_loads_conversation(self):
        conversation = "don:core:dvrv-jp-1:devo/test:conversation/12"
        identity = "don:identity:dvrv-jp-1:devo/test:revu/1"
        account_id = "a" * 32
        account = {
            "id": account_id, "username": "preview-rev", "role": "rev", "devrev_user_id": identity,
            "conversation_id": conversation,
            "password_hash": generate_password_hash("support-demo-2026", method="pbkdf2:sha256"),
        }
        entries = []

        def transport(method, path, **kwargs):
            if method == "GET":
                self.assertEqual(path, "/timeline-entries.list")
                self.assertEqual(kwargs["params"]["object"], conversation)
                return {"timeline_entries": list(entries)}
            self.assertEqual(path, "/timeline-entries.create")
            entry = kwargs["json"]
            self.assertEqual(entry["object"], conversation)
            self.assertEqual(entry["visibility"], "private")
            entries.append({**entry, "created_date": datetime.now(timezone.utc).isoformat()})
            return {}

        with patch.dict(os.environ, {
            "VERCEL_ENV": "preview",
            "SUPPORT_MODE": "conversation-preview",
            "SUPPORT_PREVIEW_SESSION_KEY": "s" * 40,
            "SUPPORT_PREVIEW_ACCOUNTS": json.dumps([account]),
            "SUPPORT_CONVERSATION_TOKEN": "conversation-test",
            "SUPPORT_AGENT_TOKEN": "agent-test",
            "SUPPORT_AGENT_ID": "demo-agent",
            "SUPPORT_WEBHOOK_ID": "demo-webhook",
            "SUPPORT_WEBHOOK_SECRET": base64.b64encode(b"test-secret").decode(),
        }), patch("sites.support.conversations.ConversationHistory.request", side_effect=transport), patch(
            "sites.support.main.get_db", side_effect=AssertionError("Unexpected database access")
        ), patch("sites.support.agent.get_db", side_effect=AssertionError("Unexpected database access")), patch(
            "sites.support.agent.httpx.post"
        ) as outbound:
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            with TestClient(preview_app, base_url="https://testserver") as preview:
                self.assertEqual(preview.get("/support/chat").status_code, 401)
                token = login(preview, "preview-rev")
                submission = preview.get("/support/chat").headers["X-Support-Chat-Submission"]
                self.assertEqual(send_chat(preview, token, "京都のことを教えてください", submission).status_code, 202)
                self.assertEqual(send_chat(preview, token, "京都のことを教えてください", submission).status_code, 202)
                self.assertEqual(send_chat(preview, token, "別のメッセージ", submission).status_code, 409)
                self.assertEqual(len(entries), 1)
                outbound.assert_called_once()
                self.assertEqual(preview.get("/support/chat").json()[0]["state"], "pending")
                request = outbound.call_args.kwargs["json"]
                event = {
                    "webhook_id": "demo-webhook", "timestamp": datetime.now(timezone.utc).isoformat(),
                    "payload": {"type": "ai_agent_response", "ai_agent_response": {
                        "agent": "demo-agent", "agent_response": "message", "message": "京都についての返答",
                        "session_object": account_id, "client_metadata": request["client_metadata"],
                    }},
                }
                raw = json.dumps(event).encode()
                sig = base64.b64encode(digest(b"test-secret", raw, "sha256")).decode()
                for _ in range(2):
                    callback = preview.post("/support/webhooks/devrev", content=raw, headers={"X-DevRev-Signature": sig})
                    self.assertEqual(callback.status_code, 200)
                self.assertEqual(len(entries), 2)
                preview.post("/support/logout", data={"csrf": token})
                token = login(preview, "preview-rev")
                self.assertEqual(preview.get("/support/chat").json(), [{
                    "message": "京都のことを教えてください", "answer": "京都についての返答", "state": "answered",
                }])
                self.assertEqual(send_chat(preview, token, "京都のことを教えてください", submission).status_code, 202)
                self.assertEqual(len(entries), 2)
                outbound.assert_called_once()
                self.assertEqual(send_chat(preview, token, "京都のことを教えてください").status_code, 202)
                self.assertEqual(len(entries), 3)
                self.assertEqual(outbound.call_count, 2)
                self.assertEqual(preview.post("/support/tickets/TKT-12/replies").status_code, 404)

    def test_preview_ticket_creation_scopes_requester_and_retries(self):
        from sites.support.config import PreviewAccount, SupportSettings
        from sites.support.tickets import PreviewTickets
        from fastapi import HTTPException

        tenant = "dvrv-jp-1:devo/test"
        identity = f"don:identity:{tenant}:revu/1"
        part = f"don:core:{tenant}:product/2"
        owner = f"don:identity:{tenant}:devu/1"
        account = PreviewAccount(
            id="a" * 32, username="creator", role="rev", devrev_user_id=identity,
            conversation_id=f"don:core:{tenant}:conversation/1",
            password_hash="pbkdf2:sha256:dummy",
        )
        stored = []
        def transport(request):
            if request.url.path == "/works.create":
                payload = json.loads(request.content)
                self.assertEqual(payload["reported_by"], [identity])
                self.assertEqual(payload["owned_by"], [owner])
                self.assertEqual(payload["applies_to_part"], part)
                stored.append({
                    **payload, "reported_by": [{"id": identity}], "owned_by": [{"id": owner}],
                    "applies_to_part": {"id": part}, "id": f"don:core:{tenant}:ticket/22",
                    "display_id": "TKT-22", "visibility": {"label": "external"},
                })
                return httpx.Response(201, json={"work": stored[-1]})
            if request.url.path == "/works.list":
                return httpx.Response(200, json={"works": list(stored)})
            self.assertEqual(request.url.path, "/works.get")
            return httpx.Response(200, json={"work": stored[0]})

        with patch.dict(os.environ, {"VERCEL_ENV": "preview"}):
            cfg = SupportSettings(
                mode="conversation-preview", preview_session_key="s" * 40, preview_accounts=[account],
                conversation_token="read", ticket_token="read",
                ticket_fixtures=f"TKT-12=don:core:{tenant}:ticket/12",
                preview_ticket_create_part=part, preview_ticket_create_owner=owner,
            )
            with httpx.Client(base_url="https://api.devrev.ai", transport=httpx.MockTransport(transport)) as api:
                service = PreviewTickets(cfg, api)
                self.assertEqual(service.create_for(account, "件名", "本文", "b"*32), "TKT-22")
                self.assertEqual(service.create_for(account, "件名", "本文", "b"*32), "TKT-22")
                self.assertEqual(len(stored), 1)
                with self.assertRaises(HTTPException) as collision:
                    service.create_for(account, "変更", "本文", "b"*32)
                self.assertEqual(collision.exception.status_code, 409)
                self.assertEqual([ticket.id for ticket in service.list_for(account)], ["TKT-22"])
                self.assertEqual(service.work_for("TKT-22", account)["reported_by"], [{"id": identity}])
                other = account.model_copy(update={"devrev_user_id": f"don:identity:{tenant}:revu/2"})
                self.assertEqual(service.list_for(other), [])
                with self.assertRaises(HTTPException) as forbidden:
                    service.work_for("TKT-22", other)
                self.assertEqual(forbidden.exception.status_code, 404)
                disabled = cfg.model_copy(update={"preview_ticket_create_part": ""})
                with self.assertRaises(HTTPException) as denied:
                    PreviewTickets(disabled, api).create_for(account, "件名", "本文", "c"*32)
                self.assertEqual(denied.exception.status_code, 403)

    def test_production_ticket_reads_require_a_short_lived_session_for_the_signed_in_rev(self):
        tenant = "dvrv-jp-1:devo/6M2YuzjOnn"
        rev_id = f"don:identity:{tenant}:revu/test"
        public_id = f"don:core:{tenant}:ticket/347"
        account = {
            "id": "a" * 32, "username": "linked-rev", "role": "rev", "devrev_user_id": rev_id,
            "conversation_id": f"don:core:{tenant}:conversation/1",
        }
        member = SimpleNamespace(
            email="linked-rev@example.test",
            password_hash=generate_password_hash("support-demo-2026", method="pbkdf2:sha256"),
        )

        def jwt(**claims):
            payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
            return f"header.{payload}.signature"

        aat = jwt(sub=f"don:identity:{tenant}:svcacc/test")
        rev_session = jwt(sub=rev_id, exp=int(time.time()) + 300)
        issued = rev_session
        public = {
            "id": public_id, "display_id": "TKT-347", "type": "ticket", "title": "顧客公開",
            "reported_by": [{"id": rev_id}],
        }
        later = {**public, "id": f"don:core:{tenant}:ticket/legacy", "display_id": "TKT-400"}
        rejected = {
            "TKT-329": {
                **public, "id": f"don:core:{tenant}:ticket/329", "display_id": "TKT-329",
                "reported_by": [{"id": f"don:identity:{tenant}:revu/other"}],
            },
            "TKT-349": {
                **public, "id": f"don:core:{tenant}:ticket/349", "display_id": "TKT-349",
                "visibility": {"label": "internal"},
            },
            "TKT-350": {
                **public, "id": "don:core:dvrv-jp-1:devo/other:ticket/350", "display_id": "TKT-350",
            },
        }
        seen_pages = []
        repeat_cursor = False

        def transport(request):
            if request.url.path == "/auth-tokens.create":
                self.assertEqual(request.headers["Authorization"], f"Bearer {aat}")
                self.assertEqual(json.loads(request.content), {
                    "rev_info": {"user_ref": member.email}, "expires_in_mins": 5,
                    "requested_token_type": "urn:devrev:params:oauth:token-type:session",
                })
                return httpx.Response(201, json={"access_token": issued})
            self.assertEqual(request.headers["Authorization"], f"Bearer {rev_session}")
            if request.url.path == "/internal/works.list":
                self.assertEqual(request.method, "POST")
                payload = json.loads(request.content)
                self.assertEqual(payload["reported_by"], [rev_id])
                self.assertEqual(payload["type"], ["ticket"])
                page = int(payload.get("cursor", "0"))
                seen_pages.append(page)
                if page == 0:
                    return httpx.Response(200, json={"works": [public, *rejected.values()], "next_cursor": "1"})
                if page < 6:
                    next_cursor = "1" if repeat_cursor else str(page + 1)
                    return httpx.Response(200, json={"works": [], "next_cursor": next_cursor})
                return httpx.Response(200, json={"works": [later]})
            if request.url.path == "/internal/works.get":
                self.assertEqual(request.method, "GET")
                requested = request.url.params["id"]
                if requested == "TKT-348":
                    return httpx.Response(403)
                work = {"TKT-347": public, "TKT-400": later, **rejected}[requested]
                return httpx.Response(200, json={"work": work})
            self.assertEqual(request.url.path, "/internal/timeline-entries.list")
            self.assertEqual(json.loads(request.content)["visibility"], ["external"])
            return httpx.Response(200, json={"timeline_entries": [
                {"type": "timeline_comment", "visibility": "external", "body": "公開の返信"},
                {"type": "timeline_comment", "visibility": "internal", "body": "社内メモ"},
            ]})

        def client_for(token):
            self.assertEqual(token, "")
            return httpx.Client(base_url="https://api.devrev.ai", transport=httpx.MockTransport(transport))

        with patch.dict(os.environ, {
            "VERCEL_ENV": "production", "SUPPORT_MODE": "conversation-production",
            "SUPPORT_PREVIEW_ACCOUNTS": json.dumps([account]),
            "SUPPORT_TICKET_FIXTURES": "",
            "SUPPORT_PRODUCTION_REV_AAT": aat,
            "DEVREV_APPLICATION_ACCESS_TOKEN__restaurant": "unused-restaurant-token",
        }), patch("sites.support.main.restaurant_member", return_value=member), patch(
            "sites.support.main.ticket_client", side_effect=client_for
        ):
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            with TestClient(preview_app, base_url="https://testserver") as client:
                login(client, "linked-rev")
                listing = client.get("/support/tickets")
                self.assertEqual(listing.status_code, 200)
                self.assertIn("TKT-347", listing.text)
                self.assertIn("TKT-400", listing.text)
                self.assertEqual(seen_pages, list(range(7)))
                for hidden in ("TKT-348", *rejected):
                    self.assertNotIn(hidden, listing.text)
                    self.assertEqual(client.get(f"/support/tickets/{hidden}").status_code, 404)
                self.assertEqual(client.get("/support/tickets/not-a-ticket").status_code, 404)
                detail = client.get("/support/tickets/TKT-347")
                self.assertEqual(detail.status_code, 200)
                self.assertIn("公開の返信", detail.text)
                self.assertNotIn("社内メモ", detail.text)
                self.assertEqual(client.get("/support/tickets/TKT-400").status_code, 200)
                repeat_cursor = True
                self.assertEqual(client.get("/support/tickets").status_code, 502)
                repeat_cursor = False
                for claims in (
                    {"sub": f"don:identity:{tenant}:revu/other", "exp": int(time.time()) + 300},
                    {"sub": rev_id},
                    {"sub": rev_id, "exp": int(time.time()) + 3600},
                ):
                    with self.subTest(claims=claims):
                        issued = jwt(**claims)
                        self.assertEqual(client.get("/support/tickets").status_code, 502)

    def test_production_portal_links_follow_the_signed_in_rev_identity(self):
        tenant = "dvrv-jp-1:devo/6M2YuzjOnn"
        account_a = {"type": "account", "id": f"don:identity:{tenant}:account/a", "display_name": "Account A"}
        account_b = {"type": "account", "id": f"don:identity:{tenant}:account/b", "display_name": "Account B"}

        def workspace(ref, name, account):
            return {
                "type": "rev_org", "id": f"don:identity:{tenant}:revo/{ref}",
                "display_id": f"REV-{ref}", "display_name": name, "account": account,
            }

        work1 = workspace("One", "work1", account_a)
        work2 = workspace("Two", "work2", account_a)
        new = workspace("New", "新しいワークスペース", account_a)
        default = {**workspace("Default", "Account B - Default Workspace", account_b), "external_ref": account_b["id"]}
        cases = (
            ("kon111", "first", [account_a, account_b, work1, work2], (work1, work2, default)),
            ("kon212", "second", [account_a, work1], (work1,)),
            ("new-member", "new", [account_a, new], (new,)),
            ("other-member", "other", [], ()),
        )
        accounts = [
            {
                "id": str(index) * 32, "username": username, "role": "rev",
                "devrev_user_id": f"don:identity:{tenant}:revu/{rev_id}",
                "conversation_id": f"don:core:{tenant}:conversation/{index}",
            }
            for index, (username, rev_id, _, _) in enumerate(cases, 1)
        ]
        member = SimpleNamespace(
            email="test@example.com", password_hash=generate_password_hash("support-demo-2026"),
        )
        directory = {account["devrev_user_id"]: case[2] for account, case in zip(accounts, cases)}
        workspace_objects = {item["id"]: item for item in (work1, work2, new)}

        def lookup(request):
            self.assertEqual(request.headers["Authorization"], "Bearer directory-read-token")
            if request.url.path == "/rev-users.associations.list":
                associations = directory[request.url.params["rev_user_id"]]
                items = associations[1:] if request.url.params.get("cursor") else associations[:1]
                data = {"associations": [{"associated_to": item} for item in items]}
                if len(associations) > 1 and not request.url.params.get("cursor"):
                    data["next_cursor"] = "more"
                return httpx.Response(200, json=data)
            if request.url.path == "/rev-orgs.get":
                return httpx.Response(200, json={"rev_org": workspace_objects[request.url.params["id"]]})
            self.assertEqual(request.url.path, "/rev-orgs.list")
            self.assertEqual(request.url.params.get("account"), account_b["id"])
            self.assertEqual(request.url.params.get("external_ref"), account_b["id"])
            return httpx.Response(200, json={"rev_orgs": [default, work1]})

        http_client = httpx.Client
        with patch.dict(os.environ, {
            "VERCEL_ENV": "production", "SUPPORT_MODE": "conversation-production",
            "SUPPORT_PREVIEW_ACCOUNTS": json.dumps(accounts[:2]),
            "SUPPORT_PRODUCTION_ACCOUNTS": json.dumps(accounts[2:]),
            "DEVREV_APPLICATION_ACCESS_TOKEN__restaurant": "test-aat",
            "SUPPORT_PORTAL_DIRECTORY_TOKEN": "directory-read-token",
        }), patch("sites.support.main.restaurant_member", return_value=member), patch(
            "sites.support.portal.httpx.Client",
            side_effect=lambda **kwargs: http_client(transport=httpx.MockTransport(lookup), **kwargs),
        ):
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            for username, _, _, workspaces in cases:
                with self.subTest(username=username), TestClient(preview_app, base_url="https://testserver") as client:
                    signed_out = client.get("/support/")
                    self.assertIn('href="https://support.devrev.ai/en-US/kon-jp/directories"', signed_out.text)
                    self.assertNotIn("https://support.devrev.ai/", signed_out.headers["content-security-policy"])
                    login(client, username)
                    page = client.get("/support/")
                    self.assertEqual(page.status_code, 200)
                    self.assertIn('href="https://support.devrev.ai/en-US/kon-jp/directories"', page.text)
                    self.assertNotIn("directory-read-token", page.text)
                    self.assertNotIn("ワークスペース別チケット", page.text)
                    self.assertNotIn("ワークスペース別チケット", client.get("/support/conversations").text)
                    for item in (work1, work2, new, default):
                        display_id = item["display_id"]
                        destination = client.get("/support/", params={"portal_workspace": display_id}, follow_redirects=False)
                        self.assertEqual(destination.status_code, 303 if item in workspaces else 404)
                        if item in workspaces:
                            self.assertEqual(destination.headers["location"],
                                             f"https://support.devrev.ai/en-US/kon-jp/{display_id.lower()}/tickets")
                    # A newly linked workspace is visible on the next page load, without a deployment.
                    if username == "new-member":
                        directory[f"don:identity:{tenant}:revu/new"].append(work2)
                        self.assertEqual(client.get("/support/?portal_workspace=REV-Two", follow_redirects=False).status_code, 303)

    def test_production_workspace_tickets_check_membership_reporter_and_visibility(self):
        tenant = "dvrv-jp-1:devo/6M2YuzjOnn"
        users = {username: f"don:identity:{tenant}:revu/{username}" for username in ("kon111", "kon212")}
        work1 = PortalWorkspace("REV-One", f"don:identity:{tenant}:revo/One", "work1", "Account A")
        work3 = PortalWorkspace("REV-Three", f"don:identity:{tenant}:revo/Three", "work3", "Account A")
        accounts = [
            {"id": str(i) * 32, "username": username, "role": "rev", "devrev_user_id": rev_id,
             "conversation_id": f"don:core:{tenant}:conversation/{i}"}
            for i, (username, rev_id) in enumerate(users.items(), 1)
        ]

        def work(number, workspace, username="kon111", visibility="external"):
            result = {"id": f"don:core:{tenant}:ticket/{number}", "display_id": f"TKT-{number}", "type": "ticket",
                      "title": f"チケット {number}", "rev_org": {"id": workspace.devrev_id},
                      "reported_by": [{"id": users[username]}]}
            if visibility is not None:
                result["visibility"] = {"label": visibility}
            return result

        items = {item["display_id"]: item for item in (
            work(328, work1), work(338, work3), work(348, work3, visibility="internal"),
            work(349, work3, visibility=None), work(350, work3, username="kon212"),
        )}
        items["TKT-328"].update(
            stage={"stage": {"name": "対応中"}, "notes": "社内ステージメモ"},
            owned_by=[{"display_name": "サポート担当者", "email": "private@example.com"}],
            created_date="2026-12-08T23:10:00Z",
        )

        def transport(request):
            if request.url.path == "/internal/works.get":
                ticket_id = request.url.params["id"]
                if request.headers["Authorization"] == "Bearer workspace-session":
                    item = next(w for w in items.values() if w["id"] == ticket_id)
                    return httpx.Response(200, json={"work": {
                        key: value for key, value in item.items()
                        if key in {"id", "display_id", "type", "title", "reported_by", "rev_org"}
                    }})
                username = {"TKT-328": "kon111", "TKT-338": "kon212"}[ticket_id]
                self.assertEqual(request.headers["Authorization"], f"Bearer {username}-session")
                work = {key: value for key, value in items[ticket_id].items()
                        if key in {"id", "display_id", "type", "title", "reported_by"}}
                return httpx.Response(200, json={"work": work})
            if request.url.path == "/internal/timeline-entries.list":
                self.assertEqual(request.headers["Authorization"], "Bearer kon111-session")
                self.assertEqual(json.loads(request.content)["visibility"], ["external"])
                return httpx.Response(200, json={"timeline_entries": []})
            self.assertEqual(request.headers["Authorization"], "Bearer directory-reader")
            self.assertEqual(request.method, "GET")
            if request.url.path == "/works.list":
                self.assertIn(request.url.params["ticket.rev_org"], (work1.devrev_id, work3.devrev_id))
                self.assertEqual(request.url.params["reported_by"], users["kon111"])
                return httpx.Response(200, json={"works": list(items.values())})
            if request.url.path == "/works.get":
                return httpx.Response(200, json={"work": items[request.url.params["id"]]})
            self.assertEqual(request.url.path, "/timeline-entries.list")
            self.assertEqual(request.url.params["visibility"], "external")
            object_id = request.url.params["object"]
            return httpx.Response(200, json={"timeline_entries": [
                {"object": object_id, "type": "timeline_comment", "visibility": "external",
                 "body": "顧客向け返信", "created_date": "2026-12-09T00:20:00Z"},
                {"object": object_id, "type": "timeline_comment", "visibility": "internal",
                 "body": "社内向け返信", "created_date": "2026-12-09T00:40:00Z"},
                {"object": "different", "type": "timeline_comment", "visibility": "external", "body": "別の返信"},
            ]})

        member = SimpleNamespace(email="test@example.com", password_hash=generate_password_hash("support-demo-2026"))
        def choices(rev_user_id, token):
            self.assertEqual(token, "directory-reader")
            return [work1, work3] if rev_user_id == users["kon111"] else [work1]

        with patch.dict(os.environ, {
            "VERCEL_ENV": "production", "SUPPORT_MODE": "conversation-production",
            "SUPPORT_PREVIEW_ACCOUNTS": json.dumps(accounts), "SUPPORT_PRODUCTION_ACCOUNTS": "[]",
            "SUPPORT_PORTAL_DIRECTORY_TOKEN": "directory-reader", "SUPPORT_PRODUCTION_REV_AAT": "test-aat",
            "SUPPORT_PAGE_SHELLS_ENABLED": "true", "SUPPORT_PAGE_WORKSPACES_ENABLED": "true",
            "SUPPORT_CUSTOMER_TICKET_READS_ENABLED": "true",
            "SUPPORT_PAGE_GROUPS": json.dumps({"customer": [f"don:identity:{tenant}:group/Customers"]}),
            "SUPPORT_PAGE_SHELL_ACCESS": json.dumps({user: ["customer"] for user in users.values()}),
        }), patch("sites.support.customers.workspace_session_context", return_value=SimpleNamespace()), patch(
            "sites.support.customers.CustomerTickets.rev_session", return_value="workspace-session",
        ), patch("sites.support.main.restaurant_member", return_value=member), patch(
            "sites.support.main.load_portal_workspaces", side_effect=choices,
        ), patch("sites.support.main.load_group_pages", return_value=("customer",)), patch("sites.support.main.ticket_client", side_effect=lambda token: httpx.Client(
            base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"},
            transport=httpx.MockTransport(transport),
        )) as reader:
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            with TestClient(preview_app, base_url="https://testserver") as client:
                login(client, "kon111")
                self.assertNotIn('action="/support/tickets"', client.get("/support/").text)
                with patch.dict(os.environ, {"SUPPORT_PAGE_GROUPS": "{}"}), patch(
                    "sites.support.main.ticket_client", side_effect=AssertionError("Groups required before data"),
                ):
                    settings.cache_clear()
                    self.assertEqual(client.get("/support/customer/?workspace=REV-One").status_code, 503)
                settings.cache_clear()
                for choice, visible in ((work1, "TKT-328"), (work3, "TKT-338")):
                    listing = client.get(f"/support/tickets?workspace={choice.id}")
                    self.assertEqual(listing.status_code, 200)
                    self.assertIn('action="/support/tickets"', listing.text)
                    self.assertIn(f'<option value="{choice.id}" selected>', listing.text)
                    new_listing = client.get("/support/customer/", params={"workspace": choice.id})
                    self.assertEqual(new_listing.status_code, 200)
                    for hidden in set(items) - {visible}:
                        self.assertNotIn(hidden, new_listing.text)
                    for ticket_id in items:
                        new_detail = client.get("/support/customer/", params={"workspace": choice.id, "ticket": ticket_id})
                        self.assertEqual(new_detail.status_code, 200 if ticket_id == visible else 404)
                        if ticket_id == visible:
                            self.assertIn("顧客向け返信", new_detail.text)
                            self.assertNotIn("社内向け返信", new_detail.text)
                            self.assertNotIn("別の返信", new_detail.text)
                            self.assertNotIn("directory-reader", new_detail.text)
                        url = f"/support/tickets/{ticket_id}?workspace={choice.id}"
                        self.assertEqual(f'href="{url}"' in listing.text, ticket_id == visible)
                        detail = client.get(url)
                        self.assertEqual(detail.status_code, 200 if ticket_id == visible else 404)
                        if ticket_id == visible:
                            self.assertIn("顧客向け返信", detail.text)
                            self.assertNotIn("社内向け返信", detail.text)
                            self.assertNotIn("別の返信", detail.text)
                            self.assertIn(f"<dd>{choice.name}</dd>", detail.text)
                            self.assertIn("<dt>最終公開返信日時</dt><dd>2026/12/09 09:20 JST</dd>", detail.text)
                            self.assertNotIn("09:40 JST", detail.text)
                            self.assertNotIn("private@example.com", detail.text)
                            self.assertNotIn("社内ステージメモ", detail.text)
                            if ticket_id == "TKT-328":
                                self.assertIn("<dt>ステージ</dt><dd>対応中</dd>", detail.text)
                                self.assertIn("<dt>担当者</dt><dd>サポート担当者</dd>", detail.text)
                                self.assertIn("<dt>作成日時</dt><dd>2026/12/09 08:10 JST</dd>", detail.text)
                            else:
                                self.assertNotIn("<dt>担当者</dt>", detail.text)
                with patch("sites.support.main.ticket_client", side_effect=AssertionError("No API before scope")):
                    self.assertEqual(client.get("/support/customer/?ticket=TKT-328").status_code, 404)
                    self.assertEqual(client.get("/support/customer/?workspace=REV-Other&ticket=TKT-328").status_code, 404)
                    self.assertEqual(client.post("/support/customer/", data={"message": "no write"}).status_code, 405)
                with patch("sites.support.tickets.PreviewTickets.rev_session", return_value="kon111-session"):
                    detail = client.get("/support/tickets/TKT-328")
                    self.assertEqual(detail.status_code, 200)
                    self.assertIn("<dt>ワークスペース</dt><dd>work1</dd>", detail.text)
                    self.assertIn("<dt>ステージ</dt><dd>対応中</dd>", detail.text)
                    self.assertIn("<dt>担当者</dt><dd>サポート担当者</dd>", detail.text)
                    self.assertNotIn("private@example.com", detail.text)
                    items["TKT-328"]["visibility"] = {"label": "internal"}
                    detail = client.get("/support/tickets/TKT-328")
                    self.assertEqual(detail.status_code, 200)
                    self.assertNotIn("<dt>担当者</dt>", detail.text)
            with TestClient(preview_app, base_url="https://testserver") as client:
                login(client, "kon212")
                self.assertNotIn("work3", client.get("/support/").text)
                reader.reset_mock()
                self.assertEqual(client.get("/support/tickets?workspace=REV-Three").status_code, 404)
                self.assertEqual(client.get("/support/tickets/TKT-338?workspace=REV-Three").status_code, 404)
                self.assertEqual(client.get("/support/customer/?workspace=REV-Three").status_code, 404)
                self.assertEqual(client.get("/support/customer/?workspace=REV-Three&ticket=TKT-338").status_code, 404)
                reader.assert_not_called()
                with patch("sites.support.tickets.PreviewTickets.rev_session", return_value="kon212-session"):
                    self.assertEqual(client.get("/support/tickets/TKT-338").status_code, 404)

    def test_live_preview_reply_requires_marked_fixture_and_direct_dev_owner(self):
        self.check_ticket_reply_permissions(local=False)

    def test_local_reply_requires_marked_fixture_and_direct_dev_owner(self):
        self.check_ticket_reply_permissions(local=True)

    def test_local_rev_can_reply_only_to_own_marked_ticket(self):
        self.check_ticket_reply_permissions(local=True, rev_replies=True)

    def test_local_native_rev_reply_checks_session_subject_and_author(self):
        self.check_ticket_reply_permissions(local=True, rev_replies=True, native=True)

    def test_preview_native_rev_reply_checks_session_subject_and_author(self):
        self.check_ticket_reply_permissions(local=False, rev_replies=True, native=True)

    def test_preview_internal_notes_require_direct_dev_and_stay_hidden_from_rev(self):
        self.check_ticket_reply_permissions(local=False, notes=True)

    def check_ticket_reply_permissions(
        self, *, local: bool, rev_replies: bool = False, native: bool = False, notes: bool = False,
    ):
        ticket = "don:core:dvrv-jp-1:devo/test:ticket/12"
        other_ticket = "don:core:dvrv-jp-1:devo/test:ticket/13"
        read_token, write_token = "read-test", "write-test"
        accounts = [
            {
                "id": str(i) * 32, "username": name, "role": role,
                "devrev_user_id": f"don:identity:dvrv-jp-1:devo/test:{kind}/{i}",
                "conversation_id": f"don:core:dvrv-jp-1:devo/test:conversation/{i}",
                "password_hash": generate_password_hash("support-demo-2026", method="pbkdf2:sha256"),
            }
            for i, (name, role, kind) in enumerate((
                ("reply-staff", "dev", "devu"), ("reply-reader", "rev", "revu"),
                ("reply-outsider", "dev", "devu"), ("reply-other-rev", "rev", "revu"),
            ), 1)
        ]
        def mocked_jwt(subject):
            payload = base64.urlsafe_b64encode(json.dumps({"sub": subject}).encode()).decode().rstrip("=")
            return f"header.{payload}.signature"

        accounts[1]["rev_user_ref"] = "confirmed-rev-ref"
        aat = mocked_jwt("don:identity:dvrv-jp-1:devo/test:svcacc/1")
        rev_session = mocked_jwt(accounts[1]["devrev_user_id"])
        session_subject = {"value": accounts[1]["devrev_user_id"]}
        work = {
            "id": ticket, "display_id": "TKT-12", "type": "ticket", "title": "返信の検証",
            "visibility": {"label": "external"}, "external_ref": "support-reply-preview-test",
            "owned_by": [{"id": accounts[0]["devrev_user_id"]}],
            "reported_by": [{"id": accounts[1]["devrev_user_id"]}],
        }
        stored = []

        def handler(request):
            authorization = request.headers["Authorization"]
            if authorization == f"Bearer {aat}":
                self.assertEqual(request.url.path, "/auth-tokens.create")
                self.assertEqual(json.loads(request.content), {"rev_info": {"user_ref": "confirmed-rev-ref"}})
                return httpx.Response(201, json={"access_token": mocked_jwt(session_subject["value"])})
            if authorization in {f"Bearer {write_token}", f"Bearer {rev_session}"}:
                self.assertEqual((request.method, request.url.path), ("POST", "/timeline-entries.create"))
                payload = json.loads(request.content)
                self.assertEqual(payload["object"], ticket)
                if payload["external_ref"].startswith("kon-support-note/"):
                    self.assertTrue(notes)
                    self.assertEqual(authorization, f"Bearer {write_token}")
                    self.assertEqual(payload["visibility"], "internal")
                else:
                    self.assertEqual(payload["visibility"], "external")
                if payload["external_ref"].startswith("kon-support-reply/rev/") and native:
                    self.assertEqual(authorization, f"Bearer {rev_session}")
                    payload["created_by"] = {"type": "rev_user", "id": accounts[1]["devrev_user_id"]}
                if any(item['external_ref'] == payload['external_ref'] for item in stored):
                    return httpx.Response(409)
                stored.append(payload)
                return httpx.Response(201, json={"timeline_entry": payload})
            self.assertEqual(request.headers["Authorization"], f"Bearer {read_token}")
            self.assertEqual(request.method, "GET")
            if request.url.path == "/works.get":
                return httpx.Response(200, json={"work": work})
            if request.url.path == "/works.list":
                return httpx.Response(200, json={"works": [work]})
            self.assertEqual(request.url.path, "/timeline-entries.list")
            if notes and request.url.params.get_list("visibility") == ["internal"]:
                return httpx.Response(200, json={"timeline_entries": [e for e in stored if e["visibility"] == "internal"]})
            return httpx.Response(200, json={"timeline_entries": stored})

        def client_for(token):
            return httpx.Client(
                base_url="https://api.devrev.ai", headers={"Authorization": f"Bearer {token}"},
                transport=httpx.MockTransport(handler),
            )

        with patch.dict(os.environ, {
            "VERCEL": "" if local else "1",
            "VERCEL_ENV": "" if local else "preview",
            "SUPPORT_MODE": "ticket-local" if local else "conversation-preview",
            "SUPPORT_LOCAL_TICKET_REPLIES": "true" if local else "false",
            "SUPPORT_LOCAL_REV_REPLIES": "true" if rev_replies or not local else "false",
            "SUPPORT_LOCAL_REV_AAT": aat if native and local else "",
            "SUPPORT_PREVIEW_REV_AAT": aat if native and not local else "",
            "SUPPORT_PREVIEW_TICKET_NOTES": "true" if notes or local else "false",
            "SUPPORT_CONVERSATION_TOKEN": "conversation-test", "SUPPORT_PREVIEW_SESSION_KEY": "s" * 40,
            "SUPPORT_PREVIEW_ACCOUNTS": json.dumps(accounts), "SUPPORT_TICKET_TOKEN": read_token,
            "SUPPORT_TICKET_REPLY_TOKEN": write_token, "SUPPORT_TICKET_REPLY_FIXTURE": ticket,
            "SUPPORT_TICKET_FIXTURES": f"TKT-12={ticket},TKT-13={other_ticket}",
        }), patch("sites.support.main.ticket_client", side_effect=client_for), patch(
            "sites.support.conversations.ConversationHistory.sessions",
            side_effect=lambda account, **_options: [account.conversation_id],
        ):
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            path = "/support/tickets/TKT-12"
            base_url = "http://127.0.0.1" if local else "https://testserver"
            with TestClient(preview_app, base_url=base_url, client=("127.0.0.1", 12345)) as preview:
                form = {"csrf": login(preview, "reply-outsider"), "message": "拒否確認", "submission": "c" * 32}
                self.assertEqual(preview.post(path + "/replies", data=form).status_code, 404)
                form["csrf"] = login(preview, "reply-other-rev")
                self.assertEqual(preview.post(path + "/replies", data=form).status_code, 404)
                form["csrf"] = login(preview, "reply-reader")
                if rev_replies:
                    self.assertIn("返信する", preview.get(path).text)
                    self.assertEqual(preview.post(path + "/replies", data={**form, "csrf": "invalid"}).status_code, 403)
                    self.assertEqual(preview.post("/support/tickets/TKT-13/replies", data=form).status_code, 404)
                else:
                    self.assertNotIn("返信する", preview.get(path).text)
                    self.assertEqual(preview.post(path + "/replies", data=form).status_code, 403)
                form["csrf"] = login(preview, "reply-staff")
                self.assertIn("返信する", preview.get(path).text)
                if not notes:
                    self.assertNotIn("社内メモを追加する", preview.get(path).text)
                    self.assertEqual(preview.post(path + "/notes", data=form).status_code, 404)
                self.assertEqual(preview.post("/support/tickets/TKT-13/replies", data=form).status_code, 404)
                work["external_ref"] = "ordinary-ticket"
                self.assertEqual(preview.post(path + "/replies", data=form).status_code, 403)
                work["external_ref"] = "support-reply-preview-test"
                self.assertEqual(preview.post(path + "/replies", data={**form, "csrf": "invalid"}).status_code, 403)
                self.assertEqual(stored, [])
                form["message"] = "公開返信の保存確認"
                for _ in range(2):
                    self.assertEqual(preview.post(path + "/replies", data=form, follow_redirects=False).status_code, 303)
                self.assertEqual(len(stored), 1)
                login(preview, "reply-reader")
                self.assertIn(form["message"], preview.get(path).text)
                if rev_replies:
                    form = {**form, "csrf": login(preview, "reply-reader"), "message": "依頼者の追加情報"}
                    if native:
                        session_subject["value"] = accounts[3]["devrev_user_id"]
                        self.assertEqual(preview.post(path + "/replies", data=form).status_code, 502)
                        self.assertEqual(len(stored), 1)
                        session_subject["value"] = accounts[1]["devrev_user_id"]
                    self.assertEqual(preview.post(path + "/replies", data=form, follow_redirects=False).status_code, 303)
                    self.assertEqual(len(stored), 2)
                    self.assertTrue(stored[-1]["external_ref"].startswith("kon-support-reply/rev/"))
                    self.assertTrue(stored[-1]["body"].endswith(form["message"]))
                    if native:
                        self.assertEqual(stored[-1]["body"], form["message"])
                        self.assertEqual(stored[-1]["created_by"]["type"], "rev_user")
                    else:
                        self.assertIn("サポートサイト経由", stored[-1]["body"])
                    login(preview, "reply-staff")
                    detail = preview.get(path).text
                    self.assertIn("依頼者（Rev）", detail)
                    self.assertIn(form["message"], detail)
                if notes:
                    note_path = path + "/notes"
                    form = {**form, "message": "担当者向けの社内メモ", "visibility": "external"}
                    form["csrf"] = login(preview, "reply-reader")
                    self.assertNotIn("社内メモを追加する", preview.get(path).text)
                    self.assertEqual(preview.post(note_path, data=form).status_code, 403)
                    form["csrf"] = login(preview, "reply-outsider")
                    self.assertEqual(preview.post(note_path, data=form).status_code, 404)
                    form["csrf"] = login(preview, "reply-staff")
                    self.assertIn("社内メモを追加する", preview.get(path).text)
                    self.assertEqual(preview.post("/support/tickets/TKT-13/notes", data=form).status_code, 404)
                    self.assertEqual(preview.post(note_path, data={**form, "csrf": "invalid"}).status_code, 403)
                    work["external_ref"] = "ordinary-ticket"
                    self.assertEqual(preview.post(note_path, data=form).status_code, 403)
                    work["external_ref"] = "support-reply-preview-test"
                    self.assertEqual(len(stored), 1)
                    for _ in range(2):
                        self.assertEqual(preview.post(note_path, data=form, follow_redirects=False).status_code, 303)
                    self.assertEqual(len(stored), 2)
                    self.assertIn(form["message"], preview.get(path).text)
                    login(preview, "reply-reader")
                    self.assertNotIn(form["message"], preview.get(path).text)
            if (native or notes) and not local:
                with patch.dict(os.environ, {"VERCEL_ENV": "production"}):
                    settings.cache_clear()
                    with TestClient(preview_app, base_url=base_url) as production:
                        endpoint = "/notes" if notes else "/replies"
                        self.assertEqual(production.post(path + endpoint, data=form).status_code, 404)
                    self.assertEqual(len(stored), 2)
                settings.cache_clear()

    def test_local_ticket_reader_is_loopback_only_and_does_not_post(self):
        ticket_id = "don:core:dvrv-jp-1:devo/test:ticket/110"
        account = {
            "id": "1" * 32, "username": "local-rev", "role": "rev",
            "devrev_user_id": "don:identity:dvrv-jp-1:devo/test:revu/1",
            "password_hash": generate_password_hash("support-demo-2026", method="pbkdf2:sha256"),
        }
        work = {
            "id": ticket_id, "display_id": "TKT-110", "type": "ticket", "title": "検証チケット",
            "visibility": {"label": "external"}, "reported_by": [{"id": account["devrev_user_id"]}],
        }

        def read(request):
            self.assertEqual(request.method, "GET")
            if request.url.path == "/works.list":
                return httpx.Response(200, json={"works": [work]})
            if request.url.path == "/works.get":
                return httpx.Response(200, json={"work": work})
            self.assertEqual(request.url.path, "/timeline-entries.list")
            self.assertEqual(request.url.params.get_list("visibility"), ["external"])
            return httpx.Response(200, json={"timeline_entries": [
                {"type": "timeline_comment", "visibility": "external", "body": "公開済みの返信"},
                {"type": "timeline_comment", "visibility": "internal", "body": "社内専用の返信"},
            ]})

        def client_for(token):
            return httpx.Client(base_url="https://api.devrev.ai", transport=httpx.MockTransport(read))

        with patch.dict(os.environ, {
            "VERCEL": "", "VERCEL_ENV": "", "SUPPORT_MODE": "ticket-local", "SUPPORT_LOCAL_TICKET_REPLIES": "false",
            "SUPPORT_PREVIEW_SESSION_KEY": "s" * 40, "SUPPORT_PREVIEW_ACCOUNTS": json.dumps([account]),
            "SUPPORT_TICKET_TOKEN": "read-test", "SUPPORT_TICKET_FIXTURES": f"TKT-110={ticket_id}",
            "SUPPORT_TICKET_REPLY_TOKEN": "write-test", "SUPPORT_TICKET_REPLY_FIXTURE": ticket_id,
        }), patch("sites.support.main.ticket_client", side_effect=client_for), patch(
            "sites.support.main.get_db", side_effect=AssertionError("Unexpected database access")
        ):
            settings.cache_clear()
            self.addCleanup(settings.cache_clear)
            with TestClient(preview_app, base_url="http://127.0.0.1", client=("127.0.0.1", 12345)) as browser:
                token = login(browser, "local-rev")
                self.assertEqual(browser.get("/support/").url.path, "/support/tickets")
                self.assertIn("TKT-110", browser.get("/support/tickets").text)
                detail = browser.get("/support/tickets/TKT-110").text
                self.assertIn("公開済みの返信", detail)
                self.assertNotIn("社内専用の返信", detail)
                self.assertNotIn("返信する", detail)
                self.assertEqual(browser.get("/support/tickets/TKT-111").status_code, 404)
                for endpoint in ("/support/chat", "/support/tickets/TKT-110/replies"):
                    self.assertEqual(browser.post(endpoint, data={"csrf": token, "message": "拒否確認"}).status_code, 404)
                self.assertEqual(browser.get("/support/", headers={"Host": "elsewhere.test"}).status_code, 400)
            with TestClient(preview_app, base_url="http://127.0.0.1", client=("192.0.2.1", 12345)) as remote:
                self.assertEqual(remote.get("/support/").status_code, 403)
