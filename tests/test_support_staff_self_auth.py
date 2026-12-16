"""A configured Dev credential is only usable for its own verified account."""
import base64
import json
import time
import unittest

import httpx
from fastapi import HTTPException
from pydantic import SecretStr, ValidationError

from sites.support.staff import create_staff_session
import test_support_staff as staff_fixtures
import test_support_operators as fixtures

USER = staff_fixtures.USER


class StaffSelfAuthTest(unittest.TestCase):
    def setUp(self):
        self.fixture = staff_fixtures.StaffTicketTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.token = fixtures.jwt(USER, int(time.time()) + 3600)
        self.fixture.session_token = lambda: self.token
        self.cfg = self.fixture.cfg
        self.cfg.staff_auth_mode = 'self-token'
        self.cfg.staff_identity_token = SecretStr('')
        self.cfg.staff_self_tokens = {USER: SecretStr(self.token)}

    def authenticate(self):
        return create_staff_session(self.cfg, self.fixture.client, self.fixture.account)

    def test_verifies_the_same_dev_without_minting_or_impersonating(self):
        self.assertEqual(self.authenticate(), self.token)
        self.assertEqual([r.url.path for r in self.fixture.calls], ['/dev-users.self'])
        self.assertEqual([t.id for t in self.fixture.reader().listing()], ['TKT-1'])
        self.assertFalse(any(r.url.path == '/auth-tokens.create' for r in self.fixture.calls))

    def test_missing_mapping_other_dev_service_and_rev_are_rejected_before_API(self):
        self.cfg.staff_identity_token = SecretStr(fixtures.jwt(staff_fixtures.ISSUER))
        for mapping in ({}, {USER + 'Other': SecretStr(self.token)},
                        {USER: SecretStr(fixtures.jwt(USER + 'Other'))},
                        {USER: SecretStr(fixtures.jwt(staff_fixtures.ISSUER))},
                        {USER: SecretStr(fixtures.jwt(fixtures.USER))}):
            self.cfg.staff_self_tokens = mapping
            with self.assertRaises(HTTPException) as exc:
                self.authenticate()
            self.assertEqual(exc.exception.status_code, 503)
        self.assertEqual(self.fixture.calls, [])

    def test_expired_inactive_and_mismatched_self_are_rejected(self):
        self.cfg.staff_self_tokens = {USER: SecretStr(fixtures.jwt(USER, int(time.time()) - 1))}
        with self.assertRaises(HTTPException) as exc:
            self.authenticate()
        self.assertEqual(exc.exception.status_code, 502)
        self.assertEqual(self.fixture.calls, [])
        self.cfg.staff_self_tokens = {USER: SecretStr(self.token)}
        for active, ident in ((False, USER), (True, USER + 'Other')):
            self.fixture.active, self.fixture.self_id = active, ident
            with self.assertRaises(HTTPException) as exc:
                self.authenticate()
            self.assertEqual(exc.exception.status_code, 502)

    def test_upstream_rejection_has_no_directory_or_delegated_fallback(self):
        seen = []
        def rejected(request):
            seen.append(request)
            return httpx.Response(401)
        with httpx.Client(base_url='https://api.devrev.ai', headers={'Authorization': 'Bearer directory-reader'},
                          transport=httpx.MockTransport(rejected)) as api:
            with self.assertRaises(HTTPException) as exc:
                create_staff_session(self.cfg, api, self.fixture.account)
        self.assertEqual(exc.exception.status_code, 502)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].headers['Authorization'], 'Bearer ' + self.token)
        self.cfg.staff_auth_mode = 'delegated'
        self.cfg.staff_identity_token = SecretStr(fixtures.jwt(staff_fixtures.ISSUER))
        seen.clear()
        with httpx.Client(base_url='https://api.devrev.ai', transport=httpx.MockTransport(rejected)) as api:
            with self.assertRaises(HTTPException) as exc:
                create_staff_session(self.cfg, api, self.fixture.account)
        self.assertEqual(exc.exception.status_code, 502)
        self.assertEqual([r.url.path for r in seen], ['/auth-tokens.create'])

    def test_login_cookie_with_own_verified_credential_and_rev_routes_denied(self):
        with self.fixture.route_client() as (client, _):
            self.assertEqual(self.fixture.login(client).status_code, 303)
            cookie = client.cookies.get('support_session')
            payload = json.loads(base64.b64decode(cookie.split('.')[0] + '==='))
            self.assertEqual(payload, {'account_id': self.fixture.account.id})
            self.assertEqual(client.get('/support/operator/?workspace=REV-One').status_code, 200)
            self.assertEqual(client.get('/support/customer/').status_code, 403)
            self.assertEqual(client.get('/support/conversations').status_code, 403)
            self.cfg.staff_self_tokens = {}
            self.assertEqual(client.get('/support/operator/').status_code, 503)

    def test_self_credentials_are_secret_and_mode_is_explicit(self):
        from sites.support.config import SupportSettings
        cfg = SupportSettings(_env_file=None, staff_self_tokens={USER: self.token})
        self.assertEqual(cfg.staff_auth_mode, 'delegated')
        self.assertNotIn(self.token, repr(cfg))
        self.assertNotIn(self.token, cfg.model_dump_json())
        with self.assertRaises(ValidationError):
            SupportSettings(_env_file=None, staff_self_tokens={fixtures.USER: self.token})
