import type { Character } from './data/characters';
import { portrait } from './data/sprites';
import { state } from './state';
import './chat.css';
import type { AnswerSource } from './chat';
import { sourceArticleMarkup } from './panelViews';
import { dialoguePages } from './dialoguePages';

export type Choice = { label: string; action?: () => void; href?: string };
export type Speaker = 'player' | 'npc';

// One current line, one active speaker. All user/LLM text is assigned as textContent.
export class DialogueView {
 private text: HTMLElement;
 private actions: HTMLElement;
 private advanceButton: HTMLButtonElement;
 private form: HTMLFormElement;
 private input: HTMLTextAreaElement;
 private confirm: HTMLButtonElement;
 private timer = 0;
 private source = '';
 private pages: string[] = [''];
 private pageIndex = 0;
 private pageText = '';
 private revealed = 0;
 private done: () => void = () => {};
 private finishLabel = '继续';
 private mode: 'line' | 'choices' | 'input' | 'waiting' = 'line';
 private composing = false;
 private compositionEndedAt = 0;
 private inputSubmit?: (value: string) => void;
 private inputDraft?: (value: string) => void;
 private inputRequired = true;
 private destroyed = false;
 private resize: ResizeObserver;
 private lastWidth = 0;
 private lastHeight = 0;
 private inputEvents = new AbortController();
 private answerEvidence: AnswerSource[] = [];
 private previousEvidence = false;
 private sourcePanel?: HTMLElement;
 private reviewAction?: () => void;
 constructor(private root: HTMLElement, readonly npc: Character, leave: () => void) {
  root.innerHTML = `<section class="conversation" role="dialog" aria-modal="true" aria-label="与${npc.name}交谈">
   <section class="speech-panel" aria-label="当前台词">
    <header class="speech-header">
     <div class="speaker-avatar" aria-hidden="true">${portrait(npc.id, 'portrait-npc')}${portrait('player', 'portrait-player')}</div>
     <div class="speaker-tab"><strong id="speaker-name"></strong><span id="speaker-role"></span></div>
     <button class="leave-dialogue">结束交谈 <kbd>Esc</kbd></button>
    </header>
    <button id="line-advance" class="line-advance" aria-label="显示完整台词或继续"><span id="spoken-text"></span></button>
    <form id="speech-form" hidden autocomplete="off"><label id="speech-label" for="speech-input">输入你想说的话……</label><div class="speech-input-row"><textarea id="speech-input" rows="2" maxlength="1000" placeholder="输入你想说的话……"></textarea><button type="submit" id="speech-confirm">发送</button></div><span id="input-error" role="alert"></span><small id="input-help">Enter 发送 · Shift+Enter 换行</small></form>
    <p id="sent-question" hidden></p>
    <nav id="speech-choices" class="speech-choices" aria-label="对话选项" hidden></nav>
    <div class="speech-footer"><span id="dialogue-note"></span><button id="review-answer" class="text-option" hidden>回看上次回答</button><button id="answer-sources" class="text-option" hidden>资料来源</button><button id="previous-page" class="text-option" hidden>上一页</button><span id="page-number" hidden></span><button id="next-action" class="text-option" hidden></button><span id="page-cue" aria-live="off"></span></div>
   </section>
  </section>`;
  this.text = root.querySelector('#spoken-text')!;
  this.actions = root.querySelector('#speech-choices')!;
  this.advanceButton = root.querySelector('#line-advance')!;
  this.form = root.querySelector('#speech-form')!;
  this.input = root.querySelector('#speech-input')!;
  this.confirm = root.querySelector('#speech-confirm')!;
  root.querySelector('#answer-sources')!.addEventListener('click', () => this.openSources());
  root.querySelector('.leave-dialogue')!.addEventListener('click', leave);
  this.advanceButton.addEventListener('click', () => this.advance());
  root.querySelector('#next-action')!.addEventListener('click', () => this.advance());
  root.querySelector('#previous-page')!.addEventListener('click', () => this.previous());
  root.querySelector('#review-answer')!.addEventListener('click', () => this.reviewAction?.());
  const signal = this.inputEvents.signal;
  window.addEventListener('keydown', event => {
   if (this.sourcePanel) { if (event.key === 'Enter' && !(event.target as HTMLElement).closest('a,button')) event.preventDefault(); return; }
   if (event.isComposing || event.keyCode === 229 || this.composing || performance.now() - this.compositionEndedAt < 80) return;
   if (event.key === 'Enter' && !event.repeat && this.mode === 'line' && !(event.target as HTMLElement).closest('a,button:not(#line-advance)')) {
    event.preventDefault(); event.stopImmediatePropagation(); this.advance();
   }
  }, { capture: true, signal });
  this.input.addEventListener('compositionstart', () => { this.composing = true; });
  this.input.addEventListener('compositionend', () => { this.composing = false; this.compositionEndedAt = performance.now(); });
  this.input.addEventListener('input', () => { this.inputDraft?.(this.input.value); this.confirm.disabled = this.inputRequired && !this.input.value.trim(); root.querySelector('#input-error')!.textContent = ''; });
  this.input.addEventListener('keydown', event => {
   if (event.key === 'Enter' && !event.shiftKey) {
    if (event.isComposing || this.composing || event.keyCode === 229 || performance.now() - this.compositionEndedAt < 80) return;
    event.preventDefault(); if (!event.repeat && !this.confirm.disabled) this.form.requestSubmit();
   }
  });
  this.form.addEventListener('submit', event => {
   event.preventDefault();
   if (this.composing || performance.now() - this.compositionEndedAt < 80 || this.mode !== 'input') return;
   const value = this.input.value.trim();
   if (this.inputRequired && !value) { root.querySelector('#input-error')!.textContent = '请填写内容，不能只输入空格。'; return; }
   const submit = this.inputSubmit; this.inputSubmit = undefined;
   this.confirm.disabled = true; submit?.(value);
  });
  this.resize = new ResizeObserver(() => {
   const width = this.text.clientWidth, height = this.text.clientHeight;
   if (width === this.lastWidth && height === this.lastHeight) return;
   this.lastWidth = width; this.lastHeight = height;
   if (this.mode === 'line' && this.source) this.layoutPages(false, true);
  });
  this.resize.observe(this.text);
 }
 private stopTimer() { window.clearInterval(this.timer); this.timer = 0; }
 private setSpeaker(speaker: Speaker) {
  this.root.querySelector('#speaker-name')!.textContent = speaker === 'npc' ? this.npc.name : state.profile?.nickname || '你';
  this.root.querySelector('#speaker-role')!.textContent = speaker === 'npc' ? this.npc.role : '新来的旅人';
  this.root.querySelector('.conversation')!.setAttribute('data-speaker', speaker);
 }
 private clear() {
  this.closeSources(); this.answerSources([]);
  this.stopTimer(); this.actions.hidden = true; this.actions.replaceChildren(); this.form.hidden = true;
  this.advanceButton.hidden = false; this.advanceButton.disabled = false;
  this.reviewAction = undefined;
  for (const id of ['review-answer', 'previous-page', 'page-number', 'next-action', 'sent-question']) (this.root.querySelector(`#${id}`) as HTMLElement).hidden = true;
  this.root.querySelector('#input-error')!.textContent = '';
 }
 note(text: string) { this.root.querySelector('#dialogue-note')!.textContent = text; }
 answerSources(sources: AnswerSource[], previous = false) {
  this.closeSources(); this.answerEvidence = sources; this.previousEvidence = previous;
  const button = this.root.querySelector('#answer-sources') as HTMLButtonElement;
  button.hidden = !sources.length; button.textContent = previous ? '上次回答的资料' : '资料来源';
 }
 review(action: () => void) {
  this.reviewAction = action; (this.root.querySelector('#review-answer') as HTMLElement).hidden = false;
 }
 question(text: string) {
  const feedback = this.root.querySelector('#sent-question') as HTMLElement;
  feedback.hidden = !text; feedback.textContent = `你：${text}`; feedback.title = text;
 }
 private openSources() {
  if (!this.answerEvidence.length || this.sourcePanel) return;
  const panel = document.createElement('section'); panel.className = 'answer-source-panel';
  const titleText = this.previousEvidence ? '上次回答的资料来源' : '本次回答的资料来源';
  panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'true'); panel.setAttribute('aria-label', titleText);
  const header = document.createElement('header'); header.className = 'panel-heading'; panel.append(header);
  const heading = document.createElement('h2'); heading.textContent = titleText; header.append(heading);
  const close = document.createElement('button'); close.className = 'pixel-button'; close.textContent = '合上资料'; close.addEventListener('click', () => this.closeSources()); header.append(close);
  const list = document.createElement('div'); list.className = 'answer-source-list'; panel.append(list);
  list.innerHTML = this.answerEvidence.map(sourceArticleMarkup).join('');
  panel.addEventListener('keydown', event => {
   if (event.key === 'Escape') { event.preventDefault(); this.closeSources(); }
   if (event.key === 'Tab') { const controls = Array.from(panel.querySelectorAll<HTMLElement>('button,a')); const first = controls[0], last = controls.at(-1); if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); } else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); } }
   event.stopPropagation();
  });
  this.sourcePanel = panel; this.root.querySelector('.conversation')!.setAttribute('inert', ''); this.root.append(panel); close.focus();
 }
 closeSources() {
  if (!this.sourcePanel) return false;
  this.sourcePanel.remove(); this.sourcePanel = undefined;
  this.root.querySelector('.conversation')?.removeAttribute('inert');
  (this.root.querySelector('#answer-sources') as HTMLButtonElement)?.focus();
  return true;
 }
 say(text: string, speaker: Speaker, done: () => void, typed = true, finishLabel = '继续') {
  if (this.destroyed) return;
  this.clear(); this.mode = 'line'; this.setSpeaker(speaker);
  this.source = text; this.pages = ['']; this.pageIndex = 0; this.done = done; this.finishLabel = finishLabel;
  this.root.querySelector('.conversation')!.setAttribute('data-turn', 'line');
  this.layoutPages(typed); this.advanceButton.focus();
 }
 private layoutPages(typed: boolean, preserve = false) {
  this.stopTimer();
  this.lastWidth = this.text.clientWidth; this.lastHeight = this.text.clientHeight;
  const anchor = preserve ? this.pages.slice(0, this.pageIndex).join('').length : 0;
  this.pages = dialoguePages(this.source, value => { this.text.textContent = value; return this.text.scrollHeight <= this.text.clientHeight + 1; });
  this.pageIndex = 0;
  let end = this.pages[0].length;
  while (this.pageIndex < this.pages.length - 1 && anchor >= end) { this.pageIndex++; end += this.pages[this.pageIndex].length; }
  this.showPage(typed);
 }
 private showPage(typed: boolean) {
  this.stopTimer();
  this.pageText = this.pages[this.pageIndex]; this.revealed = typed ? 0 : Array.from(this.pageText).length;
  this.paint();
  if (typed) this.timer = window.setInterval(() => { this.revealed++; this.paint(); if (this.revealed >= Array.from(this.pageText).length) this.stopTimer(); }, 24);
 }
 previous() {
  if (this.mode === 'line' && !this.destroyed && this.pageIndex > 0) {
   this.pageIndex--; this.showPage(false);
  }
 }
 private paint() {
  const chars = Array.from(this.pageText);
  this.text.textContent = chars.slice(0, this.revealed).join('');
  const typing = this.revealed < chars.length;
  this.root.querySelector('.conversation')!.setAttribute('data-typing', String(typing));
  const label = typing ? '显示完整本页' : this.pageIndex < this.pages.length - 1 ? '下一页' : this.finishLabel;
  this.advanceButton.setAttribute('aria-label', label);
  const next = this.root.querySelector('#next-action') as HTMLButtonElement;
  next.hidden = false; next.textContent = label;
  const prev = this.root.querySelector('#previous-page') as HTMLButtonElement;
  prev.hidden = false; prev.disabled = this.pageIndex === 0;
  const count = this.root.querySelector('#page-number') as HTMLElement;
  count.hidden = false; count.textContent = `${this.pageIndex + 1} / ${this.pages.length}`;
  this.root.querySelector('#page-cue')!.textContent = '';
 }
 advance() {
  if (this.mode !== 'line' || this.destroyed) return;
  if (this.revealed < Array.from(this.pageText).length) { this.stopTimer(); this.revealed = Array.from(this.pageText).length; this.paint(); return; }
  if (this.pageIndex < this.pages.length - 1) { this.pageIndex++; this.showPage(true); }
  else { const done = this.done; this.done = () => {}; done(); }
 }
 choices(options: Choice[]) {
  this.stopTimer(); this.mode = 'choices'; this.form.hidden = true; this.advanceButton.disabled = true;
  this.actions.hidden = false; this.actions.replaceChildren();
  this.root.querySelector('.conversation')!.setAttribute('data-turn', 'choices');
  this.root.querySelector('#page-cue')!.textContent = '↑ ↓ 选择 · Enter 确认';
  for (const id of ['previous-page', 'page-number', 'next-action']) (this.root.querySelector(`#${id}`) as HTMLElement).hidden = true;
  for (const option of options) {
   const item = document.createElement(option.href ? 'a' : 'button');
   item.className = 'dialogue-option'; item.textContent = option.label;
   if (item instanceof HTMLAnchorElement) { item.href = option.href!; item.target = '_blank'; item.rel = 'noopener noreferrer'; }
   else item.type = 'button';
   if (option.action) item.addEventListener('click', option.action);
   this.actions.append(item);
  }
  const items = Array.from(this.actions.querySelectorAll<HTMLElement>('button,a'));
  items.forEach((item, index) => item.addEventListener('keydown', event => {
   if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); items[(index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus(); }
  }));
  items[0]?.focus();
 }
 ask(options: { label?: string; value?: string; maxLength?: number; required?: boolean; sendLabel?: string; onDraft?: (value: string) => void; submit: (value: string) => void }) {
  this.clear(); this.mode = 'input'; this.setSpeaker('npc'); this.advanceButton.hidden = true; this.form.hidden = false;
  this.root.querySelector('.conversation')!.setAttribute('data-turn', 'input');
  this.root.querySelector('#speech-label')!.textContent = options.label || '输入你想说的话……';
  this.input.setAttribute('aria-label', options.label || '输入你想说的话');
  this.input.value = options.value || ''; this.input.maxLength = options.maxLength || 1000;
  this.inputRequired = options.required !== false; this.inputSubmit = options.submit; this.inputDraft = options.onDraft;
  this.confirm.disabled = this.inputRequired && !this.input.value.trim();
  this.confirm.textContent = options.sendLabel || '继续';
  this.root.querySelector('#input-help')!.textContent = `Enter ${options.sendLabel || '确认'} · Shift+Enter 换行`;
  this.root.querySelector('#page-cue')!.textContent = '';
  this.input.focus();
 }
 wait(question = '') {
  this.clear(); this.mode = 'waiting'; this.setSpeaker('npc'); this.text.textContent = `正在等待${this.npc.name}回应……`; this.advanceButton.disabled = true;
  this.question(question);
  this.root.querySelector('.conversation')!.setAttribute('data-turn', 'waiting');
  this.root.querySelector('#page-cue')!.textContent = '静候片刻';
 }
 stream(text: string, stage = '', question = '') {
  this.stopTimer(); this.mode = 'waiting'; this.setSpeaker('npc');
  this.actions.hidden = true; this.form.hidden = true; this.advanceButton.hidden = true;
  this.text.textContent = text || stage || `正在等待${this.npc.name}回应……`;
  if (question) this.question(question);
  this.root.querySelector('.conversation')!.setAttribute('data-turn', 'waiting');
  this.root.querySelector('#page-cue')!.textContent = text ? '正在生成' : '正在核对资料';
 }
 destroy() { this.closeSources(); this.destroyed = true; this.stopTimer(); this.resize.disconnect(); this.inputEvents.abort(); this.input.blur(); }
}
