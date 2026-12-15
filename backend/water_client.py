"""Bounded read-only Shuiyuan Discourse search adapter."""
import asyncio
import html
import json
import re
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import httpx

ORIGIN = 'https://shuiyuan.sjtu.edu.cn'
TTL = 300
SEARCH_LIMIT = 5


class WaterError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)  # Never retain headers, body or transport exception.


@dataclass(frozen=True)
class Evidence:
    data: dict
    queried_at: str
    expires: float
    cached: bool = False


def clean_text(value, limit):
    if not isinstance(value, str):
        return ''
    value = html.unescape(re.sub(r'<[^>]*>', ' ', value))
    value = re.sub(r'[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', ' ', value)
    return re.sub(r'\s+', ' ', value).strip()[:limit]


def integer(value):
    if type(value) is not int or value < 1:
        raise WaterError('schema')
    return value


def search_page(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get('topics'), list):
        raise WaterError('schema')
    posts = raw.get('posts', [])
    if not isinstance(posts, list):
        raise WaterError('schema')

    # Public excerpts are post blurbs; topic metadata supplies stable titles.
    excerpts, created = {}, {}
    for post in posts:
        if not isinstance(post, dict):
            continue
        topic_id = post.get('topic_id')
        if type(topic_id) is not int or topic_id < 1:
            continue
        excerpt = clean_text(post.get('blurb'), 240)
        if excerpt and topic_id not in excerpts:
            excerpts[topic_id] = excerpt
        stamp = post.get('created_at')
        if isinstance(stamp, str) and stamp:
            created[topic_id] = stamp[:40]

    items, seen = [], set()
    for topic in raw['topics']:
        if not isinstance(topic, dict):
            continue
        try:
            topic_id = integer(topic.get('id'))
        except WaterError:
            continue
        if topic_id in seen:
            continue
        title = clean_text(topic.get('title') or topic.get('fancy_title'), 200)
        if not title:
            continue
        seen.add(topic_id)
        stamp = topic.get('created_at')
        items.append(dict(id=topic_id, title=title, excerpt=excerpts.get(topic_id, ''),
                          created_at=(stamp[:40] if isinstance(stamp, str) and stamp else created.get(topic_id, ''))))
        if len(items) == SEARCH_LIMIT:
            break
    return dict(items=items, total=len(raw['topics']))


class WaterClient:
    def __init__(self, cookie_t='', transport=None, clock=time.monotonic, cookie_header=''):
        cookie_header = cookie_header.strip()
        cookie_t = cookie_t.strip()
        if cookie_header:
            self._cookie_header = cookie_header
        else:
            if cookie_t.startswith('_t='):
                cookie_t = cookie_t[3:]
            self._cookie_header = '_t=' + cookie_t if cookie_t else ''
        self._transport = transport
        self.clock = clock
        self.cache = {}
        self.lock = asyncio.Lock()
        self.request_count = 0

    async def _read(self, params):
        if not self._cookie_header:
            raise WaterError('configuration')
        if re.search(r'[\x00-\x1f\x7f]', self._cookie_header) or len(self._cookie_header) > 16384:
            raise WaterError('configuration')
        try:
            async with asyncio.timeout(8):
                return await self._cached_read(params)
        except TimeoutError:
            raise WaterError('timeout') from None

    async def _cached_read(self, params):
        key = tuple(params.items())
        async with self.lock:
            old = self.cache.get(key)
            if old and old.expires > self.clock():
                return replace(old, cached=True)
            try:
                async with asyncio.timeout(8):
                    async with httpx.AsyncClient(timeout=6, follow_redirects=False, trust_env=False,
                                                 transport=self._transport) as client:
                        self.request_count += 1
                        async with client.stream(
                            'GET', ORIGIN + '/search.json', params=params,
                            headers={'Cookie': self._cookie_header, 'Accept': 'application/json',
                                     'User-Agent': 'SJTU-Campus-Walk/0.1'},
                        ) as response:
                            if response.status_code in (401, 403):
                                raise WaterError('authentication')
                            if 300 <= response.status_code < 400:
                                raise WaterError('authentication')
                            if response.status_code == 429:
                                raise WaterError('rate_limit')
                            if response.status_code == 404:
                                raise WaterError('not_found')
                            if response.status_code != 200:
                                raise WaterError('upstream')
                            body = bytearray()
                            async for chunk in response.aiter_bytes():
                                body.extend(chunk)
                                if len(body) > 512000:
                                    raise WaterError('schema')
                            data = search_page(json.loads(body))
            except (httpx.TimeoutException, TimeoutError):
                raise WaterError('timeout') from None
            except httpx.HTTPError:
                raise WaterError('upstream') from None
            except (ValueError, TypeError, KeyError):
                raise WaterError('schema') from None
            evidence = Evidence(data, datetime.now(timezone.utc).isoformat(), self.clock() + TTL)
            self.cache[key] = evidence
            if len(self.cache) > 64:
                self.cache.pop(next(iter(self.cache)))
            return evidence

    async def search(self, query):
        query = clean_text(query, 100)
        if not query:
            raise WaterError('schema')
        return await self._read({'q': query})
