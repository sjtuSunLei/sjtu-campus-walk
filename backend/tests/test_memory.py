import unittest

from backend.memory import MemoryItem, estimate_importance, retrieve_memories


class MemoryRetrievalTests(unittest.TestCase):
    def test_relevant_older_memory_beats_recent_unrelated_memory(self):
        memories = [
            MemoryItem('我很担心高数跟不上', turn=1, importance=8),
            MemoryItem('今天天气不错', turn=9, importance=2),
        ]
        result = retrieve_memories(memories, '高数该怎么安排', current_turn=10)
        self.assertEqual(result[0][0]['text'], '我很担心高数跟不上')
        self.assertGreater(result[0][1], result[1][1])
        self.assertEqual(result[0][0]['age_turns'], 9)
        self.assertEqual(result[0][0]['importance'], 8)

    def test_emotional_memory_has_higher_importance_than_small_talk(self):
        self.assertGreater(
            estimate_importance('玩家担心自己交不到朋友', '我有点想家'),
            estimate_importance('今天天气不错'),
        )


if __name__ == '__main__':
    unittest.main()
