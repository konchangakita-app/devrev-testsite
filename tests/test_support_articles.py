import json
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from sites.support.articles import ArticleReader, resource_link
from sites.support.config import PreviewAccount, SupportSettings
import test_support_customers as customer_fixtures
import test_support_operators as fixtures

TENANT, USER = fixtures.TENANT, fixtures.USER
IDS = {category: f'don:core:{TENANT}:article/{number}' for category, number in [('A', 10), ('B', 20), ('internal', 30)]}
GROUPS = {category: f'don:identity:{TENANT}:group/Readers{category}' for category in IDS}


class ArticleAccessTest(unittest.TestCase):
    def setUp(self):
        self.fixture = customer_fixtures.CustomerTicketTest();self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.original_transport = self.fixture.transport
        self.fixture.transport = self.transport
        self.cfg, self.account, self.workspace = self.fixture.cfg, self.fixture.account, self.fixture.workspace
        self.cfg.articles_enabled = True
        self.cfg.customer_creates_enabled = self.cfg.customer_replies_enabled = False
        self.cfg.article_catalog = {ident: category for category, ident in IDS.items()}
        self.cfg.article_groups = {category: [group] for category, group in GROUPS.items()}
        self.cfg.article_resource_hosts = ['help.example.com']
        self.grants = set(GROUPS.values())
        self.denied = set()
        self.omit_native_scope = False
        self.status_error = None
        self.calls = []
        self.articles = {ident: {'id': ident, 'display_id': f'ART-{ident.rsplit("/",1)[1]}',
            'title': f'Visible {category}', 'description': f'Summary {category}', 'extracted_content': f'Body {category}',
            'status': 'published', 'scope': {'label': 'Internal' if category == 'internal' else 'External'},
            'resource': {'url': 'https://help.example.com/guide', 'artifacts': [{'url':'https://private.example/secret'}]}}
            for category, ident in IDS.items()}
        self.metadata_overrides = {}
        self.native_overrides = {}
        self.client = self.fixture.api('directory-reader')
        self.addCleanup(self.client.close)

    def transport(self, request):
        if request.url.path == '/groups.members.list':
            member = [{'member': {'id': self.account.devrev_user_id}}] if request.url.params['group'] in self.grants else []
            return httpx.Response(200, json={'members': member})
        if request.url.path in {'/articles.get', '/internal/articles.get'}:
            ident = request.url.params['id']
            native = request.headers.get('Authorization') != 'Bearer directory-reader'
            self.calls.append((ident, native))
            if native and self.status_error:
                return httpx.Response(self.status_error)
            if native and ident in self.denied:
                return httpx.Response(403)
            article = self.articles.get(ident)
            if article is None:
                return httpx.Response(404)
            overrides = self.native_overrides if native else self.metadata_overrides
            data = {**article, **overrides}
            if native and self.omit_native_scope:
                data.pop('status', None);data.pop('scope', None)
            if not native:
                data['title'] = 'ADMIN_ONLY_TITLE'
                data['description'] = 'ADMIN_ONLY_SUMMARY'
                data['extracted_content'] = 'ADMIN_ONLY_BODY'
            return httpx.Response(200, json={'article': data})
        return self.original_transport(request)

    def reader(self, page='customer'):
        return ArticleReader(self.cfg, self.client, self.account, self.workspace, page)

    def test_customer_only_A_even_if_all_groups_and_native_articles_allow(self):
        self.assertEqual([a.title for a in self.reader().listing()], ['Visible A'])
        for category in ('B', 'internal'):
            with self.assertRaises(HTTPException) as denied:
                self.reader().read(IDS[category])
            self.assertEqual(denied.exception.status_code, 404)
            self.assertFalse(any(ident == IDS[category] for ident, _ in self.calls))

    def test_operator_A_B_but_never_internal_for_rev(self):
        self.assertEqual([a.title for a in self.reader('operator').listing()], ['Visible A', 'Visible B'])
        self.assertFalse(any(ident == IDS['internal'] for ident, _ in self.calls))

    def test_dev_internal_requires_separate_readership_group_and_verified_identity(self):
        self.account = PreviewAccount(id='3'*32, username='staff', role='dev', devrev_user_id=f'don:identity:{TENANT}:devu/Staff')
        with patch('sites.support.articles.create_staff_session', return_value='verified-dev-session'):
            self.assertEqual(len(self.reader('operator').listing()), 3)
            self.grants.remove(GROUPS['internal'])
            self.calls.clear()
            self.assertEqual(len(self.reader('operator').listing()), 2)
            with self.assertRaises(HTTPException) as denied:
                self.reader('operator').read(IDS['internal'])
            self.assertEqual(denied.exception.status_code, 404)
            self.assertFalse(any(ident == IDS['internal'] for ident, _ in self.calls))

    def test_dev_reads_published_body_projection_with_own_identity(self):
        self.account = PreviewAccount(id='3'*32, username='staff', role='dev',
                                      devrev_user_id=f'don:identity:{TENANT}:devu/Staff')
        with patch('sites.support.articles.create_staff_session', return_value='verified-dev-session'), \
             patch.object(self.client, 'get', wraps=self.client.get) as get:
            self.reader('operator').read(IDS['internal'])
        self.assertTrue(any(call.args[0] == '/internal/articles.get'
            and call.kwargs.get('headers', {}).get('Authorization') == 'Bearer verified-dev-session'
            for call in get.call_args_list))

    def test_revocation_unknown_id_and_foreign_tenant_are_rejected_before_fetch(self):
        self.grants.clear()
        self.assertEqual(self.reader().listing(), [])
        with self.assertRaises(HTTPException):
            self.reader().read(IDS['A'])
        self.assertEqual(self.calls, [])
        self.grants = set(GROUPS.values())
        foreign = 'don:core:dvrv-jp-1:devo/Other:article/10'
        self.cfg.article_catalog[foreign] = 'A'
        for ident in (foreign, f'don:core:{TENANT}:article/Unknown'):
            with self.assertRaises(HTTPException):
                self.reader().read(ident)
        self.assertEqual(self.calls, [])

    def test_published_state_and_scope_misclassification_are_rejected(self):
        for overrides in ({'status':'draft'}, {'scope': {'label':'Internal'}}, {'id': IDS['B']}, {'scope':{}}):
            self.metadata_overrides = overrides
            self.calls.clear()
            with self.assertRaises(HTTPException) as denied:
                self.reader().read(IDS['A'])
            self.assertEqual(denied.exception.status_code, 404)
            self.assertEqual(self.calls, [(IDS['A'], False)])

    def test_native_denial_never_returns_admin_text_or_search_match(self):
        self.denied.add(IDS['A'])
        self.assertEqual(self.reader().listing('ADMIN_ONLY'), [])
        self.assertEqual(self.reader().listing('Visible A'), [])
        with self.assertRaises(HTTPException) as denied:
            self.reader().read(IDS['A'])
        self.assertEqual(denied.exception.status_code, 404)
        self.denied.clear()
        self.assertEqual(self.reader().listing('ADMIN_ONLY'), [])
        article = self.reader().read(IDS['A'])
        self.assertEqual(article.body, 'Body A')
        self.assertNotIn('ADMIN_ONLY', repr(article))

    def test_native_projection_and_mismatched_response(self):
        self.native_overrides = {'id': IDS['B']}
        with self.assertRaises(HTTPException) as denied:
            self.reader().read(IDS['A'])
        self.assertEqual(denied.exception.status_code, 404)
        self.native_overrides = {'scope': {'label': 'Internal'}}
        with self.assertRaises(HTTPException):
            self.reader().read(IDS['A'])
        self.native_overrides = {}
        self.assertEqual(self.reader().listing('body a')[0].id, IDS['A'])

    def test_resource_links_require_explicit_https_host_and_no_credentials(self):
        self.assertEqual(resource_link('https://help.example.com/guide', ['help.example.com']), 'https://help.example.com/guide')
        for url in ('javascript:alert(1)', 'http://help.example.com/guide', 'https://evil.example/guide',
                    'https://user:password@help.example.com/guide', 'https://@help.example.com/guide', 'https://help.example.com:8443/guide',
                    'https://help.example.com/\npath', 'https://[bad'):
            self.assertEqual(resource_link(url, ['help.example.com']), '')
        self.assertEqual(resource_link('https://help.example.com/guide', []), '')

    def test_article_routes_search_details_escaping_and_unauthorized_links(self):
        self.articles[IDS['A']]['extracted_content'] = '<script>alert(1)</script> readable'
        with self.fixture.route_client() as (client, _, _):
            listing = client.get('/support/customer/articles?workspace=REV-One')
            self.assertEqual(listing.status_code, 200)
            self.assertIn('Visible A', listing.text)
            self.assertNotIn('Visible B', listing.text)
            self.assertNotIn('ADMIN_ONLY', listing.text)
            self.assertIn('no-store', listing.headers['cache-control'])
            detail = client.get('/support/customer/articles/view', params={'id':IDS['A'],'workspace':'REV-One'})
            self.assertEqual(detail.status_code, 200)
            self.assertIn('&lt;script&gt;', detail.text)
            self.assertNotIn('<script>', detail.text)
            self.assertNotIn('https://private.example/secret', detail.text)
            self.assertIn('rel="noopener noreferrer"', detail.text)
            for category in ('B','internal'):
                response = client.get('/support/customer/articles/view', params={'id':IDS[category],'workspace':'REV-One'})
                self.assertEqual(response.status_code, 404)
            search = client.get('/support/customer/articles', params={'q':'Visible B','workspace':'REV-One'})
            self.assertEqual(search.status_code, 200)
            self.assertIn('0件', search.text)
            self.assertNotIn('Summary B', search.text)
            self.assertNotIn('Body B', search.text)
            self.assertNotIn('>Visible B</a>', search.text)
            self.assertEqual(client.get('/support/customer/articles?q='+'x'*121).status_code, 422)
            self.assertEqual(client.get('/support/customer/articles?workspace=REV-Other').status_code, 404)
            self.cfg.articles_enabled = False
            self.assertEqual(client.get('/support/customer/articles').status_code, 404)

    def test_upstream_errors_keep_ticket_page_usable_without_article_text(self):
        self.status_error = 503
        with self.fixture.route_client() as (client, _, _):
            page = client.get('/support/customer/')
            self.assertEqual(page.status_code, 200)
            self.assertIn('Shared question', page.text)
            self.assertIn('記事を取得できませんでした', page.text)
            self.assertNotIn('Visible A', page.text)
            self.assertEqual(client.get('/support/customer/articles').status_code, 502)

    def test_invalid_catalog_id_fails_configuration(self):
        with self.assertRaises(ValidationError):
            SupportSettings(_env_file=None, article_catalog={'ART-10':'A'})

    def test_missing_native_projection_fields_still_require_current_metadata(self):
        self.omit_native_scope = True
        self.assertEqual(self.reader().read(IDS['A']).body, 'Body A')
        self.metadata_overrides = {'status': 'draft'}
        with self.assertRaises(HTTPException) as denied:
            self.reader().read(IDS['A'])
        self.assertEqual(denied.exception.status_code, 404)

    def test_routes_require_login_and_page_role_before_article_fetch(self):
        from sites.support import main
        with self.fixture.route_client() as (client, groups, _):
            groups.return_value = ()
            self.assertEqual(client.get('/support/customer/articles').status_code, 403)
            self.assertEqual(self.calls, [])
            main.app.dependency_overrides[main.account_for] = lambda: None
            self.assertEqual(client.get('/support/customer/articles').status_code, 401)
            self.assertEqual(client.get('/support/admin/articles').status_code, 404)
            self.assertEqual(self.calls, [])

    def test_downloaded_body_is_rendered_and_searchable_only_after_article_permission(self):
        from sites.support.article_bodies import render_rich_text
        from test_support_article_bodies import document
        self.articles[IDS['A']]['extracted_content'] = []
        body = render_rich_text(document('<script>alert(1)</script> BODY_ONLY_NEEDLE'))
        with patch('sites.support.articles.ArticleBodyReader') as body_reader:
            body_reader.return_value.read.return_value = body
            self.reader().listing()
            body_reader.assert_not_called()
            with self.fixture.route_client() as (client, _, _):
                detail = client.get('/support/customer/articles/view', params={'id': IDS['A'], 'workspace': 'REV-One'})
                self.assertEqual(detail.status_code, 200)
                self.assertIn('<h2>接続の手順</h2>', detail.text)
                self.assertIn('<ul><li>', detail.text)
                self.assertIn('&lt;script&gt;', detail.text)
                self.assertNotIn('<script>', detail.text)
                self.assertIn('no-store', detail.headers['cache-control'])
                search = client.get('/support/customer/articles', params={'q': 'BODY_ONLY_NEEDLE', 'workspace': 'REV-One'})
                self.assertEqual(search.status_code, 200)
                self.assertIn('>Visible A</a>', search.text)
                body_reader.reset_mock()
                denied = client.get('/support/customer/articles/view', params={'id': IDS['B'], 'workspace': 'REV-One'})
                self.assertEqual(denied.status_code, 404)
                body_reader.assert_not_called()
                self.denied.add(IDS['A'])
                denied = client.get('/support/customer/articles/view', params={'id': IDS['A'], 'workspace': 'REV-One'})
                self.assertEqual(denied.status_code, 404)
                body_reader.assert_not_called()

    def test_body_denial_does_not_show_title_or_return_search_match(self):
        self.articles[IDS['A']]['extracted_content'] = []
        with patch('sites.support.articles.ArticleBodyReader') as body_reader:
            body_reader.return_value.read.side_effect = HTTPException(404, '記事が見つかりません。')
            with self.fixture.route_client() as (client, _, _):
                detail = client.get('/support/customer/articles/view', params={'id': IDS['A'], 'workspace': 'REV-One'})
                self.assertEqual(detail.status_code, 404)
                self.assertNotIn('Visible A', detail.text)
                self.assertEqual(self.reader().listing('Body'), [])
