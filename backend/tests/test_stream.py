import json

from fastapi.testclient import TestClient

from backend.chat import ChatBusy, RequestIdConflict
from backend.main import create_app
from backend.tests.isolation import IsolatedTestCase
from backend.tests.knowledge_fixtures import Catalog
from backend.tests.test_provider import TestProvider
from backend.tests.test_chat import payload


class FailingChat:
    def __init__(self, error):
        self.error = error

    async def chat(self, request):
        raise self.error


class StreamingApiTests(IsolatedTestCase):
    def test_stream_emits_stage_delta_and_validated_done(self):
        with TestClient(create_app(TestProvider())) as client:
            response = client.post('/api/chat/stream', json=payload())
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers['content-type'].startswith('text/event-stream'))
        self.assertIn('event: stage', response.text)
        self.assertIn('event: delta', response.text)
        self.assertIn('event: done', response.text)
        done = response.text.split('event: done\ndata: ', 1)[1].split('\n\n', 1)[0]
        result = json.loads(done)
        self.assertEqual(result['session_id'], 'session-a')
        self.assertEqual(result['npc_id'], 'senior_guide')
        self.assertIn('reply', result)


class StreamingErrorMappingTests(IsolatedTestCase):
    def test_stream_uses_the_same_public_error_mapping(self):
        cases = [
            (RequestIdConflict("internal detail"), "重试内容与原消息不一致，请重新发送。"),
            (ChatBusy("internal detail"), "当前聊天较多，请稍后重试。"),
            (ValueError("internal detail"), "回答生成失败，请稍后重试。"),
            (RuntimeError("internal detail"), "回答生成失败，请稍后重试。"),
        ]
        for error, message in cases:
            with self.subTest(error=type(error).__name__):
                app = create_app(TestProvider())
                with TestClient(app) as client:
                    app.state.chat = FailingChat(error)
                    if isinstance(error, (ValueError, RuntimeError)):
                        with self.assertLogs("backend.main", level="ERROR"):
                            response = client.post("/api/chat/stream", json=payload())
                    else:
                        response = client.post("/api/chat/stream", json=payload())
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("event: done", response.text)
                self.assertIn("event: error", response.text)
                event = response.text.split("event: error\ndata: ", 1)[1].split("\n\n", 1)[0]
                self.assertEqual(json.loads(event)["message"], message)
                self.assertNotIn("internal detail", response.text)


class OfficialNoticeStreamTests(Catalog, IsolatedTestCase):
    def setUp(self):
        self.setup_catalog()
        self.addCleanup(self.temp.cleanup)

    def test_notice_stream_finds_library_rule_owned_by_another_role(self):
        class Provider:
            name = 'openai_compatible'

            def __init__(self):
                self.messages = []

            async def tool_turn(self, messages, tools):
                self.messages.append(messages)
                if len(self.messages) == 1:
                    return {
                        'role': 'assistant',
                        'content': None,
                        'tool_calls': [{
                            'id': 'notice-1',
                            'type': 'function',
                            'function': {
                                'name': 'search_official',
                                'arguments': json.dumps({'query': '借多久'}),
                            },
                        }],
                    }
                return {
                    'role': 'assistant',
                    'content': json.dumps({
                        'reply': '馆方资料列出的计划内学生外借周期为17天。',
                        'claims': [{
                            'text': '计划内学生外借周期为17天。',
                            'evidence_ids': ['test-loan'],
                        }],
                        'persona': {
                            'temperament': '认真',
                            'speech_habit': '先核对资料',
                            'private_worry': '担心漏掉限制',
                            'small_ritual': '整理公告',
                        },
                    }, ensure_ascii=False),
                    'tool_calls': [],
                }

            async def complete(self, messages):
                raise AssertionError('Agent should use tool_turn')

        provider = Provider()
        with TestClient(create_app(provider, self.factory)) as client:
            response = client.post('/api/chat/stream', json=payload(
                npc_id='official_notice',
                message='图书馆借书怎么续借？',
                request_id='notice-library',
            ))
        self.assertIn('event: delta', response.text)
        done = response.text.split('event: done\ndata: ', 1)[1].split('\n\n', 1)[0]
        result = json.loads(done)
        self.assertEqual(result['answer_status'], 'supported')
        self.assertIn('test-loan', {source['entry_id'] for source in result['sources']})
        tool_message = provider.messages[1][-1]
        self.assertEqual(tool_message['role'], 'tool')
        self.assertIn('test-loan', tool_message['content'])
