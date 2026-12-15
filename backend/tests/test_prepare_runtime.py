import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.knowledge import prepare_runtime
from backend.knowledge.store import KnowledgeStore
from backend.tests.isolation import IsolatedTestCase
from backend.tests.knowledge_fixtures import Catalog


class PrepareRuntimeTests(Catalog, IsolatedTestCase):
    def setUp(self):
        self.setup_catalog()
        self.addCleanup(self.temp.cleanup)

    def test_missing_source_database_rebuilds_without_legacy_audit(self):
        output = self.root / 'prepared.sqlite3'
        missing_source = self.root / 'missing.sqlite3'
        with patch.object(prepare_runtime, 'DATA', Path(self.root)), \
                patch.object(prepare_runtime, 'DEFAULT_DB', missing_source), \
                patch.object(sys, 'argv', ['prepare_runtime', '--output', str(output)]):
            prepare_runtime.main()

        self.assertFalse(missing_source.exists())
        with KnowledgeStore(output, readonly=True) as store:
            self.assertEqual(len(store.entries()), len(self.entries))


if __name__ == '__main__':
    unittest.main()
