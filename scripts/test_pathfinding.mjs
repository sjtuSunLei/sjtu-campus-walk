import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import ts from 'typescript';

const source = await readFile(new URL('../src/game/pathfinding.ts', import.meta.url), 'utf8');
const code = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const { findPath } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);

test('pathfinder routes around a blocking wall and reaches the target', () => {
 const blocked = (x, y) => x >= 48 && x <= 60 && y >= -30 && y <= 30;
 const path = findPath({ x: 0, y: 0 }, { x: 100, y: 0 }, blocked, { step: 12 });
 assert.ok(path && path.length >= 2);
 assert.deepEqual(path[0], { x: 0, y: 0 });
 assert.deepEqual(path.at(-1), { x: 100, y: 0 });
 for (let i = 0; i < path.length; i++) {
  assert.equal(blocked(path[i].x, path[i].y), false);
  if (i) {
   const a = path[i - 1], b = path[i];
   for (let n = 1; n <= 20; n++) {
    const x = a.x + (b.x - a.x) * n / 20;
    const y = a.y + (b.y - a.y) * n / 20;
    assert.equal(blocked(x, y), false, JSON.stringify({ i, n, x, y, path }));
   }
  }
 }
});

test('pathfinder reports an unreachable target', () => {
 const blocked = (x) => x > 50;
 assert.equal(findPath({ x: 0, y: 0 }, { x: 100, y: 0 }, blocked, { step: 10 }), null);
});
