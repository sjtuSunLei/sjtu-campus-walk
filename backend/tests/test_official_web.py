"""Official website adapter boundaries and retrieval behavior."""
import httpx

from backend.official_web import (
    MAX_BYTES,
    OfficialWebClient,
    OfficialWebError,
    clean_url,
    SITES,
)
from backend.tests.isolation import IsolatedAsyncTestCase
from backend.tests.official_web_fixtures import SyntheticOfficialWeb


class OfficialWebTests(IsolatedAsyncTestCase):
    async def test_registered_sites_are_explicit_and_unique(self):
        self.assertEqual(len(SITES), 9)
        self.assertEqual(
            set(SITES),
            {'main', 'welcome', 'library', 'network', 'ourhome',
             'hospital', 'academic', 'student_affairs', 'security'},
        )
        self.assertEqual(
            len({url for site in SITES.values() for url in site.seeds}),
            sum(len(site.seeds) for site in SITES.values()),
        )

    async def test_search_and_read_registered_official_page(self):
        fixture = SyntheticOfficialWeb()
        client = fixture.client(clock=lambda: 100.0)
        first = await client.search('本科生借阅可以续借多久', 'library')
        self.assertEqual(first.data['type'], 'official_web_search')
        self.assertEqual(first.data['site'], 'library')
        self.assertGreaterEqual(len(first.data['items']), 1)
        result = next(
            item for item in first.data['items']
            if item['url'] == 'https://www.lib.sjtu.edu.cn/service/loan.htm'
        )
        self.assertEqual(result['title'], '图书借阅规则')
        self.assertEqual(result['published_at'], '2026-09-01')
        self.assertIn('30天', result['excerpt'])
        self.assertTrue(result['evidence_id'].startswith('official-web-'))
        self.assertEqual(
            result['url'],
            'https://www.lib.sjtu.edu.cn/service/loan.htm',
        )
        self.assertNotIn('https://evil.invalid/secret', fixture.calls)

        request_count = len(fixture.calls)
        cached = await client.search('本科生借阅可以续借多久', 'library')
        self.assertEqual(len(fixture.calls), request_count)
        self.assertEqual(cached.data['items'][0]['evidence_id'], result['evidence_id'])

        page = await client.read(result['evidence_id'], '本科生续借多久')
        self.assertEqual(page.data['type'], 'official_web_page')
        self.assertIn('30天', page.data['items'][0]['excerpt'])

    async def test_invalid_urls_sites_and_results_are_rejected(self):
        for value in ('http://www.lib.sjtu.edu.cn/', 'https://evil.invalid/',
                      'https://www.lib.sjtu.edu.cn/a.js',
                      'https://www.lib.sjtu.edu.cn:8443/'):
            with self.assertRaises(OfficialWebError) as error:
                clean_url(value, SITES['library'])
            self.assertEqual(error.exception.code, 'unsafe_url')

        client = OfficialWebClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text='')),
        )
        with self.assertRaises(OfficialWebError):
            await client.search('图书借阅', 'unknown')
        with self.assertRaises(OfficialWebError):
            await client.read('official-web-0000000000000000', '图书借阅')

    async def test_remote_errors_are_typed_and_redacted(self):
        for status, expected in [
            (404, 'not_found'),
            (429, 'rate_limit'),
            (500, 'upstream'),
        ]:
            fixture = SyntheticOfficialWeb()
            fixture.status = status
            with self.assertRaises(OfficialWebError) as error:
                await fixture.client().search('图书借阅', 'library')
            self.assertEqual(error.exception.code, expected)
            self.assertNotIn('SECRET', str(error.exception))

    async def test_content_type_redirect_and_size_limits(self):
        unsupported = SyntheticOfficialWeb()
        unsupported.content_type = 'image/png'
        with self.assertRaises(OfficialWebError) as error:
            await unsupported.client().search('图书借阅', 'library')
        self.assertEqual(error.exception.code, 'schema')

        redirect = OfficialWebClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    302,
                    headers={'location': 'https://evil.invalid/secret'},
                )
            ),
        )
        with self.assertRaises(OfficialWebError) as error:
            await redirect.search('图书借阅', 'library')
        self.assertEqual(error.exception.code, 'unsafe_url')

        oversized = OfficialWebClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    headers={'content-type': 'text/html'},
                    content=b'x' * (MAX_BYTES + 1),
                )
            ),
        )
        with self.assertRaises(OfficialWebError) as error:
            await oversized.search('图书借阅', 'library')
        self.assertEqual(error.exception.code, 'too_large')
