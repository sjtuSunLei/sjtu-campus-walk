import argparse
import json
import sys
from pathlib import Path

from .audit import export_audit, restore_audit
from .retrieve import search, today
from .store import DATA, DEFAULT_DB, KINDS, ROLES, TOPICS, KnowledgeStore
from .update import check_sources


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description='Independent campus evidence catalog; no NPC/chat integration')
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest='command', required=True)
    importer = commands.add_parser('import', help='Validate and idempotently import curated files')
    importer.add_argument('--data', type=Path, default=DATA)
    importer.add_argument('--audit', type=Path, help='Restore public-source observations after curated import')
    retriever = commands.add_parser('search', help='Default reliable evidence retrieval')
    retriever.add_argument('query')
    retriever.add_argument('--topic', choices=sorted(TOPICS))
    retriever.add_argument('--role', choices=sorted(ROLES))
    retriever.add_argument('--kind', choices=sorted(KINDS))
    retriever.add_argument('--campus', default='minhang')
    retriever.add_argument('--population', default='domestic_undergraduate_new')
    retriever.add_argument('--academic-year')
    retriever.add_argument('--college')
    retriever.add_argument('--as-of', default=today())
    retriever.add_argument('--limit', type=int, default=5)
    inspector = commands.add_parser('inspect', help='ADMIN ONLY: include excluded/historical entries')
    inspector.add_argument('--status')
    inspector.add_argument('--as-of', default=today())
    checker = commands.add_parser('check-sources', help='Manual network check; never approve new evidence')
    checker.add_argument('--source', action='append', dest='source_ids')
    exporter = commands.add_parser('export-audit', help='Save source versions and checks as rebuildable public data')
    exporter.add_argument('--output', type=Path, required=True)
    history = commands.add_parser('history', help='View immutable source versions and check outcomes')
    history.add_argument('source_id')
    history.add_argument('--export-version', help='SHA256 to export as inert bytes')
    history.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        if args.command != 'import' and not args.db.is_file():
            parser.error('Knowledge database missing; run import first')
        with KnowledgeStore(args.db) as store:
            if args.command == 'import':
                if args.audit:
                    audit = json.loads(args.audit.read_text(encoding='utf-8-sig'))
                    with store.connection:
                        result = store.import_directory(args.data, commit=False)
                        result['audit'] = restore_audit(store, audit, transactional=False)
                else:
                    result = store.import_directory(args.data)
            elif args.command == 'search':
                result = search(store, args.query, topic=args.topic, role=args.role, kind=args.kind, campus=args.campus,
                                population=args.population, academic_year=args.academic_year, college=args.college,
                                as_of=args.as_of, limit=args.limit)
            elif args.command == 'inspect':
                result = {'admin_only': True, 'entries': [e for e in store.inspect(args.as_of) if not args.status or e['effective_status'] == args.status]}
            elif args.command == 'check-sources':
                result = {'manual_check': True, 'results': check_sources(store, source_ids=args.source_ids)}
            elif args.command == 'export-audit':
                args.output.write_text(json.dumps(export_audit(store), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                result = {'audit_saved': str(args.output)}
            else:
                if args.export_version:
                    if not args.output:
                        parser.error('--export-version requires --output')
                    row = store.connection.execute('SELECT content FROM source_versions WHERE source_id=? AND content_hash=?',
                                                   (args.source_id, args.export_version)).fetchone()
                    if not row:
                        parser.error('Version not found')
                    if args.output.exists():
                        parser.error('Export destination already exists; choose a new path')
                    args.output.write_bytes(row['content'])
                    result = {'exported': str(args.output)}
                else:
                    result = {'source_id': args.source_id,
                        'observation_state': store.observation_state(args.source_id),
                        'versions': [dict(row) for row in store.connection.execute('SELECT content_hash,captured_at,origin,length(content) AS bytes FROM source_versions WHERE source_id=?', (args.source_id,))],
                        'checks': [dict(row) for row in store.connection.execute('SELECT * FROM checks WHERE source_id=? ORDER BY id', (args.source_id,))],
                        'reviews': [json.loads(row['data']) for row in store.connection.execute('SELECT data FROM source_reviews WHERE source_id=?', (args.source_id,))]}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f'Knowledge operation failed: {error}\n')


if __name__ == '__main__':
    main()
