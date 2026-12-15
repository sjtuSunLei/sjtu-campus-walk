"""Evidence-catalog tests. Synthetic facts live only in temporary directories."""
import copy
import json
import tempfile
import unittest
from backend.tests.isolation import IsolatedTestCase
from collections import Counter
from pathlib import Path

from backend.knowledge.audit import export_audit, restore_audit
from backend.knowledge.retrieve import search
from backend.knowledge.store import DATA, KnowledgeStore, load_bundle
from backend.knowledge.text import comparison_content, plain_text, sha256
from backend.knowledge.update import check_sources

DAY = '2026-10-08'
STAMP = '2026-10-08T08:00:00+00:00'
CONTENT = '合成测试资料，不是校园事实。借书测试规定。借书测试建议。宿舍测试说明。'


def temporary_workspace():
    # Keep SQLite journals in the writable workspace on restricted Windows hosts.
    parent = DATA / '.local'
    parent.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=parent, prefix='knowledge-test-')


def source(identifier='fixture-source', content=CONTENT):
    digest = sha256(content.encode())
    return {
        'id': identifier, 'title': '仅测试来源', 'publisher': '合成测试',
        'url': f'https://example.org/{identifier}', 'check_url': f'https://example.org/{identifier}',
        'source_type': 'official', 'published_at': None, 'fetched_at': STAMP,
        'public_access': True, 'snapshot_path': f'{identifier}.md', 'content_hash': digest,
        'format': 'markdown', 'wiki_path': None, 'wiki_commit': None,
        'access_status': 'ok', 'extraction_status': 'ok', 'comparison': {'mode': 'bytes'},
        'comparison_hash': digest, 'attribution': '仅测试，禁止作为正式依据',
    }


def entry(identifier='fixture-entry', source_record=None):
    record = source_record or source()
    return {
        'id': identifier, 'topic': 'library', 'title': '借书测试规定', 'body': '借书测试规定。',
        'kind': 'official_rule', 'scope': {'campuses': ['minhang'], 'populations': ['undergraduate'],
        'academic_years': [], 'colleges': ['all']},
        'validity': {'from': None, 'until': None, 'certainty': 'unknown'},
        'evidence': [{'source_id': record['id'], 'content_hash': record['content_hash'],
                      'quote': '借书测试规定。', 'locator': '合成测试句'}],
        'verification': {'status': 'verified', 'checked_at': STAMP, 'method': 'synthetic_test',
                         'human_reviewed': False, 'note': '仅测试，非真实核验'},
        'supersedes': [], 'conflicts': [], 'roles': ['library_assistant'],
        'keywords': ['借书'], 'limitations': '合成测试，不可混入正式知识库',
    }


