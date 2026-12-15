"""Small deterministic memory stream with keyword, recency and importance retrieval."""
import re
from dataclasses import dataclass

CHINESE = re.compile(r'[\u4e00-\u9fff]+')
LATIN = re.compile(r'[a-zA-Z0-9]{2,}')
STOP_TERMS = {'什么', '怎么', '刚才', '记得', '这个', '那个', '可以', '已经', '还是', '就是'}
IMPORTANT_TERMS = (
    '喜欢', '担心', '害怕', '焦虑', '想家', '压力', '重要', '记住', '承诺',
    '朋友', '室友', '课程', '挂失', '补办', '医保', '维修', '门禁', '丢了',
)


@dataclass(frozen=True)
class MemoryItem:
    text: str
    turn: int
    importance: int = 5

    def for_model(self, current_turn: int, relevance_score: float = 0.0) -> dict:
        return {
            'text': self.text,
            'created_turn': self.turn,
            'age_turns': max(0, current_turn - self.turn),
            'importance': self.importance,
            'retrieval_score': round(relevance_score, 3),
        }


def keywords(text: str) -> set[str]:
    lowered = text.lower()
    words = {word for word in LATIN.findall(lowered)}
    for sequence in CHINESE.findall(text):
        words.update(sequence[index:index + 2] for index in range(len(sequence) - 1))
        if len(sequence) == 1:
            words.add(sequence)
    return {word for word in words if word not in STOP_TERMS}


def estimate_importance(memory: str, message: str = '') -> int:
    combined = memory + message
    return min(10, 4 + 3 * any(term in combined for term in IMPORTANT_TERMS)
               + int('?' in message or '？' in message))


def relevance(query: str, memory: str) -> float:
    query_terms = keywords(query)
    if not query_terms:
        return 0.0
    overlap = query_terms & keywords(memory)
    return len(overlap) / max(1, min(len(query_terms), 6))


def retrieve_memories(memories, query: str, current_turn: int, limit: int = 8):
    scored = []
    for memory in memories:
        age = max(0, current_turn - memory.turn)
        keyword_score = relevance(query, memory.text)
        recency = 1 / (1 + age / 5)
        importance = max(1, min(10, memory.importance)) / 10
        score = .55 * keyword_score + .25 * recency + .20 * importance
        scored.append((score, memory))
    scored.sort(key=lambda pair: (pair[0], pair[1].turn), reverse=True)
    return [(memory.for_model(current_turn, score), score) for score, memory in scored[:limit]]
