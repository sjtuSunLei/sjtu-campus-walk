import { characters, type Character } from './data/characters';
import { MAP_PREVIEW, places, SPAWN, WORLD } from './data/map';
import { titleMarkup, introMarkup, overviewMarkup } from './entryMapView';
import { state, saveProfile, clearProfile, resetRun, gameClockLabel, type GamePhase, type Profile } from './state';
import { NpcChat, type ChatNpcId, type Turn } from './chat';
import { dialogueReply, dialogueMode } from './chatPresentation';
import { DialogueView, type Choice } from './dialogue';
import type { CampusScene } from './game/CampusScene';
import type { StartupGate } from './startup';
import { setupFullscreen } from './fullscreen';
import { dayGoalsMarkup, guardRegistrationMarkup, identityLabel, profileDetailsMarkup } from './panelViews';
import { completedGoalCount, firstDayGoals } from './data/dayGoals';
import './panels.css';

const anonymousProfile: Profile = {
 nickname: '新同学', identity: 'student', college: '未填写', major: '未填写',
 interests: '', concern: '',
};

export function renderShell() {
 document.querySelector('#app')!.innerHTML = `<main class="game-shell" data-phase="title">
  <div id="game-clock" role="timer" aria-label="游戏内时间">第1天 08:00</div>
  <div id="day-goals" role="status" aria-live="polite">新生第一天 0 / 6</div>
  <section id="world" inert aria-hidden="true"><div id="game" tabindex="0" aria-label="校园地图，使用 WASD 或方向键移动，E 交谈"></div><div id="location-toast" role="status"></div></section>
  <section id="entry-screen" aria-label="游戏入口"><img class="entry-background" src="${MAP_PREVIEW}" alt=""/><div class="entry-shade"></div><div id="entry-content"></div></section>
  <div id="overlay" hidden tabindex="-1"></div>
 <div id="toast" role="status"></div></main>`;
}