class FixtureTests(IsolatedTestCase):
    def setUp(self):
        self.temp = temporary_workspace()
        self.root = Path(self.temp.name)
        self.store = KnowledgeStore(self.root / 'test.sqlite3')
        self.sources = [source()]
        self.entries = [entry()]
        self.content = {'fixture-source': CONTENT}
        self.write()
        self.store.import_directory(self.root)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def write(self):
        for record in self.sources:
            (self.root / record['snapshot_path']).write_bytes(self.content[record['id']].encode())
        (self.root / 'sources.json').write_text(json.dumps(self.sources, ensure_ascii=False), encoding='utf-8')
        (self.root / 'entries.json').write_text(json.dumps(self.entries, ensure_ascii=False), encoding='utf-8')

    def reimport(self):
        self.write()
        return self.store.import_directory(self.root)

    def query(self, **kwargs):
        return search(self.store, '请问借书应该注意什么', as_of=DAY, **kwargs)

    def count(self, table):
        return self.store.connection.execute(f'SELECT count(*) FROM {table}').fetchone()[0]

    def test_duplicate_import_keeps_one_record_and_version(self):
        self.reimport()
        self.reimport()
        for table in ('sources', 'entries', 'source_versions', 'entry_versions'):
            self.assertEqual(self.count(table), 1)

    def test_rules_and_advice_are_separate(self):
        advice = entry('advice')
        advice.update(kind='life_advice', body='借书测试建议。')
        advice['evidence'][0]['quote'] = advice['body']
        self.entries.append(advice)
        self.reimport()
        self.assertEqual({e['kind'] for e in self.query()['results']}, {'official_rule', 'life_advice'})
        self.assertEqual([e['id'] for e in self.query(kind='life_advice')['results']], ['advice'])
        self.assertEqual([e['id'] for e in self.query(kind='official_rule')['results']], ['fixture-entry'])

    def test_campus_population_year_and_college_filter_before_ranking(self):
        self.entries[0]['scope'].update(academic_years=['2026'], colleges=['test-college'])
        self.reimport()
        self.assertTrue(self.query(college='test-college')['results'])
        for filters in ({'campus': 'xuhui'}, {'population': 'graduate'},
                        {'population': 'unknown'}, {'academic_year': '2027'}, {'college': 'another'}, {}):
            with self.subTest(filters=filters):
                self.assertFalse(self.query(**filters)['results'])

    def test_international_student_does_not_inherit_domestic_rule(self):
        self.entries[0]['scope']['populations'] = ['domestic_undergraduate_new']
        self.reimport()
        self.assertTrue(self.query()['results'])
        self.assertFalse(self.query(population='international_undergraduate_new')['results'])

    def test_role_and_topic_filter(self):
        self.assertTrue(self.query(role='library_assistant', topic='library')['results'])
        self.assertFalse(self.query(role='roommate')['results'])
        self.assertFalse(self.query(topic='housing')['results'])
        with self.assertRaises(ValueError):
            self.query(role='invented_npc')

    def test_pending_expired_and_rejected_are_not_answer_evidence(self):
        for status in ('pending', 'expired', 'rejected', 'needs_review', 'conflict', 'replaced'):
            with self.subTest(status=status):
                self.entries[0]['verification']['status'] = status
                self.reimport()
                self.assertFalse(self.query()['results'])
                self.assertEqual(self.store.inspect(DAY)[0]['effective_status'], status)

    def test_date_boundaries_and_future_start(self):
        self.entries[0]['validity'] = {'from': '2026-08-01', 'until': '2026-08-25', 'certainty': 'bounded'}
        self.reimport()
        self.assertFalse(self.query()['results'])
        self.assertTrue(search(self.store, '借书', as_of='2026-08-25')['results'])
        self.assertFalse(search(self.store, '借书', as_of='2026-07-31')['results'])
        self.assertEqual(self.store.inspect(DAY)[0]['effective_status'], 'expired')

    def test_unresolved_conflict_excluded_even_with_verified_label(self):
        other = entry('conflicting')
        self.entries.append(other)
        for first, second in ((self.entries[0], other), (other, self.entries[0])):
            first['conflicts'] = [{'entry_id': second['id'], 'status': 'unresolved', 'note': '合成冲突'}]
        self.reimport()
        self.assertFalse(self.query()['results'])
        self.assertEqual({e['effective_status'] for e in self.store.inspect(DAY)}, {'conflict'})

    def test_superseded_entry_excluded(self):
        newer = entry('newer')
        newer['supersedes'] = ['fixture-entry']
        self.entries.append(newer)
        self.reimport()
        self.assertEqual([e['id'] for e in self.query()['results']], ['newer'])
        self.assertEqual(self.store.inspect(DAY)[0]['effective_status'], 'replaced')

    def test_one_sided_unresolved_conflict_excludes_both_endpoints(self):
        self.entries.append(entry('other'))
        self.entries[0]['conflicts'] = [{'entry_id': 'other', 'status': 'unresolved', 'note': '仅一侧记录'}]
        self.reimport()
        self.assertFalse(self.query()['results'])

    def test_missing_match_has_no_invented_fact_or_link(self):
        result = search(self.store, '火星宇航员收费多少', as_of=DAY)
        self.assertEqual(result['message'], '未找到可靠依据')
        self.assertEqual(result['results'], [])

    def test_source_change_excludes_only_related_entries_and_keeps_versions(self):
        another = source('unchanged-source')
        self.sources.append(another)
        self.content[another['id']] = CONTENT
        self.entries.append(entry('unrelated', another))
        self.reimport()
        report = check_sources(self.store, source_ids=['fixture-source'], fetcher=lambda s: (CONTENT + '变更').encode())
        self.assertEqual(report[0]['outcome'], 'changed')
        self.assertEqual([e['id'] for e in self.query()['results']], ['unrelated'])
        versions = list(self.store.connection.execute('SELECT * FROM source_versions WHERE source_id=?', ('fixture-source',)))
        self.assertEqual(len(versions), 2)
        self.assertIn(CONTENT.encode(), [r['content'] for r in versions])
        self.assertEqual(self.store.sources()['fixture-source']['content_hash'], self.sources[0]['content_hash'])
        self.reimport()
        self.assertTrue(self.store.sources()['fixture-source']['_review_required'])

    def test_unchanged_and_failure_never_clear_required_review(self):
        check_sources(self.store, fetcher=lambda s: (CONTENT + '变更').encode())
        report = check_sources(self.store, fetcher=lambda s: CONTENT.encode())
        self.assertEqual(report[0]['outcome'], 'unchanged')
        self.assertTrue(self.store.sources()['fixture-source']['_review_required'])
        report = check_sources(self.store, fetcher=lambda s: (_ for _ in ()).throw(TimeoutError('fixture timeout')))
        self.assertEqual(report[0]['outcome'], 'fetch_failed')
        self.assertTrue(self.store.sources()['fixture-source']['_review_required'])
        self.assertFalse(self.query()['results'])
        self.assertEqual(self.count('checks'), 3)

    def test_fetch_failure_keeps_approved_content_and_does_not_mean_deleted(self):
        report = check_sources(self.store, fetcher=lambda s: (_ for _ in ()).throw(OSError('offline fixture')))
        self.assertEqual(report[0]['outcome'], 'fetch_failed')
        self.assertIn('not proof of deletion', report[0]['note'])
        self.assertEqual(self.count('source_versions'), 1)
        self.assertTrue(self.query()['results'])
        self.assertEqual(self.query()['results'][0]['sources'][0]['latest_check']['outcome'], 'fetch_failed')

    def test_unchanged_check_is_not_new_verification(self):
        report = check_sources(self.store, fetcher=lambda s: CONTENT.encode())
        self.assertEqual(report[0]['outcome'], 'unchanged')
        self.assertFalse(self.store.sources()['fixture-source']['_review_required'])
        self.assertEqual(self.query()['results'][0]['verification']['checked_at'], STAMP)

    def test_review_requires_ack_of_latest_version_then_old_history_remains(self):
        changed = CONTENT + '新版本'
        observed = check_sources(self.store, fetcher=lambda s: changed.encode())[0]
        self.sources[0] = source(content=changed)
        self.content['fixture-source'] = changed
        self.entries[0]['evidence'][0]['content_hash'] = self.sources[0]['content_hash']
        self.sources[0]['review_ack'] = {'observed_hash': '0' * 64, 'checked_at': observed['checked_at'], 'note': '错误版本'}
        with self.assertRaises(ValueError):
            self.reimport()
        self.assertTrue(self.store.sources()['fixture-source']['_review_required'])
        self.sources[0]['review_ack']['observed_hash'] = self.sources[0]['content_hash']
        self.sources[0]['review_ack']['note'] = '测试中核对新版本；不属于真实资料'
        self.reimport()
        self.assertTrue(self.query()['results'])
        self.assertEqual(self.count('source_versions'), 2)
        self.assertEqual(self.count('entry_versions'), 2)

    def test_archived_catalog_entry_not_silently_deleted_or_answerable(self):
        self.entries = []
        self.reimport()
        self.assertFalse(self.query()['results'])
        self.assertEqual(self.count('entries'), 1)
        self.assertEqual(self.store.inspect(DAY)[0]['effective_status'], 'archived')

    def test_source_hash_and_exact_quote_validated_before_import(self):
        for mutation in ('hash', 'quote', 'source', 'version'):
            with self.subTest(mutation=mutation):
                sources, entries = copy.deepcopy(self.sources), copy.deepcopy(self.entries)
                if mutation == 'hash':
                    self.sources[0]['content_hash'] = '0' * 64
                elif mutation == 'quote':
                    self.entries[0]['evidence'][0]['quote'] = '资料里没有的规定'
                elif mutation == 'source':
                    self.entries[0]['evidence'][0]['source_id'] = 'missing'
                else:
                    self.entries[0]['evidence'][0]['content_hash'] = '0' * 64
                with self.assertRaises(ValueError):
                    self.reimport()
                self.assertEqual(self.count('entry_versions'), 1)
                self.sources, self.entries = sources, entries

    def test_unextracted_source_cannot_receive_verified_status(self):
        self.sources[0]['extraction_status'] = 'failed'
        self.sources[0]['comparison_hash'] = None
        with self.assertRaises(ValueError):
            self.reimport()

    def test_wiki_only_cannot_verify_official_rule(self):
        self.sources[0].update(source_type='wiki', wiki_path='docs/test.md', wiki_commit='a' * 40)
        with self.assertRaises(ValueError):
            self.reimport()

    def test_snapshot_path_cannot_escape_directory(self):
        self.sources[0]['snapshot_path'] = '../outside.md'
        (self.root / 'sources.json').write_text(json.dumps(self.sources), encoding='utf-8')
        with self.assertRaises(ValueError):
            load_bundle(self.root)

    def test_unknown_validity_and_actual_review_method_are_returned(self):
        result = self.query()['results'][0]
        self.assertEqual(result['validity']['certainty'], 'unknown')
        self.assertFalse(result['verification']['human_reviewed'])
        self.assertIsNone(result['sources'][0]['published_at'])
        self.assertEqual(result['limitations'], '合成测试，不可混入正式知识库')

    def test_game_setting_is_never_default_fact_evidence(self):
        self.entries[0]['kind'] = 'game_setting'
        self.reimport()
        self.assertFalse(self.query()['results'])

    def test_extraction_failure_marks_review_and_preserves_download(self):
        content = '<article>借书测试规定。</article>'
        self.sources[0].update(format='html', comparison={'mode': 'html_region', 'start': '借书', 'end': '规定。'})
        self.content['fixture-source'] = content
        self.sources[0]['content_hash'] = sha256(content.encode())
        self.sources[0]['comparison_hash'] = sha256(comparison_content(content.encode(), self.sources[0]['comparison']))
        self.entries[0]['evidence'][0]['content_hash'] = self.sources[0]['content_hash']
        self.reimport()
        report = check_sources(self.store, fetcher=lambda s: b'<html>only footer</html>')
        self.assertEqual(report[0]['outcome'], 'extraction_failed')
        self.assertFalse(self.query()['results'])
        self.assertEqual(self.count('source_versions'), 3)  # original fixture, reviewed HTML, failed extract

    def test_never_fetch_unregistered_source(self):
        with self.assertRaises(ValueError):
            check_sources(self.store, source_ids=['not-registered'], fetcher=lambda s: self.fail('unexpected fetch'))

    def test_rebuild_preserves_changed_evidence_and_review_without_duplicates(self):
        check_sources(self.store, fetcher=lambda s: (CONTENT + '审查新版本').encode())
        audit = export_audit(self.store)
        with KnowledgeStore(self.root / 'rebuilt.sqlite3') as rebuilt:
            rebuilt.import_directory(self.root)
            restore_audit(rebuilt, audit)
            restore_audit(rebuilt, audit)
            self.assertFalse(search(rebuilt, '借书', as_of=DAY)['results'])
            self.assertEqual(rebuilt.connection.execute('SELECT count(*) FROM checks').fetchone()[0], 1)
            self.assertEqual(rebuilt.connection.execute('SELECT count(*) FROM source_versions').fetchone()[0], 2)
            self.assertTrue(rebuilt.sources()['fixture-source']['_review_required'])

    def test_corrupt_audit_rejected_without_changing_database(self):
        audit = export_audit(self.store)
        audit['source_versions'][0]['content_hash'] = '0' * 64
        with self.assertRaises(ValueError):
            restore_audit(self.store, audit)
        self.assertEqual(self.count('source_versions'), 1)
        self.assertTrue(self.query()['results'])


