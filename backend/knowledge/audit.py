"""Portable evidence/history merge. Observations never approve knowledge."""
import base64
import json
from contextlib import nullcontext

from .store import (KINDS, ROLES, STATUSES, TOPICS, check_key, check_record,
                    check_summary, event_time, iso_date, newest_checks, require, timestamp)
from .text import compact, plain_text, sha256

OUTCOMES = {'unchanged', 'changed', 'needs_review', 'fetch_failed', 'extraction_failed'}


def export_audit(store):
    sources = {}
    for identifier, source in store.sources().items():
        state = store.observation_state(identifier)
        sources[identifier] = {
            'baseline_hash': source['content_hash'], 'review_required': state['review_required'],
            'latest_observed_hash': state['latest_observed_hash'],
            'latest_observed_at': state['latest_observed_at'],
            'observation_conflict': state['observation_conflict'],
        }
    versions = [{**dict(row), 'content_base64': base64.b64encode(row['content']).decode('ascii')}
                for row in store.connection.execute('SELECT * FROM source_versions ORDER BY source_id,captured_at')]
    for version in versions:
        del version['content']
    return {
        'format_version': 2, 'sources': sources, 'source_versions': versions,
        'checks': [check_record(row) for row in store.connection.execute('SELECT * FROM checks ORDER BY id')],
        'source_reviews': [json.loads(row['data']) for row in store.connection.execute('SELECT data FROM source_reviews ORDER BY source_id,review_hash')],
        # Parents are only for archived history whose ID is absent from curated files.
        'entries': [dict(row) for row in store.connection.execute('SELECT * FROM entries ORDER BY id')],
        'entry_versions': [dict(row) for row in store.connection.execute('SELECT * FROM entry_versions ORDER BY entry_id,imported_at,data_hash')],
    }


def validate_history_entry(data, entry_ids, sources, raw_versions):
    """Validate provenance/shape, without treating historical verification as approval."""
    for key in ('id', 'topic', 'title', 'body', 'kind', 'scope', 'validity', 'evidence', 'verification',
                'supersedes', 'conflicts', 'roles', 'keywords', 'limitations'):
        require(key in data, f'History entry missing {key}')
    require(data['id'] in entry_ids and data['topic'] in TOPICS and data['kind'] in KINDS, 'Invalid historical entry identity/type')
    for key in ('title', 'body', 'limitations'):
        require(isinstance(data[key], str) and bool(data[key].strip()), f'Invalid history {key}')
    require(isinstance(data['roles'], list) and bool(data['roles']) and set(data['roles']) <= ROLES, 'Invalid history roles')
    require(isinstance(data['keywords'], list) and all(isinstance(k, str) for k in data['keywords']), 'Invalid history keywords')
    for key in ('campuses', 'populations', 'academic_years', 'colleges'):
        require(isinstance(data['scope'][key], list) and all(isinstance(v, str) for v in data['scope'][key]), 'Invalid historical scope')
    validity = data['validity']
    require(validity['certainty'] in ('bounded', 'unknown'), 'Invalid historical validity')
    iso_date(validity['from']); iso_date(validity['until'])
    require(not (validity['from'] and validity['until']) or validity['from'] <= validity['until'], 'Inverted history validity')
    require(validity['certainty'] != 'bounded' or bool(validity['until']), 'Bounded history needs end date')
    verification = data['verification']
    require(verification['status'] in STATUSES and bool(verification['method']) and bool(verification['note']), 'Invalid historical verification')
    require(isinstance(verification['human_reviewed'], bool), 'Missing history review declaration')
    if verification['checked_at']:
        timestamp(verification['checked_at'])
    require(verification['status'] != 'verified' or bool(verification['checked_at']), 'Verified history needs check time')
    require(isinstance(data['evidence'], list) and bool(data['evidence']), 'History needs evidence')
    for evidence in data['evidence']:
        key = (evidence['source_id'], evidence['content_hash'])
        require(evidence['source_id'] in sources and key in raw_versions, 'History evidence references missing source version')
        require(bool(evidence['quote']) and bool(evidence['locator']), 'Missing historical quotation/locator')
        text = plain_text(raw_versions[key], sources[evidence['source_id']]['format'])
        require(compact(evidence['quote']) in compact(text), 'Historical quotation not in source version')
    require(isinstance(data['supersedes'], list) and all(old in entry_ids and old != data['id'] for old in data['supersedes']), 'Invalid historical replacement link')
    require(isinstance(data['conflicts'], list) and all(c['entry_id'] in entry_ids and c['status'] in ('resolved', 'unresolved') for c in data['conflicts']), 'Invalid historical conflict link')


