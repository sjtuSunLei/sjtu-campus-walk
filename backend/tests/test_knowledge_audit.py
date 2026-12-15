"""P1/P2 regressions: only synthetic files and temporary SQLite databases."""
import copy
import base64
import json
import unittest
from backend.tests.isolation import IsolatedTestCase
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch

from backend.knowledge.audit import export_audit, restore_audit
from backend.knowledge.retrieve import search
from backend.knowledge.store import KnowledgeStore, encoded
from backend.knowledge.text import sha256
from backend.knowledge.update import check_sources
from backend.tests import test_knowledge as fixtures

CONTENT, DAY, source = fixtures.CONTENT, fixtures.DAY, fixtures.source

T0 = '2026-10-08T08:00:00+00:00'
T1 = '2026-10-08T09:00:00+00:00'
T2 = '2026-10-08T10:00:00+00:00'
T3 = '2026-10-08T11:00:00+00:00'
T4 = '2026-10-08T12:00:00+00:00'
A, B = CONTENT + ' 版本A', CONTENT + ' 版本B'


class AuditRegressionTests(IsolatedTestCase):
    tearDown = fixtures.FixtureTests.tearDown
    write = fixtures.FixtureTests.write
    reimport = fixtures.FixtureTests.reimport
    query = fixtures.FixtureTests.query
    count = fixtures.FixtureTests.count

    def setUp(self):
        with patch('backend.knowledge.store.utc_now', return_value=T0):
            fixtures.FixtureTests.setUp(self)

    def observe(self, content, at):
        with patch('backend.knowledge.update.utc_now', return_value=at):
            return check_sources(self.store, fetcher=lambda _: content.encode())[0]

    def approve(self, content, at):
        self.sources[0] = source(content=content)
        self.sources[0]['fetched_at'] = at
        self.sources[0]['review_ack'] = {'observed_hash': sha256(content.encode()), 'checked_at': at, 'note': '合成测试实际审核'}
        self.content['fixture-source'] = content
        self.entries[0]['evidence'][0]['content_hash'] = sha256(content.encode())
        self.entries[0]['verification']['checked_at'] = at
        with patch('backend.knowledge.store.utc_now', return_value=at):
            return self.reimport()

    def latest(self):
        return self.store.observation_state('fixture-source')

    def dump(self):
        return list(self.store.connection.iterdump())

    def version_rows(self, store):
        return [dict(row) for row in store.connection.execute('SELECT * FROM entry_versions ORDER BY entry_id,data_hash')]

    def test_old_audit_cannot_regress_B_or_allow_review_of_A(self):
        self.observe(A, T1)
        old = export_audit(self.store)
        self.observe(B, T2)
        restore_audit(self.store, old)
        self.assertEqual(self.latest()['latest_observed_hash'], sha256(B.encode()))
        self.assertEqual(self.latest()['latest_check']['content_hash'], sha256(B.encode()))
        self.assertFalse(self.query()['results'])
        before = self.dump()
        with self.assertRaisesRegex(ValueError, 'latest captured version'):
            self.approve(A, T3)
        self.assertEqual(self.dump(), before)
        self.assertFalse(self.query()['results'])
        self.approve(B, T3)
        self.assertTrue(self.query()['results'])

    def test_old_clean_audit_cannot_clear_new_review(self):
        clean = export_audit(self.store)
        self.observe(B, T2)
        restore_audit(self.store, clean)
        self.assertTrue(self.latest()['review_required'])
        self.assertEqual(self.latest()['latest_observed_hash'], sha256(B.encode()))

    def test_old_pending_backup_does_not_overturn_newer_valid_review(self):
        self.observe(A, T1)
        old = export_audit(self.store)
        self.observe(B, T2)
        self.approve(B, T3)
        current = copy.deepcopy(self.store.entries())
        restore_audit(self.store, old)
        self.assertFalse(self.latest()['review_required'])
        self.assertEqual(self.latest()['latest_observed_hash'], sha256(B.encode()))
        self.assertEqual(self.store.entries(), current)
        self.assertTrue(self.query()['results'])

    def test_equal_instant_conflicting_content_needs_later_observation(self):
        self.observe(A, T1)
        backup_a = export_audit(self.store)
        self.observe(B, '2026-10-08T17:00:00+08:00')  # Same instant, not a later string.
        backup_b = export_audit(self.store)
        restore_audit(self.store, backup_a)
        self.assertTrue(self.latest()['observation_conflict'])
        self.assertIsNone(self.latest()['latest_observed_hash'])
        self.assertEqual(self.latest()['latest_check']['outcome'], 'time_conflict')
        for content in (A, B):
            with self.assertRaisesRegex(ValueError, 'uncertain'):
                self.approve(content, T3)
        # Reverse restore order yields the same state, never an arbitrary winner.
        self.sources = [source()]
        self.content['fixture-source'] = CONTENT
        self.entries[0]['evidence'][0]['content_hash'] = self.sources[0]['content_hash']
        self.write()
        with KnowledgeStore(self.root / 'reverse.sqlite3') as reverse:
            reverse.import_directory(self.root)
            restore_audit(reverse, backup_b)
            restore_audit(reverse, backup_a)
            self.assertEqual(reverse.observation_state('fixture-source'), self.latest())
        self.observe(B, T4)
        self.assertFalse(self.latest()['observation_conflict'])
        self.assertTrue(self.latest()['review_required'])
        self.approve(B, T4)
        self.assertTrue(self.query()['results'])

    def test_checks_ordered_by_time_not_insertion_or_timezone_string(self):
        self.observe(B, '2026-10-08T18:00:00+08:00')  # 10:00 UTC
        self.observe(A, T1)  # Older event inserted later.
        self.assertEqual(self.latest()['latest_observed_hash'], sha256(B.encode()))
        self.assertEqual(self.latest()['latest_observed_at'], T2)
        self.approve(B, T3)
        self.assertTrue(self.query()['results'])

    def test_failure_does_not_replace_successful_content_or_pending_review(self):
        self.observe(B, T2)
        with patch('backend.knowledge.update.utc_now', return_value=T3):
            check_sources(self.store, fetcher=lambda _: (_ for _ in ()).throw(TimeoutError('合成失败')))
        state = self.latest()
        self.assertEqual(state['latest_check']['outcome'], 'fetch_failed')
        self.assertEqual(state['latest_successful_content']['content_hash'], sha256(B.encode()))
        self.assertEqual(state['latest_observed_hash'], sha256(B.encode()))
        self.assertEqual(state['latest_observed_at'], T2)
        self.assertTrue(state['review_required'])
        self.assertFalse(self.query()['results'])

    def test_review_time_before_successful_observation_rejected(self):
        self.observe(B, T2)
        before = self.dump()
        with self.assertRaisesRegex(ValueError, 'predates'):
            self.approve(B, T1)
        self.assertEqual(self.dump(), before)

    def test_unknown_additional_same_time_event_invalidates_earlier_approval(self):
        self.observe(A, T1)
        self.approve(A, T2)
        reviewed_a = export_audit(self.store)
        self.observe(B, T1)
        restore_audit(self.store, reviewed_a)
        self.assertTrue(self.latest()['observation_conflict'])
        self.assertFalse(self.query()['results'])

    def test_two_revisions_rebuild_exact_payload_hashes_and_original_times(self):
        self.entries[0].update(body='借书测试建议。', kind='life_advice')
        self.entries[0]['evidence'][0]['quote'] = '借书测试建议。'
        self.entries[0]['scope']['academic_years'] = ['2026']
        self.entries[0]['verification'].update(checked_at=T1, note='第一次修订')
        with patch('backend.knowledge.store.utc_now', return_value=T1):
            self.reimport()
        second = source('second-source')
        self.sources.append(second)
        self.content[second['id']] = CONTENT
        self.entries[0].update(body='宿舍测试说明。', topic='housing', kind='general_intro', roles=['roommate'])
        self.entries[0]['evidence'] = [{'source_id': second['id'], 'content_hash': second['content_hash'], 'quote': '宿舍测试说明。', 'locator': '第二来源'}]
        self.entries[0]['verification'].update(checked_at=T2, note='第二次修订')
        with patch('backend.knowledge.store.utc_now', return_value=T2):
            self.reimport()
        expected = self.version_rows(self.store)
        self.assertEqual(len(expected), 3)
        backup = export_audit(self.store)
        with KnowledgeStore(self.root / 'rebuilt.sqlite3') as rebuilt:
            with patch('backend.knowledge.store.utc_now', return_value=T4):
                rebuilt.import_directory(self.root)
            current_before = copy.deepcopy(rebuilt.entries())
            restore_audit(rebuilt, backup)
            self.assertEqual(self.version_rows(rebuilt), expected)
            self.assertEqual(rebuilt.entries(), current_before)
            restore_audit(rebuilt, backup)
            self.assertEqual(self.version_rows(rebuilt), expected)
            for version in self.version_rows(rebuilt):
                self.assertEqual(sha256(version['data'].encode()), version['data_hash'])

    def test_history_cannot_replace_current_formal_entry(self):
        old = export_audit(self.store)
        self.entries[0]['body'] = '当前正式正文，非旧版本。'
        with patch('backend.knowledge.store.utc_now', return_value=T2):
            self.reimport()
        current = copy.deepcopy(self.store.entries())
        restore_audit(self.store, old)
        self.assertEqual(self.store.entries(), current)

    def test_missing_archived_parent_restored_only_as_inactive_history(self):
        self.entries = []
        self.reimport()
        backup = export_audit(self.store)
        with KnowledgeStore(self.root / 'archived.sqlite3') as rebuilt:
            rebuilt.import_directory(self.root)
            self.assertEqual(rebuilt.entries(), [])
            restore_audit(rebuilt, backup)
            self.assertEqual(rebuilt.inspect(DAY)[0]['effective_status'], 'archived')
            self.assertFalse(search(rebuilt, '借书', as_of=DAY)['results'])
            self.assertEqual(len(self.version_rows(rebuilt)), 1)

    def test_repeat_restore_is_idempotent_including_reviews_and_checks(self):
        self.observe(B, T2)
        self.approve(B, T3)
        backup = export_audit(self.store)
        before = self.dump()
        restore_audit(self.store, backup)
        restore_audit(self.store, backup)
        self.assertEqual(self.dump(), before)

    def test_corrupt_history_is_rejected_atomically(self):
        self.observe(B, T2)
        backup = export_audit(self.store)
        self.entries[0]['body'] = '本库保留的当前内容。'
        self.reimport()
        before = self.dump()
        for mutation in ('hash', 'identity', 'source', 'field', 'time', 'review', 'missing_checks'):
            with self.subTest(mutation=mutation):
                broken = copy.deepcopy(backup)
                version = broken['entry_versions'][0]
                if mutation == 'hash':
                    version['data_hash'] = '0' * 64
                elif mutation == 'time':
                    version['imported_at'] = '2026-10-08T08:00:00'
                elif mutation == 'review':
                    broken['source_reviews'] = [{'source_id': 'fixture-source', 'content_hash': sha256(B.encode()),
                                                'checked_at': T3, 'observed_at': T2, 'reviewed_checks': ['missing'], 'note': '损坏引用'}]
                elif mutation == 'missing_checks':
                    # A new downloaded version has no matching check in either
                    # the backup or existing DB; known existing checks are valid.
                    content = (CONTENT + ' 未记录检查的观察').encode()
                    broken['source_versions'][-1]['content_base64'] = base64.b64encode(content).decode()
                    broken['source_versions'][-1]['content_hash'] = sha256(content)
                else:
                    data = json.loads(version['data'])
                    if mutation == 'identity':
                        data['id'] = 'wrong-id'
                    elif mutation == 'source':
                        data['evidence'][0]['source_id'] = 'missing'
                    else:
                        del data['verification']
                    version['data'] = encoded(data)
                    version['data_hash'] = sha256(version['data'].encode())
                with self.assertRaises((ValueError, KeyError)):
                    restore_audit(self.store, broken)
                self.assertEqual(self.dump(), before)

    def test_v1_reports_missing_history_and_cannot_clear_newer_state(self):
        self.observe(A, T1)
        legacy = export_audit(self.store)
        legacy['format_version'] = 1
        for key in ('entries', 'entry_versions', 'source_reviews'):
            del legacy[key]
        self.observe(B, T2)
        report = restore_audit(self.store, legacy)
        self.assertFalse(report['entry_history_included'])
        self.assertEqual(report['restored_entry_versions'], 0)
        self.assertIn('不包含知识条目修订历史', report['warnings'][0])
        self.assertEqual(self.latest()['latest_observed_hash'], sha256(B.encode()))
        self.assertFalse(self.query()['results'])
        self.approve(B, T3)
        restore_audit(self.store, legacy)
        self.assertTrue(self.query()['results'])

    def test_existing_v1_database_valid_review_migrates_without_inventing_time(self):
        self.observe(A, T1)
        old = export_audit(self.store)
        self.observe(B, T2)
        self.approve(B, T3)
        # Only synthetic DB: simulate the old schema's absence of separate reviews.
        with self.store.connection:
            self.store.connection.execute('DELETE FROM source_reviews')
        self.store.close()
        self.store = KnowledgeStore(self.root / 'test.sqlite3')
        restore_audit(self.store, old)
        self.assertTrue(self.query()['results'])
        review = json.loads(self.store.connection.execute('SELECT data FROM source_reviews').fetchone()[0])
        self.assertEqual(review['checked_at'], T3)
        self.assertEqual(review['observed_at'], T2)

    def test_legacy_wrong_review_of_A_cannot_be_migrated_as_valid(self):
        self.observe(A, T1)
        self.observe(B, T2)
        bad_source = source(content=A)
        bad_source['review_ack'] = {'observed_hash': sha256(A.encode()), 'checked_at': T3, 'note': '模拟旧漏洞误审A'}
        with self.store.connection:
            self.store.connection.execute('UPDATE sources SET data=?,review_required=0,latest_observed_hash=?', (encoded(bad_source), sha256(A.encode())))
        self.store.close()
        self.store = KnowledgeStore(self.root / 'test.sqlite3')
        self.assertEqual(self.latest()['latest_observed_hash'], sha256(B.encode()))
        self.assertTrue(self.latest()['review_required'])
        self.assertEqual(self.count('source_reviews'), 0)

    def test_cli_import_and_corrupt_restore_roll_back_together(self):
        from backend.knowledge.__main__ import main
        backup = export_audit(self.store)
        backup['entry_versions'][0]['data_hash'] = '0' * 64
        path = self.root / 'broken.json'
        path.write_text(json.dumps(backup), encoding='utf-8')
        database = self.root / 'cli.sqlite3'
        with patch('sys.argv', ['knowledge', '--db', str(database), 'import', '--data', str(self.root), '--audit', str(path)]):
            with redirect_stderr(StringIO()), redirect_stdout(StringIO()), self.assertRaises(SystemExit) as error:
                main()
        self.assertEqual(error.exception.code, 1)
        with KnowledgeStore(database) as fresh:
            self.assertEqual(fresh.connection.execute('SELECT count(*) FROM entries').fetchone()[0], 0)
            self.assertEqual(fresh.connection.execute('SELECT count(*) FROM sources').fetchone()[0], 0)

    def test_unknown_or_mistyped_format_rejected_without_writes(self):
        backup = export_audit(self.store)
        before = self.dump()
        for value in (None, True, 0, 3, '2'):
            with self.subTest(value=value):
                backup['format_version'] = value
                with self.assertRaisesRegex(ValueError, 'Unknown audit format'):
                    restore_audit(self.store, backup)
                self.assertEqual(self.dump(), before)


if __name__ == '__main__':
    unittest.main()
