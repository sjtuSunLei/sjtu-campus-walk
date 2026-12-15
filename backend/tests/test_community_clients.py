"""Read-only client boundaries for course and community data."""
import asyncio

import httpx

from backend.course_client import CourseClient, CourseError, course, review
from backend.tests.course_fixtures import SyntheticCommunity, raw_course, raw_reviews
from backend.tests.isolation import IsolatedAsyncTestCase
from backend.tests.water_fixtures import SyntheticWater, raw_search
from backend.water_client import WaterClient, WaterError, search_page


class CommunityClientTests(IsolatedAsyncTestCase):
    async def test_course_errors_are_typed_and_secrets_are_redacted(self):
        with self.assertRaises(CourseError) as error:
            await CourseClient().search('test')
        self.assertEqual(error.exception.code, 'configuration')
        for status, expected in [
            (401, 'authentication'), (429, 'rate_limit'), (404, 'not_found'), (500, 'upstream'),
        ]:
            client = CourseClient('synthetic', transport=httpx.MockTransport(
                lambda _: httpx.Response(status, json={'error': 'SECRET'})))
            with self.assertRaises(CourseError) as error:
                await client.search('test')
            self.assertEqual(error.exception.code, expected)
            self.assertNotIn('SECRET', str(error.exception))

    async def test_course_paths_cache_and_validation(self):
        fixture = SyntheticCommunity()
        client = fixture.client()
        await asyncio.gather(client.search('合成线性代数'), client.search('合成线性代数'))
        self.assertEqual(len(fixture.calls), 1)
        await client.detail(903)
        await client.reviews(903)
        self.assertEqual(fixture.calls[-1][1], {
            'order_by': 'created_at', 'page': '1', 'page_size': '5',
        })
        for identity in ('https://evil.invalid', '../auth/me', -1, True):
            with self.assertRaises(CourseError):
                await client.detail(identity)
        with self.assertRaises(CourseError):
            await client._read('/api/auth/me', {}, lambda value: value)
        for field in ('id', 'name', 'code', 'main_teacher', 'rating'):
            raw = raw_course()
            del raw[field]
            with self.assertRaises(CourseError):
                course(raw, True)
        with self.assertRaises(CourseError):
            review(raw_reviews()[0], 99)
        self.assertEqual(review(raw_reviews()[0], 901)['score'], 'A')

    async def test_water_errors_parsing_cookie_and_cache_are_bounded(self):
        with self.assertRaises(WaterError) as error:
            await WaterClient().search('test')
        self.assertEqual(error.exception.code, 'configuration')
        for status, expected in [
            (401, 'authentication'), (429, 'rate_limit'), (404, 'not_found'), (500, 'upstream'),
        ]:
            client = WaterClient('synthetic-cookie', transport=httpx.MockTransport(
                lambda _: httpx.Response(status, json={'error': 'SECRET'})))
            with self.assertRaises(WaterError) as error:
                await client.search('test')
            self.assertEqual(error.exception.code, expected)
            self.assertNotIn('SECRET', str(error.exception))
        with self.assertRaises(WaterError):
            await WaterClient('bad\x00cookie').search('test')
        page = search_page(raw_search())
        self.assertEqual([item['id'] for item in page['items']], [321, 322, 323])
        self.assertNotIn('<b>', page['items'][1]['title'])
        fixture = SyntheticWater()
        client = fixture.client(clock=lambda: 100.0)
        await asyncio.gather(client.search('食堂'), client.search('食堂'))
        self.assertEqual(len(fixture.calls), 1)

    async def test_full_cookie_header_is_sent_unchanged(self):
        seen = []
        header = '_t=synthetic-token; _forum_session=synthetic-session; keepalive=synthetic'
        client = WaterClient(
            cookie_header=header,
            transport=httpx.MockTransport(lambda request: (
                seen.append(request.headers['Cookie'])
                or httpx.Response(200, json=raw_search())
            )),
        )
        result = await client.search('食堂')
        self.assertEqual(result.data['items'][0]['id'], 321)
        self.assertEqual(seen, [header])
