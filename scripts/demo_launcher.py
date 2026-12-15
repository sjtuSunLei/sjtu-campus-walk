"""Local Windows supervisor. No install, data mutation, model probe or fallback."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PORTS = (8000, 4173)
URL = 'http://127.0.0.1:4173/'


class StartupError(Exception):
    """Only safe, deliberately composed messages reach the terminal."""


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def resource_errors(root):
    """Runtime-only validation; do not require or regenerate art sources."""
    errors = []

    def check(path, validate):
        try:
            validate(path)
        except (OSError, ValueError, KeyError, IndexError, TypeError, AssertionError, StopIteration, struct.error):
            errors.append(f'缺失或不兼容的资源：{path.relative_to(root).as_posix()}')

    def png(path, size=None, digest=None):
        data = path.read_bytes()
        assert data[:8] == b'\x89PNG\r\n\x1a\n'
        assert size is None or struct.unpack('>II', data[16:24]) == size
        assert digest is None or hashlib.sha256(data).hexdigest() == digest

    try:
        source = (root / 'src/data/campusManifest.ts').read_text(encoding='utf-8')
        manifest = json.loads(source.split('export const campusManifest =', 1)[1].split(' as const', 1)[0])
        maps = root / 'public' / manifest['directory']
        background, object_map = manifest['background'], manifest['objectMap']
        road_mask = manifest['roadMask']
        hashes = manifest['sha256']
        dimensions = manifest['width'], manifest['height']

        def objects(path):
            assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[object_map]
            layers = read_json(path)['layers']
            image = next(layer for layer in layers if layer['type'] == 'imagelayer')
            assert image['image'] == background and (image['imagewidth'], image['imageheight']) == dimensions
            collision = next(layer for layer in layers if layer['name'] == manifest['collisionLayer'])
            assert collision['type'] == 'objectgroup' and collision['objects']

        check(maps / object_map, objects)
        check(maps / background, lambda p: png(p, dimensions, hashes[background]))

        def roads(path):
            assert hashlib.sha256(path.read_bytes()).hexdigest() == hashes[road_mask]
            data = read_json(path)
            size = data['cellSize']
            assert data['width'] * size == dimensions[0]
            assert data['height'] * size == dimensions[1]
            assert len(data['rows']) == data['height']
            assert all(len(row) == data['width'] and set(row) <= {'0', '1'}
                       for row in data['rows'])

        check(maps / road_mask, roads)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AssertionError):
        errors.append('地图清单缺失或无法校验：src/data/campusManifest.ts')
    try:
        source = (root / 'src/data/sprites.ts').read_text(encoding='utf-8')
        names = re.findall(r"'([^']+\.png)'", source.split('spriteFiles:', 1)[1].split('};', 1)[0])
        assert names
        for name in names:
            check(root / 'public/assets/characters' / name, lambda p: png(p, (96, 128)))
    except (OSError, IndexError, AssertionError):
        errors.append('人物清单不可用：src/data/sprites.ts')
    fonts = root / 'public/assets/fonts/fusion-pixel'

    def font(_):
        manifest = read_json(fonts / 'SOURCE.json')
        data = (fonts / manifest['file']).read_bytes()
        assert data[:4] == b'wOF2' and hashlib.sha256(data).hexdigest() == manifest['file_sha256']
        assert (fonts / 'OFL.txt').is_file()
    check(fonts / 'SOURCE.json', font)

    def life_plan(path):
        data = read_json(path)
        ids = {
            'gate_guard', 'senior_guide', 'roommate', 'library_assistant',
            'official_notice', 'canteen_staff', 'repair_worker',
        }
        assert ids.issubset(data)
        route_source = (root / 'src/data/npcRoutes.ts').read_text(encoding='utf-8')
        location_ids = set(re.findall(r"id:\s*'([^']+)'", route_source))
        assert location_ids
        def minute(value):
            hour, minute_value = map(int, value.split(':'))
            assert 0 <= hour < 24 and 0 <= minute_value < 60
            return hour * 60 + minute_value
        for identifier in ids:
            plan = data[identifier]
            assert isinstance(plan.get('summary'), str) and plan['summary']
            assert isinstance(plan.get('goals'), list) and plan['goals']
            assert isinstance(plan.get('relationships'), list) and plan['relationships']
            assert isinstance(plan.get('schedule'), list) and plan['schedule']
            assert plan.get('speed', 0) > 0
            segments = []
            for item in plan['schedule']:
                assert item.get('locationId') in location_ids
                assert isinstance(item.get('place'), str) and item['place']
                assert isinstance(item.get('activity'), str) and item['activity']
                start, end = minute(item['from']), minute(item['to'])
                assert start != end
                if start < end:
                    segments.append((start, end))
                else:
                    segments.extend(((start, 1440), (0, end)))
            segments.sort()
            assert segments[0][0] == 0 and segments[-1][1] == 1440
            assert all(left[1] <= right[0] for left, right in zip(segments, segments[1:]))
    check(root / 'public/data/npc-life.json', life_plan)
    return errors


def dependency_errors(root, which=shutil.which):
    errors = []
    if sys.version_info < (3, 11):
        errors.append('需要 Python 3.11 或更新的虚拟环境。')
    node = which('node')
    if not node:
        errors.append('缺少 Node.js；请按 LOCAL_DEMO_GUIDE.md 安装。')
    else:
        try:
            result = subprocess.run([node, '-p', 'process.versions.node'], capture_output=True, text=True, timeout=10, check=True)
            major, minor, patch = map(int, result.stdout.strip().split('.'))
            if not ((major == 20 and (minor, patch) >= (19, 0)) or (major == 22 and (minor, patch) >= (12, 0)) or major > 22):
                errors.append('Node.js 版本不满足 Vite 7：需要 20.19+ 或 22.12+。')
        except (OSError, ValueError, subprocess.SubprocessError):
            errors.append('Node.js 无法正常运行。')
    if not which('npm.cmd'):
        errors.append('缺少 npm.cmd。')
    if not (root / 'backend/.venv/Scripts/python.exe').is_file():
        errors.append('缺少 backend/.venv/Scripts/python.exe。')
    for name in ('fastapi', 'uvicorn', 'httpx', 'dotenv'):
        try:
            importlib.import_module(name)
        except (ImportError, OSError):
            errors.append(f'Python 依赖不可用：{name}；请安装 backend/requirements.txt。')
    lock = read_json(root / 'package-lock.json')
    for name in ('vite', 'typescript', 'phaser'):
        try:
            installed = read_json(root / 'node_modules' / name / 'package.json')
            assert installed['version'] == lock['packages']['node_modules/' + name]['version']
        except (OSError, ValueError, KeyError, AssertionError):
            errors.append(f'缺少或不匹配的 Node 依赖：{name}；请显式运行 npm ci。')
    return errors


def configuration(root, environ=None, load=None):
    """Load the backend configuration with the same override=False precedence as main.py."""
    env = dict(os.environ if environ is None else environ)
    from dotenv import load_dotenv
    from backend.providers import LLMSettings, make_provider
    original = dict(os.environ)
    try:
        os.environ.clear()
        os.environ.update(env)
        (load or load_dotenv)(root / 'backend/.env', override=False)
        settings = LLMSettings.from_env()
        missing = [name for name in ('LLM_BASE_URL', 'LLM_API_KEY', 'LLM_MODEL') if not os.environ.get(name, '').strip()]
        if missing:
            raise StartupError('模型配置缺项：' + '、'.join(missing) + '。未启动。')
        try:
            assert make_provider(settings, None).name == 'openai_compatible'
        except (ValueError, AssertionError):
            raise StartupError('模型地址格式不受现有 Provider 支持；未启动。') from None
        env = dict(os.environ)
    finally:
        os.environ.clear()
        os.environ.update(original)
    db = Path(env.get('KNOWLEDGE_DB') or root / 'knowledge/.local/knowledge.sqlite3')
    return env, db if db.is_absolute() else root / db


def knowledge_error(path):
    from backend.knowledge.store import KnowledgeStore
    from backend.knowledge.answers import check_evidence
    from backend.knowledge.retrieve import effective_status, today
    try:
        store = KnowledgeStore(path, readonly=True)
        try:
            # No migration/import/fetch/approval. Pending/expired entries stay so.
            rows = store.entries()
            if not any(row['_active'] for row in rows):
                return '运行知识库为空；请核对既有合法资料，启动器不会自动创建资料。'
            sources = store.sources()
            for row in rows:
                if effective_status(row, rows, sources, today()) == 'verified':
                    check_evidence(store, {'id': row['id'], 'sources': [
                        {**evidence, 'url': sources[evidence['source_id']]['url']}
                        for evidence in row['evidence']]})
        finally:
            store.close()
    except Exception:
        return '运行知识库缺失、损坏、格式不完整或有效条目证据无法校验；请核对 knowledge/.local/knowledge.sqlite3（real 可由 KNOWLEDGE_DB 指定）。未改动资料。'
    return None


def check_ports(ports=PORTS):
    for port in ports:
        with socket.socket() as sock:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                sock.bind(('127.0.0.1', port))
            except OSError:
                raise StartupError(f'本机端口 {port} 已被占用或不可绑定。未接管或终止已有服务。可运行 Get-NetTCPConnection -LocalPort {port} 查看 OwningProcess。') from None


def redact(text, env):
    for name, value in env.items():
        if value and re.search(r'KEY|TOKEN|COOKIE|SECRET|PASSWORD', name, re.I):
            text = text.replace(value, '[已隐藏]')
    text = re.sub(r'(?im)^.*(?:authorization|LLM_API_KEY|api[_-]?key\s*[:=]).*$', '[认证信息已隐藏]', text)
    return re.sub(r'(https?://)[^\s/@]+(?::[^\s/@]*)?@', r'\1[已隐藏]@', text)


class ProcessGroup:
    """Windows Job Object owns ONLY this launch's gated children and descendants.

    KILL_ON_JOB_CLOSE also handles a closed launcher terminal. Children wait for
    assignment before executing, so there is no spawn-before-assignment race.
    """
    def __init__(self, root, logs, env):
        self.root, self.logs, self.env = root, logs, env
        self.children, self.readers = [], []
        kernel = self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        class Basic(ctypes.Structure):
            _fields_ = [('times', ctypes.c_int64 * 2), ('flags', wintypes.DWORD),
                        ('working', ctypes.c_size_t * 2), ('active', wintypes.DWORD),
                        ('affinity', ctypes.c_size_t), ('priority', wintypes.DWORD), ('scheduling', wintypes.DWORD)]
        class Limits(ctypes.Structure):
            _fields_ = [('basic', Basic), ('io', ctypes.c_uint64 * 6), ('memory', ctypes.c_size_t * 4)]
        kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = kernel.CreateJobObjectW(None, None)
        limits = Limits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.handle or not kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.close()
            raise StartupError('无法建立本轮进程清理边界；没有启动服务。')

    def start(self, name, command, env=None):
        # Base Python avoids the venv redirector spawning a child before assignment.
        child_env = self.env if env is None else env
        log = (self.logs / f'{name}.log').open('w', encoding='utf-8')
        try:
            child = subprocess.Popen([sys._base_executable, '-X', 'utf8', str(Path(__file__).resolve()), '--child', *map(str, command)],
                                     cwd=self.root, env={**child_env, 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1'},
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        except BaseException:
            log.close()
            raise
        if not self.kernel.AssignProcessToJobObject(self.handle, wintypes.HANDLE(int(child._handle))):
            child.kill(); child.wait(); child.stdin.close(); child.stdout.close()
            log.close()
            raise StartupError(f'无法管理 {name} 子进程，已停止；没有继续启动。')
        self.children.append(child)

        def capture():
            with log:
                for line in iter(child.stdout.readline, b''):
                    log.write(redact(line.decode('utf-8', errors='replace'), child_env)); log.flush()
            child.stdout.close()
        reader = threading.Thread(target=capture, daemon=True)
        reader.start(); self.readers.append(reader)
        child.stdin.write(b'go\n'); child.stdin.flush(); child.stdin.close()
        return child

    def close(self):
        if getattr(self, 'handle', None):
            self.kernel.CloseHandle(self.handle)
            self.handle = None
        for child in self.children:
            child.wait(timeout=10)
        for reader in self.readers:
            reader.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def get_local(url):
    # Do not route local readiness checks through an inherited proxy.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=2) as response:
        return response.read()


def wait_ready(children, url, fetch=get_local, timeout=30):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if any(child.poll() is not None for child in children):
            raise StartupError('本轮子进程提前退出；请查看本轮日志。未接管端口上的其他服务。')
        try:
            health = json.loads(fetch(url))
        except (OSError, ValueError):
            time.sleep(.2)
            continue
        if health.get('status') != 'ok' or health.get('provider') != 'openai_compatible':
            raise StartupError('模型服务核对失败；已停止。')
        return
    raise StartupError('本地服务未在 30 秒内就绪；请查看日志。没有发送模型问题。')


def commands(root):
    python = root / 'backend/.venv/Scripts/python.exe'
    backend = [python, '-X', 'utf8', '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8000']
    return backend, [shutil.which('node'), root / 'node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', '4173', '--strictPort']


def launch(root, env, logs, stop, open_browser=False, group_factory=ProcessGroup, ready=wait_ready):
    # Backend .env belongs only to the backend, never inject it into Vite/build.
    with group_factory(root, logs, dict(os.environ)) as group:
        print('正在构建当前源码；构建失败不会启动服务。', flush=True)
        build = group.start('build', [os.environ.get('ComSpec', 'cmd.exe'), '/d', '/s', '/c', 'npm run build'])
        if build.wait() != 0:
            raise StartupError('正式构建失败；请查看 build.log。')
        check_ports()  # Recheck after build; never adopt a service started meanwhile.
        backend_command, frontend_command = commands(root)
        backend = group.start('backend', backend_command, env=env)
        ready([backend], 'http://127.0.0.1:8000/api/health')
        frontend = group.start('frontend', frontend_command)
        ready([backend, frontend], URL + 'api/health')
        try:
            assert b'<html' in get_local(URL)
        except (OSError, AssertionError):
            raise StartupError('前端页面尚不可用；已停止本轮服务。') from None
        print(f'已就绪：{URL}\nDeepSeek 对话服务已装配（健康检查未调用模型）\n按 Enter 或 Ctrl+C 停止本轮前后端；不要直接关闭其他服务。', flush=True)
        if open_browser:
            webbrowser.open(URL)
        stop([backend, frontend])


def console_stop(children):
    stopped = threading.Event()
    def read():
        sys.stdin.readline()
        stopped.set()
    threading.Thread(target=read, daemon=True).start()
    while not stopped.wait(.3):
        if any(child.poll() is not None for child in children):
            raise StartupError('本轮服务意外退出，正在关闭剩余服务。请查看日志后重新启动。')


def main():
    parser = argparse.ArgumentParser(description='Local DeepSeek demo; no auto-install, fallback or model probe.')
    parser.add_argument('--open-browser', action='store_true')
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    if os.name != 'nt':
        print('此入口面向 Windows；其他系统请使用 README 原始启动命令。')
        return 1
    logs = ROOT / 'output/local-demo' / (time.strftime('%Y%m%d-%H%M%S') + f'-{os.getpid()}')
    try:
        errors = dependency_errors(ROOT) + resource_errors(ROOT)
        if errors:
            raise StartupError('\n'.join(errors))
        env, database = configuration(ROOT)
        if not database.exists():
            raise StartupError('运行知识库缺失；请先按 README 构建并导入 knowledge/.local/knowledge.sqlite3。')
        else:
            error = knowledge_error(database)
            if error:
                raise StartupError(error)
            knowledge_status = '只读知识库已通过预检。'
        check_ports()
        print('预检通过：依赖、运行资源与本机端口。', flush=True)
        print(knowledge_status, flush=True)
        if args.check_only:
            print('仅预检；未启动服务，未验证模型联网。')
            return 0
        logs.mkdir(parents=True)
        print(f'本轮日志：{logs.relative_to(ROOT)}', flush=True)
        launch(ROOT, env, logs, console_stop, args.open_browser)
        print('已关闭本轮服务；其他服务和本地资料保持不变。')
        return 0
    except KeyboardInterrupt:
        print('\n已停止本轮启动流程及子进程。')
        return 0
    except StartupError as exc:
        print(f'无法启动：{exc}', flush=True)
    except Exception as exc:
        # Never dump exception strings which may contain personal config values.
        print(f'启动器异常（{type(exc).__name__}）；本轮子进程已清理。请检查依赖及本轮日志。', flush=True)
    return 1


if __name__ == '__main__':
    if sys.argv[1:2] == ['--child']:
        # Internal gated worker, launched hidden and attached to our Windows job.
        if sys.stdin.buffer.readline() == b'go\n':
            try:
                sys.exit(subprocess.call(sys.argv[2:], stdin=subprocess.DEVNULL,
                                         stdout=sys.stdout, stderr=sys.stderr,
                                         creationflags=subprocess.CREATE_NO_WINDOW))
            except OSError:
                print('Child executable could not start.', flush=True)
        sys.exit(1)
    sys.exit(main())
