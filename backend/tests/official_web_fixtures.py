"""Synthetic official websites for isolated adapter tests."""
import httpx

from backend.official_web import OfficialWebClient


class SyntheticOfficialWeb:
    def __init__(self):
        self.calls = []
        self.status = None
        self.content_type = 'text/html; charset=utf-8'

    def handle(self, request):
        self.calls.append(str(request.url))
        if self.status:
            return httpx.Response(
                self.status,
                headers={'content-type': self.content_type},
                content='<html><title>SECRET</title>官网暂时不可用</html>',
            )
        if request.method != 'GET':
            return httpx.Response(405)
        if str(request.url) in (
            'https://www.lib.sjtu.edu.cn/',
            'https://www.lib.sjtu.edu.cn/fresh/xinsheng.html',
        ):
            return httpx.Response(
                200,
                headers={'content-type': self.content_type},
                text=(
                    '<html><head><title>上海交通大学图书馆</title></head><body>'
                    '<a href="/service/loan.htm">图书借阅规则</a>'
                    '<a href="https://evil.invalid/secret">外部链接</a>'
                    '</body></html>'
                ),
            )
        if str(request.url) == 'https://www.lib.sjtu.edu.cn/service/loan.htm':
            return httpx.Response(
                200,
                headers={'content-type': self.content_type},
                text=(
                    '<html><head><title>图书借阅规则</title>'
                    '<meta name="publishdate" content="2026-09-01"></head><body>'
                    '<p>计划内本科生外借周期为30天，可以续借，每次续借30天。</p>'
                    '<p>特殊馆藏以馆员说明为准。</p>'
                    '</body></html>'
                ),
            )
        return httpx.Response(404, headers={'content-type': self.content_type}, text='not found')

    def client(self, **kwargs):
        return OfficialWebClient(
            transport=httpx.MockTransport(self.handle),
            **kwargs,
        )
