"""Article readership is group membership AND the verified user's DevRev access."""

from dataclasses import dataclass
import re
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from markupsafe import Markup

from .article_bodies import ArticleBodyReader
from .config import PreviewAccount, SupportSettings
from .portal import PortalWorkspace, group_scopes, workspace_session_context
from .staff import create_staff_session
from .tickets import PreviewTickets


@dataclass(frozen=True)
class SupportArticle:
    id: str
    display_id: str
    title: str
    summary: str
    body: str
    category: str
    resource_url: str = ""
    body_html: Markup = Markup('')
    body_notice: str = ''


def label(value) -> str:
    return value.get('label', '').casefold() if isinstance(value, dict) and isinstance(value.get('label'), str) else ''


def resource_link(url, allowed_hosts: list[str]) -> str:
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) < 32 or ord(c) == 127 for c in url):
        return ''
    try:
        parsed = urlsplit(url)
        if (parsed.scheme == 'https' and parsed.hostname and parsed.username is None and parsed.password is None
                and parsed.port in {None, 443} and parsed.hostname.casefold() in {host.casefold() for host in allowed_hosts}):
            return url
    except ValueError:
        pass
    return ''


class ArticleReader:
    def __init__(self, cfg: SupportSettings, api: httpx.Client, account: PreviewAccount,
                 workspace: PortalWorkspace, page: str):
        if not cfg.articles_enabled or not cfg.production_read_only:
            raise HTTPException(404, '記事が見つかりません。')
        if (workspace.devrev_id.split(':')[:4] != account.devrev_user_id.split(':')[:4]
                or page not in {'customer', 'operator'} or (page == 'customer' and account.role != 'rev')):
            raise HTTPException(403, '記事を閲覧する権限がありません。')
        self.cfg, self.api, self.account = cfg, api, account
        caps = {'A'} if page == 'customer' else {'A', 'B'} if account.role == 'rev' else {'A', 'B', 'internal'}
        try:
            self.categories = caps.intersection(group_scopes(api, account.devrev_user_id, cfg.article_groups))
            if self.categories:
                self.token = (PreviewTickets(cfg, api).rev_session(account, workspace=workspace_session_context(api, workspace))
                              if account.role == 'rev' else create_staff_session(cfg, api, account))
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(502, '記事の閲覧権限を確認できませんでした。') from None

    def read(self, article_id: str, *, include_body: bool = True) -> SupportArticle:
        category = self.cfg.article_catalog.get(article_id)
        tenant = ':'.join(self.account.devrev_user_id.split(':')[2:4])
        if (category not in self.categories
                or not re.fullmatch(rf'don:core:{re.escape(tenant)}:article/[A-Za-z0-9_-]+', article_id)):
            raise HTTPException(404, '記事が見つかりません。')
        try:
            response = self.api.get('/articles.get', params={'id': article_id})
            response.raise_for_status()
            metadata = response.json()['article']
            scope = 'internal' if category == 'internal' else 'external'
            if (not isinstance(metadata, dict) or metadata.get('id') != article_id
                    or metadata.get('status') != 'published' or label(metadata.get('scope')) != scope):
                raise HTTPException(404, '記事が見つかりません。')
            # The public Dev projection omits published_version, including with beta scope.
            response = self.api.get('/internal/articles.get', params={'id': article_id},
                                    headers={'Authorization': f'Bearer {self.token}'})
            response.raise_for_status()
            article = response.json()['article']
            if (not isinstance(article, dict) or article.get('id') != article_id
                    or not isinstance(article.get('display_id'), str) or not re.fullmatch(r'ART-[A-Za-z0-9_-]+', article['display_id'])
                    or not isinstance(article.get('title'), str) or not article['title'].strip()
                    or ('status' in article and article['status'] != 'published')
                    or ('scope' in article and label(article['scope']) != scope)):
                raise HTTPException(404, '記事が見つかりません。')
            # Only fields from the user's response may leave the server, including title/search text.
            summary = article.get('description') if isinstance(article.get('description'), str) else ''
            body = article.get('extracted_content') if isinstance(article.get('extracted_content'), str) else ''
            body_html, body_notice = Markup(''), ''
            if include_body and not body:
                content = ArticleBodyReader(self.api, self.token, self.account.role, tenant,
                                            self.cfg.article_body_download_hosts).read(article)
                body, body_html, body_notice = content.text, content.html, content.notice
            resource = article.get('resource') if isinstance(article.get('resource'), dict) else {}
            return SupportArticle(article_id, article['display_id'], article['title'], summary, body, category,
                                  resource_link(resource.get('url'), self.cfg.article_resource_hosts), body_html, body_notice)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {403, 404}:
                raise HTTPException(404, '記事が見つかりません。') from None
            raise HTTPException(502, '記事を取得できませんでした。') from None
        except (httpx.RequestError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(502, '記事を取得できませんでした。') from None

    def listing(self, query: str = '') -> list[SupportArticle]:
        needle = query.strip().casefold()
        result = []
        for article_id, category in self.cfg.article_catalog.items():
            if category not in self.categories:
                continue
            try:
                article = self.read(article_id, include_body=bool(needle))
            except HTTPException as exc:
                if exc.status_code == 404:
                    continue
                raise
            if not needle or needle in '\n'.join((article.title, article.summary, article.body)).casefold():
                result.append(article)
        return sorted(result, key=lambda article: (article.title.casefold(), article.id))
