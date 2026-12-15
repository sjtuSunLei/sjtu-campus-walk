"""Synthetic read-only knowledge catalog shared by Agent tests."""
import json
from pathlib import Path

from backend.knowledge.store import KnowledgeStore
from backend.tests import test_knowledge as fixtures


class Catalog:
    def setup_catalog(self):
        self.temp = fixtures.temporary_workspace()
        self.root = Path(self.temp.name)
        self.db = self.root / 'library.sqlite3'
        self.quote = '合成测试：读者类型 外借周期 续借次数 续借周期 计划内学生 17天 无限 17天。核对登记。找不到书。'
        self.source = fixtures.source(content=self.quote)
        self.entries = []
        for identifier, title, body, words, kind in [
            ('test-loan', '计划内学生纸质图书外借周期', '合成测试，计划内学生外借周期17天。', ['外借周期', '借多久'], 'official_rule'),
            ('test-renew', '计划内学生续借次数与周期', '合成测试，续借次数列为无限、续借周期17天，不保证逾期或预约催还仍能续借。', ['续借次数', '续借周期'], 'official_rule'),
            ('test-check', '自助借书后核对登记', '合成测试，核对登记，异常询问服务台。', ['自助借书', '登记'], 'life_advice'),
            ('test-find', '按索书号找不到书时求助', '合成测试，看看相邻书架，再询问服务台。', ['找不到书', '索书号'], 'life_advice'),
        ]:
            entry = fixtures.entry(identifier, self.source)
            entry.update(title=title, body=body, keywords=words, kind=kind)
            entry['evidence'][0]['quote'] = self.quote
            self.entries.append(entry)
        self.save()

    def save(self):
        (self.root / self.source['snapshot_path']).write_text(self.quote, encoding='utf-8')
        (self.root / 'sources.json').write_text(
            json.dumps([self.source], ensure_ascii=False), encoding='utf-8')
        (self.root / 'entries.json').write_text(
            json.dumps(self.entries, ensure_ascii=False), encoding='utf-8')
        with KnowledgeStore(self.db) as store:
            store.import_directory(self.root)

    def factory(self):
        return KnowledgeStore(self.db, readonly=True)
