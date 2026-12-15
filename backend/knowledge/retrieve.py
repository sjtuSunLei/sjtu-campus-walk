"""Conservative Chinese lexical retrieval after scope/evidence filtering."""
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from .store import ROLES, TOPICS

POPULATION_PARENTS = {
    'undergraduate_new': {'undergraduate', 'student'},
    'domestic_undergraduate_new': {'undergraduate_new', 'undergraduate', 'student'},
    'international_undergraduate_new': {'undergraduate_new', 'undergraduate', 'student'},
    'undergraduate': {'student'}, 'graduate': {'student'},
}


def today():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def effective_status(entry, entries, sources, day):
    if not entry['_active']:
        return 'archived'
    status = entry['verification']['status']
    if status != 'verified':
        return status
    if any(c['status'] == 'unresolved' for c in entry['conflicts']) or any(
        other['_active'] and any(c['entry_id'] == entry['id'] and c['status'] == 'unresolved'
                                  for c in other['conflicts']) for other in entries):
        return 'conflict'
    if any(other['_active'] and entry['id'] in other['supersedes'] for other in entries):
        return 'replaced'
    if any(sources[e['source_id']]['_review_required'] for e in entry['evidence']):
        return 'needs_review'
    if any(sources[e['source_id']]['extraction_status'] != 'ok' or
           sources[e['source_id']]['content_hash'] != e['content_hash'] for e in entry['evidence']):
        return 'needs_review'
    if entry['validity']['until'] and entry['validity']['until'] < day:
        return 'expired'
    if entry['validity']['from'] and entry['validity']['from'] > day:
        return 'not_yet_valid'
    return 'verified'


def applies(entry, campus, population, academic_year, college):
    scope = entry['scope']
    if campus not in scope['campuses'] and 'all' not in scope['campuses']:
        return False
    population_options = {population, *POPULATION_PARENTS.get(population, set()), 'all'}
    if not population_options.intersection(scope['populations']):
        return False
    if scope['academic_years'] and academic_year not in scope['academic_years']:
        return False
    if 'all' not in scope['colleges'] and college not in scope['colleges']:
        return False
    return True


def normalize(text):
    text = unicodedata.normalize('NFKC', text).lower()
    for filler in ('上海交通大学', '请问', '告诉我', '一下', '能不能', '可以', '应该', '需要', '如何', '怎么'):
        text = text.replace(filler, '')
    for phrase, equivalent in (
        ('图书馆借书多久', '图书馆借多久'),
        ('借书多久', '借多久'),
        ('借阅期限', '借多久'),
        ('能借多长时间', '借多久'),
        ('几点开门', '开放时间'),
        ('几点关门', '开放时间'),
        ('开馆时间', '开放时间'),
        ('闭馆时间', '开放时间'),
        ('饭卡', '校园卡'),
        ('餐卡', '校园卡'),
        ('学生卡', '校园卡'),
        ('一卡通', '校园卡'),
        ('找不到', '丢卡'),
        ('丢了', '丢卡'),
        ('遗失', '丢卡'),
    ):
        text = text.replace(phrase, equivalent)
    return text


def terms(text):
    text = normalize(text)
    result = set(re.findall(r'[a-z0-9]+', text))
    for run in re.findall(r'[\u3400-\u9fff]+', text):
        result.update(run[i:i+2] for i in range(len(run)-1))
    return result


def relevance(query, entry):
    query_text = normalize(query)
    # A place/topic name alone must not turn an unrelated rule into an answer.
    topic_words = terms(
        '图书馆 闵行校区 宿舍 新生 具体 内容 信息 问题 建议 一般 '
        '什么 多少 几点 什么时候 时间 地址 方式 方法 学生 中心 事务 服务 '
        '办理 教务 教务处 学生事务 一门式 校历 在哪里 哪里'
    ) | {'学生', '中心', '事务', '服务', '办理', '教务', '教务处', '学生事务', '一门式', '校历'}
    shared = (terms(query) & terms(entry['title'] + entry['body'] + ''.join(entry['keywords']))) - topic_words
    anchors = [
        word for word in entry['keywords']
        if word not in topic_words and len(normalize(word)) >= 2 and normalize(word) in query_text
    ]
    # Require an explicit curated search term or more than one shared Chinese pair.
    if not anchors and len(shared) < 2:
        return 0
    return len(shared) + sum(10 + 2 * len(word) for word in anchors) + 2 * len(terms(query) & terms(entry['title']))


def search(store, query, *, topic=None, role=None, campus='minhang',
           population='domestic_undergraduate_new', academic_year=None, college=None,
           as_of=None, kind=None, limit=5):
    from .store import KINDS, iso_date
    if topic is not None and topic not in TOPICS:
        raise ValueError('Unknown topic')
    if role is not None and role not in ROLES:
        raise ValueError('Unknown NPC role')
    if kind is not None and kind not in KINDS:
        raise ValueError('Unknown knowledge kind')
    day = as_of or today()
    iso_date(day)
    year = academic_year or day[:4]
    entries, sources = store.entries(), store.sources()
    ranked = []
    for entry in entries:
        if effective_status(entry, entries, sources, day) != 'verified' or entry['kind'] == 'game_setting':
            continue
        if topic and entry['topic'] != topic or role and role not in entry['roles'] or kind and kind != entry['kind']:
            continue
        if not applies(entry, campus, population, year, college):
            continue
        score = relevance(query, entry)
        if score >= 4:
            citations = []
            for evidence in entry['evidence']:
                source = sources[evidence['source_id']]
                citations.append({'source_id': source['id'], 'title': source['title'], 'publisher': source['publisher'],
                                  'url': source['url'], 'source_type': source['source_type'],
                                  'published_at': source['published_at'], 'quote': evidence['quote'], 'locator': evidence['locator'],
                                  'content_hash': evidence['content_hash'], 'attribution': source['attribution'],
                                  'latest_check': source['_latest_check'],
                                  'latest_successful_content': source['_latest_successful_content']})
            ranked.append({'id': entry['id'], 'topic': entry['topic'], 'title': entry['title'], 'body': entry['body'],
                           'kind': entry['kind'], 'scope': entry['scope'], 'validity': entry['validity'],
                           'limitations': entry['limitations'], 'verification': entry['verification'],
                           'sources': citations, 'score': score})
    ranked.sort(key=lambda e: (-e['score'], e['id']))
    if ranked:
        cutoff = max(4, ranked[0]['score'] * 0.65)
        ranked = [item for item in ranked if item['score'] >= cutoff]
    results = ranked[:max(0, min(limit, 20))]
    return {'message': '找到以下依据（请同时阅读类型和适用限制）' if results else '未找到可靠依据',
            'query': query, 'as_of': day, 'filters': {'topic': topic, 'role': role, 'campus': campus,
            'population': population, 'academic_year': year, 'college': college, 'kind': kind}, 'results': results}
