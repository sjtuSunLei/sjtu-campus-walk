"""Per-test configuration/network isolation, never imported by production code."""
import http.client
import ipaddress
import os
import socket
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx

TEST_ENV = {
    'COURSE_COMMUNITY_API_KEY': '',
    'SHUIYUAN_COOKIE_T': '',
    'LLM_BASE_URL': '', 'LLM_API_KEY': '', 'LLM_MODEL': '',
    # Do not accidentally open a developer's runtime database when not injected.
    'KNOWLEDGE_DB': str(Path(__file__).with_name('not-a-runtime-database.sqlite3')),
}


class ExternalNetworkBlocked(RuntimeError):
    """Fail before sending requests; never echo addresses, headers or keys."""


def block_transport(*args, **kwargs):
    raise ExternalNetworkBlocked('Automatic tests require TestClient or an explicit in-memory transport')


async def block_async_transport(*args, **kwargs):
    block_transport()


def guarded_connect(original):
    def connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            try:
                loopback = ipaddress.ip_address(address[0]).is_loopback
            except (ValueError, TypeError):
                loopback = False
            if not loopback:
                raise ExternalNetworkBlocked('External sockets are disabled in automatic tests')
        # Windows event-loop/socketpair machinery can require local sockets.
        return original(sock, address)
    return connect


@contextmanager
def isolated_test_environment():
    from backend import main
    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, TEST_ENV))
        # Patch the application's imported alias, before lifespan starts. Do not
        # read the personal file even when every Provider was explicitly injected.
        stack.enter_context(patch.object(main, 'load_dotenv', return_value=False))
        stack.enter_context(patch.object(httpx.HTTPTransport, 'handle_request', block_transport))
        stack.enter_context(patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', block_async_transport))
        # Also block urllib/http.client, including requests routed via localhost
        # proxies. TestClient, ASGITransport and MockTransport bypass these hooks.
        stack.enter_context(patch.object(http.client.HTTPConnection, 'connect', block_transport))
        stack.enter_context(patch.object(http.client.HTTPSConnection, 'connect', block_transport))
        stack.enter_context(patch.object(socket.socket, 'connect', guarded_connect(socket.socket.connect)))
        stack.enter_context(patch.object(socket.socket, 'connect_ex', guarded_connect(socket.socket.connect_ex)))
        yield


class _IsolatedRun:
    def run(self, result=None):
        # Includes setUp/tearDown, async phases and cleanups, even on failure.
        with isolated_test_environment():
            return super().run(result)


class IsolatedTestCase(_IsolatedRun, unittest.TestCase):
    pass


class IsolatedAsyncTestCase(_IsolatedRun, unittest.IsolatedAsyncioTestCase):
    pass
