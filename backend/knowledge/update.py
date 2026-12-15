"""Manual public-source checks: immutable observations, never automatic approval."""
import ssl
from urllib.request import HTTPRedirectHandler, Request, build_opener, HTTPSHandler
from urllib.parse import urlparse

from .store import public_url, utc_now
from .text import comparison_content, sha256


class SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        public_url(newurl)
        if urlparse(newurl).hostname != urlparse(request.full_url).hostname:
            raise ValueError('Cross-host redirect requires explicit source review')
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def fetch_public(source):
    public_url(source['check_url'])
    opener = build_opener(SameHostRedirect(), HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(Request(source['check_url'], headers={'User-Agent': 'CampusDemo-KnowledgeCheck/1.0'}), timeout=12) as response:
        content = response.read(4_000_001)
    if len(content) > 4_000_000:
        raise ValueError('Source exceeds 4 MB check limit')
    return content


def check_sources(store, *, source_ids=None, fetcher=fetch_public):
    sources = store.sources()
    if source_ids and not set(source_ids) <= sources.keys():
        raise ValueError('Unregistered source ID')
    reports = []
    for identifier, source in sources.items():
        if source_ids and identifier not in source_ids:
            continue
        if not source['public_access']:
            continue
        report = {'source_id': identifier, 'content_hash': None, 'comparison_hash': None}
        content = None
        try:
            content = fetcher(source)
            report['content_hash'] = sha256(content)
        except Exception as error:
            report.update(outcome='fetch_failed', note=f'{type(error).__name__}: {error}; retained previous evidence, not proof of deletion')
        else:
            try:
                comparable = comparison_content(content, source['comparison'])
                report['comparison_hash'] = sha256(comparable)
            except (ValueError, UnicodeError, KeyError) as error:
                report.update(outcome='extraction_failed', note=f'{error}; downloaded version requires review')
            else:
                if source['comparison_hash'] is None:
                    report.update(outcome='needs_review', note='No reviewed text comparison baseline; download success does not establish extractable evidence')
                elif report['comparison_hash'] != source['comparison_hash']:
                    report.update(outcome='changed', note='Content differs from reviewed baseline; related entries excluded until reviewed')
                else:
                    report.update(outcome='unchanged', note='Declared content region matches reviewed baseline; this is not a new fact verification')
        # Observation time is completion, not request start or database insertion order.
        checked_at = report['checked_at'] = utc_now()
        with store.connection:
            if content is not None:
                store.connection.execute('INSERT OR IGNORE INTO source_versions VALUES(?,?,?,?,?)',
                                         (identifier, report['content_hash'], content, checked_at, 'unreviewed_observation'))
            store.record_check(report)
            store.refresh_source_state(identifier)
        reports.append(report)
    return reports
