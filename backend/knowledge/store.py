"""Validated, rebuildable SQLite evidence catalog. No chat/user data is stored."""
import json
import re
import sqlite3
from contextlib import nullcontext
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from .text import compact, comparison_content, plain_text, sha256

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'knowledge'
DEFAULT_DB = DATA / '.local/knowledge.sqlite3'
ROLES = {
    'gate_guard', 'senior_guide', 'roommate', 'library_assistant',
    'official_notice', 'canteen_staff', 'repair_worker',
}
TOPICS = {'arrival', 'library', 'housing', 'campus_life', 'health'}
KINDS = {'official_rule', 'general_intro', 'life_advice', 'game_setting'}
STATUSES = {'verified', 'pending', 'needs_review', 'expired', 'replaced', 'conflict', 'rejected'}


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def iso_date(value):
    if value is not None:
        date.fromisoformat(value)


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None, 'Timestamp must include timezone')


def event_time(value):
    timestamp(value)
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def check_record(row):
    return {key: row[key] for key in ('source_id', 'checked_at', 'outcome', 'content_hash', 'comparison_hash', 'note')}


def check_key(record):
    normalized = {**check_record(record), 'checked_at': event_time(record['checked_at']).isoformat()}
    return sha256(encoded(normalized).encode())


def newest_checks(checks):
    if not checks:
        return []
    newest = max(event_time(check['checked_at']) for check in checks)
    return sorted((check for check in checks if event_time(check['checked_at']) == newest), key=check_key)


def check_summary(checks):
    if not checks:
        return None
    signatures = {(c['outcome'], c['content_hash'], c['comparison_hash']) for c in checks}
    if len(signatures) == 1:
        return checks[0]
    return {'source_id': checks[0]['source_id'], 'checked_at': event_time(checks[0]['checked_at']).isoformat(),
            'outcome': 'time_conflict', 'content_hash': None, 'comparison_hash': None,
            'note': 'Different observations at the same instant; no import-order winner', 'candidates': checks}


def public_url(value):
    url = urlparse(value)
    require(url.scheme == 'https' and bool(url.hostname) and not url.username and not url.password, 'Use public HTTPS URLs')


def local_path(root: Path, name: str):
    result = (root / name).resolve()
    require(result.is_relative_to(root.resolve()), 'Snapshot path escapes data directory')
    return result


