"""Read a published body using the reader's artifact permission, without exporting URLs."""

from dataclasses import dataclass
from html import escape
import json
import re
from urllib.parse import urlsplit

from fastapi import HTTPException
import httpx
from markupsafe import Markup

MAX_BODY_BYTES = 256 * 1024
BODY_UNAVAILABLE = 'この記事の本文は現在表示できません。'
SUPPORTED_TYPES = {'devrev/rt', 'text/plain', 'text/markdown'}


@dataclass(frozen=True)
class ArticleBody:
    text: str = ''
    html: Markup = Markup('')
    notice: str = ''


def render_rich_text(value) -> ArticleBody:
    """Construct HTML from known nodes only; upstream HTML/attributes are never trusted."""
    root = value.get('article') if isinstance(value, dict) else None
    if not isinstance(root, dict) or root.get('type') != 'doc':
        raise ValueError('Invalid rich text document')
    nodes, characters, omitted = 0, 0, False
    blocks = {'doc': '', 'paragraph': 'p', 'bulletList': 'ul', 'orderedList': 'ol',
              'listItem': 'li', 'blockquote': 'blockquote', 'codeBlock': 'pre',
              'table': 'table', 'tableRow': 'tr', 'tableCell': 'td', 'tableHeader': 'th'}

    def render(node, depth=0):
        nonlocal nodes, characters, omitted
        nodes += 1
        if depth > 32 or nodes > 5000 or not isinstance(node, dict):
            raise ValueError('Invalid or oversized rich text document')
        kind = node.get('type')
        if kind == 'text':
            text = node.get('text')
            if not isinstance(text, str):
                raise ValueError('Invalid text')
            characters += len(text)
            if characters > 100_000:
                raise ValueError('Oversized rich text document')
            html = escape(text)
            marks = node.get('marks', [])
            if not isinstance(marks, list) or len(marks) > 16:
                raise ValueError('Invalid text marks')
            for mark in marks:
                if not isinstance(mark, dict):
                    raise ValueError('Invalid text mark')
                tag = {'bold': 'strong', 'strong': 'strong', 'italic': 'em',
                       'em': 'em', 'code': 'code', 'strike': 's', 'underline': 'u'}.get(mark.get('type'))
                if tag:
                    html = f'<{tag}>{html}</{tag}>'
                else:
                    omitted = True
            return text, html
        if kind in {'hardBreak', 'horizontalRule'}:
            return '\n', '<br>' if kind == 'hardBreak' else '<hr>'
        if not isinstance(kind, str) or kind not in {*blocks, 'heading'}:
            omitted = True
            return '', ''
        children = node.get('content', [])
        if not isinstance(children, list):
            raise ValueError('Invalid children')
        rendered = [render(child, depth + 1) for child in children]
        text = ''.join(part[0] for part in rendered)
        html = ''.join(part[1] for part in rendered)
        if kind == 'heading':
            attrs = node.get('attrs')
            level = attrs.get('level') if isinstance(attrs, dict) else None
            tag = f'h{level}' if type(level) is int and 1 <= level <= 6 else 'h2'
        else:
            tag = blocks[kind]
        if tag:
            html = f'<{tag}>{html}</{tag}>'
        if kind in {'tableCell', 'tableHeader'}:
            text += '\t'
        elif kind != 'doc':
            text += '\n'
        return text, html

    text, html = render(root)
    return ArticleBody(text.strip(), Markup(html),
                       '画像・埋め込みなど、一部の内容は表示していません。' if omitted else '')


def download_client() -> httpx.Client:
    # Never inherit the API client's bearer/cookies, proxy credentials, or redirect behavior.
    return httpx.Client(timeout=10, follow_redirects=False, trust_env=False)


def permitted_download(url, hosts: set[str]) -> bool:
    if not isinstance(url, str) or len(url) > 8192 or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        return False
    try:
        parsed = urlsplit(url)
        return bool(parsed.scheme == 'https' and parsed.hostname in hosts
                and re.fullmatch(r'devrev-artifacts-[a-z0-9-]+\.s3-accelerate\.dualstack\.amazonaws\.com', parsed.hostname or '')
                and parsed.username is None and parsed.password is None
                and parsed.port in {None, 443} and not parsed.fragment)
    except ValueError:
        return False


