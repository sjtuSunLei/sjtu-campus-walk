"""Deterministic, conservative checks that claims are grounded in cited evidence."""
import json
import math
import re
import unicodedata
from decimal import Decimal, InvalidOperation

from .knowledge.text import compact

NUMBER = re.compile(r'\d+(?:\.\d+)?')
NUMBER_UNIT = re.compile(
    r'(?<!\d)(\d+(?:\.\d+)?)\s*(个月|小时|分钟|工作日|天|日|周|年|本|次|元|门|学分|%|％|人|张|个|点|号)'
)
LATIN = re.compile(r'[a-zA-Z0-9]{2,}')
CHINESE = re.compile(r'[\u4e00-\u9fff]+')
UNIT_ALIASES = {'日': '天', '个月': '月', '％': '%'}
STOP_TERMS = {
    '一个', '一些', '以及', '已经', '可以', '可能', '如果', '应该', '就是', '这个',
    '那个', '其中', '主要', '认为', '表示', '相关', '内容', '情况', '信息', '需要',
    '进行', '通过', '同时', '比较', '非常', '时候', '这里', '那里', '一般', '目前',
    '学生', '老师', '课程', '作业', '学校', '校园',
}
MODES = {'id_only', 'id_numeric', 'semantic'}
SYNONYMS = (('借阅', '外借'), ('借书', '外借'))
NEGATED_REQUIREMENT = re.compile(
    r'(?:不需要|无需|不用|不必)([^，。；！？,.;:!\?\s]{2,12})'
)
SCOPE_TERMS = (
    {'本科新生', '研究生', '国际本科新生'},
    {'闵行校区', '徐汇校区'},
)


def _normalized(text):
    result = unicodedata.normalize('NFKC', str(text)).lower()
    for source, target in SYNONYMS:
        result = result.replace(source, target)
    return result


def _terms(text):
    value = _normalized(text)
    result = {word for word in LATIN.findall(value) if word not in STOP_TERMS}
    for sequence in CHINESE.findall(value):
        if len(sequence) == 1:
            if sequence not in STOP_TERMS:
                result.add(sequence)
            continue
        result.update(
            sequence[index:index + 2]
            for index in range(len(sequence) - 1)
            if sequence[index:index + 2] not in STOP_TERMS
        )
    return result


def _number_units(text):
    result = set()
    for number, unit in NUMBER_UNIT.findall(_normalized(text)):
        normalized = _number(number)
        result.add(f'{normalized}{UNIT_ALIASES.get(unit, unit)}')
    return result


def _number(value):
    try:
        return format(Decimal(value).normalize(), 'f')
    except InvalidOperation:
        return value


def _numbers(text):
    return {_number(value) for value in NUMBER.findall(str(text))}


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _direct_evidence_text(item):
    parts = []
    for key, value in item.items():
        if key in ('evidence_id', 'url'):
            continue
        if isinstance(value, dict):
            if 'evidence_id' not in value:
                parts.append(_direct_evidence_text(value))
        elif isinstance(value, list):
            parts.extend(
                _direct_evidence_text(child)
                for child in value
                if isinstance(child, dict) and 'evidence_id' not in child
            )
        elif isinstance(value, (str, int, float)):
            parts.append(str(value))
    return ' '.join(part for part in parts if part)


def evidence_texts(collected):
    result = {}
    for payload in collected:
        for item in _walk(payload):
            identifier = item.get('evidence_id')
            if isinstance(identifier, str) and identifier:
                text = _direct_evidence_text(item)
                if text:
                    result.setdefault(identifier, []).append(text)
    return {identifier: compact(' '.join(parts)) for identifier, parts in result.items()}


def claim_support_error(claim, evidence):
    text = claim['text']
    identifiers = claim['evidence_ids']
    missing = [identifier for identifier in identifiers if identifier not in evidence]
    if missing:
        return f'引用的证据不存在：{missing[0]}'

    evidence_text = compact(' '.join(evidence[identifier] for identifier in identifiers))
    for scope in SCOPE_TERMS:
        claim_scope = {term for term in scope if term in _normalized(text)}
        evidence_scope = {term for term in scope if term in _normalized(evidence_text)}
        if claim_scope and evidence_scope and claim_scope.isdisjoint(evidence_scope):
            return '结论的适用范围与被引证据冲突'

    claim_years = set(re.findall(r'20\d{2}', _normalized(text)))
    evidence_years = set(re.findall(r'20\d{2}', _normalized(evidence_text)))
    if claim_years and evidence_years and claim_years.isdisjoint(evidence_years):
        return '结论的年份与被引证据冲突'

    for match in NEGATED_REQUIREMENT.finditer(_normalized(text)):
        if match.group(0) not in _normalized(evidence_text) and match.group(1) in _normalized(evidence_text):
            return '结论否定了证据中的办理要求'
    for match in NEGATED_REQUIREMENT.finditer(_normalized(evidence_text)):
        if match.group(0) not in _normalized(text) and match.group(1) in _normalized(text):
            return '结论遗漏或反转了证据中的否定要求'

    unsupported_units = _number_units(text) - _number_units(evidence_text)
    if unsupported_units:
        return f'结论中的数字和单位未在证据中出现：{sorted(unsupported_units)[0]}'

    claim_terms = _terms(text)
    if not claim_terms or compact(text) in evidence_text:
        return None
    overlap = claim_terms & _terms(evidence_text)
    minimum = min(3, max(2, math.ceil(len(claim_terms) * 0.35)))
    if len(overlap) < minimum:
        return '结论与被引证据缺少足够的语义支持'
    return None


def grounding_errors(claims, reply, collected):
    if not claims:
        return []
    evidence = evidence_texts(collected)
    errors = [error for claim in claims if (error := claim_support_error(claim, evidence))]
    claim_units = {
        unit for claim in claims for unit in _number_units(claim['text'])
    }
    unsupported_reply_units = _number_units(reply) - claim_units
    if unsupported_reply_units:
        errors.append(
            f'正文包含未进入证据结论的数字和单位：{sorted(unsupported_reply_units)[0]}'
        )
    return errors


def validate_grounding(mode, claims, reply, collected):
    if mode not in MODES:
        raise ValueError(f'unknown grounding mode: {mode}')
    if not claims:
        return []
    evidence = evidence_texts(collected)
    missing = [
        identifier
        for claim in claims
        for identifier in claim['evidence_ids']
        if identifier not in evidence
    ]
    if missing:
        return [f'引用的证据不存在：{missing[0]}']
    if mode == 'id_only':
        return []

    allowed_numbers = _numbers(json.dumps(collected, ensure_ascii=False))
    used_numbers = _numbers(reply)
    for claim in claims:
        used_numbers.update(_numbers(claim['text']))
    unsupported = used_numbers - allowed_numbers
    if unsupported:
        return [f'使用了证据中不存在的数字：{sorted(unsupported)[0]}']
    if mode == 'id_numeric':
        return []
    return grounding_errors(claims, reply, collected)
