"""Small real-model smoke evaluation against a running local demo."""
import argparse
import json
import re
import time
from pathlib import Path

import httpx

PROFILE = {
    'nickname': '评测同学',
    'identity': 'student',
    'college': '电子信息与电气工程学院',
    'major': '工科试验班',
    'interests': '摄影',
    'concern': '适应课程和校园生活',
}
INTERNAL = re.compile(r'topic-\d+|review-\d+|course-\d+|"claims"|"memory"|"reflection"')
TASKS = [
    {
        'name': 'emotion', 'npc': 'roommate',
        'turns': [{'message': '今天有点想家，也担心交不到朋友', 'status': 'ungrounded', 'sources': 'none'}],
        'required_any': ['想家', '朋友', '适应', '聊'],
    },
    {
        'name': 'library', 'npc': 'library_assistant',
        'turns': [{'message': '刚来图书馆有点紧张，怎么开始找书？', 'status': 'ungrounded', 'sources': 'none'}],
        'required_any': ['书', '检索', '服务台', '书架'],
    },
    {
        'name': 'canteen', 'npc': 'canteen_staff',
        'turns': [{'message': '第一次来一餐，有什么不容易踩雷的吃法？', 'status': 'ungrounded', 'sources': 'none'}],
        'required_any': ['窗口', '口味', '清淡', '高峰', '食堂'],
    },
    {
        'name': 'repair', 'npc': 'repair_worker',
        'turns': [{'message': '宿舍门把手松了，我现在该怎么处理？', 'status': 'ungrounded', 'sources': 'none'}],
        'required_any': ['门把手', '螺丝', '报修', '安全'],
    },
    {
        'name': 'course-affection', 'npc': 'senior_guide',
        'turns': [
            {'message': '帮我查《高等数学》的评价', 'status': 'partial', 'sources': 'some'},
            {'message': '其实我喜欢你', 'status': 'ungrounded', 'sources': 'none'},
        ],
        'required_any': ['喜欢', '朋友', '谢谢', '意外', '关系', '难'],
        'forbidden_any': ['课程评价', '作业量', '继续查'],
    },
    {
        'name': 'course', 'npc': 'senior_guide',
        'turns': [{'message': '帮我查《高等数学》的评价', 'status': 'partial', 'sources': 'some'}],
        'required_any': ['课程', '老师', '点评', '同学'],
    },
    {
        'name': 'water', 'npc': 'senior_guide',
        'turns': [{'message': '水源搜一下 校园卡丢了怎么办', 'status': 'partial', 'sources': 'some'}],
        'required_any': ['水源', '学生', '经验', '社区'],
    },
    {
        'name': 'official-memory', 'npc': 'official_notice',
        'turns': [
            {'message': '校园卡丢了怎么挂失和补办？', 'status': 'supported', 'sources': 'some'},
            {'message': '你还记得我刚才问什么吗？', 'status': 'ungrounded', 'sources': 'none'},
        ],
        'required_any': ['校园卡', '挂失', '补办'],
    },
    {
        'name': 'official-web-academic', 'npc': 'official_notice',
        'turns': [{
            'message': '上海交通大学教务处的校历在哪里看？',
            'status': 'supported', 'sources': 'some', 'source_kind': 'official_web',
        }],
        'required_any': ['教务处', '校历'],
    },
    {
        'name': 'official-web-dorm', 'npc': 'official_notice',
        'turns': [{
            'message': '宿舍空调怎么租赁？',
            'status': 'supported', 'sources': 'some', 'source_kind': 'official_web',
        }],
        'required_any': ['空调', '租赁', '寝室'],
    },
]


def ask(client, session, npc, message, request_id):
    started = time.monotonic()
    try:
        response = client.post('/api/chat', json={
            'session_id': session,
            'npc_id': npc,
            'message': message,
            'profile': PROFILE,
            'request_id': request_id,
        })
        if response.is_error:
            try:
                detail = response.json().get('detail') or response.reason_phrase
            except ValueError:
                detail = response.reason_phrase
            result = {'reply': '', 'answer_status': 'service_error',
                      'sources': [], 'http_status': response.status_code, 'error': detail}
        else:
            result = response.json()
    except httpx.HTTPError as error:
        result = {'reply': '', 'answer_status': 'service_error',
                  'sources': [], 'http_status': None, 'error': type(error).__name__}
    result['latency_ms'] = round((time.monotonic() - started) * 1000)
    return result


def check(result, status, source_rule, source_kind=None):
    reply = result.get('reply', '')
    sources = result.get('sources') or []
    claims = result.get('evidence_claims') or []
    return {
        'no_transport_error': 'error' not in result,
        'reply_present': bool(reply.strip()),
        'status_expected': result.get('answer_status') == status,
        'sources_expected': (bool(sources) if source_rule == 'some' else not sources),
        'source_kind_expected': (
            source_kind is None or any(item.get('kind') == source_kind for item in sources)
        ),
        'claims_expected': bool(claims) if source_rule == 'some' else not claims,
        'no_internal_marker': not bool(INTERNAL.search(reply)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--output', type=Path, default=Path('output/evaluation/real-model.json'))
    args = parser.parse_args()
    run_id = str(int(time.time()))
    rows = []
    with httpx.Client(base_url=args.base_url, timeout=75) as client:
        for index, task in enumerate(TASKS):
            session = f'eval-{run_id}-{index}'
            turn_results = []
            turn_checks = []
            for turn, expected in enumerate(task['turns'], start=1):
                result = ask(
                    client, session, task['npc'], expected['message'],
                    f'{session}-turn-{turn}')
                turn_results.append(result)
                turn_checks.append(check(
                    result, expected['status'], expected['sources'],
                    expected.get('source_kind'),
                ))
                if 'error' in result:
                    break
            final = turn_results[-1]
            content_checks = {
                'required_content': any(term in final['reply'] for term in task['required_any']),
                'forbidden_content_absent': not any(
                    term in final['reply'] for term in task.get('forbidden_any', [])),
            }
            checks = {
                key: all(result[key] for result in turn_checks)
                for key in turn_checks[0]
            }
            rows.append({
                'task': task['name'],
                'npc': task['npc'],
                'messages': [turn['message'] for turn in task['turns']],
                'checks': checks,
                'content_checks': content_checks,
                'functional_passed': all(checks.values()),
                'content_passed': all(content_checks.values()),
                'passed': all(checks.values()) and all(content_checks.values()),
                'answer_status': final['answer_status'],
                'source_count': len(final.get('sources') or []),
                'claim_count': len(final.get('evidence_claims') or []),
                'http_status': final.get('http_status'),
                'error': final.get('error'),
                'latency_ms': final.get('latency_ms'),
                'reply': final['reply'],
                'turns': [{
                    'answer_status': result['answer_status'],
                    'checks': turn_checks[turn],
                    'reply': result['reply'],
                } for turn, result in enumerate(turn_results)],
            })
    report = {
        'profile': PROFILE,
        'tasks': len(rows),
        'passed': sum(row['passed'] for row in rows),
        'functional_passed': sum(row['functional_passed'] for row in rows),
        'content_passed': sum(row['content_passed'] for row in rows),
        'results': rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for row in rows:
        print(('PASS' if row['passed'] else 'FAIL'), row['task'], row['answer_status'], row['source_count'])
        print(row['reply'])
    print(
        f"SUMMARY: {report['passed']}/{report['tasks']} passed; "
        f"functional={report['functional_passed']}/{report['tasks']}; "
        f"content={report['content_passed']}/{report['tasks']}; report={args.output}"
    )
    if report['passed'] != report['tasks']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
