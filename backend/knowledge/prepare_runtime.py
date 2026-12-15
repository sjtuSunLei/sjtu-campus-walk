"""Explicit local-copy preparation; never overwrite a DB, catalog or audit backup."""
import argparse
from contextlib import closing
import sqlite3
from pathlib import Path
from .store import DEFAULT_DB, DATA, KnowledgeStore
from .audit import restore_audit
import json


def main():
    parser = argparse.ArgumentParser(description='Prepare a separate read-only game catalog, preserving existing observations')
    parser.add_argument('--source-db', type=Path, default=DEFAULT_DB)
    parser.add_argument('--output', type=Path, default=DATA / '.local/library-runtime.sqlite3')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists. Back it up and choose a new output path; it will not be overwritten.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.source_db.is_file():
        with closing(sqlite3.connect(args.source_db.resolve().as_uri() + '?mode=ro', uri=True)) as source, closing(sqlite3.connect(args.output)) as target:
            source.backup(target)
        # Migrate only the separate copy; no reimport that could override review state.
        with KnowledgeStore(args.output):
            pass
    else:
        with KnowledgeStore(args.output) as store:
            with store.connection:
                store.import_directory(DATA, commit=False)
                audit = DATA / 'check-history.json'
                if audit.is_file():
                    restore_audit(store, json.loads(audit.read_text(encoding='utf-8-sig')), transactional=False)
    with KnowledgeStore(args.output, readonly=True) as store:
        print(json.dumps({'prepared': str(args.output), 'source_preserved': str(args.source_db), 'entries': len(store.entries())}))


if __name__ == '__main__':
    main()
