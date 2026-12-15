"""Shared NPC life plans used by the language agent at conversation time."""
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

LIFE_PATH = Path(__file__).resolve().parents[1] / 'public' / 'data' / 'npc-life.json'


@lru_cache(maxsize=1)
def lives():
    data = json.loads(LIFE_PATH.read_text(encoding='utf-8'))
    return {key: value for key, value in data.items() if not key.startswith('_')}


def minutes(value):
    hour, minute = (int(part) for part in value.split(':', 1))
    return hour * 60 + minute


def current_life(npc_id, minute_of_day=None):
    life = lives()[npc_id]
    now = datetime.now().astimezone()
    current = now.hour * 60 + now.minute if minute_of_day is None else int(minute_of_day)
    item = next(
        (entry for entry in life['schedule']
         if minutes(entry['from']) <= current < minutes(entry['to'])
         or (minutes(entry['from']) > minutes(entry['to'])
             and (current >= minutes(entry['from']) or current < minutes(entry['to'])))),
        life['schedule'][0],
    )
    return {
        'summary': life['summary'],
        'goals': life['goals'],
        'relationships': life['relationships'],
        'local_time': f'{current // 60:02d}:{current % 60:02d}',
        'place': item['place'],
        'activity': item['activity'],
    }
