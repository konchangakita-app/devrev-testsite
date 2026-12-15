import json
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException

from sites.support.article_bodies import ArticleBodyReader, render_rich_text


TENANT = 'dvrv-jp-1:devo/TestBody'
ARTIFACT = f'don:core:{TENANT}:artifact/1'
HOST = 'devrev-artifacts-prod-apnortheast1.s3-accelerate.dualstack.amazonaws.com'
URL = f'https://{HOST}/body?X-Amz-Signature=PRIVATE_SIGNATURE'


def document(text='本文の確認'):
    return {'article': {'type': 'doc', 'content': [
        {'type': 'heading', 'attrs': {'level': 2}, 'content': [{'type': 'text', 'text': '接続の手順'}]},
        {'type': 'paragraph', 'content': [{'type': 'text', 'text': text}]},
        {'type': 'bulletList', 'content': [{'type': 'listItem', 'content': [
            {'type': 'paragraph', 'content': [{'type': 'text', 'text': '設定を確認'}]}]}]},
    ]}, 'artifactIds': []}


class ArticleBodyTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.storage_calls = []
        self.status = 200
        self.location = URL
        self.raw = json.dumps(document(), ensure_ascii=False).encode()
        self.metadata_id = ARTIFACT
        self.metadata_version = 'published-v1'
        self.content_type = 'devrev/rt'
        self.storage_status = 200
        self.encoding = None
        self.metadata_size = None
        self.streaming = False
        self.role = 'rev'
        self.article = {'resource': {'type': 'devrev', 'published_version': 'published-v1',
            'artifacts': [{'id': ARTIFACT, 'file': {'type': 'devrev/rt', 'size': 100},
                           'original_url': 'https://evil.example/untrusted'}]},
            'extracted_content': [{'id': f'don:core:{TENANT}:artifact/2', 'file': {'type': 'text/plain'}}]}
        self.api = httpx.Client(base_url='https://api.devrev.ai',
            headers={'Authorization': 'Bearer ADMIN_SECRET'}, transport=httpx.MockTransport(self.api_transport))
        self.addCleanup(self.api.close)

    def api_transport(self, request):
        self.calls.append(request)
        self.assertEqual(request.headers['authorization'], 'Bearer OWN_SESSION')
        self.assertEqual(request.url.params['id'], ARTIFACT)
        self.assertEqual(request.url.params['version'], 'published-v1')
        if self.status != 200:
            return httpx.Response(self.status)
        if request.url.path.endswith('artifacts.get'):
            return httpx.Response(200, json={'artifact': {'id': self.metadata_id,
                'file': {'type': self.article['resource']['artifacts'][0]['file']['type'],
                         'size': len(self.raw) if self.metadata_size is None else self.metadata_size}},
                'version': {'version': self.metadata_version}})
        self.assertEqual(request.url.path, ('/internal' if self.role == 'rev' else '') + '/artifacts.download')
        return httpx.Response(303, headers={'Location': self.location})

    def storage_transport(self, request):
        self.storage_calls.append(request)
        self.assertEqual(request.url.host, HOST)
        self.assertNotIn('authorization', request.headers)
        self.assertNotIn('cookie', request.headers)
        headers = {'Content-Type': self.content_type}
        if self.encoding:
            headers['Content-Encoding'] = self.encoding
        if self.streaming:
            raw = self.raw
            class Chunks(httpx.SyncByteStream):
                def __iter__(self):
                    for start in range(0, len(raw), 16384):
                        yield raw[start:start + 16384]
            return httpx.Response(self.storage_status, stream=Chunks(), headers=headers)
        return httpx.Response(self.storage_status, content=self.raw, headers=headers)

    def read(self, hosts=None):
        transport = httpx.MockTransport(self.storage_transport)
        with patch('sites.support.article_bodies.download_client',
                   side_effect=lambda: httpx.Client(transport=transport, follow_redirects=False)):
            return ArticleBodyReader(self.api, 'OWN_SESSION', self.role, TENANT,
                [HOST] if hosts is None else hosts).read(self.article)

    def test_publication_version_and_own_artifact_permission_before_download(self):
        body = self.read()
        self.assertIn('本文の確認', body.text)
        self.assertIn('<h2>接続の手順</h2>', body.html)
        self.assertIn('<ul><li>', body.html)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(len(self.storage_calls), 1)
        self.assertNotIn('PRIVATE_SIGNATURE', body.html)
        self.assertNotIn('https://evil.example', body.html)

    def test_permission_failure_and_wrong_identity_never_download(self):
        for status in (403, 404):
            self.status = status
            with self.assertRaises(HTTPException) as exc:
                self.read()
            self.assertEqual(exc.exception.status_code, 404)
            self.assertEqual(self.storage_calls, [])
        self.status = 200
        for attr, value in [('metadata_id', f'don:core:{TENANT}:artifact/Other'),
                            ('metadata_version', 'unpublished-latest')]:
            original = getattr(self, attr)
            setattr(self, attr, value)
            with self.assertRaises(HTTPException):
                self.read()
            self.assertEqual(self.storage_calls, [])
            setattr(self, attr, original)

    def test_dev_uses_own_permission_on_public_artifact_endpoints(self):
        self.role = 'dev'
        self.assertIn('本文の確認', self.read().text)
        self.assertEqual([r.url.path for r in self.calls], ['/artifacts.get', '/artifacts.download'])

    def test_missing_version_foreign_artifact_and_no_download_hosts_fail_closed(self):
        self.assertFalse(self.read(hosts=[]).text)
        self.assertEqual(self.calls, [])
        self.article['resource'].pop('published_version')
        self.assertFalse(self.read().text)
        self.assertEqual(self.calls, [])
        self.article['resource']['published_version'] = 'published-v1'
        self.article['resource']['artifacts'][0]['id'] = 'don:core:dvrv-jp-1:devo/Other:artifact/1'
        with self.assertRaises(HTTPException):
            self.read()
        self.assertEqual(self.calls, [])

    def test_download_destination_redirects_size_and_format_are_checked(self):
        for bad in ('http://' + HOST + '/body', 'https://evil.example/body',
                    'https://' + HOST + ':8443/body', 'https://user@' + HOST + '/body',
                    'https://127.0.0.1/body', 'https://' + HOST + '/body\n',
                    'https://' + HOST + '/body#fragment'):
            self.location = bad
            with self.assertRaises(HTTPException):
                self.read()
            self.assertEqual(self.storage_calls, [])
        self.location = URL
        self.raw = b'x' * (256 * 1024 + 1)
        with self.assertRaises(HTTPException):
            self.read()
        self.assertEqual(self.storage_calls, [])
        self.raw = b'not JSON'
        with self.assertRaises(HTTPException):
            self.read()

    def test_safe_rich_text_drops_embeds_attributes_and_executable_marks(self):
        value = document('<script>alert(1)</script>')
        paragraph = value['article']['content'][1]
        paragraph['content'][0]['marks'] = [{'type': 'link', 'attrs': {'href': 'javascript:alert(1)'}},
                                           {'type': 'bold'}]
        value['article']['content'].extend([
            {'type': 'image', 'attrs': {'src': 'https://private.example/secret'}},
            {'type': 'iframe', 'content': [{'type': 'text', 'text': 'SECRET_EMBED'}]},
        ])
        body = render_rich_text(value)
        self.assertIn('&lt;script&gt;', body.html)
        self.assertIn('<strong>', body.html)
        self.assertNotIn('<script>', body.html)
        self.assertNotIn('javascript:', body.html)
        self.assertNotIn('private.example', body.html)
        self.assertNotIn('SECRET_EMBED', body.text)
        self.assertTrue(body.notice)

    def test_storage_errors_redirects_and_unexpected_mime_never_fall_back(self):
        for status in (302, 403, 404, 503):
            self.storage_status = status
            with self.assertRaises(HTTPException) as exc:
                self.read()
            self.assertEqual(exc.exception.status_code, 404 if status in (403, 404) else 502)
        self.storage_status = 200
        self.content_type = 'text/html'
        with self.assertRaises(HTTPException):
            self.read()

    def test_stream_limit_even_if_metadata_size_is_small(self):
        self.streaming = True
        self.metadata_size = 10
        self.raw = b'x' * (256 * 1024 + 1)
        with self.assertRaises(HTTPException):
            self.read()
        self.assertEqual(len(self.storage_calls), 1)

    def test_compressed_body_is_rejected(self):
        import gzip
        self.encoding = 'gzip'
        self.raw = gzip.compress(self.raw)
        with self.assertRaises(HTTPException) as exc:
            self.read()
        self.assertEqual(exc.exception.status_code, 502)

    def test_unsupported_artifact_does_not_fetch_extracted_or_arbitrary_attachment(self):
        self.article['resource']['artifacts'][0]['file']['type'] = 'application/pdf'
        self.assertFalse(self.read().text)
        self.assertEqual(self.calls, [])

    def test_plain_text_is_kept_as_text_and_ambiguous_body_is_rejected(self):
        from sites.support.article_bodies import permitted_download
        self.assertFalse(permitted_download('https://127.0.0.1/body', {'127.0.0.1'}))
        self.article['resource']['artifacts'][0]['file']['type'] = 'text/plain'
        self.raw = '<script>alert(1)</script>\n日本語'.encode()
        self.content_type = 'text/plain'
        body = self.read()
        self.assertEqual(body.text, '<script>alert(1)</script>\n日本語')
        self.assertFalse(body.html)
        self.calls.clear()
        self.article['resource']['artifacts'].append(dict(self.article['resource']['artifacts'][0]))
        with self.assertRaises(HTTPException):
            self.read()
        self.assertEqual(self.calls, [])

    def test_malformed_and_deep_documents_are_bounded(self):
        for value in ({'article': {'type': 'doc', 'content': 'bad'}}, {'article': {'type': 'text', 'text': 'bad'}}):
            with self.assertRaises(ValueError):
                render_rich_text(value)
        node = {'type': 'text', 'text': 'deep'}
        for _ in range(40):
            node = {'type': 'paragraph', 'content': [node]}
        with self.assertRaises(ValueError):
            render_rich_text({'article': {'type': 'doc', 'content': [node]}})
