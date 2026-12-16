from contextlib import contextmanager
import re
import base64
import json
import time
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
import os

from sites.support.config import PreviewAccount, SupportSettings
from sites.support.operators import OperatorTickets
from sites.support.portal import PortalWorkspace

TENANT = 'dvrv-jp-1:devo/6M2YuzjOnn'
USER = f'don:identity:{TENANT}:revu/Operator'
WS = f'don:identity:{TENANT}:revo/One'
GROUP = f'don:identity:{TENANT}:group/Operators'
ACCOUNT = f'don:identity:{TENANT}:account/One'


def jwt(sub, expiration=None):
    claims = {'sub': sub, 'exp': int(time.time()) + 300 if expiration is None else expiration}
    return 'e30.' + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=') + '.signature'


class OperatorTicketTest(unittest.TestCase):
    def setUp(self):
        self.account = PreviewAccount(id='1'*32, username='operator', role='rev', devrev_user_id=USER,
                                      rev_user_ref='existing-operator', conversation_id=f'don:core:{TENANT}:conversation/1')
        self.workspace = PortalWorkspace('REV-One', WS, 'One', 'Company One')
        self.cfg = SupportSettings(_env_file=None, mode='conversation-production',
                                   production_rev_aat=jwt(f'don:identity:{TENANT}:svcacc/Service'),
                                   page_groups={'operator': [GROUP]}, operator_workspace_access={USER: [WS]})
        self.work = {'id': f'don:core:{TENANT}:ticket/1', 'display_id': 'TKT-1', 'type': 'ticket',
                     'title': 'Shared question', 'body': 'Customer body', 'visibility': {'label': 'external'},
                     'rev_org': {'id': WS}, 'reported_by': [{'id': f'don:identity:{TENANT}:revu/Customer'}],
                     'shared_with': [{'member': {'id': USER}}]}
        self.session_subject = USER
        self.expiration = None
        self.group_workspace = WS
        self.membership = True
        self.rev_denied = False
        self.visible_work = None
        self.account_ref = 'existing-company'
        self.stored = []
        self.lose_response = False
        self.write_corruption = {}
        self.race_conflict = False
        self.calls = []
        self.client = httpx.Client(base_url='https://api.devrev.ai', transport=httpx.MockTransport(self.transport))
        self.addCleanup(self.client.close)

    def transport(self, request):
        self.calls.append(request)
        path = request.url.path
        rev = request.headers.get('Authorization', '').startswith('Bearer e30.')
        if path == '/groups.members.list':
            return httpx.Response(200, json={'members': [{'member': {'id': USER}, 'member_rev_org': {'id': self.group_workspace}}] if self.membership else []})
        if path == '/rev-orgs.get':
            return httpx.Response(200, json={'rev_org': {'id': WS, 'external_ref': 'existing-workspace', 'account': {'id': ACCOUNT}}})
        if path == '/accounts.get':
            return httpx.Response(200, json={'account': {'id': ACCOUNT, 'external_refs': [self.account_ref]}})
        if path == '/auth-tokens.create':
            payload = json.loads(request.content)
            self.assertEqual(payload['rev_info'], {'user_ref': 'existing-operator', 'account_ref': 'existing-company', 'workspace_ref': 'existing-workspace'})
            self.assertEqual(payload['expires_in_mins'], 5)
            return httpx.Response(201, json={'access_token': jwt(self.session_subject, self.expiration)})
        if path == '/internal/works.list':
            self.assertTrue(rev)
            self.assertEqual(json.loads(request.content)['type'], ['ticket'])
            self.assertNotIn('ticket.rev_org', json.loads(request.content))
            return httpx.Response(200, json={'works': [self.visible_work if self.visible_work is not None else self.work]})
        if path == '/internal/works.get':
            if rev and self.rev_denied:
                return httpx.Response(403)
            return httpx.Response(200, json={'work': self.visible_work if rev and self.visible_work is not None else self.work})
        if path == '/timeline-entries.list':
            self.assertFalse(rev)
            return httpx.Response(200, json={'timeline_entries': self.stored})
        if path == '/timeline-entries.create':
            self.assertTrue(rev)
            payload = json.loads(request.content)
            self.assertEqual(payload['visibility'], 'external')
            self.assertEqual(payload['body_type'], 'text')
            if any(e['external_ref'] == payload['external_ref'] for e in self.stored):
                return httpx.Response(409)
            entry = {**payload, 'created_by': {'id': USER, 'type': 'rev_user'}, **self.write_corruption}
            self.stored.append(entry)
            if self.lose_response:
                raise httpx.ReadTimeout('Lost response', request=request)
            return httpx.Response(409 if self.race_conflict else 201, json={'timeline_entry': entry})
        if path == '/internal/timeline-entries.list':
            self.assertTrue(rev)
            return httpx.Response(200, json={'timeline_entries': self.stored + [
                {'object': self.work['id'], 'type': 'timeline_comment', 'visibility': 'external', 'body': 'Public answer'},
                {'object': self.work['id'], 'type': 'timeline_comment', 'visibility': 'internal', 'body': 'Secret note'},
                {'object': 'different', 'type': 'timeline_comment', 'visibility': 'external', 'body': 'Other ticket'},
            ]})
        raise AssertionError(path)

    def reader(self):
        return OperatorTickets(self.cfg, self.client, self.account, self.workspace)

    def test_direct_share_with_separate_reporter_and_public_comments(self):
        reader = self.reader()
        self.assertEqual([w.id for w in reader.listing()], ['TKT-1'])
        ticket, replies = reader.detail('TKT-1')
        self.assertEqual(ticket.description, 'Customer body')
        self.assertEqual([r.body for r in replies], ['Public answer'])
        self.assertFalse(ticket.reply_allowed)
        writes = [r.url.path for r in self.calls if r.method == 'POST']
        self.assertTrue(all(p in {'/auth-tokens.create', '/internal/works.list', '/internal/timeline-entries.list'} for p in writes))

    def test_attributes_use_only_the_authorized_rev_response(self):
        self.work['admin_only'] = 'ADMIN_METADATA_MUST_NOT_BE_DISPLAYED'
        self.visible_work = {key: value for key, value in self.work.items() if key != 'admin_only'}
        self.visible_work['custom_fields'] = {'tnt__request_type': '設定確認', 'nested': [0, False]}
        self.visible_work['future_attribute'] = None
        reader = self.reader()
        ticket, _ = reader.detail('TKT-1')
        fields = {field.key: field.value for field in ticket.attributes}
        self.assertEqual(set(fields), set(self.visible_work))
        self.assertNotIn('ADMIN_METADATA_MUST_NOT_BE_DISPLAYED', str(ticket.attributes))
        self.assertEqual(json.loads(fields['custom_fields']), self.visible_work['custom_fields'])
        self.assertEqual(fields['future_attribute'], 'null')
        self.assertEqual(reader.listing()[0].attributes, ())

    def test_signed_site_created_ticket_can_be_answered_without_static_allowlist(self):
        from pydantic import SecretStr
        from sites.support.created_tickets import signed_reference
        self.cfg.operator_replies_enabled = self.cfg.operator_ticket_reads_enabled = True
        self.cfg.created_ticket_routing_enabled = True
        self.cfg.created_ticket_signing_key = SecretStr('test-routing-key-' * 3)
        self.cfg.created_ticket_operator_groups = {WS: [GROUP]}
        self.cfg.created_ticket_operator_role = f'don:identity:{TENANT}:role/Editor'
        self.cfg.customer_create_owner = f'don:identity:{TENANT}:devu/Creator'
        self.cfg.customer_create_part = f'don:core:{TENANT}:product/Support'
        self.cfg.customer_create_token = SecretStr(jwt(self.cfg.customer_create_owner))
        self.work.update(account={'id': ACCOUNT}, owned_by=[{'id': self.cfg.customer_create_owner}],
                         applies_to_part={'id': self.cfg.customer_create_part},
                         created_by={'id': self.cfg.customer_create_owner},
                         shared_with=[{'member': {'id': GROUP}, 'role': {'id': self.cfg.created_ticket_operator_role}}])
        self.work['external_ref'] = signed_reference(self.cfg, ACCOUNT, self.work['reported_by'][0]['id'], WS, 'a'*32)
        reader = self.reader()
        self.assertTrue(reader.detail('TKT-1')[0].reply_allowed)
        reader.reply_to_shared('TKT-1', 'Answer', 'b'*32)
        self.assertEqual(len(self.stored), 1)
        for replacement in ('kon-support-customer/forged', self.work['external_ref'][:-1] + 'x'):
            self.work['external_ref'] = replacement
            self.assertFalse(reader.detail('TKT-1')[0].reply_allowed)
            with self.assertRaises(HTTPException) as denied:
                reader.reply_to_shared('TKT-1', 'Not allowed', 'c'*32)
            self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(len(self.stored), 1)

    def test_group_share_requires_workspace_specific_membership(self):
        self.work['shared_with'] = [{'member': {'id': GROUP}}]
        self.assertEqual(len(self.reader().listing()), 1)
        for membership, workspace in ((False, WS), (True, WS + 'Other')):
            self.membership, self.group_workspace = membership, workspace
            reader = self.reader()
            self.assertEqual(reader.listing(), [])
            with self.assertRaises(HTTPException) as denied:
                reader.detail('TKT-1')
            self.assertEqual(denied.exception.status_code, 404)

    def test_revoked_share_denied_even_when_rev_api_still_allows(self):
        reader = self.reader()
        self.work['shared_with'] = []
        self.assertEqual(reader.listing(), [])
        self.calls.clear()
        with self.assertRaises(HTTPException) as denied:
            reader.detail('TKT-1')
        self.assertEqual(denied.exception.status_code, 404)
        self.assertEqual(len(self.calls), 1)

    def test_rev_session_denial_is_not_retried_with_admin(self):
        self.rev_denied = True
        reader = self.reader()
        self.assertEqual(reader.listing(), [])
        with self.assertRaises(HTTPException) as denied:
            reader.detail('TKT-1')
        self.assertEqual(denied.exception.status_code, 404)
        self.assertFalse(any(r.url.path.endswith('timeline-entries.list') for r in self.calls))

    def test_workspace_tenant_and_visibility_boundaries(self):
        reader = self.reader()
        for key, value in (
            ('rev_org', {'id': WS+'Other'}), ('visibility', {'label': 'internal'}), ('visibility', {}),
            ('id', 'don:core:dvrv-jp-1:devo/Other:ticket/1'), ('type', 'issue'),
        ):
            original = self.work[key]
            self.work[key] = value
            self.assertEqual(reader.listing(), [])
            with self.assertRaises(HTTPException) as denied:
                reader.detail('TKT-1')
            self.assertEqual(denied.exception.status_code, 404)
            self.work[key] = original

    def test_wrong_identity_workspace_and_expiry_sessions_are_rejected(self):
        for subject, expiration in ((USER+'Other', None), (f'{WS}Other:revu/Operator', None),
                                    (USER, int(time.time())-1), (USER, int(time.time())+3600)):
            self.session_subject, self.expiration = subject, expiration
            with self.assertRaises(HTTPException) as denied:
                self.reader()
            self.assertEqual(denied.exception.status_code, 502)
        self.session_subject, self.expiration = f'{WS}:revu/Operator', None
        self.assertEqual(len(self.reader().listing()), 1)

    def test_unassigned_workspace_has_no_api_calls(self):
        self.cfg.operator_workspace_access = {}
        with self.assertRaises(HTTPException) as denied:
            self.reader()
        self.assertEqual(denied.exception.status_code, 403)
        self.assertEqual(self.calls, [])

    def test_missing_references_do_not_provision_workspace(self):
        self.account_ref = ''
        with self.assertRaises(HTTPException) as denied:
            self.reader()
        self.assertEqual(denied.exception.status_code, 502)
        self.assertFalse(any(r.url.path == '/auth-tokens.create' for r in self.calls))

    def test_group_api_failure_blocks_direct_share_too(self):
        with patch.object(OperatorTickets, 'pages', side_effect=HTTPException(502)):
            with self.assertRaises(HTTPException) as denied:
                self.reader()
            self.assertEqual(denied.exception.status_code, 502)

    def test_operator_route_enforces_page_assignment_and_current_share(self):
        from sites.support import main
        self.cfg.preview_accounts = [self.account]
        self.cfg.page_shells_enabled = True
        self.cfg.page_workspaces_enabled = True
        self.cfg.operator_ticket_reads_enabled = True
        self.cfg.portal_directory_token = type(self.cfg.portal_directory_token)('directory-reader')
        old = main.app.dependency_overrides.copy()
        main.app.dependency_overrides[main.account_for] = lambda: self.account
        self.addCleanup(lambda: (main.app.dependency_overrides.clear(), main.app.dependency_overrides.update(old)))
        with patch.dict(os.environ, {'VERCEL_ENV': 'production'}), \
             patch('sites.support.main.settings', return_value=self.cfg), \
             patch('sites.support.main.resolved_secret_key', return_value='test-session-secret'), \
             patch('sites.support.main.load_group_pages', return_value=('operator',)) as groups, \
             patch('sites.support.main.load_portal_workspaces', return_value=[self.workspace]), \
             patch('sites.support.main.ticket_client', side_effect=lambda _: httpx.Client(
                 base_url='https://api.devrev.ai', transport=httpx.MockTransport(self.transport),
             )) as api, TestClient(main.preview_app, base_url='https://testserver') as client:
            response = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            self.assertEqual(response.status_code, 200)
            self.assertIn('Shared question', response.text)
            self.assertIn('Public answer', response.text)
            self.assertIn('チケット属性', response.text)
            self.assertIn('data-ticket-attribute="reported_by"', response.text)
            self.assertIn('data-ticket-attribute="rev_org"', response.text)
            self.assertNotIn('Secret note', response.text)
            self.assertNotIn('Other ticket', response.text)
            self.assertNotIn('directory-reader', response.text)
            self.assertEqual(client.post('/support/operator/', data={'message':'not enabled'}).status_code, 405)
            api.reset_mock()
            self.assertEqual(client.get('/support/operator/?workspace=REV-Other').status_code, 404)
            api.assert_not_called()
            self.cfg.operator_workspace_access = {}
            self.assertEqual(client.get('/support/operator/?workspace=REV-One').status_code, 404)
            api.assert_not_called()
            self.cfg.operator_workspace_access = {USER:[WS]}
            groups.return_value = ()
            self.assertEqual(client.get('/support/operator/?workspace=REV-One').status_code, 403)
            api.assert_not_called()
            groups.return_value = ('operator',)
            self.work['shared_with'] = []
            self.assertEqual(client.get('/support/operator/?workspace=REV-One&ticket=TKT-1').status_code, 404)
            self.cfg.operator_ticket_reads_enabled = False
            api.reset_mock()
            response = client.get('/support/operator/')
            self.assertEqual(response.status_code, 200)
            self.assertNotIn('Shared question', response.text)
            api.assert_not_called()

    def test_rev_response_identity_and_workspace_are_checked_again(self):
        reader = self.reader()
        for changed in ({'id': f'don:core:{TENANT}:ticket/2'}, {'rev_org': {'id': WS+'Other'}},
                        {'visibility': {'label': 'internal'}}):
            self.visible_work = {**self.work, **changed}
            self.assertEqual(reader.listing(), [])
            with self.assertRaises(HTTPException) as denied:
                reader.detail('TKT-1')
            self.assertEqual(denied.exception.status_code, 404)

    def test_invalid_ticket_id_is_rejected_before_read(self):
        reader = self.reader()
        self.calls.clear()
        with self.assertRaises(HTTPException) as denied:
            reader.detail('../TKT-1')
        self.assertEqual(denied.exception.status_code, 404)
        self.assertEqual(self.calls, [])

    def test_rev_projection_may_omit_visibility_but_metadata_must_declare_it(self):
        self.visible_work = {key: value for key, value in self.work.items() if key not in {'visibility', 'shared_with'}}
        reader = self.reader()
        self.assertEqual(len(reader.listing()), 1)
        self.assertEqual(reader.detail('TKT-1')[0].id, 'TKT-1')
        del self.work['visibility']
        with self.assertRaises(HTTPException) as denied:
            reader.detail('TKT-1')
        self.assertEqual(denied.exception.status_code, 404)

    def enable_replies(self):
        self.cfg.operator_ticket_reads_enabled = True
        self.cfg.operator_replies_enabled = True
        self.cfg.operator_reply_tickets = [self.work['id']]

    def test_reply_uses_rev_author_and_is_idempotent(self):
        self.enable_replies()
        reader = self.reader()
        reader.reply_to_shared('TKT-1', 'Public reply', 'a'*32)
        reader.reply_to_shared('TKT-1', 'Public reply', 'a'*32)
        self.assertEqual(len(self.stored), 1)
        self.assertEqual(self.stored[0]['created_by']['id'], USER)
        self.assertEqual(reader.detail('TKT-1')[1][0].body, 'Public reply')
        self.assertEqual(reader.detail('TKT-1')[1][0].author, '自分')
        with self.assertRaises(HTTPException) as denied:
            reader.reply_to_shared('TKT-1', 'Different body', 'a'*32)
        self.assertEqual(denied.exception.status_code, 409)
        self.assertEqual(len(self.stored), 1)

    def test_reply_requires_enabled_target_and_current_sharing(self):
        for enabled, targets in ((False, [self.work['id']]), (True, [])):
            self.cfg.operator_replies_enabled, self.cfg.operator_reply_tickets = enabled, targets
            with self.assertRaises(HTTPException) as denied:
                self.reader().reply_to_shared('TKT-1', 'Body', 'a'*32)
            self.assertEqual(denied.exception.status_code, 403)
        self.enable_replies()
        reader = self.reader()
        self.work['shared_with'] = []
        with self.assertRaises(HTTPException) as denied:
            reader.reply_to_shared('TKT-1', 'Body', 'a'*32)
        self.assertEqual(denied.exception.status_code, 404)
        self.assertEqual(self.stored, [])

    def test_lost_reply_response_can_be_retried_without_duplicate(self):
        self.enable_replies()
        reader = self.reader()
        self.lose_response = True
        with self.assertRaises(HTTPException) as uncertain:
            reader.reply_to_shared('TKT-1', 'Body', 'a'*32)
        self.assertEqual(uncertain.exception.status_code, 502)
        self.lose_response = False
        self.reader().reply_to_shared('TKT-1', 'Body', 'a'*32)
        self.assertEqual(len(self.stored), 1)

    def test_reply_checks_identity_visibility_body_and_object(self):
        self.enable_replies()
        for corruption in ({'created_by': {'id': USER+'Other', 'type': 'rev_user'}},
                           {'visibility': 'internal'}, {'body': 'changed'}, {'object': 'different'}):
            self.stored.clear()
            self.write_corruption = corruption
            with self.assertRaises(HTTPException) as uncertain:
                self.reader().reply_to_shared('TKT-1', 'Body', 'a'*32)
            self.assertEqual(uncertain.exception.status_code, 502)

    def test_concurrent_reply_conflict_checks_existing_exact_match(self):
        self.enable_replies()
        self.race_conflict = True
        self.reader().reply_to_shared('TKT-1', 'Body', 'a'*32)
        self.assertEqual(len(self.stored), 1)

    @contextmanager
    def route_client(self):
        from sites.support import main
        self.cfg.preview_accounts = [self.account]
        self.cfg.page_shells_enabled = True
        self.cfg.page_workspaces_enabled = True
        self.cfg.operator_ticket_reads_enabled = True
        self.cfg.portal_directory_token = type(self.cfg.portal_directory_token)('directory-reader')
        old = main.app.dependency_overrides.copy()
        main.app.dependency_overrides[main.account_for] = lambda: self.account
        try:
            with patch.dict(os.environ, {'VERCEL_ENV': 'production'}), \
                 patch('sites.support.main.settings', return_value=self.cfg), \
                 patch('sites.support.main.resolved_secret_key', return_value='test-session-secret'), \
                 patch('sites.support.main.load_group_pages', return_value=('operator',)) as groups, \
                 patch('sites.support.main.load_portal_workspaces', return_value=[self.workspace]), \
                 patch('sites.support.main.ticket_client', side_effect=lambda _: httpx.Client(
                     base_url='https://api.devrev.ai', transport=httpx.MockTransport(self.transport))), \
                 TestClient(main.preview_app, base_url='https://testserver') as client:
                yield client, groups
        finally:
            main.app.dependency_overrides.clear()
            main.app.dependency_overrides.update(old)

    def test_reply_route_csrf_target_replay_and_revocation(self):
        self.enable_replies()
        with self.route_client() as (client, groups):
            page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            self.assertEqual(page.status_code, 200)
            data = {name: re.search(r'name="'+name+r'" value="([^"]+)"', page.text)[1]
                    for name in ('csrf', 'workspace', 'submission')}
            data['message'] = 'Route reply'
            url = '/support/operator/tickets/TKT-1/replies'
            self.assertEqual(client.post(url, data={**data, 'csrf': 'bad'}).status_code, 403)
            self.assertEqual(client.post(url, data={**data, 'workspace': 'REV-Other'}).status_code, 403)
            self.assertEqual(client.post(url.replace('TKT-1', 'TKT-2'), data=data).status_code, 403)
            self.assertEqual(client.post(url, data={**data, 'submission': 'b'*32}).status_code, 403)
            self.assertEqual(self.stored, [])
            for _ in range(2):
                self.assertEqual(client.post(url, data=data, follow_redirects=False).status_code, 303)
            self.assertEqual(len(self.stored), 1)
            self.assertEqual(client.post(url, data={**data, 'message': 'changed'}).status_code, 409)
            groups.return_value = ()
            self.assertEqual(client.post(url, data=data).status_code, 403)
            groups.return_value = ('operator',)
            self.work['shared_with'] = []
            self.assertEqual(client.post(url, data=data).status_code, 404)
            self.assertEqual(len(self.stored), 1)

    def test_reply_route_default_disabled(self):
        with self.route_client() as (client, _):
            page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            self.assertNotIn('action="/support/operator/tickets/TKT-1/replies"', page.text)
            csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
            response = client.post('/support/operator/tickets/TKT-1/replies', data={
                'csrf': csrf, 'workspace': 'REV-One', 'submission': 'a'*32, 'message': 'Disabled',
            })
            self.assertEqual(response.status_code, 404)
            self.assertEqual(self.stored, [])

    def test_group_membership_revoked_after_form_blocks_reply(self):
        self.enable_replies()
        self.work['shared_with'] = [{'member': {'id': GROUP}}]
        with self.route_client() as (client, _):
            page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            self.assertEqual(page.status_code, 200)
            data = {name: re.search(r'name="'+name+r'" value="([^"]+)"', page.text)[1]
                    for name in ('csrf', 'workspace', 'submission')}
            data['message'] = 'Must be rejected'
            self.membership = False
            response = client.post('/support/operator/tickets/TKT-1/replies', data=data)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(self.stored, [])

    def test_blank_oversized_reply_and_disabled_reads_are_rejected(self):
        self.enable_replies()
        with self.route_client() as (client, _):
            page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
            data = {name: re.search(r'name="'+name+r'" value="([^"]+)"', page.text)[1]
                    for name in ('csrf', 'workspace', 'submission')}
            url = '/support/operator/tickets/TKT-1/replies'
            for message in ('   ', 'a'*4001):
                self.assertEqual(client.post(url, data={**data, 'message': message}).status_code, 422)
            self.cfg.operator_ticket_reads_enabled = False
            self.assertEqual(client.post(url, data={**data, 'message': 'Body'}).status_code, 503)
            self.assertEqual(self.stored, [])

    def test_reloaded_operator_form_persists_new_submission(self):
        self.enable_replies()
        with self.route_client() as (client, _):
            url = '/support/operator/tickets/TKT-1/replies'
            for index in range(2):
                page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
                page = client.get('/support/operator/?workspace=REV-One&ticket=TKT-1')
                data = {name: re.search(r'name="'+name+r'" value="([^"]+)"', page.text)[1]
                        for name in ('csrf', 'workspace', 'submission')}
                data['message'] = f'After reload {index}'
                self.assertEqual(client.post(url, data=data, follow_redirects=False).status_code, 303)
            self.assertEqual(len(self.stored), 2)
