import json
import os
import re
import time
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from werkzeug.security import generate_password_hash

from sites.support.config import PreviewAccount, SupportSettings
from sites.support.portal import PortalWorkspace
from sites.support.staff import StaffTickets, create_staff_session
import test_support_operators as fixtures

TENANT = fixtures.TENANT
USER = f'don:identity:{TENANT}:devu/Staff'
WS = f'don:identity:{TENANT}:revo/One'
GROUP = f'don:identity:{TENANT}:group/SupportStaff'
ISSUER = f'don:identity:{TENANT}:svcacc/SupportAuth'


class StaffTicketTest(unittest.TestCase):
    def setUp(self):
        self.account = PreviewAccount(id='3'*32, username='staff-test', role='dev', devrev_user_id=USER,
                                      password_hash=generate_password_hash('support-demo-2026', method='pbkdf2:sha256'))
        self.cfg = SupportSettings(_env_file=None, mode='conversation-production', preview_accounts=[self.account],
            page_shells_enabled=True, page_groups={'operator': [GROUP]}, page_workspaces_enabled=True,
            staff_enabled=True, staff_ticket_reads_enabled=True, staff_replies_enabled=True,
            staff_identity_token=fixtures.jwt(ISSUER), staff_workspace_access={USER: [WS]},
            operator_reply_tickets=[f'don:core:{TENANT}:ticket/1'], portal_directory_token='directory-reader')
        self.workspace = PortalWorkspace('REV-One', WS, 'Staff Workspace', 'Company One')
        self.work = {'id': f'don:core:{TENANT}:ticket/1', 'display_id': 'TKT-1', 'type': 'ticket',
            'title': 'Staff question', 'body': 'Customer body', 'rev_org': {'id': WS},
            'visibility': {'label': 'external'}, 'owned_by': [{'id': USER}], 'reported_by': [{'id': fixtures.USER}]}
        self.membership = True
        self.denied = False
        self.subject = USER
        self.self_id = USER
        self.active = True
        self.base_expiration = int(time.time()) + 300
        self.expiration = None
        self.author_override = None
        self.stored = []
        self.calls = []
        self.client = self.api('directory-reader')
        self.addCleanup(self.client.close)

    def api(self, token):
        return httpx.Client(base_url='https://api.devrev.ai', headers={'Authorization': f'Bearer {token}'},
                            transport=httpx.MockTransport(self.transport))

    def session_token(self):
        return fixtures.jwt(self.subject, self.base_expiration if self.expiration is None else self.expiration)

    def transport(self, request):
        self.calls.append(request)
        if request.url.path == '/auth-tokens.create':
            self.assertEqual(request.headers['Authorization'], 'Bearer '+self.cfg.staff_identity_token.get_secret_value())
            self.assertEqual(json.loads(request.content), {'act_as': USER, 'expires_in_mins': 5,
                'requested_token_type': 'urn:devrev:params:oauth:token-type:session:dev'})
            return httpx.Response(201, json={'access_token': self.session_token()})
        self.assertEqual(request.headers['Authorization'], 'Bearer '+self.session_token())
        if request.url.path == '/dev-users.self':
            return httpx.Response(200, json={'dev_user': {'id': self.self_id, 'state': 'active' if self.active else 'suspended'}})
        if request.url.path == '/groups.members.list':
            return httpx.Response(200, json={'members': [{'member': {'id': USER}}] if self.membership else []})
        if request.url.path == '/works.list':
            self.assertEqual(request.method, 'GET')
            return httpx.Response(200, json={'works': [self.work]})
        if request.url.path == '/works.get':
            return httpx.Response(403) if self.denied else httpx.Response(200, json={'work': self.work})
        if request.url.path == '/timeline-entries.list':
            return httpx.Response(200, json={'timeline_entries': self.stored+[
                {'type': 'timeline_comment', 'object': self.work['id'], 'visibility': 'internal', 'body': 'Secret note'},
                {'type': 'timeline_comment', 'object': 'other', 'visibility': 'external', 'body': 'Other ticket'},
            ]})
        if request.url.path == '/timeline-entries.create':
            payload = json.loads(request.content)
            self.assertEqual(payload['visibility'], 'external')
            self.stored.append({**payload, 'created_by': self.author_override or {'id': USER, 'type': 'dev_user'}})
            return httpx.Response(201, json={'timeline_entry': self.stored[-1]})
        raise AssertionError(request.url.path)

    def reader(self):
        return StaffTickets(self.cfg, self.client, self.account, self.workspace)

    def test_short_session_self_identity_and_owned_ticket(self):
        with patch.object(SupportSettings, 'restaurant_aat', property(lambda _: (_ for _ in ()).throw(AssertionError('No Rev AAT')))):
            reader = self.reader()
            self.assertEqual([w.id for w in reader.listing()], ['TKT-1'])
            self.assertEqual(reader.detail('TKT-1')[1], [])
            reader.reply_to_shared('TKT-1', 'Staff answer', 'a'*32)
            reader.reply_to_shared('TKT-1', 'Staff answer', 'a'*32)
            self.assertEqual(len(self.stored), 1)
            self.assertEqual(self.stored[0]['created_by']['id'], USER)

    def test_group_assignment_requires_actual_staff_membership(self):
        self.work['owned_by'] = []
        self.work['group'] = {'id': GROUP}
        self.assertEqual(len(self.reader().listing()), 1)
        self.membership = False
        with self.assertRaises(HTTPException) as denied:
            self.reader()
        self.assertEqual(denied.exception.status_code, 403)

    def test_other_owner_workspace_tenant_and_internal_ticket_are_rejected(self):
        reader = self.reader()
        for key, value in (('owned_by', [{'id': USER+'Other'}]), ('rev_org', {'id': WS+'Other'}),
                           ('id', 'don:core:dvrv-jp-1:devo/Other:ticket/1'), ('visibility', {'label': 'internal'})):
            original = self.work[key];self.work[key] = value
            self.assertEqual(reader.listing(), [])
            with self.assertRaises(HTTPException) as denied:
                reader.reply_to_shared('TKT-1', 'Not allowed', 'a'*32)
            self.assertEqual(denied.exception.status_code, 404)
            self.work[key] = original
        self.assertEqual(self.stored, [])

    def test_identity_expiry_and_self_mismatch_fail_before_data(self):
        for subject, expiration, self_id, active in ((USER+'Other', None, USER, True),
                (USER, int(time.time())-1, USER, True), (USER, int(time.time())+3600, USER, True),
                (USER, None, USER+'Other', True), (USER, None, USER, False)):
            self.subject, self.expiration, self.self_id, self.active = subject, expiration, self_id, active
            with self.assertRaises(HTTPException) as denied:
                self.reader()
            self.assertEqual(denied.exception.status_code, 502)
        self.assertFalse(any(r.url.path.startswith('/works.') for r in self.calls))

    def test_personal_issuer_disabled_scope_and_upstream_denial(self):
        self.cfg.staff_identity_token = SecretStr(fixtures.jwt(USER))
        with self.assertRaises(HTTPException) as denied:
            self.reader()
        self.assertEqual(denied.exception.status_code, 503)
        self.assertEqual(self.calls, [])
        self.cfg.staff_identity_token = SecretStr(fixtures.jwt(ISSUER))
        self.cfg.staff_workspace_access = {}
        with self.assertRaises(HTTPException) as denied:
            self.reader()
        self.assertEqual(denied.exception.status_code, 403)
        self.cfg.staff_workspace_access = {USER: [WS]}
        self.denied = True
        with self.assertRaises(HTTPException) as denied:
            self.reader().detail('TKT-1')
        self.assertEqual(denied.exception.status_code, 404)
        self.assertEqual(self.stored, [])

    @contextmanager
    def route_client(self):
        from sites.support import main
        with patch.dict(os.environ, {'VERCEL_ENV': 'production'}), \
             patch('sites.support.main.settings', return_value=self.cfg), \
             patch('sites.support.main.resolved_secret_key', return_value='staff-test-session'), \
             patch('sites.support.main.restaurant_member', side_effect=AssertionError('Not a Rev member')), \
             patch('sites.support.main.load_group_pages', return_value=('operator',)), \
             patch('sites.support.main.load_staff_workspaces', return_value=[self.workspace]) as directory, \
             patch('sites.support.main.ticket_client', side_effect=self.api), \
             TestClient(main.preview_app, base_url='https://testserver') as client:
            yield client, directory

    def login(self, client):
        page = client.get('/support/')
        csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        return client.post('/support/login', data={'csrf': csrf, 'username': self.account.username,
                           'password': 'support-demo-2026'}, follow_redirects=False)

    def test_real_login_flow_and_reply_with_no_rev_database(self):
        with self.route_client() as (client, directory):
            self.assertEqual(self.login(client).status_code, 303)
            self.assertEqual(client.get('/support/', follow_redirects=False).headers['location'], '/support/operator/')
            page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            self.assertEqual(page.status_code, 200)
            self.assertIn('Staff question', page.text)
            self.assertNotIn('href="/support/conversations"', page.text)
            self.assertNotIn('href="/support/tickets"', page.text)
            self.assertNotIn('Secret note', page.text)
            data = {name: re.search(r'name="'+name+r'" value="([^"]+)"', page.text)[1]
                    for name in ('csrf', 'workspace', 'submission')}
            data['message'] = 'Staff route answer'
            url = '/support/operator/tickets/TKT-1/replies'
            self.assertEqual(client.post(url, data={**data, 'csrf': 'bad'}).status_code, 403)
            self.assertEqual(client.post(url, data=data, follow_redirects=False).status_code, 303)
            self.assertEqual(len(self.stored), 1)
            for path in ('/support/tickets', '/support/tickets/TKT-1', '/support/conversations', '/support/customer/'):
                self.assertEqual(client.get(path).status_code, 403)
            directory.return_value = []
            self.assertEqual(client.post(url, data=data).status_code, 404)

    def test_wrong_identity_prevents_login_cookie(self):
        self.self_id = USER+'Other'
        with self.route_client() as (client, _):
            self.assertEqual(self.login(client).status_code, 502)
            self.assertEqual(client.get('/support/operator/', follow_redirects=False).status_code, 303)

    def test_staff_requires_password_hash_and_explicit_flag(self):
        with self.assertRaises(ValidationError):
            SupportSettings(_env_file=None, mode='conversation-production', preview_accounts=[self.account.model_copy(update={'password_hash': None})])
        with patch.dict(os.environ, {'VERCEL_ENV': 'production'}):
            self.assertTrue(self.cfg.enabled)
            self.cfg.staff_enabled = False
            self.assertFalse(self.cfg.enabled)

    def test_wrong_author_and_disabled_staff_reply_are_rejected(self):
        self.author_override = {'id': USER+'Other', 'type': 'dev_user'}
        with self.assertRaises(HTTPException) as uncertain:
            self.reader().reply_to_shared('TKT-1', 'Body', 'a'*32)
        self.assertEqual(uncertain.exception.status_code, 502)
        self.stored.clear()
        self.cfg.staff_replies_enabled = False
        with self.assertRaises(HTTPException) as denied:
            self.reader().reply_to_shared('TKT-1', 'Body', 'b'*32)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.stored, [])

    def test_disabling_staff_returns_503_before_csrf_session_access(self):
        with self.route_client() as (client, _):
            self.assertEqual(self.login(client).status_code, 303)
            page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            data = {name: re.search(r'name="'+name+r'" value="([^"]+)"', page.text)[1]
                    for name in ('csrf', 'workspace', 'submission')}
            data['message'] = 'Must be rejected'
            self.cfg.staff_enabled = False
            self.assertEqual(client.post('/support/operator/tickets/TKT-1/replies', data=data).status_code, 503)
            self.assertEqual(self.stored, [])

    def test_staff_directory_only_resolves_explicit_same_tenant_ids(self):
        from sites.support.portal import load_staff_workspaces
        seen = []
        def lookup(request):
            seen.append(request)
            self.assertEqual(request.url.path, '/rev-orgs.get')
            self.assertEqual(request.url.params['id'], WS)
            return httpx.Response(200, json={'rev_org': {'id': WS, 'display_id': 'REV-One', 'display_name': 'One',
                'account': {'id': f'don:identity:{TENANT}:account/One', 'display_name': 'Company One'}}})
        http_client = httpx.Client
        with patch('sites.support.portal.httpx.Client', side_effect=lambda **kwargs: http_client(
                  transport=httpx.MockTransport(lookup), **kwargs)):
            choices = load_staff_workspaces(USER, [WS, WS, 'don:identity:dvrv-jp-1:devo/Other:revo/Other'], 'reader')
            self.assertEqual(len(choices), 1)
            self.assertEqual(len(seen), 1)
