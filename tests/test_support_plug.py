import json
import base64
import re
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

import test_support_customers as customer_fixtures
import test_support_operators as fixtures
from sites.support.plug import customer_plug_app_id, customer_plug_surface_id, issue_customer_plug_session


class CustomerPlugTest(unittest.TestCase):
    def setUp(self):
        self.fixture = customer_fixtures.CustomerTicketTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.cfg = self.fixture.cfg
        self.cfg.customer_plug_enabled = True
        self.cfg.customer_plug_app_id = f'don:core:{fixtures.TENANT}:plug_setting/1'

    def test_only_current_customer_can_request_token_with_csrf(self):
        from sites.support import main
        with self.fixture.route_client() as (client, groups, _), \
             patch('sites.support.main.issue_customer_plug_session', return_value='own-short-session') as mint:
            page = client.get('/support/customer/')
            self.assertIn('id="customer-plug"', page.text)
            self.assertNotIn('チャットで相談', page.text)
            self.assertIn('/support/static/customer-plug.js', page.text)
            self.assertIn('https://plug-platform.devrev.ai', page.headers['content-security-policy'])
            csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
            url = '/support/customer/plug/session-token'
            response = client.post(url, data={'csrf': csrf, 'user_ref': 'forged-other-user'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['access_token'], 'own-short-session')
            self.assertIn('no-store', response.headers['cache-control'])
            self.assertEqual(mint.call_args.args[1].devrev_user_id, self.fixture.account.devrev_user_id)
            mint.reset_mock()
            self.assertEqual(client.post(url, data={'csrf': 'bad'}).status_code, 403)
            groups.return_value = ('operator',)
            self.assertEqual(client.post(url, data={'csrf': csrf}).status_code, 403)
            self.assertNotIn('plug-platform.devrev.ai', client.get('/support/operator/').headers['content-security-policy'])
            main.app.dependency_overrides[main.account_for] = lambda: None
            self.assertEqual(client.post(url, data={'csrf': csrf}).status_code, 401)
            mint.assert_not_called()

    def test_disabled_chat_has_no_widget_or_token(self):
        self.cfg.customer_plug_enabled = False
        with self.fixture.route_client() as (client, _, _), \
             patch('sites.support.main.issue_customer_plug_session') as mint:
            page = client.get('/support/customer/')
            self.assertNotIn('/support/static/customer-plug.js', page.text)
            csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
            self.assertEqual(client.post('/support/customer/plug/session-token', data={'csrf': csrf}).status_code, 404)
            mint.assert_not_called()

    def test_wrapped_public_app_id_with_vendor_suffix(self):
        encoded = base64.b64encode((self.cfg.customer_plug_app_id + '__|__2026-06-04 UTC').encode()).decode()
        self.cfg.customer_plug_app_id = 'DvRvStP' + encoded + 'xlxendsDvRv'
        self.assertEqual(customer_plug_app_id(self.cfg), self.cfg.customer_plug_app_id)
        self.assertEqual(customer_plug_surface_id(self.cfg), f'don:core:{fixtures.TENANT}:plug_setting/1')

    def test_non_plug_surface_cannot_mint_chat_session(self):
        self.cfg.customer_plug_app_id = f'don:core:{fixtures.TENANT}:article/151'
        with patch('sites.support.plug.httpx.Client') as client:
            with self.assertRaises(HTTPException):
                issue_customer_plug_session(self.cfg, self.fixture.account)
            client.assert_not_called()

    def test_token_issuer_uses_aat_and_verified_rev_without_traits_or_pat(self):
        seen = []
        def transport(request):
            seen.append(request)
            self.assertEqual(request.url.path, '/internal/auth-tokens.create')
            self.assertEqual(request.headers['Authorization'], 'Bearer '+self.cfg.production_rev_token)
            self.assertEqual(json.loads(request.content), {
                'rev_info': {'user_ref': 'existing-operator', 'surface_id': self.cfg.customer_plug_app_id}, 'expires_in_mins': 5,
                'requested_token_type': 'urn:devrev:params:oauth:token-type:session',
            })
            return httpx.Response(201, json={'access_token': fixtures.jwt(fixtures.USER)})
        api = httpx.Client(base_url='https://api.devrev.ai', transport=httpx.MockTransport(transport))
        with patch('sites.support.plug.httpx.Client', return_value=api):
            token = issue_customer_plug_session(self.cfg, self.fixture.account)
        self.assertTrue(token)
        self.assertEqual(len(seen), 1)

    def test_other_tenant_app_id_and_wrong_session_identity_are_rejected(self):
        self.cfg.customer_plug_app_id = 'don:core:dvrv-jp-1:devo/Other:plug_setting/1'
        self.assertEqual(customer_plug_app_id(self.cfg), '')
        with patch('sites.support.plug.httpx.Client') as client:
            with self.assertRaises(HTTPException):
                issue_customer_plug_session(self.cfg, self.fixture.account)
            client.assert_not_called()
        self.cfg.customer_plug_app_id = f'don:core:{fixtures.TENANT}:plug_setting/1'
        api = httpx.Client(base_url='https://api.devrev.ai', transport=httpx.MockTransport(
            lambda _: httpx.Response(201, json={'access_token': fixtures.jwt(fixtures.USER+'Other')})))
        with patch('sites.support.plug.httpx.Client', return_value=api):
            with self.assertRaises(HTTPException) as denied:
                issue_customer_plug_session(self.cfg, self.fixture.account)
            self.assertEqual(denied.exception.status_code, 502)
