"""Isolation lifecycle/production loading checks, synthetic settings, no live API."""
import asyncio
import io
import os
import socket
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

import httpx
from dotenv import load_dotenv as actual_load_dotenv
from fastapi.testclient import TestClient

from backend import main
from backend.chat import ChatService
from backend.providers import LLMSettings, ProviderError
from backend.tests.isolation import ExternalNetworkBlocked, IsolatedTestCase, IsolatedAsyncTestCase, isolated_test_environment
from backend.tests.test_provider import TestProvider
from backend.tests.test_knowledge import temporary_workspace


class IsolationTests(IsolatedTestCase):
    def test_defaults_require_model_configuration_and_do_not_create_mock(self):
        self.assertEqual(LLMSettings.from_env(), LLMSettings())
        self.assertIsInstance(ChatService(TestProvider()).agent, object)
        with self.assertRaises(ProviderError):
            with TestClient(main.create_app()):
                pass
        main.load_dotenv.assert_called()
        self.assertFalse(Path(os.environ['KNOWLEDGE_DB']).exists())

    def test_hostile_environment_is_overridden_then_restored(self):
        external = {'LLM_BASE_URL': 'https://example.invalid/v1', 'LLM_API_KEY': 'synthetic-key',
                    'LLM_MODEL': 'synthetic-model'}
        with patch.dict(os.environ, external):
            before = dict(os.environ)
            original_transport = httpx.AsyncHTTPTransport.handle_async_request
            with isolated_test_environment():
                self.assertEqual(LLMSettings.from_env(), LLMSettings())
            self.assertTrue(dict(os.environ) == before, 'Environment was not restored')
            self.assertIs(httpx.AsyncHTTPTransport.handle_async_request, original_transport)

    def test_isolation_restores_environment_and_hooks_on_exception(self):
        before = dict(os.environ)
        loader = main.load_dotenv
        transport = httpx.HTTPTransport.handle_request
        with self.assertRaisesRegex(RuntimeError, 'synthetic failure'):
            with isolated_test_environment():
                os.environ['TEST_ONLY_MUTATION'] = 'remove on cleanup'
                raise RuntimeError('synthetic failure')
        self.assertTrue(dict(os.environ) == before, 'Environment was not restored')
        self.assertIs(main.load_dotenv, loader)
        self.assertIs(httpx.HTTPTransport.handle_request, transport)

    def test_httpx_urllib_and_external_sockets_block_before_connection(self):
        with httpx.Client() as client:
            for url in ('https://example.invalid', 'http://127.0.0.1:7897'):
                with self.assertRaises(ExternalNetworkBlocked):
                    client.get(url)
        with self.assertRaises(ExternalNetworkBlocked):
            urlopen('https://example.invalid', timeout=1)
        with socket.socket() as sock:
            with self.assertRaises(ExternalNetworkBlocked):
                sock.connect(('203.0.113.1', 443))
            with self.assertRaises(ExternalNetworkBlocked):
                sock.connect_ex(('203.0.113.1', 443))

    def test_synthetic_transport_and_testclient_are_allowed(self):
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={'synthetic': True}))) as client:
            self.assertEqual(client.get('https://example.invalid').json(), {'synthetic': True})
        with TestClient(main.create_app(TestProvider())) as client:
            self.assertEqual(client.get('/api/health').status_code, 200)

    def test_production_lifespan_keeps_real_dotenv_loading_and_override_false(self):
        # Keep the production lifespan unchanged, redirect ONLY this test's loader
        # to a synthetic file. No personal .env, real key, or network is involved.
        with temporary_workspace() as directory:
            path = Path(directory) / 'synthetic.env'
            path.write_text('LLM_BASE_URL=https://example.invalid/v1\nLLM_API_KEY=synthetic-only-key\nLLM_MODEL=file-model\n', encoding='utf-8')
            with patch.dict(os.environ):
                for key in ('LLM_BASE_URL', 'LLM_API_KEY', 'LLM_MODEL'):
                    os.environ.pop(key, None)
                os.environ['LLM_MODEL'] = 'synthetic-process-model'
                calls = []
                def synthetic_loader(requested, override):
                    calls.append((requested, override))
                    return actual_load_dotenv(path, override=override)
                with patch.object(main, 'load_dotenv', side_effect=synthetic_loader):
                    app = main.create_app()
                    with TestClient(app) as client:
                        self.assertEqual(client.get('/api/health').json()['provider'], 'openai_compatible')
                        self.assertEqual(app.state.chat.provider.settings.api_key, 'synthetic-only-key')
                        self.assertEqual(app.state.chat.provider.settings.model, 'synthetic-process-model')
                        self.assertIsInstance(app.state.chat.agent, object)
                self.assertEqual(calls, [(Path(main.__file__).parent / '.env', False)])

    def test_repeated_and_reversed_test_order_cleans_up_each_case(self):
        events = []
        class Changes(IsolatedTestCase):
            def test_change(self):
                self.assertEqual(os.environ['LLM_MODEL'], '')
                os.environ['LLM_MODEL'] = 'test-only-model'
                events.append('change')
        class Defaults(IsolatedTestCase):
            def test_default(self):
                self.assertEqual(LLMSettings.from_env(), LLMSettings())
                events.append('default')
        before = dict(os.environ)
        for order in ([Changes, Defaults], [Defaults, Changes], [Changes, Defaults]):
            suite = unittest.TestSuite(cls('test_change' if cls is Changes else 'test_default') for cls in order)
            result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
            self.assertTrue(result.wasSuccessful())
            self.assertTrue(dict(os.environ) == before, 'Environment was not restored')
        self.assertEqual(len(events), 6)


class AsyncIsolationTests(IsolatedAsyncTestCase):
    async def test_async_real_transport_is_blocked_and_synthetic_asgi_works(self):
        async with httpx.AsyncClient() as client:
            with self.assertRaises(ExternalNetworkBlocked):
                await client.get('https://example.invalid')
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, text='synthetic'))) as client:
            self.assertEqual((await client.get('https://example.invalid')).text, 'synthetic')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.create_app(TestProvider())), base_url='http://testserver') as client:
            self.assertEqual((await client.get('/openapi.json')).status_code, 200)
        await asyncio.sleep(0)  # The event loop remains usable.
