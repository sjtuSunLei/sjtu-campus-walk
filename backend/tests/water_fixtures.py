"""Synthetic Shuiyuan search responses; never uses a network transport."""
import httpx

from backend.water_client import WaterClient


def raw_search():
    return {
        'topics': [
            {'id': 321, 'title': '校园卡丢了怎么补办', 'created_at': '2026-11-01T10:00:00Z'},
            {'id': 322, 'title': '新生食堂避雷与推荐', 'fancy_title': '<b>新生食堂</b>避雷与推荐'},
            {'id': 323, 'title': '选课经验交流'},
        ],
        'posts': [
            {'topic_id': 321, 'blurb': '先去 <b>一餐</b> 服务台问一下，记得带证件。', 'username': 'DO_NOT_FORWARD'},
            {'topic_id': 322, 'blurb': '一餐二楼选择很多，高峰时段人会比较多。'},
            {'topic_id': 323, 'blurb': '建议先看课程介绍，再问学长学姐。'},
        ],
    }


class SyntheticWater:
    def __init__(self):
        self.calls = []
        self.status = None
        self.fail_once = False

    def handle(self, request):
        assert request.method == 'GET'
        assert request.url.host == 'shuiyuan.sjtu.edu.cn'
        assert request.url.path == '/search.json'
        assert request.headers['Cookie'] == '_t=synthetic-cookie'
        self.calls.append(dict(request.url.params))
        if self.fail_once:
            self.fail_once = False
            return httpx.Response(429, json={'error': 'synthetic retry'})
        if self.status:
            return httpx.Response(self.status, json={'error': 'synthetic'})
        return httpx.Response(200, json=raw_search())

    def client(self, **kwargs):
        return WaterClient('synthetic-cookie', transport=httpx.MockTransport(self.handle), **kwargs)
