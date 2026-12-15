"""Server-owned source cards for the Agent."""
from .course_client import ORIGIN as COURSE_ORIGIN
from .models import AnswerSource
from .official_web import SITES
from .water_client import ORIGIN as WATER_ORIGIN


def course_source(course, evidence, limitations, row=None):
    kind, identity = ('review', row['id']) if row else ('course', course['id'])
    source_id = f'jcourse-{kind}-{identity}'
    return AnswerSource(
        entry_id=source_id, source_id=source_id,
        title=f'{course["name"]}｜{course["teacher"]}' + (f'｜点评{identity}' if row else ''),
        publisher='选课社区（学生社区）', source_type='student_community', kind='student_review',
        url=f'{COURSE_ORIGIN}/{kind}/{identity}', verified_at=evidence.queried_at,
        limitations=(
            limitations + ' 社区未说明适用校区、人群或学院，不能据此推断选课资格。'
            + (' 本次使用缓存。' if evidence.cached else ' 本次读取。')
        ),
        scope=dict(
            campuses=['unknown'], populations=['unknown'],
            academic_years=[row['semester']] if row and row['semester'] else [],
            colleges=['unknown'],
        ),
        validity={'from': None, 'until': None, 'certainty': 'unknown'},
    )


def water_source(item, evidence):
    source_id = f'water-topic-{item["id"]}'
    return AnswerSource(
        entry_id=source_id, source_id=source_id, title=item['title'],
        publisher='水源社区（学生社区）', source_type='student_community', kind='forum_post',
        url=f'{WATER_ORIGIN}/t/{item["id"]}', verified_at=evidence.queried_at,
        limitations=(
            '水源社区用户发帖，非学校官方信息；本次只读取搜索摘要，未核验完整上下文。'
            + (' 本次使用缓存。' if evidence.cached else ' 本次读取。')
        ),
        scope=dict(campuses=['unknown'], populations=['unknown'], academic_years=[], colleges=['unknown']),
        validity={'from': None, 'until': None, 'certainty': 'unknown'},
    )


def official_web_source(item, evidence):
    site = SITES[item['site_id']]
    return AnswerSource(
        entry_id=item['evidence_id'], source_id=item['evidence_id'],
        title=item['title'], publisher=site.name, source_type='official',
        kind='official_web', url=item['url'], verified_at=evidence.queried_at,
        limitations=(
            '本次从学校公开官网实时读取并清洗正文；只代表该页面当前可见内容。'
            '页面可能继续更新，办理前仍应以主管部门最新通知为准。'
            + (' 本次使用缓存。' if evidence.cached else ' 本次读取。')
        ),
        scope=dict(
            campuses=['unknown'], populations=['unknown'],
            academic_years=[], colleges=['unknown'],
        ),
        validity={'from': None, 'until': None, 'certainty': 'unknown'},
    )
