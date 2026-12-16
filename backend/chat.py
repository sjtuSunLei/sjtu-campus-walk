import asyncio
import secrets
from collections import OrderedDict, deque
from dataclasses import dataclass, field

from .agent import CampusAgent
from .course_client import CourseClient
from .knowledge.runtime import runtime_store
from .models import ChatRequest, ChatResponse
from .memory import MemoryItem, estimate_importance
from .official_web import OfficialWebClient
from .providers import Provider
from .water_client import WaterClient


class RequestIdConflict(Exception):
    """A retried request reused an id with a different payload."""


class ChatBusy(Exception):
    """All conversation slots are currently active."""


@dataclass
class Conversation:
    history: deque = field(default_factory=lambda: deque(maxlen=20))
    memories: deque = field(default_factory=lambda: deque(maxlen=32))
    reflection: str = ''
    persona: dict[str, str] | None = None
    persona_seed: str = field(default_factory=lambda: secrets.token_hex(4))
    turn_count: int = 0
    completed: OrderedDict = field(default_factory=OrderedDict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ChatService:
    def __init__(self, provider: Provider, max_sessions: int = 128, library_store_factory=runtime_store,
                 course_client=None, water_client=None, official_web_client=None):
        self.provider = provider
        self.course_client = course_client if course_client is not None else CourseClient()
        self.water_client = water_client if water_client is not None else WaterClient()
        self.official_web_client = (
            official_web_client if official_web_client is not None else OfficialWebClient()
        )
        self.agent = CampusAgent(
            provider, self.course_client, self.water_client,
            library_store_factory, official_web_client=self.official_web_client,
        )
        self.conversations: OrderedDict[tuple[str, str], Conversation] = OrderedDict()
        self.max_sessions = max_sessions

    def conversation(self, request: ChatRequest) -> Conversation:
        key = (request.session_id, request.npc_id)
        if key not in self.conversations:
            if len(self.conversations) >= self.max_sessions:
                idle = next((k for k, v in self.conversations.items() if not v.lock.locked()), None)
                if idle is None:
                    raise ChatBusy()
                del self.conversations[idle]
            self.conversations[key] = Conversation()
        self.conversations.move_to_end(key)
        return self.conversations[key]

    async def chat(self, request: ChatRequest) -> ChatResponse:
        conversation = self.conversation(request)
        async with conversation.lock:
            fingerprint = request.model_dump_json()
            if request.request_id in conversation.completed:
                cached = conversation.completed[request.request_id]
                if fingerprint != cached[0]:
                    raise RequestIdConflict()
                return cached[1]

            result = await self.agent.answer(
                request, conversation.history, conversation.memories, conversation.reflection,
                conversation.persona, conversation.persona_seed, conversation.turn_count + 1)
            if result.agent_persona and conversation.persona is None:
                conversation.persona = result.agent_persona
            if result.agent_memory:
                importance = result.agent_memory_importance or estimate_importance(
                    result.agent_memory, request.message)
                conversation.memories.append(MemoryItem(
                    result.agent_memory, conversation.turn_count + 1, importance))
            if result.agent_reflection:
                conversation.reflection = result.agent_reflection
            conversation.turn_count += 1
            conversation.history.extend((
                {'role': 'user', 'content': request.message},
                {'role': 'assistant', 'content': result.reply},
            ))
            if request.request_id:
                conversation.completed[request.request_id] = (fingerprint, result, 'agent')
                if len(conversation.completed) > 10:
                    conversation.completed.popitem(last=False)
            return result
