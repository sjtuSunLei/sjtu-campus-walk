import asyncio
import json
import unittest
from backend.tests.isolation import IsolatedTestCase, IsolatedAsyncTestCase
from backend.tests.test_provider import TEST_PERSONA, TestProvider

import httpx
from fastapi.testclient import TestClient

from backend.chat import ChatBusy, ChatService, RequestIdConflict
from backend.main import create_app
from backend.models import ChatRequest
from backend.providers import CompatibleProvider, LLMSettings, ProviderError, make_provider


def payload(session="session-a", message="学习方法", **extra):
    return {
        "session_id": session, "npc_id": "senior_guide", "message": message,
        "profile": {
            "nickname": "小禾", "identity": "student",
            "college": "电子信息与电气工程学院", "major": "工科试验班",
            "interests": "摄影", "concern": "时间管理",
        },
        **extra,
    }


class CaptureProvider:
    name = "openai_compatible"

    def __init__(self):
        self.calls = []
        self.fail = False

    async def complete(self, messages):
        context = json.loads(messages[1]["content"])
        structured = context.get("type") in {
            "teacher_course_review_summary", "course_review_summary", "shuiyuan_summary",
            "official_campus_summary", "library_controlled_answer", "roommate_controlled_answer",
        }
        if self.fail:
            if not structured:
                self.calls.append(messages)
            raise ProviderError("测试服务不可用")
        if structured:
            # Exercise the server-owned fallback; production always calls the configured model.
            return "invalid test summary"
        self.calls.append(messages)
        return "测试回复"

    async def tool_turn(self, messages, tools):
        reply = await self.complete(messages)
        state = json.loads(messages[1]["content"])
        payload = {"reply": reply, "claims": []}
        if state.get("persona") is None:
            payload["persona"] = TEST_PERSONA
        return {
            "role": "assistant",
            "content": json.dumps(payload, ensure_ascii=False),
            "tool_calls": [],
        }


class FailingChat:
    def __init__(self, error):
        self.error = error

    async def chat(self, request):
        raise self.error