export function setupUI(scene: CampusScene, startup: StartupGate) {
 let session = crypto.randomUUID();
 const chats = {
  senior_guide: new NpcChat('senior_guide', session, () => scene.npcStatus('senior_guide')),
  roommate: new NpcChat('roommate', session, () => scene.npcStatus('roommate')),
  library_assistant: new NpcChat('library_assistant', session, () => scene.npcStatus('library_assistant')),
  official_notice: new NpcChat('official_notice', session, () => scene.npcStatus('official_notice')),
  canteen_staff: new NpcChat('canteen_staff', session, () => scene.npcStatus('canteen_staff')),
  repair_worker: new NpcChat('repair_worker', session, () => scene.npcStatus('repair_worker')),
 };
 const el = (id: string) => document.getElementById(id)!;
 const escapeHtml = (value: string) => value.replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]!));
 const root = el('overlay');
 scene.onClock = label => { el('game-clock').textContent = label; };
 el('game-clock').textContent = gameClockLabel();
 const fullscreen = setupFullscreen(document.querySelector<HTMLElement>('.game-shell')!, () => scene.stopMoving());
 let view: DialogueView | undefined;
 let unsubscribe: (() => void) | undefined;
 let toastTimer = 0, locationTimer = 0;
 let goalsCelebrated = false;
 let overviewReturn: 'exploring' | 'pause' = 'exploring';
 let pauseBack: () => void = resume;
 function cleanup() { unsubscribe?.(); unsubscribe = undefined; view?.destroy(); view = undefined; }
 function phase(next: GamePhase) {
  cleanup(); scene.stopMoving(); state.phase = next;
  if (next !== 'dialogue') scene.setDialogue();
  document.querySelector('.game-shell')!.setAttribute('data-phase', next);
  el('world').inert = next !== 'exploring';
  el('world').setAttribute('aria-hidden', String(next !== 'exploring'));
  el('entry-screen').hidden = next !== 'title' && next !== 'intro';
  root.hidden = next === 'title' || next === 'intro' || next === 'exploring';
  root.replaceChildren(); el('location-toast').classList.remove('show'); el('toast').classList.remove('show');
 }
 function resume() { phase('exploring'); el('game').focus(); }
 function toast(message: string) {
  el('toast').textContent = message; el('toast').classList.add('show');
  clearTimeout(toastTimer); toastTimer = window.setTimeout(() => el('toast').classList.remove('show'), 3000);
 }
 function refreshGoals() {
  const count = completedGoalCount(state.progress);
  el('day-goals').textContent = `新生第一天 ${count} / ${firstDayGoals.length}`;
  el('day-goals').setAttribute('aria-label', `新生第一天目标已完成 ${count} 项，共 ${firstDayGoals.length} 项`);
  if (count === firstDayGoals.length && !goalsCelebrated) {
   goalsCelebrated = true;
   toast('新生第一天清单完成。可以继续自由探索。');
  }
 }
 function button(id: string, fn: () => void) { el(id).addEventListener('click', () => fn()); }
 function updateStartup() {
  if (state.phase !== 'title') return;
  const start = document.getElementById('start-button') as HTMLButtonElement | null;
  if (!start) return;
  start.disabled = startup.status === 'preparing';
  start.textContent = startup.status === 'failed' ? '重新加载' : '开始游戏';
  el('startup-status').textContent = startup.message;
  el('entry-content').dataset.startup = startup.status;
  if (!start.disabled && document.activeElement === document.body) start.focus();
 }
 function title() {
  phase('title'); resetRun(); scene.returnToGate(); session = crypto.randomUUID();
  goalsCelebrated = false; refreshGoals(); scene.resetNpcs(); el('game-clock').textContent = gameClockLabel();
  Object.values(chats).forEach(chat => chat.reset(session));
  el('entry-content').innerHTML = titleMarkup;
  const status = document.createElement('p'); status.id = 'startup-status'; status.className = 'startup-status'; status.setAttribute('role', 'status');
  el('start-button').after(status); updateStartup();
  button('start-button', () => { if (startup.status === 'ready') intro(); else if (startup.status === 'failed') window.location.reload(); });
  el('start-button').focus();
 }
 function intro() {
  phase('intro'); el('entry-content').innerHTML = introMarkup;
  button('enter-campus', resume); el('enter-campus').focus();
 }
 function conversation(npc: Character) {
  if (npc.id === 'gate_guard' || npc.id === 'repair_worker') {
   state.progress.met.add(npc.id);
   refreshGoals();
  }
  phase('dialogue'); scene.setDialogue(npc.id);
  view = new DialogueView(root, npc, resume); return view;
 }
 function choiceLine(v: DialogueView, text: string, choices: Choice[]) { v.say(text, 'npc', () => v.choices(choices)); }
 function guardConfirmation() {
  const profile = state.profile || anonymousProfile;
  state.progress.met.add('gate_guard');
  refreshGoals();
  const identity = identityLabel(profile.identity);
  const access = profile.identity === 'visitor'
   ? '<p>访客登记只是游戏内的身份记录，不代表已经获得真实入校许可。请按保卫处官网说明，由校内接待单位完成访客登记；校外车辆不能从思源门驶入。</p><p><a href="https://bwc.sjtu.edu.cn/" target="_blank" rel="noopener noreferrer">打开保卫处官网核对访客与车辆入校规定</a></p>'
   : profile.identity === 'student'
    ? `<p>已记录为${escapeHtml(profile.college)}学生。真实入校时仍要凭校园卡或思源码通过校门核验。</p>`
    : '<p>已记录为教职工。真实入校时仍要凭校园卡或思源码通过校门核验；携带访客或车辆需另走登记流程。</p>';
  phase('dialogue'); scene.setDialogue('gate_guard');
  paper(`登记完成：${escapeHtml(profile.nickname)}`, `<div class="book-copy"><p><strong>${escapeHtml(identity)}</strong></p>${access}</div><p class="paper-small">按 Esc 可返回游戏；之后按 Esc 打开手册，也能修改入校登记。</p>`, '<button id="guard-enter" class="pixel-button">进入校园</button><button id="guard-edit" class="pixel-button">修改登记</button>');
  button('guard-enter', resume);
  button('guard-edit', () => guardRegistration('可以重新选择称呼、身份和学院。'));
  el('guard-enter').focus();
 }
 function guardRegistration(message = '') {
  phase('dialogue'); scene.setDialogue('gate_guard');
  paper('思源门入校登记', guardRegistrationMarkup(state.profile, message), '<button id="cancel-profile" class="pixel-button">暂不登记，返回校园</button>');
  const form = el('profile-form') as HTMLFormElement;
  const identityChanged = () => {
   const checked = form.querySelector<HTMLInputElement>('input[name="identity"]:checked');
   form.dataset.identity = checked?.value || 'student';
  };
  form.querySelectorAll<HTMLInputElement>('input[name="identity"]').forEach(input =>
   input.addEventListener('change', identityChanged));
  identityChanged();
  form.addEventListener('submit', event => {
   event.preventDefault();
   const data = new FormData(form);
   const identityValue = String(data.get('identity') || 'student');
   const identity = identityValue === 'visitor' || identityValue === 'staff'
    ? identityValue : 'student';
   const college = identity === 'student' ? String(data.get('college') || '').trim() : '';
   if (identity === 'student' && !college) {
    const warning = el('profile-form').querySelector('.registration-message')
      || document.createElement('p');
    warning.className = 'registration-message';
    warning.setAttribute('role', 'status');
    warning.textContent = '请选择所在学院。';
    el('profile-form').prepend(warning);
    return;
   }
   const profile: Profile = {
    nickname: String(data.get('nickname') || '').trim(),
    identity,
    college,
    major: identity === 'student' ? college : identityLabel(identity),
    interests: String(data.get('interests') || '').trim(),
    concern: String(data.get('concern') || '').trim(),
   };
   const saved = saveProfile(profile);
   if (!saved) toast('浏览器无法持久保存，登记只保留在本局。');
   guardConfirmation();
  });
  button('cancel-profile', resume);
  (form.elements.namedItem('nickname') as HTMLInputElement).focus();
 }
 function agent(npc: Character, id: ChatNpcId) {
  const v = conversation(npc), chat = chats[id];
  let stage: 'reading' | 'waiting' | 'input' | 'error' = 'reading';
  const lastAnswer = () => chat.snapshot.turns.reverse().find(turn => turn.role === 'assistant');
  const mode = (turn: Turn) => dialogueMode(turn.provider, turn.expressionPath);
  function connectAndGreet() {
   stage = 'waiting'; v.wait('连接服务');
   void chat.checkHealth().then(available => {
    if (stage !== 'waiting' || chat.snapshot.pending || chat.snapshot.turns.length) return;
    if (!available) {
     stage = 'error'; v.note('');
     choiceLine(v, '本地后端服务没有连接。请回到启动终端运行 .\\scripts\\start_demo.ps1 -OpenBrowser，再重新检测。', [
      { label: '重新检测', action: connectAndGreet },
      { label: '结束交谈', action: resume },
     ]);
     return;
    }
    v.wait('打个招呼');
    chat.submit('你好，我刚走到你身边。', state.profile || anonymousProfile);
    update();
   });
  }
  function readAnswer(turn: Turn) {
   if (id === 'senior_guide' && turn.sources?.some(source => source.kind === 'student_review')) {
    state.progress.used.add('course');
    refreshGoals();
   }
   if (id === 'official_notice' && turn.sources?.some(source => ['official', 'wiki', 'other'].includes(source.source_type))) {
    state.progress.used.add('official');
    refreshGoals();
   }
   stage = 'reading'; v.say(dialogueReply(turn.text, turn.provider), 'npc', () => { chat.markRead(turn); input(); }, true, '继续聊');
   v.note(mode(turn)); v.answerSources(turn.sources || []);
  }
  function input() {
   stage = 'input'; v.ask({ value: chat.draft, onDraft: value => { chat.draft = value; }, submit: value => {
    stage = 'waiting'; v.wait(value); v.note('等待回应'); chat.submit(value, state.profile || anonymousProfile);
   }, sendLabel: '发送' });
   const last = lastAnswer();
   v.note(last ? `上次回答：${mode(last)}` : '');
   if (last) { v.review(() => readAnswer(last)); v.answerSources(last.sources || [], true); }
  }
  function update() {
   const snapshot = chat.snapshot;
   if (stage !== 'waiting') return;
   if (snapshot.busy) {
    if (snapshot.streamText || snapshot.streamStage) v.stream(snapshot.streamText, snapshot.streamStage, snapshot.pending);
    v.note(snapshot.streamText ? '正在生成回答' : '正在核对资料');
    return;
   }
   if (snapshot.error) {
    stage = 'error'; v.note(''); choiceLine(v, snapshot.error, [{ label: '再试一次', action: () => { stage = 'waiting'; v.wait(snapshot.pending); chat.retry(); } }, { label: '继续输入', action: () => { chat.cancelPending(); input(); } }, { label: '结束交谈', action: resume }]);
    v.question(snapshot.pending || '');
   } else {
    const last = snapshot.turns.at(-1);
    if (last?.role === 'assistant') readAnswer(last);
   }
  }
  unsubscribe = chat.subscribe(update);
  const snapshot = chat.snapshot;
  if (snapshot.pending) { stage = 'waiting'; v.wait(snapshot.pending); update(); }
  else if (snapshot.unread) readAnswer(snapshot.unread);
  else if (id !== 'library_assistant' && lastAnswer()) readAnswer(lastAnswer()!);
  else {
   connectAndGreet();
  }
  update();
 }
 function interact(npc: Character) {
  if (npc.id === 'gate_guard') {
   guardRegistration();
   return;
  }
  agent(npc, npc.id);
 }
 function paper(title: string, contents: string, footer = '', kind = 'page') {
  root.innerHTML = `<section class="paper-screen" role="dialog" aria-modal="true" aria-labelledby="panel-title"><div class="handbook menu-book" data-paper="${kind}"><header class="panel-heading"><h2 id="panel-title">${title}</h2></header><div class="panel-body">${contents}</div><footer class="panel-footer">${footer}</footer></div></section>`;
 }
 function returnPause(id: string) { pause(); el(id).focus(); }
 function pause() {
  phase('pause'); pauseBack = resume;
  paper('随身手册', `<nav class="pause-options" aria-label="暂停菜单"><button id="resume" class="menu-option">继续探索</button><button id="pause-goals" class="menu-option">新生第一天 <span>${completedGoalCount(state.progress)} / ${firstDayGoals.length}</span></button><button id="pause-map" class="menu-option">校园全图 <kbd>M</kbd></button><button id="pause-help" class="menu-option">操作说明</button><button id="pause-profile" class="menu-option">入校登记与身份</button><button id="pause-home" class="menu-option">返回校门</button><button id="pause-title" class="menu-option">返回标题</button></nav><p class="paper-small">Esc · 继续探索</p>`, '', 'pause');
  button('resume', resume); button('pause-goals', goalsPage); button('pause-map', () => overview('pause')); button('pause-help', help); button('pause-profile', profilePage);
  button('pause-home', () => { scene.returnToGate(); resume(); toast('已回到思源门附近。'); }); button('pause-title', confirmTitle); el('resume').focus();
 }
 function goalsPage() {
  phase('pause'); pauseBack = () => returnPause('pause-goals');
  paper('新生第一天', dayGoalsMarkup(state.progress), '<button id="back-goals" class="pixel-button">返回手册</button>');
  button('back-goals', pauseBack); el('back-goals').focus();
 }
 function help() {
  phase('pause'); pauseBack = () => returnPause('pause-help');
  paper('走走，看看，聊聊', `<div class="controls"><p><kbd>WASD</kbd> / <kbd>方向键</kbd> 移动</p><p><kbd>E</kbd> 和身边的人交谈</p><p><kbd>M</kbd> 打开或合上校园全图</p><p><kbd>Esc</kbd> 暂停，或结束当前交谈</p><p><kbd>Enter</kbd> 展开台词、翻页或确认发言</p></div><p class="paper-small">进入校园后，先在思源门和陈师傅完成称呼、身份和学院登记。之后按 Esc 打开手册，可以随时修改。</p><p class="paper-small">陈师傅的入校登记使用本地表单，不调用大模型；访客可通过页面中的保卫处官网链接核对登记要求。其余六位人物有自己的性格、关系、目标、日程和短期记忆，并会沿校园道路活动。</p><p class="paper-small">课程与水源讨论由小田查询，正式校园通知由小布核对。资料来源可以查看出处、适用范围与限制；账号、身份和登记信息不会被当作校园事实依据。</p>` , '<button id="back-pause" class="pixel-button">返回手册</button>');
  button('back-pause', pauseBack); el('back-pause').focus();
 }
 function profilePage(message = '') {
  phase('pause'); pauseBack = () => returnPause('pause-profile');
  paper('入校登记与身份', `<div id="profile-details">${profileDetailsMarkup(state.profile)}</div><p class="paper-small">${escapeHtml(message || '称呼、身份和学院保存在本机。交谈时会随发言交给后端及配置的模型服务。')}</p>`, `<button id="edit-profile" class="pixel-button">${state.profile ? '修改入校登记' : '去陈师傅处登记'}</button>${state.profile ? '<button id="clear-profile" class="pixel-button red-button">清除本机登记</button>' : ''}<button id="back-pause" class="pixel-button">返回手册</button>`);
  button('edit-profile', () => guardRegistration()); button('back-pause', pauseBack); el('back-pause').focus();
  if (state.profile) button('clear-profile', confirmClearProfile);
 }
 function confirmClearProfile() {
  phase('pause'); pauseBack = profilePage;
  paper('清除本机登记？', '<p class="book-copy">这只会删除保存在当前浏览器里的称呼、身份、学院、兴趣和困惑，不会删除游戏进度或后端配置。</p>', '<button id="cancel-clear" class="pixel-button">保留登记</button><button id="clear-profile-confirm" class="pixel-button red-button">确认清除</button>');
  button('cancel-clear', () => profilePage()); button('clear-profile-confirm', () => {
   const cleared = clearProfile();
   profilePage(cleared ? '本机登记已清除。' : '本局已改为匿名，但浏览器拒绝删除已保存登记。');
  }); el('cancel-clear').focus();
 }
 function confirmTitle() {
  phase('pause'); pauseBack = () => returnPause('pause-title');
  paper('要结束这段漫游吗？', '<p class="book-copy">返回标题后，本局位置、身份和短期交谈会重新开始。已保存在本机的新生资料会保留。</p>', '<button id="stay" class="pixel-button">继续留在校园</button><button id="confirm-title" class="pixel-button red-button">返回标题</button>');
  button('stay', pauseBack); button('confirm-title', title); el('stay').focus();
 }
 function overview(from: 'exploring' | 'pause' = overviewReturn) {
  overviewReturn = from; phase('overview');
  root.innerHTML = overviewMarkup(places, WORLD, MAP_PREVIEW, { x: scene.player?.x ?? SPAWN.x, y: scene.player?.y ?? SPAWN.y });
  root.querySelectorAll<HTMLElement | SVGElement>('[data-place]').forEach(marker => {
   const select = () => {
    const place = places.find(p => p.id === marker.dataset.place); if (!place) return;
    root.querySelectorAll<HTMLElement | SVGElement>('[data-place]').forEach(item => {
     const selected = item.dataset.place === place.id;
     item.classList.toggle('selected', selected); item.setAttribute('aria-pressed', String(selected));
    });
    el('map-selection').textContent = `已选：${place.name}`;
   };
   marker.addEventListener('click', select);
   if (marker instanceof SVGElement) marker.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); if (!event.repeat) select(); } });
  });
  button('close-map', closeMap); el('close-map').focus();
 }
 function closeMap() { if (overviewReturn === 'pause') { pause(); el('pause-map').focus(); } else resume(); }
 el('entry-content').addEventListener('keydown', event => {
  // Holding the activation key must not skip the newly focused introduction.
  if (event.repeat && (event.key === 'Enter' || event.key === ' ')) event.preventDefault();
 });
 root.addEventListener('keydown', event => {
  if ((state.phase === 'overview' || state.phase === 'pause') && event.key === 'Tab') {
   const items = Array.from(root.querySelectorAll<HTMLElement>('button,[tabindex="0"]'));
   const first = items[0], last = items.at(-1);
   if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
   else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
  }
  if (state.phase !== 'pause' || !['ArrowUp', 'ArrowDown'].includes(event.key)) return;
  const items = Array.from(root.querySelectorAll<HTMLButtonElement>('.pause-options button'));
  const index = items.indexOf(document.activeElement as HTMLButtonElement);
  if (index >= 0) { event.preventDefault(); items[(index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus(); }
 });
 window.addEventListener('keydown', event => {
  if (fullscreen.consumeEscape(event)) { event.stopImmediatePropagation(); return; }
  if (event.isComposing || event.keyCode === 229 || event.repeat) return;
  if (event.key === 'Escape') {
   event.preventDefault(); event.stopImmediatePropagation();
   if (state.phase === 'dialogue') { if (!view?.closeSources()) resume(); }
   else if (state.phase === 'overview') closeMap();
   else if (state.phase === 'pause') pauseBack();
   else if (state.phase === 'exploring') {
    if (state.profile) pause();
    else guardRegistration('先在思源门确认称呼、身份和学院，之后也会记住你的选择。');
   }
  } else if (event.key.toLowerCase() === 'm' && !(event.target as HTMLElement)?.matches('input,textarea')) {
   if (state.phase === 'overview') { event.preventDefault(); event.stopImmediatePropagation(); closeMap(); }
   else if (state.phase === 'exploring' || state.phase === 'pause') { event.preventDefault(); event.stopImmediatePropagation(); overview(state.phase); }
  }
 }, true);
 scene.onInteract = interact;
 scene.onLocation = id => {
  const place = places.find(p => p.id === id);
  if (place && state.phase === 'exploring') {
   if (id === 'canteen_1' || id === 'bao_library') {
    state.progress.visited.add(id);
    refreshGoals();
   }
   el('location-toast').textContent = place.name; el('location-toast').classList.add('show');
   clearTimeout(locationTimer); locationTimer = window.setTimeout(() => el('location-toast').classList.remove('show'), 2000);
  }
 };
 title();
 startup.subscribe(updateStartup);
}
