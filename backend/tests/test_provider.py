"""Deterministic test-only provider. Never included in production assembly."""
import json
from typing import Literal

from backend.providers import Message

TEST_PERSONA = {
    'temperament': '耐心',
    'speech_habit': '先回答问题',
    'private_worry': '担心说得太复杂',
    'small_ritual': '整理桌面',
}


class TestProvider:
    name: Literal["openai_compatible"] = "openai_compatible"

    @staticmethod
    def learning_advice(major: str) -> str:
        computing = any(word in major for word in ("计算机", "软件"))
        materials = "材料" in major
        if computing and not materials:
            return "可以每周选一个小程序练习，先写清输入和预期输出，再用几个测试例子检查；遇到错误时保留调试记录，复盘原因，而不是只抄答案。"
        if materials and not computing:
            return "可以从正在读的学习材料中选两个例子，画出结构、性能与加工条件的关系，用对照表整理差异；读图表时检查单位和证据，分清观察结果与自己的推测。"
        return "可以先每周列出两三个小目标，用自己的话复述新概念，把不懂的问题记下来和同学交流；暂时不按具体培养方案给建议。"

    async def complete(self, messages: list[Message]) -> str:
        context = json.loads(messages[1]["content"])
        if context.get("npc_id") == "roommate":
            return self.roommate_reply(messages, context["profile"])
        profile = context["profile"]
        current = messages[-1]["content"]
        history = [m["content"] for m in messages[2:-1] if m["role"] == "user"]
        if any(word in current for word in ("校规", "流程", "开放", "几点", "时间表", "入校", "政策", "课程安排", "选课", "图书馆", "教务", "课表")):
            return "当前尚未接入这类官方政策资料，建议以学校官方信息为准。你可以先列出想确认的时间、材料或要求，再查看学校官方通知。"
        if any(word in current for word in ("刚才", "之前", "上一", "记得", "接着", "那", "具体")):
            if history:
                return f"接着你刚才提到的“{history[-1][:70]}”，这周先做两件事：选一个小目标试着完成，再用自己的话记下哪里卡住，和同学交流。"
            return "这次会话里还没有你此前的问题，能再说一下想继续聊的内容吗？这里仅保留有限的短期对话。"
        focus = profile["concern"] or "适应大学学习节奏"
        interest = f"也可以给{profile['interests'][:35]}留一点时间。" if profile["interests"] else "也记得留出休息时间。"
        advice = self.learning_advice(profile["major"])
        return f"你填写的专业或大类是{profile['major']}。围绕“{focus[:50]}”，{advice}{interest}这些是通用学习建议，不代表学校课程要求。"

    async def tool_turn(self, messages: list[Message], tools: list[dict]) -> dict:
        context = json.loads(messages[1]['content'])
        payload = {'reply': await self.complete(messages), 'claims': []}
        if context.get('persona') is None:
            payload['persona'] = TEST_PERSONA
        return {
            'role': 'assistant',
            'content': json.dumps(payload, ensure_ascii=False),
            'tool_calls': [],
        }

    @staticmethod
    def roommate_reply(messages: list[Message], profile: dict[str, str]) -> str:
        current = messages[-1]["content"]
        history = [m["content"] for m in messages[2:-1] if m["role"] == "user"]
        official = ("制度", "规定", "政策", "校规", "分配", "楼栋", "收费", "费用", "多少钱", "住宿费", "电费", "门禁", "熄灯", "断电", "作息", "几点", "办理", "流程", "允许", "能不能", "可不可以", "校方", "官方", "开放时间")
        if any(word in current for word in official):
            return "当前缺少这类宿舍政策的正式依据，建议以学校官方信息为准。我不能确定楼栋、费用或具体时间。可以先列出需要确认的事项，再查学校正式通知。"
        situations = ("吵", "睡", "休息", "噪音", "打电话", "卫生", "打扫", "东西", "空间", "生活习惯")
        has_situation = lambda text: any(word in text for word in situations)
        followup = not has_situation(current) and any(word in current for word in ("刚才", "之前", "上一", "记得", "接着", "那", "具体", "怎么开口"))
        if followup and not history:
            return "你和我这次还没有聊过此前的问题，我也看不到你与其他角色的聊天。能再说一下想继续聊什么吗？"
        topic = history[-1] if followup else current
        lead = f"接着你刚才提到的“{topic[:60]}”，" if followup else "我是虚拟室友小雨。" if not history else ""
        situation = next((text for text in reversed(history) if has_situation(text)), topic) if followup else current
        focus = situation + " " + profile["concern"]
        if any(word in focus for word in ("吵", "睡", "休息", "噪音")):
            advice = "可以在双方平静时说：‘声音让我有点难休息，我们试试戴耳机、把通话移到不打扰人的地方好吗？’先商量一个双方愿意尝试的办法，过几天再一起调整。"
        elif any(word in focus for word in ("卫生", "打扫", "东西", "空间")):
            advice = "可以一起划清个人与公共空间，商量垃圾和清洁如何轮流处理；借东西先问，归还时说一声。先试行一个简单分工，再讨论哪里需要调整。"
        else:
            advice = "可以先聊彼此需要安静和独处的时候，借用物品前先问一声；有分歧时用‘我需要……’说清感受，再一起商量办法。刚入住不必急着融入所有活动，每天熟悉一件生活小事就好。"
        interests = profile["interests"]
        if any(word in interests for word in ("音乐", "吉他", "唱")):
            interest_tip = "喜欢音乐的话，可以先交换歌单；练习或外放前问问会不会打扰别人。"
        elif "摄影" in interests:
            interest_tip = "喜欢摄影的话，可以邀请愿意的室友一起散步拍照，拍到别人前先征求同意。"
        elif interests:
            interest_tip = f"也可以从你喜欢的“{interests[:30]}”聊起，发出一次轻松邀请，尊重对方不参加的选择。"
        else:
            interest_tip = "不必有相同爱好才能好好相处。"
        return lead + advice + interest_tip + "这些是相处建议，不是校方规定。"
