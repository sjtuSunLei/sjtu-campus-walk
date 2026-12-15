"""Shared read-only answer evidence checks; no retrieval or role decisions."""
from .store import sha256, encoded, public_url
from .text import compact, plain_text


def check_evidence(store, entry):
    current = next(item for item in store.entries() if item['id'] == entry['id'])
    current.pop('_active')
    if not store.connection.execute('SELECT 1 FROM entry_versions WHERE entry_id=? AND data_hash=?',
                                    (entry['id'], sha256(encoded(current).encode()))).fetchone():
        raise ValueError('Knowledge entry integrity mismatch')
    for citation in entry['sources']:
        public_url(citation['url'])
        raw = store.connection.execute('SELECT content FROM source_versions WHERE source_id=? AND content_hash=?',
                                       (citation['source_id'], citation['content_hash'])).fetchone()
        if not raw or sha256(bytes(raw['content'])) != citation['content_hash']:
            raise ValueError('Knowledge evidence bytes missing or corrupted')
        source = store.sources()[citation['source_id']]
        if compact(citation['quote']) not in compact(plain_text(bytes(raw['content']), source['format'])):
            raise ValueError('Knowledge quote is not present in registered evidence')


def answer_sources(materials):
    return [{**{key: citation[key] for key in ('source_id', 'title', 'publisher', 'source_type', 'url', 'attribution')},
             'entry_id': entry['id'], 'verified_at': entry['verification']['checked_at'],
             'limitations': entry['limitations'], 'kind': entry['kind'],
             'scope': entry['scope'], 'validity': entry['validity']}
            for entry in materials for citation in entry['sources']]