def load_bundle(directory: Path):
    """Reject broken provenance before changing the database; assertions never confer trust."""
    sources = json.loads((directory / 'sources.json').read_text(encoding='utf-8-sig'))
    entries = json.loads((directory / 'entries.json').read_text(encoding='utf-8-sig'))
    require(len({s['id'] for s in sources}) == len(sources), 'Duplicate source ID')
    require(len({e['id'] for e in entries}) == len(entries), 'Duplicate knowledge ID')
    source_map = {}
    for source in sources:
        for key in ('id', 'title', 'publisher', 'url', 'source_type', 'fetched_at', 'access_status', 'extraction_status'):
            require(bool(source.get(key)), f'Source missing {key}')
        public_url(source['url'])
        public_url(source['check_url'])
        require(source['source_type'] in ('official', 'wiki', 'other'), 'Unknown source type')
        require(source['access_status'] in ('ok', 'failed') and source['extraction_status'] in ('ok', 'failed'), 'Unknown source access/extraction status')
        timestamp(source['fetched_at'])
        iso_date(source['published_at'])
        require(source['public_access'] is True, 'Only explicitly registered public sources')
        if source['source_type'] == 'wiki':
            require(bool(source['wiki_path']) and re.fullmatch(r'[0-9a-f]{40}', source['wiki_commit'] or ''), 'Wiki needs path and commit')
        if source['snapshot_path']:
            content = local_path(directory, source['snapshot_path']).read_bytes()
            require(sha256(content) == source['content_hash'], f'Source hash mismatch: {source["id"]}')
            if source['extraction_status'] == 'ok':
                require(sha256(comparison_content(content, source['comparison'])) == source['comparison_hash'], 'Comparison hash mismatch')
            source_map[source['id']] = (source, plain_text(content, source['format']) if source['format'] != 'binary' else '')
        else:
            require(source['content_hash'] is None and source['access_status'] != 'ok', 'Missing successful snapshot')
            source_map[source['id']] = (source, '')
    for entry in entries:
        for key in ('id', 'topic', 'title', 'body', 'kind', 'scope', 'validity', 'evidence', 'verification', 'supersedes', 'conflicts', 'roles', 'keywords'):
            require(key in entry, f'Entry missing {key}')
        require(entry['topic'] in TOPICS and entry['kind'] in KINDS, 'Unknown topic/kind')
        require(bool(entry['body'].strip()) and bool(entry['title'].strip()), 'Empty entry')
        require(bool(entry['roles']) and set(entry['roles']) <= ROLES, 'Unknown NPC role')
        require(bool(entry.get('limitations')), 'Entry needs explicit applicability limitations')
        for key in ('campuses', 'populations', 'academic_years', 'colleges'):
            require(isinstance(entry['scope'][key], list), f'Scope {key} must be a list')
        validity = entry['validity']
        require(validity['certainty'] in ('bounded', 'unknown'), 'Declare validity certainty')
        iso_date(validity['from']); iso_date(validity['until'])
        require(not (validity['from'] and validity['until']) or validity['from'] <= validity['until'], 'Inverted validity')
        require(validity['certainty'] != 'bounded' or bool(validity['until']), 'Bounded validity needs end date')
        verification = entry['verification']
        require(verification['status'] in STATUSES, 'Unknown verification status')
        require(bool(verification['note']) and bool(verification['method']), 'Verification needs method/note')
        require(isinstance(verification.get('human_reviewed'), bool), 'Declare whether human review occurred')
        if verification['checked_at']:
            timestamp(verification['checked_at'])
        require(bool(entry['evidence']), 'Entry needs evidence (even pending candidates)')
        for evidence in entry['evidence']:
            require(evidence['source_id'] in source_map, 'Unknown source')
            source, text = source_map[evidence['source_id']]
            require(evidence['content_hash'] == source['content_hash'], 'Evidence version mismatch')
            require(bool(evidence['locator']) and bool(evidence['quote']), 'Missing quotation/locator')
            require(compact(evidence['quote']) in compact(text), f'Quotation not in source: {entry["id"]}')
        if verification['status'] == 'verified':
            require(bool(verification['checked_at']), 'Verified entry needs check time')
            require(bool(entry['scope']['campuses']) and bool(entry['scope']['populations']), 'Verified entry needs known scope')
            require(all(source_map[e['source_id']][0]['access_status'] == 'ok' and source_map[e['source_id']][0]['extraction_status'] == 'ok' for e in entry['evidence']), 'Cannot verify inaccessible/unextracted source')
            if entry['kind'] == 'official_rule':
                require(any(source_map[e['source_id']][0]['source_type'] == 'official' for e in entry['evidence']), 'Official rule requires official evidence')
        for old in entry['supersedes']:
            require(old in {e['id'] for e in entries} and old != entry['id'], 'Unknown/self replaced entry')
        for conflict in entry['conflicts']:
            require(conflict['entry_id'] in {e['id'] for e in entries} and conflict['status'] in ('unresolved', 'resolved'), 'Invalid conflict')
    return sources, entries


