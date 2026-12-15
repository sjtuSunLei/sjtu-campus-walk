import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import ts from 'typescript';

const source = await readFile(new URL('../src/game/gameClock.ts', import.meta.url), 'utf8');
const code = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const { CLOCK_RATES, createClock, advanceClock, clockReading } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);

test('new game starts on day 1 at 08:00', () => {
 assert.deepEqual(clockReading(createClock()), { day: 1, minuteOfDay: 480, label: '08:00' });
});

test('clock uses move, idle, dialogue and paused rates', () => {
 assert.deepEqual(CLOCK_RATES, { move: 8, idle: 120, dialogue: 4 });
 const moving = createClock();
 let advanced = 0;
 for (let i = 0; i < 600; i++) advanced += advanceClock(moving, 100, 'exploring', true, true);
 assert.equal(clockReading(moving).label, '08:08');
 assert.equal(advanced, 8 * 60_000);

 const idle = createClock();
 for (let i = 0; i < 600; i++) advanceClock(idle, 100, 'exploring', false, true);
 assert.equal(clockReading(idle).label, '09:58');

 const dialogue = createClock();
 for (let i = 0; i < 600; i++) advanceClock(dialogue, 100, 'dialogue', false, true);
 assert.equal(clockReading(dialogue).label, '08:04');

 const paused = createClock();
 for (let i = 0; i < 600; i++) advanceClock(paused, 100, 'pause', true, true);
 assert.equal(clockReading(paused).label, '08:00');
});

test('clock crosses midnight and does not catch up while hidden', () => {
 const clock = createClock();
 clock.elapsedGameMs = (24 * 60 * 60 - 1) * 1_000;
 for (let i = 0; i < 5; i++) advanceClock(clock, 100, 'exploring', true, true);
 assert.deepEqual(clockReading(clock), { day: 2, minuteOfDay: 0, label: '00:00' });
 const before = clock.elapsedGameMs;
 for (let i = 0; i < 600; i++) advanceClock(clock, 100, 'exploring', true, false);
 assert.equal(clock.elapsedGameMs, before);
});