class ArticleBodyReader:
    def __init__(self, api: httpx.Client, token: str, role: str, tenant: str, hosts: list[str]):
        self.api, self.token, self.role, self.tenant = api, token, role, tenant
        self.hosts = {host.casefold() for host in hosts}

    def read(self, article) -> ArticleBody:
        resource = article.get('resource')
        if not isinstance(resource, dict) or not self.hosts:
            return ArticleBody(notice=BODY_UNAVAILABLE)
        version = resource.get('published_version')
        artifacts = resource.get('artifacts')
        if not isinstance(version, str) or not 0 < len(version) <= 256 or not isinstance(artifacts, list):
            return ArticleBody(notice=BODY_UNAVAILABLE)
        candidates = [a for a in artifacts if isinstance(a, dict) and isinstance(a.get('file'), dict)
                      and isinstance(a['file'].get('type'), str) and a['file']['type'] in SUPPORTED_TYPES]
        if not candidates:
            return ArticleBody(notice=BODY_UNAVAILABLE)
        if len(candidates) != 1:
            raise HTTPException(502, '記事本文を取得できませんでした。')
        artifact = candidates[0]
        ident = artifact.get('id')
        if not isinstance(ident, str) or not re.fullmatch(rf'don:core:{re.escape(self.tenant)}:artifact/[A-Za-z0-9_-]+', ident):
            raise HTTPException(502, '記事本文を取得できませんでした。')
        params = {'id': ident, 'version': version}
        headers = {'Authorization': f'Bearer {self.token}'}
        prefix = '/internal' if self.role == 'rev' else ''
        try:
            response = self.api.get(prefix + '/artifacts.get', params=params, headers=headers)
            response.raise_for_status()
            data = response.json()
            metadata = data['artifact']
            file = metadata['file']
            mime = artifact['file']['type']
            if (metadata['id'] != ident or data['version']['version'] != version or file['type'] != mime
                    or type(file['size']) is not int or not 0 <= file['size'] <= MAX_BODY_BYTES):
                raise ValueError('Invalid artifact metadata')
            response = self.api.get(prefix + '/artifacts.download', params=params, headers=headers, follow_redirects=False)
            if response.status_code != 303:
                response.raise_for_status()
                raise ValueError('Expected download redirect')
            location = response.headers.get('location')
            if not location:
                location = response.json().get('location')
            if not permitted_download(location, self.hosts):
                raise ValueError('Invalid download destination')
            with download_client() as client, client.stream('GET', location, headers={
                'Accept-Encoding': 'identity', 'Cache-Control': 'no-store',
            }) as downloaded:
                if downloaded.status_code != 200:
                    downloaded.raise_for_status()
                    raise ValueError('Unexpected storage response')
                actual_type = downloaded.headers.get('content-type', '').split(';', 1)[0].strip().casefold()
                if (actual_type not in ({'devrev/rt', 'application/json'} if mime == 'devrev/rt' else {mime})
                        or downloaded.headers.get('content-encoding', 'identity').casefold() != 'identity'):
                    raise ValueError('Invalid body format')
                size_header = downloaded.headers.get('content-length')
                if size_header is not None and not 0 <= int(size_header) <= MAX_BODY_BYTES:
                    raise ValueError('Oversized body')
                raw = bytearray()
                for chunk in downloaded.iter_bytes(chunk_size=16384):
                    if len(raw) + len(chunk) > MAX_BODY_BYTES:
                        raise ValueError('Oversized body')
                    raw.extend(chunk)
            text = raw.decode('utf-8-sig')
            if '\x00' in text:
                raise ValueError('Invalid body text')
            return render_rich_text(json.loads(text)) if mime == 'devrev/rt' else ArticleBody(text=text)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {403, 404}:
                raise HTTPException(404, '記事が見つかりません。') from None
            raise HTTPException(502, '記事本文を取得できませんでした。') from None
        except (httpx.RequestError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise HTTPException(502, '記事本文を取得できませんでした。') from None
