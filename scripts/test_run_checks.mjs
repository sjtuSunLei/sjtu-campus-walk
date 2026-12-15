import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { runChecks, defaultSteps } from './run_checks.mjs';

const quiet = { log() {}, error() {} };
const steps = ['backend', 'frontend', 'build'].map(name => ({ name, command: name, args: [] }));

test('runner executes all checks serially in the required order', () => {
  const calls = [];
  assert.equal(runChecks(steps, (cmd, args, options) => {
    calls.push(cmd); assert.equal(options.shell, false); return { status: 0 };
  }, quiet), 0);
  assert.deepEqual(calls, ['backend', 'frontend', 'build']);
  assert.deepEqual(defaultSteps.map(s => s.name), [
    'Backend tests',
    'Evidence guard evaluation',
    'Frontend and runner tests',
    'Production build',
  ]);
});

for (const failed of [0, 1, 2]) {
  test(`runner stops at stage ${failed + 1} and preserves its nonzero status`, () => {
    const calls = [];
    assert.equal(runChecks(steps, cmd => { calls.push(cmd); return { status: calls.length - 1 === failed ? 7 : 0 }; }, quiet), 7);
    assert.equal(calls.length, failed + 1);
  });
}

test('runner converts launch errors and signals into failure', () => {
  for (const result of [{ status: null, error: new Error('synthetic') }, { status: null, signal: 'SIGTERM' }]) {
    let calls = 0;
    assert.equal(runChecks(steps, () => { calls++; return result; }, quiet), 1);
    assert.equal(calls, 1);
  }
  assert.equal(runChecks(steps, () => { throw new Error('synthetic'); }, quiet), 1);
});

test('a real child failure exits nonzero and never launches the next child', () => {
  const runner = new URL('./run_checks.mjs', import.meta.url).href;
  const code = `import {runChecks} from ${JSON.stringify(runner)};
    process.exitCode = runChecks([
      {name:'safe synthetic failure',command:process.execPath,args:['-e','process.exit(7)']},
      {name:'must not run',command:process.execPath,args:['-e','console.log("UNEXPECTED_NEXT_STAGE")']}
    ]);`;
  const result = spawnSync(process.execPath, ['--input-type=module', '-e', code], { encoding: 'utf8' });
  assert.equal(result.status, 7);
  assert.ok(!result.stdout.includes('UNEXPECTED_NEXT_STAGE'));
  assert.ok(!result.stdout.includes('must not run'));
});