class KnowledgeStore:
    def __init__(self, path: Path = DEFAULT_DB, *, readonly=False):
        path = Path(path)
        if readonly:
            # Game requests must never create, migrate, approve or fetch a catalog.
            self.path = path
            self.connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
            self.connection.row_factory = sqlite3.Row
            try:
                self.connection.execute('PRAGMA query_only=ON')
                tables = {row[0] for row in self.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                require({'sources', 'source_versions', 'entries', 'entry_versions', 'checks', 'catalog'} <= tables, 'Knowledge schema incomplete')
                self._has_source_reviews = 'source_reviews' in tables
                self.connection.execute('SELECT value FROM catalog LIMIT 1')
                if self.connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise ValueError('Knowledge database integrity check failed')
                # All reads in this connection see one coherent catalog snapshot.
                self.connection.execute('BEGIN')
            except Exception:
                self.connection.close()
                raise
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute('PRAGMA foreign_keys=ON')
        self.connection.executescript('''
            CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY, data TEXT NOT NULL, review_required INTEGER NOT NULL DEFAULT 0,
                latest_check TEXT, latest_observed_hash TEXT);
            CREATE TABLE IF NOT EXISTS source_versions (
                source_id TEXT NOT NULL REFERENCES sources(id), content_hash TEXT NOT NULL,
                content BLOB NOT NULL, captured_at TEXT NOT NULL, origin TEXT NOT NULL,
                PRIMARY KEY(source_id, content_hash));
            CREATE TABLE IF NOT EXISTS entries (
                id TEXT PRIMARY KEY, topic TEXT NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS entry_versions (
                entry_id TEXT NOT NULL REFERENCES entries(id), data_hash TEXT NOT NULL,
                data TEXT NOT NULL, imported_at TEXT NOT NULL, PRIMARY KEY(entry_id, data_hash));
            CREATE TABLE IF NOT EXISTS checks (
                id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
                checked_at TEXT NOT NULL, outcome TEXT NOT NULL, content_hash TEXT,
                comparison_hash TEXT, note TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS source_reviews (
                source_id TEXT NOT NULL REFERENCES sources(id), review_hash TEXT NOT NULL,
                data TEXT NOT NULL, PRIMARY KEY(source_id, review_hash));
            CREATE TABLE IF NOT EXISTS catalog (
                key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS entries_topic ON entries(topic);
        ''')
        # Existing v1 databases may contain an actual approved review_ack but no
        # separate review table. Reconstruct only associations proved by checks.
        with self.connection:
            for row in self.connection.execute('SELECT * FROM sources').fetchall():
                source = json.loads(row['data'])
                ack = source.get('review_ack')
                reviews = self.connection.execute('SELECT 1 FROM source_reviews WHERE source_id=?', (row['id'],)).fetchone()
                if not row['review_required'] and ack and not reviews:
                    checks = [check_record(c) for c in self.connection.execute('SELECT * FROM checks WHERE source_id=? AND content_hash IS NOT NULL', (row['id'],))
                              if event_time(c['checked_at']) <= event_time(ack['checked_at'])]
                    observed = newest_checks(checks)
                    summary = check_summary(observed)
                    if summary and summary['outcome'] != 'time_conflict' and summary['content_hash'] == ack['observed_hash'] == source['content_hash']:
                        self.record_review({'source_id': row['id'], 'content_hash': ack['observed_hash'],
                                            'checked_at': ack['checked_at'], 'observed_at': event_time(summary['checked_at']).isoformat(),
                                            'reviewed_checks': sorted(check_key(c) for c in observed), 'note': ack['note']})
                self.refresh_source_state(row['id'])

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def observation_state(self, identifier):
        row = self.connection.execute('SELECT * FROM sources WHERE id=?', (identifier,)).fetchone()
        require(row is not None, 'Unknown source state')
        source = json.loads(row['data'])
        checks = [check_record(c) for c in self.connection.execute('SELECT * FROM checks WHERE source_id=?', (identifier,))]
        latest = check_summary(newest_checks(checks))
        successful = newest_checks([c for c in checks if c['content_hash'] is not None])
        observation = check_summary(successful)
        conflict = observation is not None and observation['outcome'] == 'time_conflict'
        # A legacy read-only catalog has no independent approvals. Treat changed
        # evidence conservatively; only explicit writable preparation migrates approvals.
        reviews = [json.loads(r['data']) for r in self.connection.execute('SELECT data FROM source_reviews WHERE source_id=?', (identifier,))] if getattr(self, '_has_source_reviews', True) else []
        reviews = [r for r in reviews if r['content_hash'] == source['content_hash']]
        approval = max(reviews, key=lambda r: (event_time(r['observed_at']), event_time(r['checked_at'])), default=None)
        triggers = [c for c in checks if c['outcome'] in ('changed', 'needs_review', 'extraction_failed')]
        pending = any(approval is None or event_time(c['checked_at']) > event_time(approval['observed_at']) or
                      (event_time(c['checked_at']) == event_time(approval['observed_at']) and check_key(c) not in approval['reviewed_checks'])
                      for c in triggers)
        # Incomplete legacy state cannot be made safe by guessing an observation time.
        legacy_pending = bool(row['review_required']) and not checks and approval is None
        return {'latest_check': latest, 'latest_successful_content': observation,
                'latest_observed_hash': observation['content_hash'] if observation else None,
                'latest_observed_at': event_time(observation['checked_at']).isoformat() if observation else None,
                'observation_conflict': conflict, 'review_required': bool(conflict or pending or legacy_pending)}

    def refresh_source_state(self, identifier):
        state = self.observation_state(identifier)
        self.connection.execute('UPDATE sources SET latest_check=?,latest_observed_hash=?,review_required=? WHERE id=?',
                                (encoded(state['latest_check']) if state['latest_check'] else None,
                                 state['latest_observed_hash'], int(state['review_required']), identifier))
        return state

    def record_check(self, record):
        existing = {check_key(c) for c in self.connection.execute('SELECT * FROM checks WHERE source_id=?', (record['source_id'],))}
        if check_key(record) not in existing:
            self.connection.execute('INSERT INTO checks(source_id,checked_at,outcome,content_hash,comparison_hash,note) VALUES(?,?,?,?,?,?)',
                                    tuple(record[k] for k in ('source_id', 'checked_at', 'outcome', 'content_hash', 'comparison_hash', 'note')))

    def record_review(self, record):
        data = encoded(record)
        self.connection.execute('INSERT OR IGNORE INTO source_reviews VALUES(?,?,?)',
                                (record['source_id'], sha256(data.encode()), data))

    def import_directory(self, directory: Path = DATA, *, commit=True):
        sources, entries = load_bundle(Path(directory))
        now = utc_now()
        with (self.connection if commit else nullcontext()):
            for source in sources:
                existing = self.connection.execute('SELECT * FROM sources WHERE id=?', (source['id'],)).fetchone()
                # A reimport of the old catalog must never clear change-triggered review.
                state = self.observation_state(source['id']) if existing else None
                review = state['review_required'] if state else False
                if review and source.get('review_ack'):
                    ack = source['review_ack']
                    timestamp(ack['checked_at'])
                    require(not state['observation_conflict'] and state['latest_successful_content'] is not None,
                            'Observation order is uncertain; obtain a later unambiguous version before review')
                    require(ack['observed_hash'] == state['latest_observed_hash'] == source['content_hash'], 'Review must acknowledge latest captured version')
                    require(event_time(ack['checked_at']) >= event_time(state['latest_observed_at']), 'Review predates observed content')
                    require(bool(ack['note']), 'Review acknowledgement requires note')
                    checks = [check_record(c) for c in self.connection.execute('SELECT * FROM checks WHERE source_id=? AND content_hash IS NOT NULL', (source['id'],))]
                    self.record_review({'source_id': source['id'], 'content_hash': ack['observed_hash'],
                                        'checked_at': ack['checked_at'], 'observed_at': state['latest_observed_at'],
                                        'reviewed_checks': sorted(check_key(c) for c in newest_checks(checks)), 'note': ack['note']})
                    review = 0
                self.connection.execute('''INSERT INTO sources(id,data,review_required) VALUES(?,?,?)
                    ON CONFLICT(id) DO UPDATE SET data=excluded.data,review_required=excluded.review_required''',
                    (source['id'], encoded(source), review))
                if source['snapshot_path']:
                    content = local_path(Path(directory), source['snapshot_path']).read_bytes()
                    self.connection.execute('INSERT OR IGNORE INTO source_versions VALUES(?,?,?,?,?)',
                                            (source['id'], source['content_hash'], content, source['fetched_at'], 'reviewed_catalog'))
                self.refresh_source_state(source['id'])
            for entry in entries:
                data = encoded(entry)
                self.connection.execute('INSERT INTO entries VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET topic=excluded.topic,data=excluded.data',
                                        (entry['id'], entry['topic'], data))
                self.connection.execute('INSERT OR IGNORE INTO entry_versions VALUES(?,?,?,?)', (entry['id'], sha256(data.encode()), data, now))
            # Missing catalog entries are archived, never silently deleted or left answerable.
            self.connection.execute("INSERT INTO catalog VALUES('active_ids',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                                    (encoded([entry['id'] for entry in entries]),))
        return {'sources': len(sources), 'entries': len(entries)}

    def sources(self):
        result = {}
        for row in self.connection.execute('SELECT * FROM sources'):
            state = self.observation_state(row['id'])
            result[row['id']] = {**json.loads(row['data']), '_review_required': state['review_required'],
                                 '_latest_check': state['latest_check'],
                                 '_latest_successful_content': state['latest_successful_content'],
                                 '_observation_conflict': state['observation_conflict']}
        return result

    def entries(self):
        active = self.connection.execute("SELECT value FROM catalog WHERE key='active_ids'").fetchone()
        ids = set(json.loads(active['value'])) if active else set()
        return [{**json.loads(row['data']), '_active': row['id'] in ids} for row in self.connection.execute('SELECT * FROM entries')]

    def inspect(self, as_of=None):
        from .retrieve import effective_status, today
        sources = self.sources()
        entries = self.entries()
        day = as_of or today()
        iso_date(day)
        return [{**entry, 'effective_status': effective_status(entry, entries, sources, day)} for entry in entries]
