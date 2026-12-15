import json
from collections import deque

from backend.chat import ChatService
from backend.agent import AGENT_RULES, PROMPT_ROOT, ROLE_PROMPTS
from backend.natural_answer import clean_summary
from backend.models import AnswerSource, ChatRequest
from backend.providers import ProviderError
from backend.tests.course_fixtures import SyntheticCommunity
from backend.tests.isolation import IsolatedAsyncTestCase, IsolatedTestCase
from backend.tests.knowledge_fixtures import Catalog
from backend.tests.official_web_fixtures import SyntheticOfficialWeb
from backend.tests.test_chat import payload
from backend.tests.test_provider import TEST_PERSONA, TestProvider


class AgentProvider:
    name = 'openai_compatible'

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def tool_turn(self, messages, tools):
        self.calls.append((messages, tools))
        response = self.responses.pop(0)
        if response.get('content') and not response.get('tool_calls'):
            parsed = json.loads(response['content'])
            state = json.loads(messages[1]['content'])
            if state.get('persona') is None and 'persona' not in parsed:
                parsed['persona'] = TEST_PERSONA
                response = {**response, 'content': json.dumps(parsed, ensure_ascii=False)}
        return response

    async def complete(self, messages):
        raise AssertionError('Agent should use tool_turn')


class AgentTests(IsolatedAsyncTestCase):
    def service(self, provider, official_web_client=None):
        community = SyntheticCommunity()
        return ChatService(
            provider, course_client=community.client(),
            official_web_client=official_web_client,
        ), community

    async def test_model_chooses_teacher_tool_and_returns_server_sources(self):
        provider = AgentProvider([
            {
                'role': 'assistant', 'content': None,
                'tool_calls': [{
                    'id': 'call-1', 'type': 'function',
                    'function': {
                        'name': 'search_teacher_reviews',
                        'arguments': json.dumps({'teacher': '合成陈'}),
                    },
                }],
            },
            {
                'role': 'assistant',
                'content': json.dumps({
                    'reply': '学生认为这位老师讲解清楚，但作业需要时间。',
                    'claims': [{
                        'text': '学生认为讲解清楚但作业需要投入时间。',
                        'evidence_ids': ['course-901', 'review-9011'],
                    }],
                }, ensure_ascii=False),
                'tool_calls': [],
            },
        ])
        service, community = self.service(provider)
        result = await service.chat(ChatRequest(**payload(message='帮我查合成陈老师风评')))
        self.assertEqual(result.answer_type, 'agent_answer')
        self.assertEqual(result.expression_path, 'agent_tools')
        self.assertEqual(result.answer_status, 'partial')
        self.assertEqual(result.evidence_claims[0].evidence_ids, ['course-901', 'review-9011'])
        self.assertTrue(result.sources)
        self.assertEqual(len(community.calls), 8)
        tool_message = provider.calls[1][0][-1]
        self.assertEqual(tool_message['role'], 'tool')
        self.assertIn('teacher_reviews', tool_message['content'])

    async def test_social_switch_is_decided_without_using_old_tool_results(self):
        provider = AgentProvider([{
            'role': 'assistant',
            'content': json.dumps({
                'reply': '谢谢你告诉我。我会把你当作朋友，继续陪你聊校园生活。',
                'claims': [],
            }, ensure_ascii=False),
            'tool_calls': [],
        }])
        service, community = self.service(provider)
        request = ChatRequest(**payload(message='其实我喜欢你', request_id='agent-social'))
        result = await service.chat(request)
        self.assertEqual(await service.chat(request), result)
        self.assertIsNone(result.answer_type)
        self.assertEqual(result.answer_status, 'ungrounded')
        self.assertIn('朋友', result.reply)
        self.assertEqual(community.calls, [])
        self.assertEqual(len(provider.calls), 1)

    async def test_question_then_confession_keeps_context_without_replaying_research(self):
        provider = AgentProvider([
            {
                'role': 'assistant', 'content': None,
                'tool_calls': [{
                    'id': 'call-course', 'type': 'function',
                    'function': {
                        'name': 'search_teacher_reviews',
                        'arguments': json.dumps({'teacher': '合成陈'}),
                    },
                }],
            },
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '大家主要提到讲解清楚，但作业要留时间。',
                    'claims': [{
                        'text': '学生认为讲解清楚，作业需要投入时间。',
                        'evidence_ids': ['course-901', 'review-9011'],
                    }],
                }, ensure_ascii=False),
            },
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '等一下，这句比课程评价难接多了。我有点意外，但谢谢你认真告诉我。',
                    'claims': [],
                }, ensure_ascii=False),
            },
        ])
        service, community = self.service(provider)
        await service.chat(ChatRequest(**payload(message='帮我查合成陈老师风评')))
        calls_before = len(community.calls)
        result = await service.chat(ChatRequest(**payload(message='其实我喜欢你')))

        self.assertIsNone(result.answer_type)
        self.assertEqual(result.answer_status, 'ungrounded')
        self.assertIn('意外', result.reply)
        self.assertEqual(len(community.calls), calls_before)
        messages = provider.calls[-1][0]
        self.assertEqual(messages[-3]['content'], '帮我查合成陈老师风评')
        self.assertEqual(messages[-2]['content'], '大家主要提到讲解清楚，但作业要留时间。')
        self.assertEqual(messages[-1]['content'], '其实我喜欢你')

    async def test_agent_exposes_only_role_tools(self):
        provider = AgentProvider([])
        service, _ = self.service(provider)
        senior = {tool['function']['name'] for tool in service.agent.tools_for('senior_guide')}
        library = {tool['function']['name'] for tool in service.agent.tools_for('library_assistant')}
        roommate = {tool['function']['name'] for tool in service.agent.tools_for('roommate')}
        notice = {tool['function']['name'] for tool in service.agent.tools_for('official_notice')}
        canteen = {tool['function']['name'] for tool in service.agent.tools_for('canteen_staff')}
        repair = {tool['function']['name'] for tool in service.agent.tools_for('repair_worker')}
        self.assertIn('search_courses', senior)
        self.assertNotIn('search_courses', library)
        self.assertNotIn('search_official', senior)
        self.assertEqual(roommate, set())
        self.assertEqual(library, set())
        self.assertEqual(canteen, set())
        self.assertEqual(repair, set())
        self.assertEqual(
            notice,
            {'search_official', 'search_official_web', 'read_official_page'},
        )

    async def test_notice_npc_can_choose_official_site_tool(self):
        fixture = SyntheticOfficialWeb()
        provider = AgentProvider([
            {
                'role': 'assistant', 'content': None,
                'tool_calls': [{
                    'id': 'call-web', 'type': 'function',
                    'function': {
                        'name': 'search_official_web',
                        'arguments': json.dumps({
                            'query': '本科生图书借阅可以续借多久',
                            'site': 'library',
                        }, ensure_ascii=False),
                    },
                }],
            },
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '学校图书馆页面写明，计划内本科生外借周期为30天。',
                    'claims': [{
                        'text': '计划内本科生外借周期为30天。',
                        'evidence_ids': ['official-web-placeholder'],
                    }],
                }, ensure_ascii=False),
            },
        ])
        service, _ = self.service(provider, fixture.client())
        request = ChatRequest(**payload(
            npc_id='official_notice',
            message='本科生图书借阅可以续借多久',
        ))

        original_tool_turn = provider.tool_turn

        async def replace_evidence_id(messages, tools):
            response = await original_tool_turn(messages, tools)
            if response.get('content') and not response.get('tool_calls'):
                payload_value = json.loads(response['content'])
                if payload_value.get('claims'):
                    tool_message = next(
                        item for item in reversed(messages) if item.get('role') == 'tool'
                    )
                    result = json.loads(tool_message['content'])
                    payload_value['claims'][0]['evidence_ids'] = [
                        result['items'][0]['evidence_id']
                    ]
                    response = {
                        **response,
                        'content': json.dumps(payload_value, ensure_ascii=False),
                    }
            return response

        provider.tool_turn = replace_evidence_id
        result = await service.chat(request)
        self.assertEqual(result.answer_status, 'supported')
        self.assertTrue(result.grounded)
        self.assertEqual(result.sources[0].source_type, 'official')
        self.assertEqual(result.sources[0].kind, 'official_web')
        self.assertIn('30天', result.reply)

    async def test_model_failure_is_connection_error_without_rule_fallback(self):
        class OfflineProvider:
            name = 'openai_compatible'

            async def tool_turn(self, messages, tools):
                raise ProviderError('暂时无法连接模型服务，请稍后重试。')

        service, community = self.service(OfflineProvider())
        request = ChatRequest(**payload(message='其实我喜欢你'))
        with self.assertRaisesRegex(ProviderError, '无法连接模型服务'):
            await service.chat(request)
        conversation = service.conversations[(request.session_id, request.npc_id)]
        self.assertEqual(conversation.history, deque())
        self.assertEqual(community.calls, [])

    async def test_grounding_validation_failure_returns_natural_fallback(self):
        class BadGroundingProvider:
            name = 'openai_compatible'

            def __init__(self):
                self.calls = 0

            async def tool_turn(self, messages, tools):
                self.calls += 1
                if self.calls == 1:
                    return {
                        'role': 'assistant', 'content': None,
                        'tool_calls': [{
                            'id': 'bad-1', 'type': 'function',
                            'function': {
                                'name': 'search_official_web',
                                'arguments': json.dumps({
                                    'query': '本科生图书借阅可以续借多久',
                                    'site': 'library',
                                }, ensure_ascii=False),
                            },
                        }],
                    }
                evidence = json.loads(next(
                    item['content'] for item in reversed(messages)
                    if item.get('role') == 'tool'))
                evidence_id = evidence['items'][0]['evidence_id']
                return {
                    'role': 'assistant', 'tool_calls': [],
                    'content': json.dumps({
                        'reply': '计划内本科生外借周期是31天。',
                        'claims': [{
                            'text': '计划内本科生外借周期是31天。',
                            'evidence_ids': [evidence_id],
                        }],
                        'persona': TEST_PERSONA,
                    }, ensure_ascii=False),
                }

            async def complete(self, messages):
                raise AssertionError('Agent should use tool_turn')

        provider = BadGroundingProvider()
        fixture = SyntheticOfficialWeb()
        service, _ = self.service(provider, fixture.client())
        result = await service.chat(ChatRequest(**payload(
            npc_id='official_notice',
            message='本科生图书借阅可以续借多久',
        )))
        self.assertEqual(result.answer_status, 'supported')
        self.assertNotIn('证据', result.reply)
        self.assertNotIn('31天', result.reply)
        self.assertTrue(result.reply)
        self.assertEqual(provider.calls, 4)

    async def test_character_memory_and_reflection_are_carried_to_next_turn(self):
        provider = AgentProvider([
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '刚来会有点乱，先记住你最想解决的那件事。',
                    'claims': [],
                    'memory': '玩家刚来校园，最担心的是适应节奏。',
                    'reflection': '这个新同学需要先被理解，再听建议。',
                }, ensure_ascii=False),
            },
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '所以你还在担心节奏，对吗？',
                    'claims': [],
                }, ensure_ascii=False),
            },
        ])
        service, _ = self.service(provider)
        await service.chat(ChatRequest(**payload(message='我有点担心适应不了')))
        await service.chat(ChatRequest(**payload(message='你记得我刚才在担心什么吗')))
        state = json.loads(provider.calls[1][0][1]['content'])
        self.assertEqual(state['type'], 'agent_state')
        self.assertIn('适应节奏', state['memory_stream'][0]['text'])
        self.assertIn('先被理解', state['reflection'])

    async def test_llm_persona_is_chosen_once_and_reused_for_the_same_game(self):
        persona = {
            'temperament': '慢热但说到感兴趣的事会多讲两句',
            'speech_habit': '回答前常轻轻确认一句',
            'private_worry': '担心自己给新生的建议听起来太像命令',
            'small_ritual': '整理课程卡片时会把边角对齐',
        }
        provider = AgentProvider([
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '先别急着把所有课都摸透，我们挑一门问问？',
                    'claims': [],
                    'persona': persona,
                }, ensure_ascii=False),
            },
            {
                'role': 'assistant', 'tool_calls': [],
                'content': json.dumps({
                    'reply': '我也记得是你，刚才说到选课有点没底。',
                    'claims': [],
                    'persona': {**persona, 'temperament': '不该覆盖的新设定'},
                }, ensure_ascii=False),
            },
        ])
        service, _ = self.service(provider)
        await service.chat(ChatRequest(**payload(message='我有点不知道怎么开始')))
        first_state = json.loads(provider.calls[0][0][1]['content'])
        self.assertIsNone(first_state['persona'])
        self.assertTrue(first_state['random_seed'])

        await service.chat(ChatRequest(**payload(message='你还记得我吗')))
        second_state = json.loads(provider.calls[1][0][1]['content'])
        self.assertEqual(second_state['persona'], persona)
        self.assertIsNone(second_state['random_seed'])
        self.assertEqual(service.conversations[('session-a', 'senior_guide')].persona, persona)

    def test_shared_rules_handle_a_factual_turn_followed_by_affection(self):
        self.assertIn('表白', AGENT_RULES)
        self.assertIn('不要把旧资料再讲一遍', AGENT_RULES)
        self.assertIn('不要在同一回复里催着回到上一轮资料任务', AGENT_RULES)
        self.assertIn('不夹英文口语', AGENT_RULES)
        self.assertIn('不要先给完整答案再反问', AGENT_RULES)

    async def test_json_is_recovered_when_model_wraps_it_in_explanation(self):
        service, _ = self.service(AgentProvider([]))
        reply, claims, memory, memory_importance, reflection, persona = service.agent._final(
            '下面是回答：\n{"reply":"我在门口值班。","claims":[]}\n希望有帮助。',
            [], {},
        )
        self.assertEqual(reply, '我在门口值班。')
        self.assertEqual(claims, [])
        self.assertIsNone(memory)
        self.assertIsNone(memory_importance)
        self.assertIsNone(reflection)
        self.assertIsNone(persona)

    async def test_blank_optional_memory_and_reflection_are_normalized(self):
        service, _ = self.service(AgentProvider([]))
        reply, claims, memory, memory_importance, reflection, persona = service.agent._final(
            json.dumps({'reply': '门把手松了先别硬拽。', 'claims': [], 'memory': '', 'reflection': '  '},
                       ensure_ascii=False),
            [], {},
        )
        self.assertEqual(reply, '门把手松了先别硬拽。')
        self.assertEqual(claims, [])
        self.assertIsNone(memory)
        self.assertIsNone(memory_importance)
        self.assertIsNone(reflection)
        self.assertIsNone(persona)

    async def test_casual_chat_can_use_common_arabic_numbers_without_evidence(self):
        service, _ = self.service(AgentProvider([]))
        reply, claims, _, _, _, _ = service.agent._final(
            json.dumps({'reply': '我一般 11:30 去一餐，走 5 分钟就到。', 'claims': []},
                       ensure_ascii=False),
            [], {},
        )
        self.assertIn('11:30', reply)
        self.assertEqual(claims, [])

    async def test_visible_reply_normalizes_mixed_punctuation(self):
        self.assertEqual(
            clean_summary('先挂失,再补办;拿到预约码后去取卡?'),
            '先挂失，再补办；拿到预约码后去取卡？',
        )

    async def test_student_community_summary_can_use_natural_paraphrase(self):
        service, _ = self.service(AgentProvider([]))
        source = {
            'entry_id': 'review-1',
            'source_id': 'review-1',
            'title': '高等数学｜合成老师｜点评 1',
            'publisher': '选课社区（学生社区）',
            'source_type': 'student_community',
            'url': 'https://course.sjtu.plus/review/1',
            'verified_at': '2026-12-13T00:00:00Z',
            'limitations': '学生社区资料，非官方。',
            'kind': 'student_review',
            'scope': {'campuses': ['minhang'], 'populations': ['undergraduate'],
                      'academic_years': [], 'colleges': ['all']},
            'validity': {'from': None, 'until': None, 'certainty': 'unknown'},
        }
        content = json.dumps({
            'reply': '学生觉得这门课有挑战，但讲解和答疑比较负责。',
            'claims': [{
                'text': '学生认为课程有挑战，但讲解和答疑负责。',
                'evidence_ids': ['review-1'],
            }],
        }, ensure_ascii=False)
        reply, claims, *_ = service.agent._final(
            content,
            [{
                'type': 'course_reviews',
                'course': {'evidence_id': 'course-1', 'name': '高等数学',
                           'teacher': '合成老师'},
                'reviews': [{'evidence_id': 'review-1',
                             'content': '老师讲得清楚，答疑负责，作业很有挑战。'}],
            }],
            {('review-1', source['url']): AnswerSource(**source)},
        )
        self.assertIn('有挑战', reply)
        self.assertEqual(claims[0].evidence_ids, ['review-1'])

    async def test_internal_protocol_and_evidence_ids_never_reach_visible_reply(self):
        service, _ = self.service(AgentProvider([]))
        reply, _, _, _, _, _ = service.agent._final(
            json.dumps({
                'reply': '可以先挂失（topic-149265）。\n\n{"claims":[],"memory":"内部记录"}',
                'claims': [],
            }, ensure_ascii=False),
            [{'evidence_id': 'topic-149265'}], {},
        )
        self.assertEqual(reply, '可以先挂失。')

    async def test_first_turn_requires_a_persona(self):
        class PersonaProvider:
            name = 'openai_compatible'

            def __init__(self):
                self.calls = 0

            async def tool_turn(self, messages, tools):
                self.calls += 1
                payload = {'reply': '我在门口值班。', 'claims': []}
                if self.calls > 1:
                    payload['persona'] = TEST_PERSONA
                return {'role': 'assistant', 'content': json.dumps(payload, ensure_ascii=False), 'tool_calls': []}

            async def complete(self, messages):
                raise AssertionError('Agent should use tool_turn')

        provider = PersonaProvider()
        service, _ = self.service(provider)
        result = await service.chat(ChatRequest(**payload(message='你好')))
        self.assertEqual(result.reply, '我在门口值班。')
        self.assertEqual(provider.calls, 2)
        self.assertEqual(service.conversations[('session-a', 'senior_guide')].persona, TEST_PERSONA)

    async def test_official_question_without_tool_returns_safe_fallback(self):
        provider = TestProvider()
        service, _ = self.service(provider)
        result = await service.chat(ChatRequest(**payload(
            npc_id='official_notice', message='校园卡丢了怎么办？')))
        self.assertEqual(result.answer_status, 'ungrounded')
        self.assertIn('请把要办理的事项', result.reply)
        self.assertEqual(result.sources, [])

    def test_role_prompts_stay_concise_and_leave_shared_rules_separate(self):
        self.assertLessEqual(len(AGENT_RULES), 1800)
        for npc_id, filename in ROLE_PROMPTS.items():
            with self.subTest(npc_id=npc_id):
                text = (PROMPT_ROOT / filename).read_text(encoding='utf-8')
                self.assertLessEqual(len(text), 900)
                self.assertNotIn('没有长期记忆', text)

    async def test_game_clock_and_live_location_override_server_time(self):
        provider = AgentProvider([{
            'role': 'assistant',
            'content': json.dumps({'reply': '正要去一餐。', 'claims': []}, ensure_ascii=False),
            'tool_calls': [],
        }])
        service, _ = self.service(provider)
        request = ChatRequest(**payload(
            message='你现在去哪？',
            world_context={
                'place': '中院到一餐的步道上',
                'activity': '前往一餐',
                'game_day': 1,
                'game_minute': 690,
            },
        ))
        await service.chat(request)
        state = json.loads(provider.calls[0][0][1]['content'])['life']
        self.assertEqual(state['place'], '中院到一餐的步道上')
        self.assertEqual(state['activity'], '前往一餐')
        self.assertEqual(state['game_day'], 1)
        self.assertEqual(state['local_time'], '11:30')
        self.assertTrue(state['relationships'])


class OfficialNoticeTests(Catalog, IsolatedTestCase):
    def setUp(self):
        self.setup_catalog()
        self.addCleanup(self.temp.cleanup)

    def test_notice_npc_finds_rule_owned_by_library_role(self):
        service = ChatService(
            AgentProvider([]), library_store_factory=self.factory)
        request = ChatRequest(**payload(
            npc_id='official_notice',
            message='图书馆借书怎么续借？',
            profile={'nickname': '新同学', 'major': '工科试验班', 'interests': '', 'concern': ''},
        ))
        result = service.agent._search_official(
            request, {'query': '外借周期'})
        self.assertIn('test-loan', {source.entry_id for source in result.sources})
        self.assertIn('test-loan', {
            item['evidence_id'] for item in result.payload['items']})
