"""Bounded discovery and reading for registered SJTU public websites."""
from __future__ import annotations

import asyncio
import hashlib
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from .knowledge.retrieve import terms


TTL = 300
MAX_BYTES = 1_500_000
MAX_LINKS = 40
MAX_RESULTS = 5
MAX_EXCERPTS = 3
MAX_EXCERPT_CHARS = 360


@dataclass(frozen=True)
class Site:
    id: str
    name: str
    hosts: tuple[str, ...]
    seeds: tuple[str, ...]
    description: str


SITES = {
    'main': Site(
        'main', '上海交通大学',
        ('www.sjtu.edu.cn',),
        ('https://www.sjtu.edu.cn/',),
        '学校总览、新闻、院系和公共服务入口',
    ),
    'welcome': Site(
        'welcome', '上海交通大学迎新网',
        ('welcome.sjtu.edu.cn',),
        (
            'https://welcome.sjtu.edu.cn/',
            'https://welcome.sjtu.edu.cn/info/1026/1503.htm',
            'https://welcome.sjtu.edu.cn/info/1026/1493.htm',
        ),
        '新生报到、入学准备和迎新安排',
    ),
    'library': Site(
        'library', '上海交通大学图书馆',
        ('www.lib.sjtu.edu.cn',),
        ('https://www.lib.sjtu.edu.cn/', 'https://www.lib.sjtu.edu.cn/fresh/xinsheng.html'),
        '开放时间、借阅、续借、预约、馆藏和资源检索',
    ),
    'network': Site(
        'network', '上海交通大学网络信息中心',
        ('net.sjtu.edu.cn',),
        (
            'https://net.sjtu.edu.cn/',
            'https://net.sjtu.edu.cn/info/1194/2739.htm',
            'https://net.sjtu.edu.cn/info/1194/2738.htm',
            'https://net.sjtu.edu.cn/info/1194/3226.htm',
            'https://net.sjtu.edu.cn/xxfw/wxwl.htm',
            'https://net.sjtu.edu.cn/xxfw/xyykt.htm',
        ),
        '校园卡、网络、信息化服务与账号服务',
    ),
    'ourhome': Site(
        'ourhome', '上海交通大学家园网',
        ('ourhome.sjtu.edu.cn',),
        (
            'https://ourhome.sjtu.edu.cn/',
            'https://ourhome.sjtu.edu.cn/article/98',
            'https://ourhome.sjtu.edu.cn/article/1092',
            'https://ourhome.sjtu.edu.cn/article/101',
            'https://ourhome.sjtu.edu.cn/noti',
        ),
        '学生社区、宿舍服务、维修、水电和网络申请',
    ),
    'hospital': Site(
        'hospital', '上海交通大学校医院',
        ('hospital.sjtu.edu.cn',),
        (
            'https://hospital.sjtu.edu.cn/web/index',
            'https://hospital.sjtu.edu.cn/web/news/view/xxfbtzgg/266684208221655040',
            'https://hospital.sjtu.edu.cn/web/news/xxfbtzgg',
            'https://hospital.sjtu.edu.cn/web/news/xwdt',
        ),
        '校医院服务、门诊安排、体检和医保通知',
    ),
    'academic': Site(
        'academic', '上海交通大学教务处',
        ('jwc.sjtu.edu.cn',),
        (
            'https://jwc.sjtu.edu.cn/',
            'https://jwc.sjtu.edu.cn/xwtg/tztg.htm',
            'https://jwc.sjtu.edu.cn/gzzd/zcfg.htm',
            'https://jwc.sjtu.edu.cn/jxxl/bnxlst.htm',
            'https://jwc.sjtu.edu.cn/xwtg/zcxw.htm',
        ),
        '学籍、教学、选课、考试、培养和教务通知',
    ),
    'student_affairs': Site(
        'student_affairs', '上海交通大学学生事务',
        ('affairs.sjtu.edu.cn',),
        ('https://affairs.sjtu.edu.cn/',),
        '学生事务、奖助、住宿和生活服务入口',
    ),
    'security': Site(
        'security', '上海交通大学保卫处',
        ('bwc.sjtu.edu.cn',),
        ('https://bwc.sjtu.edu.cn/',),
        '校园安全、门禁、交通和保卫服务',
    ),
}

SITE_IDS = tuple(SITES)
OFFICIAL_SITE_IDS = tuple(site_id for site_id in SITE_IDS)


class OfficialWebError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Evidence:
    data: dict
    queried_at: str
    expires: float
    cached: bool = False