class ApiTests(IsolatedTestCase):
    def test_health_and_model_chat(self):
        with TestClient(create_app(TestProvider())) as client:
            self.assertEqual(client.get("/api/health").json(), {"status": "ok", "provider": "openai_compatible", "grounded": False})
            response = client.post("/api/chat", json=payload())
            self.assertEqual(response.status_code, 200)
            body = response.json()
            self.assertEqual(body["session_id"], "session-a")
            self.assertEqual(body["npc_id"], "senior_guide")
            self.assertEqual(body["provider"], "openai_compatible")
            self.assertIs(body["grounded"], False)
            self.assertIn("工科试验班", body["reply"])

    def test_profile_and_prompt_reach_provider_context(self):
        provider = CaptureProvider()
        with TestClient(create_app(provider)) as client:
            client.post("/api/chat", json=payload())
        messages = provider.calls[0]
        self.assertIn("不是真实学生", messages[0]["content"])
        self.assertIn("可以通过后端工具查询", messages[0]["content"])
        profile = json.loads(messages[1]["content"])["profile"]
        self.assertEqual(profile, payload()["profile"])

    def test_same_question_has_substantively_different_major_advice(self):
        majors = ("计算机科学与技术", "材料科学与工程")
        replies = []
        with TestClient(create_app(TestProvider())) as client:
            for index, major in enumerate(majors):
                request = payload(session=f"major-{index}", message="怎样适应大学学习？")
                request["profile"]["major"] = major
                response = client.post("/api/chat", json=request)
                self.assertEqual(response.status_code, 200)
                body = response.json()
                self.assertEqual(body["provider"], "openai_compatible")
                self.assertIs(body["grounded"], False)
                replies.append(body["reply"].replace(major, "<专业>"))
        # Changing only the echoed major must not satisfy personalization.
        self.assertNotEqual(*replies)
        self.assertIn("调试记录", replies[0])
        self.assertIn("预期输出", replies[0])
        self.assertNotIn("调试记录", replies[1])
        self.assertIn("结构、性能与加工条件", replies[1])
        self.assertIn("观察结果", replies[1])
        self.assertNotIn("结构、性能与加工条件", replies[0])

    def test_free_text_software_major_uses_computing_advice(self):
        request = payload(message="怎样适应大学学习？")
        request["profile"]["major"] = "软件工程（尚未确定方向）"
        with TestClient(create_app(TestProvider())) as client:
            response = client.post("/api/chat", json=request)
        self.assertEqual(response.status_code, 200)
        self.assertIn("调试记录", response.json()["reply"])

    def test_unknown_major_uses_interests_and_concern_without_curriculum_claims(self):
        request = payload(message="怎样适应大学学习？")
        request["profile"].update(major="尚未分流的跨学科方向", interests="合唱", concern="学习与休息的平衡")
        with TestClient(create_app(TestProvider())) as client:
            response = client.post("/api/chat", json=request)
        self.assertEqual(response.status_code, 200)
        reply = response.json()["reply"]
        for phrase in ("合唱", "学习与休息的平衡", "不按具体培养方案"):
            self.assertIn(phrase, reply)
        self.assertNotIn("调试记录", reply)
        self.assertNotIn("结构、性能与加工条件", reply)

    def test_sessions_are_isolated(self):
        with TestClient(create_app(TestProvider())) as client:
            client.post("/api/chat", json=payload(message="我正在练习独特的番茄学习法"))
            a = client.post("/api/chat", json=payload(message="刚才聊了什么？")).json()
            b = client.post("/api/chat", json=payload(session="session-b", message="刚才聊了什么？")).json()
            self.assertIn("番茄学习法", a["reply"])
            self.assertNotIn("番茄学习法", b["reply"])
            self.assertIn("还没有", b["reply"])

    def test_memory_is_limited_to_ten_complete_turns(self):
        provider = CaptureProvider()
        app = create_app(provider)
        with TestClient(app) as client:
            for index in range(12):
                self.assertEqual(client.post("/api/chat", json=payload(message=f"学习问题-{index}")).status_code, 200)
            history = list(app.state.chat.conversations[("session-a", "senior_guide")].history)
            self.assertEqual(len(history), 20)
            self.assertEqual(history[0]["content"], "学习问题-2")
            self.assertEqual([m["role"] for m in history], ["user", "assistant"] * 10)
            self.assertEqual(len(provider.calls[-1]), 23)  # prompt + profile + 20 history + current

    def test_idempotent_retry_and_conflicting_request(self):
        provider = CaptureProvider()
        with TestClient(create_app(provider)) as client:
            request = payload(request_id="retry-1")
            first = client.post("/api/chat", json=request)
            second = client.post("/api/chat", json=request)
            self.assertEqual(first.json(), second.json())
            self.assertEqual(len(provider.calls), 1)
            self.assertEqual(client.post("/api/chat", json=payload(message="改了内容", request_id="retry-1")).status_code, 409)

    def test_public_error_mapping_does_not_classify_internal_exceptions(self):
        cases = [
            (RequestIdConflict("internal detail"), 409, "重试内容与原消息不一致，请重新发送。"),
            (ChatBusy("internal detail"), 503, "当前聊天较多，请稍后重试。"),
            (ValueError("internal detail"), 500, "回答生成失败，请稍后重试。"),
            (RuntimeError("internal detail"), 500, "回答生成失败，请稍后重试。"),
        ]
        for error, status, detail in cases:
            with self.subTest(error=type(error).__name__):
                app = create_app(CaptureProvider())
                with TestClient(app) as client:
                    app.state.chat = FailingChat(error)
                    if isinstance(error, (ValueError, RuntimeError)):
                        with self.assertLogs("backend.main", level="ERROR"):
                            response = client.post("/api/chat", json=payload())
                    else:
                        response = client.post("/api/chat", json=payload())
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["detail"], detail)
                self.assertNotIn("internal detail", response.text)

    def test_provider_failure_does_not_pollute_history(self):
        provider = CaptureProvider()
        app = create_app(provider)
        with TestClient(app) as client:
            provider.fail = True
            self.assertEqual(client.post("/api/chat", json=payload(request_id="retry-1")).status_code, 502)
            self.assertEqual(len(app.state.chat.conversations[("session-a", "senior_guide")].history), 0)
            provider.fail = False
            self.assertEqual(client.post("/api/chat", json=payload(request_id="retry-1")).status_code, 200)
            self.assertEqual(len(app.state.chat.conversations[("session-a", "senior_guide")].history), 2)

    def test_removed_club_id_rejected_before_provider_or_session(self):
        provider = CaptureProvider()
        app = create_app(provider)
        with TestClient(app) as client:
            request = payload(npc_id="club_representative", request_id="removed-role")
            for _ in range(2):
                response = client.post("/api/chat", json=request)
                self.assertEqual(response.status_code, 422)
                self.assertTrue(any(error["loc"] == ["body", "npc_id"]
                                    for error in response.json()["detail"]))
            self.assertEqual(provider.calls, [])
            self.assertEqual(len(app.state.chat.conversations), 0)

    def test_gate_guard_is_local_ui_only_and_never_calls_provider(self):
        provider = CaptureProvider()
        app = create_app(provider)
        with TestClient(app) as client:
            response = client.post("/api/chat", json=payload(
                npc_id="gate_guard", message="谁都可以进校吗？", request_id="gate-local"))
        self.assertEqual(response.status_code, 422)
        self.assertEqual(provider.calls, [])
        self.assertEqual(len(app.state.chat.conversations), 0)

    def test_validation_and_other_npcs_rejected(self):
        with TestClient(create_app(TestProvider())) as client:
            self.assertEqual(client.post("/api/chat", json=payload(npc_id="official_notice", message="校园卡丢了怎么办")).status_code, 200)
            self.assertEqual(client.post("/api/chat", json=payload(npc_id="gate_guard", message="今天校门忙吗")).status_code, 422)
            for change in ({"message": "  "}, {"npc_id": "club_representative"}, {"session_id": "bad id"}, {"message": "x" * 1001}, {"profile": {"nickname": "x", "major": " "}}):
                self.assertEqual(client.post("/api/chat", json=payload(**change)).status_code, 422)
            incomplete = payload(world_context={"place": "中院", "activity": "整理笔记", "game_day": 1})
            self.assertEqual(client.post("/api/chat", json=incomplete).status_code, 422)

    def test_official_facts_are_not_invented_without_evidence(self):
        with TestClient(create_app(TestProvider())) as client:
            for major in ("工科试验班", "计算机科学与技术", "材料科学与工程"):
                with self.subTest(major=major):
                    request = payload(message="图书馆几点开放？")
                    request["profile"]["major"] = major
                    reply = client.post("/api/chat", json=request).json()["reply"]
                    self.assertIn("当前尚未接入这类官方政策资料，建议以学校官方信息为准", reply)

    def test_restart_has_no_history(self):
        with TestClient(create_app(TestProvider())) as client:
            client.post("/api/chat", json=payload(message="我的独特问题"))
        with TestClient(create_app(TestProvider())) as client:
            reply = client.post("/api/chat", json=payload(message="刚才的问题呢")).json()["reply"]
            self.assertIn("还没有", reply)