class RealCatalogTests(IsolatedTestCase):
    """Test actual curated Chinese text locally; not a network or human-review test."""
    def setUp(self):
        self.temp = temporary_workspace()
        self.store = KnowledgeStore(Path(self.temp.name) / 'real.sqlite3')
        self.store.import_directory(DATA)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_three_real_chinese_questions(self):
        cases = [
            ('新生报到前应该先看什么入学准备资料？', 'arrival', 'gate_guard', 'arrival-2026-registration'),
            ('图书馆借的纸质图书能借多久？', 'library', 'library_assistant', 'library-2026-loan'),
            ('宿舍钥匙和生活用品怎么领？', 'housing', 'roommate', 'arrival-2026-dorm-key'),
        ]
        for query, topic, role, expected in cases:
            with self.subTest(query=query):
                result = search(self.store, query, topic=topic, role=role, as_of=DAY)
                self.assertEqual(result['results'][0]['id'], expected)
                self.assertTrue(result['results'][0]['sources'][0]['url'].startswith('https://'))

    def test_official_statuses_and_specific_gaps(self):
        counts = Counter(e['effective_status'] for e in self.store.inspect('2026-11-29'))
        self.assertEqual(counts, {'verified': 28})
        self.assertEqual(search(self.store, '今天图书馆几点开门', topic='library', as_of=DAY)['results'][0]['id'],
                         'library-2026-hours')
        self.assertEqual(search(self.store, '图书馆停车场收费多少', topic='library', as_of=DAY)['message'],
                         '未找到可靠依据')
        for query in ('学生事务中心的一门式服务在哪里办理', '上海交通大学教务处的校历在哪里看'):
            with self.subTest(query=query):
                self.assertEqual(
                    search(self.store, query, kind='official_rule', as_of=DAY)['message'],
                    '未找到可靠依据',
                )

    def test_actual_history_cannot_be_applied_to_other_year_or_population(self):
        query = '2026年新生报到时间带什么材料'
        result = search(self.store, query, topic='arrival', kind='official_rule', as_of='2026-08-20')
        self.assertEqual(result['results'][0]['id'], 'arrival-2026-registration')
        for extra in ({'academic_year': '2027'}, {'population': 'graduate'},
                      {'campus': 'xuhui'}, {'population': 'international_undergraduate_new'}):
            with self.subTest(extra=extra):
                self.assertFalse(search(self.store, query, topic='arrival', kind='official_rule', as_of='2026-08-20', **extra)['results'])

    def test_no_fake_school_event_and_unknown_role_is_rejected(self):
        self.assertFalse(search(self.store, '电院大草坪游园会什么时候开始', as_of=DAY)['results'])
        with self.assertRaises(ValueError):
            search(self.store, '图书馆借多久', role='unknown_role', as_of=DAY)

    def test_requested_campus_card_health_and_dorm_topics_are_indexed(self):
        cases = [
            ('校园卡丢了怎么挂失补办和充值', 'campus_life', 'campus-card-2026-lost'),
            ('2027年度大学生医保什么时候缴费', 'health', 'health-insurance-2027-enrollment'),
            ('宿舍维修门禁网络和用电怎么查', 'housing', 'housing-2026-repair'),
        ]
        for query, topic, expected in cases:
            with self.subTest(query=query):
                result = search(self.store, query, topic=topic, as_of='2026-11-29')
                self.assertIn(expected, [item['id'] for item in result['results']])

    def test_specific_queries_require_matching_evidence(self):
        self.assertEqual(search(self.store, '图书馆借书多久', topic='library', as_of=DAY)['results'][0]['id'],
                         'library-2026-loan')
        self.assertEqual(search(self.store, '借阅期限', topic='library', as_of=DAY)['results'][0]['id'],
                         'library-2026-loan')
        self.assertEqual(search(self.store, '图书馆停车场收费多少', topic='library', as_of=DAY)['message'],
                         '未找到可靠依据')
        self.assertEqual(search(self.store, '新生报到具体日期是什么', topic='arrival', as_of=DAY)['results'][0]['id'],
                         'arrival-2026-registration')

    def test_colloquial_synonyms_match_but_generic_topic_words_do_not(self):
        card_result = search(
            self.store, '饭卡找不到了，怕别人拿去刷怎么办？',
            kind='official_rule', as_of=DAY)
        self.assertIn(
            'campus-card-2026-lost',
            [item['id'] for item in card_result['results']],
        )
        self.assertEqual(
            search(self.store, '新生宿舍床是什么尺寸？', kind='official_rule', as_of=DAY)['message'],
            '未找到可靠依据',
        )
        self.assertNotIn(
            'library-2026-hours',
            [item['id'] for item in search(
                self.store, '宿舍门禁几点？', kind='official_rule', as_of=DAY)['results']],
        )
        self.assertNotIn(
            'campus-card-2026-lost',
            [item['id'] for item in search(
                self.store, '银行卡怎么办理？', kind='official_rule', as_of=DAY)['results']],
        )

    def test_table_header_and_row_are_retained_not_flat_numbers_only(self):
        record = search(self.store, '外借周期', topic='library', as_of=DAY)['results'][0]
        quote = record['sources'][0]['quote']
        self.assertEqual(record['id'], 'library-2026-loan')
        for item in ('读者类型', '外借周期', '续借次数', '续借周期', '计划内学生', '30天'):
            self.assertIn(item, quote)
        self.assertIn('特殊馆藏', record['limitations'])


class TextTests(IsolatedTestCase):
    def test_script_is_data_not_visible_evidence(self):
        self.assertEqual(plain_text(b'<p>real</p><script>run command</script>', 'html').strip(), 'real')


if __name__ == '__main__':
    unittest.main()