def restore_audit(store, audit, *, transactional=True):
    """Validate entire backup, then merge in one transaction; keep active catalog untouched."""
    format_version = audit['format_version']
    require(type(format_version) is int and format_version in (1, 2), 'Unknown audit format')
    registered = store.sources()
    versions = []
    raw_versions = {(r['source_id'], r['content_hash']): r['content']
                    for r in store.connection.execute('SELECT * FROM source_versions')}
    for version in audit['source_versions']:
        require(version['source_id'] in registered, 'Unregistered observation')
        require(version['source_id'] in audit['sources'], 'Observation missing source audit record')
        content = base64.b64decode(version['content_base64'], validate=True)
        require(sha256(content) == version['content_hash'], 'Audit content hash mismatch')
        timestamp(version['captured_at'])
        require(version['origin'] in ('reviewed_catalog', 'unreviewed_observation'), 'Unknown observation origin')
        versions.append((version['source_id'], version['content_hash'], content, version['captured_at'], version['origin']))
        raw_versions[(version['source_id'], version['content_hash'])] = content
    for identifier, state in audit['sources'].items():
        require(identifier in registered, 'Audit contains unregistered source')
        # A historical baseline is evidence only; it never replaces the current baseline.
        require(state['baseline_hash'] is None or (identifier, state['baseline_hash']) in raw_versions, 'Missing audit baseline version')
        require(isinstance(state['review_required'], bool), 'Invalid review flag')
        if state.get('latest_observed_hash'):
            require((identifier, state['latest_observed_hash']) in raw_versions, 'Observation lacks captured version')
    all_checks = {check_key(row): check_record(row) for row in store.connection.execute('SELECT * FROM checks')}
    for check in audit['checks']:
        require(check['source_id'] in registered and check['outcome'] in OUTCOMES, 'Invalid source check')
        require(check['source_id'] in audit['sources'], 'Check missing source audit record')
        timestamp(check['checked_at'])
        require(isinstance(check['note'], str) and bool(check['note']), 'Check needs note')
        if check['outcome'] == 'fetch_failed':
            require(check['content_hash'] is None and check['comparison_hash'] is None, 'Failed fetch cannot supply content')
        else:
            require((check['source_id'], check['content_hash']) in raw_versions, 'Check lacks immutable observation')
        if check['comparison_hash'] is not None:
            require(isinstance(check['comparison_hash'], str) and len(check['comparison_hash']) == 64 and
                    all(c in '0123456789abcdef' for c in check['comparison_hash']), 'Invalid comparison hash')
        all_checks[check_key(check)] = check_record(check)
    for version in versions:
        if version[4] == 'unreviewed_observation':
            require(any(c['source_id'] == version[0] and c['content_hash'] == version[1] for c in all_checks.values()),
                    'Unreviewed source version lacks corresponding observation')
    for identifier, state in audit['sources'].items():
        if state['review_required']:
            source_checks = [c for c in all_checks.values() if c['source_id'] == identifier]
            latest_success = check_summary(newest_checks([c for c in source_checks if c['content_hash']]))
            require(any(c['outcome'] in ('changed', 'needs_review', 'extraction_failed') for c in source_checks) or
                    bool(latest_success and latest_success['outcome'] == 'time_conflict'),
                    'Pending source audit lacks observation evidence')
    reviews = audit['source_reviews'] if format_version == 2 else []
    for review in reviews:
        require(review['source_id'] in registered and (review['source_id'], review['content_hash']) in raw_versions, 'Invalid review source/version')
        require(review['source_id'] in audit['sources'], 'Review missing source audit record')
        require(event_time(review['checked_at']) >= event_time(review['observed_at']), 'Review precedes observation')
        require(bool(review['note']) and bool(review['reviewed_checks']), 'Incomplete review record')
        for key in review['reviewed_checks']:
            require(key in all_checks, 'Review references missing check')
            check = all_checks[key]
            require(check['source_id'] == review['source_id'] and check['content_hash'] == review['content_hash'] and
                    event_time(check['checked_at']) == event_time(review['observed_at']), 'Review/check association mismatch')
    parents = audit['entries'] if format_version == 2 else []
    history = audit['entry_versions'] if format_version == 2 else []
    require(len({p['id'] for p in parents}) == len(parents), 'Duplicate history parent ID')
    entry_ids = {r['id'] for r in store.connection.execute('SELECT id FROM entries')} | {p['id'] for p in parents}
    validated_history = []
    for version in history:
        require(isinstance(version['data'], str) and sha256(version['data'].encode()) == version['data_hash'], 'History content hash mismatch')
        timestamp(version['imported_at'])
        data = json.loads(version['data'])
        require(data['id'] == version['entry_id'] and data['id'] in entry_ids, 'History entry ID mismatch/missing parent')
        validate_history_entry(data, entry_ids, registered, raw_versions)
        validated_history.append(version)
    historical_data = {(v['entry_id'], v['data']) for v in validated_history}
    for parent in parents:
        data = json.loads(parent['data'])
        require(data['id'] == parent['id'] and data['topic'] == parent['topic'], 'History parent ID/topic mismatch')
        require((parent['id'], parent['data']) in historical_data, 'History parent lacks exact version')
    with (store.connection if transactional else nullcontext()):
        for version in versions:
            identifier, digest, _, captured, origin = version
            prior = store.connection.execute('SELECT captured_at FROM source_versions WHERE source_id=? AND content_hash=?', (identifier, digest)).fetchone()
            store.connection.execute('INSERT OR IGNORE INTO source_versions VALUES(?,?,?,?,?)', version)
            if prior and event_time(captured) < event_time(prior['captured_at']):
                store.connection.execute('UPDATE source_versions SET captured_at=?,origin=? WHERE source_id=? AND content_hash=?', (captured, origin, identifier, digest))
        for check in audit['checks']:
            store.record_check(check)
        for review in reviews:
            store.record_review(review)
        for parent in parents:
            store.connection.execute('INSERT OR IGNORE INTO entries VALUES(?,?,?)', (parent['id'], parent['topic'], parent['data']))
        for version in validated_history:
            identifier, digest, data, imported = (version[k] for k in ('entry_id', 'data_hash', 'data', 'imported_at'))
            prior = store.connection.execute('SELECT imported_at FROM entry_versions WHERE entry_id=? AND data_hash=?', (identifier, digest)).fetchone()
            store.connection.execute('INSERT OR IGNORE INTO entry_versions VALUES(?,?,?,?)', (identifier, digest, data, imported))
            if prior and event_time(imported) < event_time(prior['imported_at']):
                store.connection.execute('UPDATE entry_versions SET imported_at=? WHERE entry_id=? AND data_hash=?', (imported, identifier, digest))
        for identifier in audit['sources']:
            store.refresh_source_state(identifier)
    warnings = ['旧审计格式 v1 不包含知识条目修订历史与独立审核记录；未完整恢复这部分历史，未编造时间。'] if format_version == 1 else []
    return {'format_version': format_version, 'restored_versions': len(versions), 'restored_checks': len(audit['checks']),
            'restored_entry_versions': len(validated_history), 'entry_history_included': format_version == 2, 'warnings': warnings}
