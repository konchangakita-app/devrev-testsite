import unittest
from unittest.mock import patch

import httpx

from sites.support.portal import load_group_pages


class GroupAccessTest(unittest.TestCase):
    def test_pagination_tenant_boundary_and_rev_membership(self):
        user = 'don:identity:dvrv-jp-1:devo/Test:revu/One'
        group = 'don:core:dvrv-jp-1:devo/Test:group/Operators'
        seen = []

        def handler(request):
            seen.append(request)
            if request.url.params.get('cursor') == 'next':
                return httpx.Response(200, json={'members': [{'member': {'id': user}}]})
            return httpx.Response(200, json={'members': [], 'next_cursor': 'next'})

        client = httpx.Client(transport=httpx.MockTransport(handler), base_url='https://api.devrev.ai')
        with patch('sites.support.portal.httpx.Client', return_value=client):
            self.assertEqual(load_group_pages(user, {
                'customer': ['don:core:dvrv-jp-1:devo/Other:group/Customers'],
                'operator': [group],
            }, 'test-token'), ('operator',))
        self.assertEqual(len(seen), 2)
        self.assertTrue(all(r.url.params['group'] == group for r in seen))

    def test_failed_lookup_discards_partial_grants(self):
        user = 'don:identity:dvrv-jp-1:devo/Test:devu/One'
        group = 'don:identity:dvrv-jp-1:devo/Test:group/'

        def handler(request):
            if request.url.params['group'].endswith('Broken'):
                return httpx.Response(503)
            return httpx.Response(200, json={'members': [{'member': {'id': user}}]})

        client = httpx.Client(transport=httpx.MockTransport(handler), base_url='https://api.devrev.ai')
        with patch('sites.support.portal.httpx.Client', return_value=client):
            self.assertEqual(load_group_pages(user, {
                'customer': [group + 'Allowed'], 'operator': [group + 'Broken'],
            }, 'test-token'), ())
        self.assertEqual(load_group_pages(user, {'operator': [group + 'Allowed']}, ''), ())
