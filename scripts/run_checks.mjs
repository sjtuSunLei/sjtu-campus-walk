import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const python = path.join(root, 'backend', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');

export const defaultSteps = [
  { name: 'Backend tests', command: python, args: ['-X', 'utf8', '-m', 'unittest', 'discover', '-s', 'backend/tests', '-v'] },
  { name: 'Evidence guard evaluation', command: python, args: ['-X', 'utf8', 'scripts/evaluate_grounding.py'] },
  { name: 'Frontend and runner tests', command: process.execPath, args: ['--test', 'scripts/test_chat.mjs', 'scripts/test_dialogue_pages.mjs', 'scripts/test_entry_map.mjs', 'scripts/test_game_clock.mjs', 'scripts/test_pathfinding.mjs', 'scripts/test_startup_fullscreen.mjs', 'scripts/test_game_panels.mjs', 'scripts/test_run_checks.mjs'] },
  { name: 'Production build', command: process.platform === 'win32' ? (process.env.ComSpec || 'cmd.exe') : 'npm',
    args: process.platform === 'win32' ? ['/d', '/s', '/c', 'npm run build'] : ['run', 'build'] },
];

export function runChecks(steps = defaultSteps, execute = spawnSync, log = console) {
  for (const step of steps) {
    log.log(`\n${step.name}`);
    let result;
    try {
      result = execute(step.command, step.args, { cwd: root, stdio: 'inherit', shell: false });
    } catch {
      log.error(`${step.name}: could not start`);
      return 1;
    }
    if (result.error || result.signal || result.status !== 0) {
      const code = Number.isInteger(result.status) && result.status > 0 ? result.status : 1;
      log.error(`${step.name}: failed (exit ${code}); remaining steps were not run`);
      return code;
    }
  }
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  if (!existsSync(python)) {
    console.error('Create backend/.venv and install backend/requirements.txt before running checks.');
    process.exitCode = 1;
  } else {
    process.exitCode = runChecks();
  }
}