class ServiceTests(IsolatedAsyncTestCase):
    async def test_session_capacity_evicts_oldest_idle(self):
        service = ChatService(TestProvider(), max_sessions=2)
        for session in ("a", "b", "c"):
            await service.chat(ChatRequest(**payload(session=session)))
        self.assertEqual(set(service.conversations), {("b", "senior_guide"), ("c", "senior_guide")})

    async def test_request_conflict_and_busy_use_dedicated_exceptions(self):
        service = ChatService(TestProvider(), max_sessions=1)
        await service.chat(ChatRequest(**payload(session="a", request_id="retry-1")))
        with self.assertRaises(RequestIdConflict):
            await service.chat(ChatRequest(**payload(session="a", message="改了内容", request_id="retry-1")))

        conversation = service.conversation(ChatRequest(**payload(session="a")))
        await conversation.lock.acquire()
        try:
            with self.assertRaises(ChatBusy):
                await service.chat(ChatRequest(**payload(session="b")))
        finally:
            conversation.lock.release()

    async def test_concurrent_same_session_keeps_ordered_pairs(self):
        class SlowProvider(CaptureProvider):
            async def complete(self, messages):
                await asyncio.sleep(.01)
                return await super().complete(messages)
        provider = SlowProvider()
        service = ChatService(provider)
        await asyncio.gather(*(service.chat(ChatRequest(**payload(message=f'学习建议-{i}'))) for i in range(3)))
        self.assertEqual([len(m) for m in provider.calls], [3, 5, 7])

    async def test_compatible_provider_wire_format(self):
        seen = []
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json={"choices": [{"message": {"content": "真实接口格式的测试替身"}}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = make_provider(LLMSettings("https://provider.example/v1/", "test-only-key", "demo-model"), client)
            reply = await provider.complete([{"role": "user", "content": "你好"}])
        self.assertEqual(provider.name, "openai_compatible")
        self.assertEqual(reply, "真实接口格式的测试替身")
        self.assertEqual(str(seen[0].url), "https://provider.example/v1/chat/completions")
        self.assertEqual(seen[0].headers["authorization"], "Bearer test-only-key")
        self.assertEqual(json.loads(seen[0].content)["model"], "demo-model")

    async def test_compatible_provider_tool_turn_wire_format(self):
        seen = []
        message = {
            "role": "assistant", "content": None,
            "tool_calls": [{
                "id": "call-1", "type": "function",
                "function": {"name": "search_courses", "arguments": '{"query":"高数"}'},
            }],
        }
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json={"choices": [{"message": message}]})
        tools = [{"type": "function", "function": {"name": "search_courses", "parameters": {"type": "object"}}}]
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = CompatibleProvider(
                LLMSettings("https://provider.example/v1", "test-only-key", "demo-model"), client)
            result = await provider.tool_turn([{"role": "user", "content": "查高数"}], tools)
        self.assertEqual(result, message)
        request = json.loads(seen[0].content)
        self.assertEqual(request["tool_choice"], "auto")
        self.assertEqual(request["tools"], tools)
        self.assertEqual(request["max_tokens"], 900)

    async def test_missing_config_fails_and_remote_errors_are_redacted(self):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(401, text="test-only-secret"))) as client:
            with self.assertRaises(ProviderError) as missing:
                make_provider(LLMSettings(model="partial"), client)
            self.assertIn("LLM_API_KEY", str(missing.exception))
            real = CompatibleProvider(LLMSettings("https://provider.example/v1", "test-only-secret", "model"), client)
            with self.assertRaises(ProviderError) as result:
                await real.complete([])
            self.assertNotIn("test-only-secret", str(result.exception))


if __name__ == "__main__":
    unittest.main()