@dataclass(frozen=True)
class Document:
    url: str
    site: Site
    title: str
    text: str
    links: tuple[tuple[str, str], ...]
    published_at: str | None
    expires: float


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignored = 0
        self.in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.current_href: str | None = None
        self.current_link: list[str] = []
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        values = {key.lower(): value for key, value in attrs if key}
        if tag in ('script', 'style', 'noscript'):
            self.ignored += 1
        elif tag == 'title':
            self.in_title = True
        elif tag == 'a':
            self.current_href = values.get('href')
            self.current_link = []
        elif tag == 'meta':
            name = (values.get('property') or values.get('name') or '').lower()
            content = values.get('content')
            if name and content:
                self.meta[name] = content.strip()

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.ignored:
            self.ignored -= 1
        elif tag == 'title':
            self.in_title = False
        elif tag == 'a' and self.current_href:
            label = re.sub(r'\s+', ' ', ''.join(self.current_link)).strip()
            if label:
                self.links.append((self.current_href, label))
            self.current_href = None
            self.current_link = []

    def handle_data(self, data):
        if self.ignored:
            return
        value = re.sub(r'\s+', ' ', data).strip()
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        else:
            self.text_parts.append(value)
        if self.current_href:
            self.current_link.append(value)


GENERIC_TERMS = {
    '上海', '交通', '大学', '学校', '校园', '学生', '服务', '通知', '信息', '相关',
    '内容', '问题', '情况', '信息', '最新', '具体', '怎么', '什么', '可以', '需要',
    '网址', '网站', '官网', '页面', '首页', '查看', '办理', '入口',
}


def query_terms(value: str) -> set[str]:
    return {item for item in terms(value) if item not in GENERIC_TERMS}


def relevance(query: str, title: str, text: str) -> int:
    wanted = query_terms(query)
    if not wanted:
        return 0
    title_terms = query_terms(title)
    body_terms = query_terms(text[:120_000])
    return 4 * len(wanted & title_terms) + len(wanted & body_terms)


def snippets(text: str, query: str, limit=MAX_EXCERPTS) -> list[str]:
    wanted = query_terms(query)
    windows = []
    for term in sorted(wanted, key=len, reverse=True):
        start = 0
        while len(windows) < limit * 6:
            position = text.find(term, start)
            if position < 0:
                break
            left = max(0, position - 120)
            right = min(len(text), position + MAX_EXCERPT_CHARS)
            snippet = text[left:right].strip()
            if snippet:
                score = len(wanted & query_terms(snippet))
                windows.append((score, -position, snippet))
            start = position + len(term)
    if windows:
        windows.sort(key=lambda item: (-item[0], -item[1]))
        result = []
        for _, _, snippet in windows:
            if any(snippet in existing or existing in snippet for existing in result):
                continue
            result.append(snippet)
            if len(result) == limit:
                break
        return result
    fallback = re.sub(r'\s+', ' ', text).strip()
    return [fallback[:MAX_EXCERPT_CHARS]] if fallback else []


def clean_url(url: str, site: Site) -> str:
    value = urljoin(site.seeds[0], url)
    parsed = urlsplit(value)
    host = (parsed.hostname or '').lower()
    try:
        port = parsed.port
    except ValueError:
        raise OfficialWebError('unsafe_url') from None
    if (parsed.scheme != 'https' or host not in site.hosts or
            parsed.username or parsed.password or port not in (None, 443)):
        raise OfficialWebError('unsafe_url')
    path = parsed.path or '/'
    if re.search(r'\.(?:jpg|jpeg|png|gif|webp|svg|css|js|zip|rar|7z|docx?|xlsx?)$', path, re.I):
        raise OfficialWebError('unsafe_url')
    return urlunsplit(('https', parsed.netloc, path, '', ''))


def result_id(url: str) -> str:
    return 'official-web-' + hashlib.sha256(url.encode()).hexdigest()[:16]


def published_at(meta: dict[str, str], text: str) -> str | None:
    candidates = [
        meta.get('article:published_time'),
        meta.get('publishdate'),
        meta.get('pubdate'),
        meta.get('date'),
    ]
    for value in candidates:
        if value:
            match = re.search(r'20\d{2}[-/年]\d{1,2}[-/月]\d{1,2}', value)
            if match:
                return match.group(0)
    match = re.search(r'20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日', text[:5000])
    return match.group(0) if match else None


