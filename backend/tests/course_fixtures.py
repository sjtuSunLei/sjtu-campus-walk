"""Synthetic community, for isolated tests/demo only. Never uses a network transport."""
import copy
import httpx
from backend.course_client import CourseClient


def raw_course(identity=901, name='合成数据结构', teacher='合成陈老师', count=3):
    return dict(id=identity, name=name, code=f'DEMO{identity}', main_teacher={'id': identity, 'name': teacher},
                rating=dict(count=count, avg=3.3 if count else None, score=3.1 if count else 0,
                            distribution=[0, 1, 1, 0, 1] if count else [0]*5),
                last_semester='2025-2026-2', my_review={'private': 'DO_NOT_FORWARD'},
                my_enrollments=[{'private': 'DO_NOT_FORWARD'}], notification_level=1)


def raw_reviews(identity=901):
    return [dict(id=identity*10+i, course_id=identity, semester=semester, rating=rating, score=score,
                 content=content, moderator_remark='', user_id=12345, vote={'my_vote': 1})
            for i, (semester, rating, score, content) in enumerate([
                ('2025-2026-2', 5, 'A', '每周有作业，需要花时间写代码。老师讲解清楚，我会提前复习基础。'),
                ('2025-2026-1', 2, '90', '作业和项目对我来说负担较重，期末考试有难度。个人体验，不代表其他同学。'),
                ('2024-2025-2', 3, '4.0', '我觉得作业量尚可，考试前要整理错题。学期不同，课程安排可能变化。')], 1)]


class SyntheticCommunity:
    def __init__(self):
        self.calls = []
        self.failed_once = False
        self.status = None
        self.courses = [raw_course(), raw_course(902, teacher='合成李老师'),
                        raw_course(903, '合成线性代数'), raw_course(904, '合成无点评', count=0),
                        raw_course(905, '合成故障测试')]
        self.reviews = {c['id']: raw_reviews(c['id']) if c['rating']['count'] else [] for c in self.courses}

    def handle(self, request):
        assert request.method == 'GET' and request.url.host == 'course.sjtu.plus'
        path = request.url.path
        self.calls.append((path, dict(request.url.params)))  # Never headers.
        if self.status:
            return httpx.Response(self.status, json={'error': 'synthetic'})
        if path == '/api/course/':
            q = request.url.params['q']
            limit = int(request.url.params['page_size'])
            if q == '合成故障测试' and not self.failed_once:
                self.failed_once = True
                return httpx.Response(429, json={'error': 'synthetic retry'})
            items = [c for c in self.courses if q in c['name'] or q in c['main_teacher']['name']]
            # Simulate documented list/detail distribution discrepancy.
            items = copy.deepcopy(items)
            for c in items:
                c['rating']['distribution'] = [0]*5
            return httpx.Response(200, json=dict(items=items[:limit], total=len(items), page=1, page_size=limit))
        identity = int(path.split('/')[3])
        if path.endswith('/review'):
            rows = self.reviews[identity]
            return httpx.Response(200, json=dict(items=rows[:5], total=len(rows), page=1, page_size=5))
        return httpx.Response(200, json=next(c for c in self.courses if c['id'] == identity))

    def client(self, **kwargs):
        return CourseClient('synthetic-not-a-credential', transport=httpx.MockTransport(self.handle), **kwargs)
