import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import ts from 'typescript';

const source = await readFile(new URL('../src/dialoguePages.ts', import.meta.url), 'utf8');
const code = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const { dialoguePages } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);

test('pages preserve every Chinese character, whitespace, emoji and final restriction', () => {
 const text = '先读已确认的部分。\n  资料有适用限制，不能代表全部情况。📚\n'.repeat(20) + '最后的限制不得丢失。';
 for (const capacity of [1, 19, 57, 160, 2000]) {
  const pages = dialoguePages(text, v => Array.from(v).length <= capacity);
  assert.equal(pages.join(''), text);
  assert.ok(pages.every(p => Array.from(p).length <= capacity));
  assert.ok(!pages.some(p => /^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/.test(p)));
 }
});

test('page counts respond to width and have no blank trailing page', () => {
 const text = '甲乙丙丁'.repeat(20);
 assert.equal(dialoguePages(text, v => v.length <= 20).length, 4);
 assert.equal(dialoguePages(text, v => v.length <= 40).length, 2);
 assert.deepEqual(dialoguePages('', () => true), ['']);
});

test('sentence-friendly splits retain punctuation and newlines', () => {
 const text = '这是第一句。第二句还没有说完。\n下一段还有条件。';
 const pages = dialoguePages(text, v => v.length <= 9);
 assert.equal(pages[0], '这是第一句。');
 assert.equal(pages.join(''), text);
});

test('zero-size measurement still progresses without dropping content', () => {
 const text = '一😀二';
 assert.deepEqual(dialoguePages(text, () => false), ['一','😀','二']);
});
