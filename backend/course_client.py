"""Bounded read-only jCourse adapter. No identity endpoints or arbitrary URLs."""
import asyncio
import math
import json
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import httpx

ORIGIN = 'https://course.sjtu.plus'
TTL = 300
SEARCH_LIMIT = 6
REVIEW_LIMIT = 5


class CourseError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)  # Never retain headers, body or transport exception.


@dataclass(frozen=True)
class Evidence:
    data: dict
    queried_at: str
    expires: float
    cached: bool = False


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise CourseError('schema')
    return value


def string(value, limit=200, optional=False):
    if optional and value is None:
        return ''
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise CourseError('schema')
    return value.strip()


def number(value, maximum=None):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (maximum is not None and value > maximum):
        raise CourseError('schema')
    return value


def course(raw, detail=False):
    # Explicit whitelist: never copy identity, credit, enrollment or personal review.
    if not isinstance(raw, dict) or not isinstance(raw.get('main_teacher'), dict):
        raise CourseError('schema')
    result = dict(id=integer(raw.get('id'), 1), name=string(raw.get('name')),
                  code=string(raw.get('code')), teacher=string(raw['main_teacher'].get('name')))
    if detail:
        rating = raw.get('rating')
        if not isinstance(rating, dict) or not all(k in rating for k in ('count', 'avg', 'score', 'distribution')):
            raise CourseError('schema')
        count = integer(rating['count'])
        distribution = rating['distribution']
        if not isinstance(distribution, list) or len(distribution) != 5:
            raise CourseError('schema')
        distribution = [integer(v) for v in distribution]
        result['rating'] = dict(count=count, avg=number(rating['avg'], 5), score=number(rating['score']),
                                distribution=distribution if sum(distribution) == count else None)
        if count and (result['rating']['avg'] is None or result['rating']['avg'] < 1):
            raise CourseError('schema')
        result['last_semester'] = string(raw.get('last_semester'), optional=True)
    return result


def review(raw, course_id):
    if not isinstance(raw, dict) or 'content' not in raw or integer(raw.get('course_id'), 1) != course_id:
        raise CourseError('schema')
    rating = integer(raw.get('rating'), 1)
    if rating > 5:
        raise CourseError('schema')
    return dict(id=integer(raw.get('id'), 1), semester=string(raw.get('semester'), optional=True),
                rating=rating, score=string(raw.get('score'), 200, True),
                content=string(raw.get('content'), 50000, True),
                moderator_remark=string(raw.get('moderator_remark'), 2000, True))


def page(raw, limit, transform):
    if not isinstance(raw, dict) or not isinstance(raw.get('items'), list):
        raise CourseError('schema')
    total = integer(raw.get('total'))
    if raw.get('page') != 1 or raw.get('page_size') != limit or len(raw['items']) > limit or total < len(raw['items']) or (total and not raw['items']):
        raise CourseError('schema')
    items = [transform(item) for item in raw['items']]
    if len({item['id'] for item in items}) != len(items):
        raise CourseError('schema')
    return dict(items=items, total=total)


class CourseClient:
    def __init__(self, api_key='', transport=None, clock=time.monotonic):
        self._key = api_key
        self._transport = transport
        self.clock = clock
        self.cache = OrderedDict()
        self.lock = asyncio.Lock()
        self.request_count = 0

    async def _read(self, path, params, transform):
        if not re.fullmatch(r'/api/course/(?:[1-9][0-9]*(?:/review)?)?', path):
            raise CourseError('schema')
        if not self._key:
            raise CourseError('configuration')
        try:
            # Includes waiting for another session's single-flight request.
            async with asyncio.timeout(8):
                return await self._cached_read(path, params, transform)
        except TimeoutError:
            raise CourseError('timeout') from None

    async def _cached_read(self, path, params, transform):
        key = (path, tuple(params.items()))
        async with self.lock:
            old = self.cache.get(key)
            if old and old.expires > self.clock():
                self.cache.move_to_end(key)
                return replace(old, cached=True)
            try:
                async with asyncio.timeout(8):
                    async with httpx.AsyncClient(timeout=6, follow_redirects=False, trust_env=False, transport=self._transport) as client:
                        self.request_count += 1
                        async with client.stream('GET', ORIGIN + path, params=params,
                                                 headers={'Authorization': 'Bearer ' + self._key, 'Accept': 'application/json'}) as response:
                            if response.status_code in (401, 403):
                                raise CourseError('authentication')
                            if response.status_code == 429:
                                raise CourseError('rate_limit')
                            if response.status_code == 404:
                                raise CourseError('not_found')
                            if response.status_code != 200:
                                raise CourseError('upstream')
                            body = bytearray()
                            async for chunk in response.aiter_bytes():
                                body.extend(chunk)
                                if len(body) > 512000:
                                    raise CourseError('schema')
                            data = transform(json.loads(body))
            except (httpx.TimeoutException, TimeoutError):
                raise CourseError('timeout') from None
            except httpx.HTTPError:
                raise CourseError('upstream') from None
            except (ValueError, TypeError, KeyError):
                raise CourseError('schema') from None
            evidence = Evidence(data, datetime.now(timezone.utc).isoformat(), self.clock() + TTL)
            self.cache[key] = evidence
            if len(self.cache) > 128:
                self.cache.popitem(last=False)
            return evidence

    async def search(self, name, limit=SEARCH_LIMIT):
        name = string(name, 100)
        if type(limit) is not int or not 1 <= limit <= 12:
            raise CourseError('schema')
        return await self._read('/api/course/', {'q': name, 'page': 1, 'page_size': limit},
                                lambda raw: page(raw, limit, course))

    async def detail(self, course_id):
        course_id = integer(course_id, 1)
        def validate(raw):
            data = course(raw, True)
            if data['id'] != course_id:
                raise CourseError('schema')
            return data
        return await self._read(f'/api/course/{course_id}', {}, validate)

    async def reviews(self, course_id):
        course_id = integer(course_id, 1)
        return await self._read(f'/api/course/{course_id}/review',
                                {'order_by': 'created_at', 'page': 1, 'page_size': REVIEW_LIMIT},
                                lambda raw: page(raw, REVIEW_LIMIT, lambda item: review(item, course_id)))