class OfficialWebClient:
    def __init__(self, transport=None, clock=time.monotonic):
        self._transport = transport
        self.clock = clock
        self.page_cache: dict[str, Document] = {}
        self.result_cache: dict[str, tuple[str, Site, str, float]] = {}

    def _site(self, site_id):
        if site_id not in SITES:
            raise OfficialWebError('schema')
        return SITES[site_id]

    async def _download(self, client, url, site):
        current = clean_url(url, site)
        for _ in range(3):
            async with client.stream(
                'GET', current,
                headers={'User-Agent': 'SJTU-Campus-Walk-Official/1.0', 'Accept': 'text/html,text/plain'},
            ) as response:
                if 300 <= response.status_code < 400:
                    target = response.headers.get('location')
                    if not target:
                        raise OfficialWebError('upstream')
                    current = clean_url(urljoin(current, target), site)
                    continue
                if response.status_code == 404:
                    raise OfficialWebError('not_found')
                if response.status_code == 429:
                    raise OfficialWebError('rate_limit')
                if response.status_code != 200:
                    raise OfficialWebError('upstream')
                content_type = response.headers.get('content-type', '').lower()
                if not (content_type.startswith('text/html') or content_type.startswith('text/plain')):
                    raise OfficialWebError('schema')
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise OfficialWebError('too_large')
                encoding = response.encoding or 'utf-8'
                try:
                    text = body.decode(encoding)
                except (LookupError, UnicodeDecodeError):
                    text = body.decode('utf-8-sig', errors='replace')
                return current, text, content_type
        raise OfficialWebError('redirect')

    async def _page(self, client, url, site):
        key = clean_url(url, site)
        old = self.page_cache.get(key)
        if old and old.expires > self.clock():
            return old
        try:
            async with asyncio.timeout(9):
                final_url, raw, content_type = await self._download(client, key, site)
        except TimeoutError:
            raise OfficialWebError('timeout') from None
        except httpx.TimeoutException:
            raise OfficialWebError('timeout') from None
        except httpx.HTTPError:
            raise OfficialWebError('upstream') from None
        if content_type.startswith('text/plain'):
            title = site.name
            links = ()
        else:
            parser = PageParser()
            try:
                parser.feed(raw)
                parser.close()
            except (ValueError, TypeError):
                raise OfficialWebError('schema') from None
            title = re.sub(r'\s+', ' ', ''.join(parser.title_parts)).strip()[:180] or site.name
            text = re.sub(r'\s+', ' ', ' '.join(parser.text_parts)).strip()
            links = tuple(parser.links[:MAX_LINKS])
        document = Document(
            url=final_url,
            site=site,
            title=title,
            text=text,
            links=links,
            published_at=published_at(parser.meta if content_type.startswith('text/html') else {}, text),
            expires=self.clock() + TTL,
        )
        self.page_cache[key] = document
        return document

    async def search(self, query, site_id):
        query = str(query).strip()[:120]
        if not query:
            raise OfficialWebError('schema')
        site = self._site(site_id)
        async with httpx.AsyncClient(
            timeout=6, follow_redirects=False, trust_env=False, transport=self._transport
        ) as client:
            seed_results = await asyncio.gather(
                *(self._page(client, url, site) for url in site.seeds),
                return_exceptions=True,
            )
            documents = [item for item in seed_results if isinstance(item, Document)]
            if not documents:
                error = next(
                    (item for item in seed_results if isinstance(item, OfficialWebError)),
                    None,
                )
                if error is not None:
                    raise error
                raise OfficialWebError('not_found')
            candidates: dict[str, tuple[int, str, str]] = {}
            for document in documents:
                candidates[document.url] = (
                    relevance(query, document.title, document.text),
                    document.title,
                    document.url,
                )
                for href, label in document.links:
                    try:
                        target = clean_url(href, site)
                    except OfficialWebError:
                        continue
                    score = relevance(query, label, '')
                    if score and (target not in candidates or score > candidates[target][0]):
                        candidates[target] = (score, label[:180], target)
            ranked_links = sorted(candidates.values(), key=lambda item: -item[0])[:4]
            fetched = await asyncio.gather(
                *(self._page(client, item[2], site) for item in ranked_links),
                return_exceptions=True,
            )
            pages = {document.url: document for document in documents}
            pages.update(
                (document.url, document) for document in fetched if isinstance(document, Document)
            )
        ranked = []
        for document in pages.values():
            score = relevance(query, document.title, document.text)
            if not score:
                continue
            excerpts = snippets(document.text, query)
            if not excerpts:
                continue
            identifier = result_id(document.url)
            self.result_cache[identifier] = (
                document.url, site, document.title, self.clock() + TTL
            )
            ranked.append({
                'evidence_id': identifier,
                'site_id': site.id,
                'site_name': site.name,
                'title': document.title,
                'url': document.url,
                'published_at': document.published_at,
                'excerpt': ' '.join(excerpts),
                'score': score,
            })
        ranked.sort(key=lambda item: (-item['score'], item['evidence_id']))
        items = ranked[:MAX_RESULTS]
        if not items:
            raise OfficialWebError('not_found')
        queried_at = datetime.now(timezone.utc).isoformat()
        return Evidence(
            data={'type': 'official_web_search', 'query': query, 'site': site.id, 'items': items},
            queried_at=queried_at,
            expires=self.clock() + TTL,
        )

    async def read(self, identifier, query):
        cached = self.result_cache.get(str(identifier))
        if not cached or cached[3] <= self.clock():
            raise OfficialWebError('not_found')
        url, site, title, _ = cached
        async with httpx.AsyncClient(
            timeout=6, follow_redirects=False, trust_env=False, transport=self._transport
        ) as client:
            document = await self._page(client, url, site)
        excerpts = snippets(document.text, str(query).strip()[:120], limit=4)
        if not excerpts:
            raise OfficialWebError('not_found')
        return Evidence(
            data={
                'type': 'official_web_page',
                'query': str(query).strip()[:120],
                'items': [{
                    'evidence_id': str(identifier),
                    'site_id': site.id,
                    'site_name': site.name,
                    'title': title,
                    'url': document.url,
                    'published_at': document.published_at,
                    'excerpt': ' '.join(excerpts),
                }],
            },
            queried_at=datetime.now(timezone.utc).isoformat(),
            expires=self.clock() + TTL,
        )
