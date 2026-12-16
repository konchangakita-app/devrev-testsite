import json
import os
import re
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

from sites.support.customers import CustomerTickets
import test_support_operators as operator_fixtures

TENANT, USER, WS, ACCOUNT = (operator_fixtures.TENANT, operator_fixtures.USER,
                             operator_fixtures.WS, operator_fixtures.ACCOUNT)
PART = f'don:core:{TENANT}:product/Support'
OWNER = f'don:identity:{TENANT}:devu/Support'
CREATOR = f'don:identity:{TENANT}:svcacc/SiteWriter'


class CustomerTicketTest(unittest.TestCase):
    def setUp(self):
        self.fixture = operator_fixtures.OperatorTicketTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.cfg, self.account, self.workspace = self.fixture.cfg, self.fixture.account, self.fixture.workspace
        self.cfg.customer_ticket_reads_enabled = True
        self.cfg.customer_creates_enabled = True
        self.cfg.customer_replies_enabled = True
        self.cfg.customer_write_workspaces = [WS]
        self.cfg.customer_reply_tickets = [f'don:core:{TENANT}:ticket/1', f'don:core:{TENANT}:ticket/100']
        self.cfg.customer_create_part = PART
        self.cfg.customer_create_owner = OWNER
        self.cfg.customer_create_token = SecretStr(operator_fixtures.jwt(CREATOR))
        self.cfg.page_groups = {'customer': [operator_fixtures.GROUP]}
        self.fixture.work['reported_by'] = [{'id': USER}]
        self.fixture.work['account'] = {'id': ACCOUNT}
        self.created = []
        self.create_corruption = {}
        self.lose_create = False
        self.race_create = False
        self.routing_failure = False
        self.api_calls = []
        self.client = self.api('directory-reader')
        self.writer = self.api(self.cfg.customer_create_token.get_secret_value())
        self.addCleanup(self.client.close)
        self.addCleanup(self.writer.close)

    def api(self, token):
        return httpx.Client(base_url='https://api.devrev.ai', headers={'Authorization': f'Bearer {token}'},
                            transport=httpx.MockTransport(self.transport))

    def work_for(self, ident):
        return next((w for w in [self.fixture.work, *self.created] if ident in {w['id'], w['display_id']}), None)

    def transport(self, request):
        self.api_calls.append(request)
        if request.url.path == '/works.list':
            return httpx.Response(200, json={'works': [self.fixture.work, *self.created]})
        if request.url.path in {'/works.get', '/internal/works.get'}:
            if request.url.path.startswith('/internal') and self.fixture.rev_denied:
                return httpx.Response(403)
            w = self.work_for(request.url.params['id'])
            if request.url.path.startswith('/internal') and self.fixture.visible_work is not None:
                w = self.fixture.visible_work
            return httpx.Response(200, json={'work': w}) if w else httpx.Response(404)
        if request.url.path == '/internal/works.update':
            if self.routing_failure:
                return httpx.Response(503)
            data = json.loads(request.content)
            w = self.work_for(data['id'])
            w['shared_with'] = [{'member': {'id': x['member']}, 'role': {'id': x['role']}}
                                for x in data['shared_with']['set']]
            return httpx.Response(200, json={'work': w})
        if request.url.path == '/works.create':
            self.assertEqual(request.headers['Authorization'], 'Bearer '+self.cfg.customer_create_token.get_secret_value())
            data = json.loads(request.content)
            self.assertEqual(data['reported_by'], [USER])
            self.assertEqual(data['account'], ACCOUNT)
            self.assertEqual(data['rev_org'], WS)
            self.assertEqual(data['owned_by'], [OWNER])
            number = 100 + len(self.created)
            work = {**data, 'id': f'don:core:{TENANT}:ticket/{number}', 'display_id': f'TKT-{number}',
                    'reported_by': [{'id': u} for u in data['reported_by']],
                    'owned_by': [{'id': u} for u in data['owned_by']], 'visibility': {'label': 'external'},
                    'account': {'id': ACCOUNT}, 'rev_org': {'id': WS}, 'applies_to_part': {'id': PART},
                    'created_by': {'id': CREATOR}, 'shared_with': [],
                    **self.create_corruption}
            self.created.append(work)
            if self.lose_create:
                raise httpx.ReadTimeout('Lost create response', request=request)
            return httpx.Response(409 if self.race_create else 201, json={'work': work})
        return self.fixture.transport(request)

    def service(self):
        return CustomerTickets(self.cfg, self.client, self.account, self.workspace)

    def test_customer_attributes_are_from_own_session_and_displayed_in_sidebar(self):
        self.fixture.work['admin_only'] = 'ADMIN_METADATA_ONLY'
        self.fixture.visible_work = {k: v for k, v in self.fixture.work.items() if k != 'admin_only'}
        self.fixture.visible_work['custom_fields'] = {'tnt__request': '設定確認'}
        fields = {field.key: field.value for field in self.service().attributes_for('TKT-1')}
        self.assertEqual(set(fields), set(self.fixture.visible_work))
        self.assertNotIn('ADMIN_METADATA_ONLY', str(fields))
        with self.route_client() as (client, _, _):
            response = client.get('/support/customer/?workspace=REV-One&ticket=TKT-1')
            self.assertEqual(response.status_code, 200)
            self.assertIn('class="ticket-detail-layout"', response.text)
            self.assertIn('ticket-attribute-sidebar', response.text)
            self.assertIn('data-ticket-attribute="custom_fields"', response.text)
            self.assertNotIn('ADMIN_METADATA_ONLY', response.text)
            self.fixture.rev_denied = True
            self.assertEqual(client.get('/support/customer/?workspace=REV-One&ticket=TKT-1').status_code, 404)

    def enable_routing(self):
        self.cfg.page_groups['operator'] = [operator_fixtures.GROUP]
        self.cfg.created_ticket_routing_enabled = True
        self.cfg.created_ticket_signing_key = SecretStr('test-routing-key-' * 3)
        self.cfg.created_ticket_operator_groups = {WS: [operator_fixtures.GROUP]}
        self.cfg.created_ticket_operator_role = f'don:identity:{TENANT}:role/Editor'
        self.cfg.customer_reply_tickets = []

    def test_created_ticket_routing_and_signed_followup(self):
        from sites.support.created_tickets import is_created_ticket
        self.enable_routing()
        service = self.service()
        self.assertEqual(service.create(self.writer, 'Question', 'Details', 'a'*32), 'TKT-100')
        w = self.created[0]
        self.assertTrue(is_created_ticket(self.cfg, w))
        self.assertEqual(w['shared_with'], [{'member': {'id': operator_fixtures.GROUP},
                                            'role': {'id': self.cfg.created_ticket_operator_role}}])
        service.authorized_work('TKT-100')
        self.assertTrue(service.can_reply_to(w['id']))
        service.reply('TKT-100', 'Follow up', 'b'*32)
        self.assertEqual(len(self.fixture.stored), 1)
        original = w['external_ref']
        w['external_ref'] = original[:-1] + ('0' if original[-1] != '0' else '1')
        self.assertFalse(is_created_ticket(self.cfg, w))
        with self.assertRaises(HTTPException) as denied:
            service.reply('TKT-100', 'Not allowed', 'c'*32)
        self.assertEqual(denied.exception.status_code, 403)

    def test_routing_retry_does_not_create_duplicate_ticket(self):
        self.enable_routing()
        service = self.service()
        self.routing_failure = True
        with self.assertRaises(HTTPException) as failed:
            service.create(self.writer, 'Question', 'Details', 'a'*32)
        self.assertEqual(failed.exception.status_code, 502)
        self.assertEqual(len(self.created), 1)
        self.routing_failure = False
        self.assertEqual(service.create(self.writer, 'Question', 'Details', 'a'*32), 'TKT-100')
        self.assertEqual(len(self.created), 1)
        self.assertEqual(len(self.created[0]['shared_with']), 1)

    def test_enabled_routing_missing_key_or_group_blocks_creation(self):
        self.enable_routing()
        for changes in ({'created_ticket_signing_key': SecretStr('')},
                        {'created_ticket_operator_groups': {}}, {'created_ticket_operator_role': ''},
                        {'page_groups': {'operator': []}}):
            cfg = self.cfg.model_copy(update=changes)
            service = CustomerTickets(cfg, self.client, self.account, self.workspace)
            self.assertFalse(service.can_create())
            with self.assertRaises(HTTPException):
                service.create(self.writer, 'Question', 'Details', 'a'*32)
        self.assertEqual(self.created, [])

    def test_create_binds_reporter_workspace_owner_and_replay(self):
        service = self.service()
        self.assertEqual(service.create(self.writer, 'Question', 'Details', 'a'*32), 'TKT-100')
        self.assertEqual(service.create(self.writer, 'Question', 'Details', 'a'*32), 'TKT-100')
        self.assertEqual(len(self.created), 1)
        self.assertEqual(service.authorized_work('TKT-100')['reported_by'], [{'id': USER}])
        with self.assertRaises(HTTPException) as conflict:
            service.create(self.writer, 'Changed', 'Details', 'a'*32)
        self.assertEqual(conflict.exception.status_code, 409)

    def test_create_lost_response_and_race_do_not_duplicate(self):
        service = self.service()
        self.lose_create = True
        with self.assertRaises(HTTPException) as uncertain:
            service.create(self.writer, 'Question', 'Details', 'a'*32)
        self.assertEqual(uncertain.exception.status_code, 502)
        self.lose_create = False
        self.assertEqual(service.create(self.writer, 'Question', 'Details', 'a'*32), 'TKT-100')
        self.race_create = True
        self.assertEqual(service.create(self.writer, 'Other', 'Details', 'b'*32), 'TKT-101')
        self.assertEqual(len(self.created), 2)

    def test_create_result_checks_account_workspace_reporter_owner_part_and_visibility(self):
        service = self.service()
        for corruption in ({'account': {'id': ACCOUNT+'Other'}}, {'rev_org': {'id': WS+'Other'}},
                           {'reported_by': [{'id': USER+'Other'}]}, {'owned_by': [{'id': OWNER+'Other'}]},
                           {'applies_to_part': {'id': PART+'Other'}}, {'visibility': {'label': 'internal'}},
                           {'title': 'Changed'}, {'body': 'Changed'}, {'external_ref': 'different'},
                           {'account': 'malformed'}, {'reported_by': ['malformed']}):
            self.created.clear()
            self.create_corruption = corruption
            with self.assertRaises(HTTPException) as uncertain:
                service.create(self.writer, 'Question', 'Details', 'a'*32)
            self.assertEqual(uncertain.exception.status_code, 502)

    def test_personal_dev_credential_cannot_enable_customer_creation(self):
        cfg = self.cfg.model_copy(update={'customer_create_token': SecretStr(operator_fixtures.jwt(OWNER))})
        service = CustomerTickets(cfg, self.client, self.account, self.workspace)
        self.assertFalse(service.can_create())
        with self.assertRaises(HTTPException) as denied:
            service.create(self.writer, 'Question', 'Details', 'a'*32)
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.created, [])

    def test_create_disabled_scope_and_foreign_writer_are_rejected(self):
        service = self.service()
        cases = ({'customer_creates_enabled': False}, {'customer_write_workspaces': []},
                 {'customer_create_part': ''}, {'customer_create_owner': ''},
                 {'customer_create_token': SecretStr('invalid')},
                 {'customer_create_token': SecretStr(operator_fixtures.jwt('don:identity:dvrv-jp-1:devo/Other:devu/Support'))})
        for updates in cases:
            cfg = self.cfg.model_copy(update=updates)
            with self.assertRaises(HTTPException) as denied:
                CustomerTickets(cfg, self.client, self.account, self.workspace).create(self.writer, 'Question', 'Details', 'a'*32)
            self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.created, [])

    def test_followup_requires_explicit_ticket_allowlist(self):
        self.cfg.customer_reply_tickets = []
        service = self.service()
        self.assertFalse(service.can_reply_to(self.fixture.work['id']))
        with self.assertRaises(HTTPException) as denied:
            service.reply('TKT-1', 'Not allowed', 'a'*32)
        self.assertEqual(denied.exception.status_code, 403)
        with self.route_client() as (client, _, _):
            response = client.get('/support/customer/?workspace=REV-One&ticket=TKT-1')
            self.assertEqual(response.status_code, 200)
            self.assertNotIn('action="/support/customer/tickets/TKT-1/replies"', response.text)
        self.assertEqual(self.fixture.stored, [])

    def test_followup_only_own_external_ticket_and_rev_author(self):
        service = self.service()
        service.reply('TKT-1', 'Follow up', 'a'*32)
        service.reply('TKT-1', 'Follow up', 'a'*32)
        self.assertEqual(len(self.fixture.stored), 1)
        self.assertEqual(self.fixture.stored[0]['created_by']['id'], USER)
        self.fixture.work['reported_by'] = [{'id': USER+'Other'}]
        with self.assertRaises(HTTPException) as denied:
            service.reply('TKT-1', 'Not allowed', 'b'*32)
        self.assertEqual(denied.exception.status_code, 404)
        self.assertEqual(len(self.fixture.stored), 1)

    def test_followup_workspace_visibility_and_rev_api_denial(self):
        service = self.service()
        for key, value in (('rev_org', {'id': WS+'Other'}), ('visibility', {'label': 'internal'})):
            original = self.fixture.work[key]
            self.fixture.work[key] = value
            with self.assertRaises(HTTPException) as denied:
                service.reply('TKT-1', 'Not allowed', 'a'*32)
            self.assertEqual(denied.exception.status_code, 404)
            self.fixture.work[key] = original
        self.fixture.rev_denied = True
        with self.assertRaises(HTTPException) as denied:
            service.reply('TKT-1', 'Not allowed', 'a'*32)
        self.assertEqual(denied.exception.status_code, 404)
        self.assertEqual(self.fixture.stored, [])

    @contextmanager
    def route_client(self):
        from sites.support import main
        self.cfg.preview_accounts = [self.account]
        self.cfg.page_shells_enabled = self.cfg.page_workspaces_enabled = True
        self.cfg.portal_directory_token = SecretStr('directory-reader')
        old = main.app.dependency_overrides.copy()
        main.app.dependency_overrides[main.account_for] = lambda: self.account
        try:
            with patch.dict(os.environ, {'VERCEL_ENV': 'production'}), \
                 patch('sites.support.main.settings', return_value=self.cfg), \
                 patch('sites.support.main.resolved_secret_key', return_value='test-session-secret'), \
                 patch('sites.support.main.load_group_pages', return_value=('customer',)) as groups, \
                 patch('sites.support.main.load_portal_workspaces', return_value=[self.workspace]) as directory, \
                 patch('sites.support.main.ticket_client', side_effect=self.api), \
                 TestClient(main.preview_app, base_url='https://testserver') as client:
                yield client, groups, directory
        finally:
            main.app.dependency_overrides.clear()
            main.app.dependency_overrides.update(old)

    def form(self, page, action):
        form = re.search(r'<form[^>]+action="'+re.escape(action)+r'".*?</form>', page.text, re.S)[0]
        return {name: re.search(r'name="'+name+r'" value="([^"]+)"', form)[1]
                for name in ('csrf', 'workspace', 'submission')}

    def test_customer_routes_create_and_followup_with_bound_forms(self):
        with self.route_client() as (client, _, _):
            page = client.get('/support/customer/')
            self.assertEqual(page.status_code, 200)
            create_url = '/support/customer/tickets/new'
            data = {**self.form(page, create_url), 'title': 'Question', 'body': 'Details', 'reported_by': 'untrusted'}
            for _ in range(2):
                response = client.post(create_url, data=data, follow_redirects=False)
                self.assertEqual(response.status_code, 303)
                self.assertIn('ticket=TKT-100', response.headers['location'])
            self.assertEqual(len(self.created), 1)
            detail = client.get(response.headers['location'])
            reply_url = '/support/customer/tickets/TKT-100/replies'
            followup = {**self.form(detail, reply_url), 'message': 'Follow up'}
            for _ in range(2):
                self.assertEqual(client.post(reply_url, data=followup, follow_redirects=False).status_code, 303)
            self.assertEqual(len(self.fixture.stored), 1)
            self.assertEqual(client.post(reply_url, data={**followup, 'message': 'Changed'}).status_code, 409)

    def test_customer_routes_reject_csrf_form_tampering_revocation_and_scope_removal(self):
        with self.route_client() as (client, groups, directory):
            page = client.get('/support/customer/?ticket=TKT-1')
            url = '/support/customer/tickets/TKT-1/replies'
            data = {**self.form(page, url), 'message': 'Follow up'}
            for changed in ({'csrf': 'bad'}, {'workspace': 'REV-Other'}, {'submission': 'a'*32}):
                self.assertEqual(client.post(url, data={**data, **changed}).status_code, 403)
            self.assertEqual(client.post(url.replace('TKT-1', 'TKT-2'), data=data).status_code, 403)
            groups.return_value = ()
            self.assertEqual(client.post(url, data=data).status_code, 403)
            groups.return_value = ('customer',)
            directory.return_value = []
            self.assertEqual(client.post(url, data=data).status_code, 404)
            directory.return_value = [self.workspace]
            self.cfg.customer_write_workspaces = []
            self.assertEqual(client.post(url, data=data).status_code, 403)
            self.assertEqual(self.fixture.stored, [])

    def test_customer_routes_default_flags_disable_forms_and_posts(self):
        self.cfg.customer_creates_enabled = self.cfg.customer_replies_enabled = False
        with self.route_client() as (client, _, _):
            page = client.get('/support/customer/?ticket=TKT-1')
            self.assertNotIn('action="/support/customer/tickets/new"', page.text)
            csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
            data = {'csrf': csrf, 'workspace': 'REV-One', 'submission': 'a'*32, 'title': 'Q', 'body': 'B', 'message': 'B'}
            self.assertEqual(client.post('/support/customer/tickets/new', data=data).status_code, 404)
            self.assertEqual(client.post('/support/customer/tickets/TKT-1/replies', data=data).status_code, 404)
            self.assertEqual(self.created, [])
            self.assertEqual(self.fixture.stored, [])

    def test_invalid_creation_and_followup_fields_do_not_write(self):
        service = self.service()
        for title, body, submission in ((' ', 'Body', 'a'*32), ('Title', ' ', 'a'*32),
                                         ('x'*161, 'Body', 'a'*32), ('Title', 'x'*4001, 'a'*32),
                                         ('Title', 'Body', 'bad')):
            with self.assertRaises(HTTPException) as denied:
                service.create(self.writer, title, body, submission)
            self.assertEqual(denied.exception.status_code, 422)
        for message, submission in ((' ', 'a'*32), ('x'*4001, 'a'*32), ('Body', 'bad')):
            with self.assertRaises(HTTPException) as denied:
                service.reply('TKT-1', message, submission)
            self.assertEqual(denied.exception.status_code, 422)
        self.assertEqual(self.created, [])
        self.assertEqual(self.fixture.stored, [])
