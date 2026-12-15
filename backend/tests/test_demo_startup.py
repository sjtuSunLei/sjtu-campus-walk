"""Launcher checks: synthetic resources/config, local children; never a model call."""
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import Mock, patch

from backend.tests.isolation import IsolatedTestCase
from backend.tests.knowledge_fixtures import Catalog
from scripts import demo_launcher as demo


class StartupTests(IsolatedTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='campus demo test ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def test_configuration_is_always_deepseek_and_uses_backend_entrypoint(self):
        load = Mock(side_effect=lambda path, override: (
            os.environ.update({
                'LLM_BASE_URL': 'https://example.invalid/v1',
                'LLM_API_KEY': 'synthetic-only-key',
                'LLM_MODEL': 'synthetic-model',
            }) or True
        ))
        env, db = demo.configuration(
            self.root, {'KNOWLEDGE_DB': 'data/runtime.sqlite3'}, load)
        load.assert_called_once()
        self.assertEqual(env['LLM_MODEL'], 'synthetic-model')
        self.assertEqual(db, self.root / 'data/runtime.sqlite3')
        backend, front = demo.commands(self.root)
        self.assertIn('backend.main:app', backend)
        self.assertNotIn('run_mock.py', ' '.join(map(str, backend)))
        self.assertIn('127.0.0.1', front)
        wrapper = (demo.ROOT / 'scripts/start_demo.ps1').read_text()
        self.assertNotIn('$Mode', wrapper)
        self.assertNotIn('--mode', wrapper)
        self.assertNotIn('mock', wrapper.lower())

    def test_real_synthetic_config_uses_production_precedence_without_network(self):
        self.write('backend/.env', 'LLM_BASE_URL=https://example.invalid/v1\nLLM_API_KEY=synthetic-secret\nLLM_MODEL=file-model\nKNOWLEDGE_DB=data/db.sqlite\n')
        original = dict(os.environ)
        env, db = demo.configuration(self.root, {'LLM_MODEL': 'process-model'})
        self.assertEqual(env['LLM_MODEL'], 'process-model')
        self.assertEqual(db, self.root / 'data/db.sqlite')
        self.assertEqual(dict(os.environ), original)
        with self.assertRaisesRegex(demo.StartupError, 'LLM_API_KEY'):
            demo.configuration(self.root, {'LLM_API_KEY': ''})
        with self.assertRaisesRegex(demo.StartupError, '格式'):
            demo.configuration(self.root, {'LLM_BASE_URL': 'https://fake:credential@example.invalid/v1'})

    def test_missing_configuration_fails_explicitly(self):
        with self.assertRaisesRegex(demo.StartupError, 'LLM_BASE_URL.*LLM_API_KEY.*LLM_MODEL'):
            demo.configuration(self.root, {})

    def test_preflight_refuses_missing_catalog(self):
        database = self.root / 'knowledge/.local/knowledge.sqlite3'
        with patch.multiple(
            demo, ROOT=self.root, dependency_errors=Mock(return_value=[]),
            resource_errors=Mock(return_value=[]), configuration=Mock(return_value=({}, database)),
            check_ports=Mock(),
        ), patch('builtins.print') as output:
            with patch.object(sys, 'argv', ['demo_launcher', '--check-only']):
                self.assertEqual(demo.main(), 1)
                output.assert_any_call('无法启动：运行知识库缺失；请先按 README 构建并导入 knowledge/.local/knowledge.sqlite3。', flush=True)
            self.assertFalse(database.exists())

    def resource_fixture(self):
        def png(w, h):
            return b'\x89PNG\r\n\x1a\n' + b'\0' * 8 + struct.pack('>II', w, h)
        m = 'assets/maps/campus-overview'
        image = png(64, 64)
        geometry = json.dumps({'layers': [
            dict(name='bg', type='imagelayer', image='map.png', imagewidth=64, imageheight=64),
            dict(name='collision', type='objectgroup', objects=[dict(x=5, y=5, width=4, height=4, rotation=0)]),
        ]}).encode()
        roads = json.dumps({'cellSize': 16, 'width': 4, 'height': 4, 'rows': ['1111'] * 4}).encode()
        manifest = dict(directory=m, width=64, height=64, background='map.png', objectMap='map.json',
                        roadMask='road-mask.json',
                        collisionLayer='collision', sha256={'map.png': hashlib.sha256(image).hexdigest(),
                                                            'map.json': hashlib.sha256(geometry).hexdigest(),
                                                            'road-mask.json': hashlib.sha256(roads).hexdigest()})
        self.write('src/data/campusManifest.ts', 'export const campusManifest = ' + json.dumps(manifest) + ' as const;')
        self.write('public/' + m + '/map.png', image)
        self.write('public/' + m + '/map.json', geometry)
        self.write('public/' + m + '/road-mask.json', roads)
        self.write('src/data/sprites.ts', "export const spriteFiles: Record<SpriteId, string> = { player: 'smallville/Player.png', gate_guard: 'team/Guard.png' };")
        self.write('src/data/npcRoutes.ts', "export const activityLocations = { synthetic: { id: 'synthetic', name: 'Synthetic', x: 1, y: 1 } };")
        self.write('public/assets/characters/smallville/Player.png', png(96,128))
        self.write('public/assets/characters/team/Guard.png', png(96,128))
        font = b'wOF2synthetic fixture only'
        f = 'public/assets/fonts/fusion-pixel/'
        self.write(f + 'SOURCE.json', json.dumps({'file':'synthetic.woff2','file_sha256':hashlib.sha256(font).hexdigest()}))
        self.write(f + 'synthetic.woff2', font)
        self.write(f + 'OFL.txt', 'Synthetic fixture, not a real font license')
        self.write('public/data/npc-life.json', json.dumps({
            identifier: {
                'summary': 'Synthetic life plan',
                'goals': ['Synthetic goal'],
                'relationships': ['Synthetic relationship'],
                'schedule': [
                    {'from': '00:00', 'to': '23:59', 'locationId': 'synthetic',
                     'place': 'Synthetic place', 'activity': 'Synthetic activity'},
                    {'from': '23:59', 'to': '00:00', 'locationId': 'synthetic',
                     'place': 'Synthetic place', 'activity': 'Synthetic activity'},
                ],
                'speed': 1,
            }
            for identifier in (
                'gate_guard', 'senior_guide', 'roommate', 'library_assistant',
                'official_notice', 'canteen_staff', 'repair_worker',
            )
        }))

    def test_runtime_assets_and_missing_or_corrupt_files_in_temporary_tree(self):
        self.resource_fixture()
        self.assertEqual(demo.resource_errors(self.root), [])
        paths = ['public/assets/maps/campus-overview/map.png',
                 'public/assets/maps/campus-overview/map.json',
                 'public/assets/maps/campus-overview/road-mask.json',
                 'public/assets/characters/team/Guard.png',
                 'public/assets/fonts/fusion-pixel/synthetic.woff2',
                 'public/data/npc-life.json']
        for path in paths:
            with self.subTest(path=path):
                original = (self.root / path).read_bytes()
                (self.root / path).unlink()
                self.assertTrue(demo.resource_errors(self.root))
                self.write(path, original)
        self.write(paths[0], b'broken synthetic image')
        self.assertIn(paths[0], '\n'.join(demo.resource_errors(self.root)))

    def test_missing_dependencies_stop_before_start(self):
        self.write('package-lock.json', '{"packages":{}}')
        errors = demo.dependency_errors(self.root, which=lambda _: None)
        self.assertTrue(any('Node.js' in e for e in errors))
        self.assertTrue(any('npm.cmd' in e for e in errors))
        self.assertTrue(any('.venv' in e for e in errors))
        self.assertEqual(sum('Node 依赖' in e for e in errors), 3)

    def test_occupied_port_is_not_adopted_or_killed(self):
        with socket.socket() as other:
            other.bind(('127.0.0.1',0)); other.listen()
            port = other.getsockname()[1]
            with self.assertRaisesRegex(demo.StartupError, str(port)):
                demo.check_ports((port,))
            self.assertEqual(other.getsockname()[1], port)
        demo.check_ports((port,))

    def test_health_mismatch_and_exited_child_are_errors(self):
        live, dead = Mock(), Mock()
        live.poll.return_value = None; dead.poll.return_value = 1
        fetch = Mock(return_value=b'{"status":"ok","provider":"openai_compatible"}')
        demo.wait_ready([live], 'unused', fetch=fetch)
        with self.assertRaisesRegex(demo.StartupError, '提前退出'):
            demo.wait_ready([dead], 'unused', fetch=fetch)
        mismatch = Mock(return_value=b'{"status":"ok","provider":"other"}')
        with self.assertRaisesRegex(demo.StartupError, '核对失败'):
            demo.wait_ready([live], 'unused', fetch=mismatch)
        with self.assertRaisesRegex(demo.StartupError, '未在'):
            demo.wait_ready([live], 'unused', fetch=fetch, timeout=0)

    def test_build_failure_and_partial_start_failure_always_close_group(self):
        for stage in ('build', 'backend', 'frontend', 'success'):
            with self.subTest(stage=stage):
                group = Mock()
                group.__enter__ = Mock(return_value=group)
                group.__exit__ = Mock(return_value=False)
                build, backend, frontend = Mock(), Mock(), Mock()
                build.wait.return_value = 1 if stage == 'build' else 0
                group.start.side_effect = [build, backend, frontend]
                ready = Mock(side_effect=demo.StartupError('synthetic startup failure') if stage == 'backend' else [None, demo.StartupError('synthetic startup failure')] if stage == 'frontend' else None)
                stop = Mock()
                with patch.object(demo, 'check_ports'), patch.object(demo, 'get_local', return_value=b'<html>synthetic'), patch.object(demo.webbrowser,'open') as browser:
                    if stage == 'success':
                        demo.launch(self.root, {}, self.root, stop, group_factory=lambda *a:group, ready=ready)
                        stop.assert_called_once_with([backend,frontend])
                    else:
                        with self.assertRaises(demo.StartupError):
                            demo.launch(self.root, {}, self.root, stop, group_factory=lambda *a:group, ready=ready)
                        stop.assert_not_called()
                    browser.assert_not_called()
                group.__exit__.assert_called_once()
                self.assertEqual(group.start.call_count, {'build':1,'backend':2,'frontend':3,'success':3}[stage])

    def test_redaction_covers_key_headers_and_proxy_credentials(self):
        raw = 'synthetic-secret\nAuthorization: Bearer something\nhttp://username:password@localhost:123\nLLM_API_KEY=other\nSHUIYUAN_COOKIE_T=cookie-secret\nnormal error'
        output = demo.redact(raw, {'LLM_API_KEY':'synthetic-secret', 'SHUIYUAN_COOKIE_T':'cookie-secret'})
        for secret in ('synthetic-secret','Bearer','username','password','other','cookie-secret'):
            self.assertNotIn(secret, output)
        self.assertIn('normal error', output)

    def test_backend_file_config_is_not_injected_into_frontend_or_build(self):
        group = Mock()
        group.__enter__ = Mock(return_value=group); group.__exit__ = Mock(return_value=False)
        child = Mock(); child.wait.return_value = 0
        group.start.return_value = child
        factory = Mock(return_value=group)
        synthetic = {'LLM_API_KEY':'synthetic-backend-only','LLM_MODEL':'fake'}
        with patch.object(demo,'check_ports'), patch.object(demo,'get_local',return_value=b'<html>test'):
            demo.launch(self.root,synthetic,self.root,Mock(),group_factory=factory,ready=Mock())
        self.assertNotEqual(factory.call_args.args[2].get('LLM_API_KEY'), synthetic['LLM_API_KEY'])
        calls = group.start.call_args_list
        self.assertEqual(calls[0].kwargs, {})
        self.assertEqual(calls[1].kwargs, {'env':synthetic})
        self.assertEqual(calls[2].kwargs, {})

    def test_windows_job_cleans_descendant_after_parent_failure_and_preserves_other_process(self):
        # Actual local processes, no ports/network; path deliberately contains spaces.
        marker = self.root / 'descendant-heartbeat'
        heartbeat = 'import pathlib,time,sys\np=pathlib.Path(sys.argv[1])\nwhile True:\n p.write_text(str(time.time()))\n time.sleep(.05)'
        worker = self.write('synthetic worker.py', heartbeat)
        unrelated = subprocess.Popen([sys._base_executable,'-c','import time;time.sleep(30)'], creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            with demo.ProcessGroup(self.root,self.root,dict(os.environ)) as group:
                # Direct child starts a descendant then exits; job still owns descendant.
                parent = group.start('synthetic', [sys._base_executable,'-c',
                    'import subprocess,sys; subprocess.Popen([sys.executable,sys.argv[1],sys.argv[2]])', worker, marker])
                parent.wait(timeout=10)
                until = time.monotonic()+5
                while not marker.exists() and time.monotonic()<until:
                    time.sleep(.05)
                self.assertTrue(marker.exists())
            first = marker.read_text()
            time.sleep(.25)
            self.assertEqual(marker.read_text(), first)
            self.assertIsNone(unrelated.poll())
        finally:
            unrelated.kill(); unrelated.wait(timeout=5)

    def test_child_executable_failure_is_nonzero_and_cleaned(self):
        with demo.ProcessGroup(self.root,self.root,dict(os.environ)) as group:
            child = group.start('missing', [self.root / 'does-not-exist.exe'])
            self.assertNotEqual(child.wait(timeout=10), 0)
        self.assertIn('could not start', (self.root/'missing.log').read_text())

    def test_nested_child_output_is_logged_and_redacted(self):
        with demo.ProcessGroup(self.root,self.root,{**os.environ,'LLM_API_KEY':'synthetic-secret'}) as group:
            child = group.start('output', [sys._base_executable, '-c', 'import sys; print("synthetic-secret"); print("readable error", file=sys.stderr)'])
            self.assertEqual(child.wait(timeout=10), 0)
        text = (self.root / 'output.log').read_text(encoding='utf-8')
        self.assertIn('readable error', text)
        self.assertNotIn('synthetic-secret', text)
        self.assertIn('[已隐藏]', text)


class StartupKnowledgeTests(Catalog, IsolatedTestCase):
    def setUp(self):
        self.setup_catalog()
        self.addCleanup(self.temp.cleanup)

    def test_database_is_readonly_and_missing_or_damaged_database_is_not_created(self):
        before = self.db.read_bytes()
        self.assertIsNone(demo.knowledge_error(self.db))
        self.assertEqual(self.db.read_bytes(), before)
        missing = self.root / 'missing.sqlite3'
        self.assertIsNotNone(demo.knowledge_error(missing))
        self.assertFalse(missing.exists())
        damaged = self.root / 'damaged.sqlite3'
        damaged.write_bytes(b'synthetic invalid database')
        self.assertIsNotNone(demo.knowledge_error(damaged))
        self.assertEqual(damaged.read_bytes(), b'synthetic invalid database')

    def test_valid_entry_evidence_corruption_fails_without_repairing_database(self):
        from backend.knowledge.store import KnowledgeStore
        with KnowledgeStore(self.db) as store:
            store.connection.execute('UPDATE source_versions SET content=?', (b'synthetic corruption',))
            store.connection.commit()
        before = self.db.read_bytes()
        self.assertIsNotNone(demo.knowledge_error(self.db))
        self.assertEqual(self.db.read_bytes(), before)
