import type { Profile } from './state';

export type Provider = 'openai_compatible';
export type ChatNpcId = 'senior_guide' | 'roommate' | 'library_assistant' | 'official_notice' | 'canteen_staff' | 'repair_worker';
export type WorldContext = { place: string; activity: string; game_day: number; game_minute: number };
export type AnswerStatus = 'supported' | 'partial' | 'ungrounded';
export type AnswerSource = { entry_id: string; source_id: string; title: string; publisher: string; source_type: string; url: string; verified_at: string; limitations: string; kind: string; scope: { campuses: string[]; populations: string[]; academic_years: string[]; colleges: string[] }; validity: { from: string | null; until: string | null; certainty: string }; attribution?: string | null };
type EvidenceClaim = { text: string; evidence_ids: string[] };
type Reply = { session_id: string; npc_id: ChatNpcId; reply: string; provider: Provider; grounded: boolean; answer_status?: AnswerStatus; sources?: AnswerSource[]; evidence_claims?: EvidenceClaim[]; expression_path?: 'agent_tools' | null; answer_type?: 'agent_answer' | null };
export type Turn = { role: 'user' | 'assistant'; text: string; sources?: AnswerSource[]; status?: AnswerStatus; expressionPath?: string | null; provider?: Provider };
type PendingMessage = { id: string; text: string; profile: Profile; context?: WorldContext };
function publicError(value: string) {
 return /证据|校验|结论|数字和单位|JSON|schema|claims|supported|partial|ungrounded/i.test(value)
  ? '请把问题说得更具体一些，我再查一次。'
  : value;
}
function validSource(source: AnswerSource): boolean {
 if (!source || typeof source !== 'object') return false;
 if (!['entry_id', 'source_id', 'title', 'publisher', 'source_type', 'url', 'verified_at', 'limitations', 'kind'].every(key => typeof source[key as keyof AnswerSource] === 'string')) return false;
 if (!['entry_id', 'source_id', 'title', 'publisher'].every(k => (source[k as keyof AnswerSource] as string).trim())) return false;
 try { const url = new URL(source.url); if (url.protocol !== 'https:' || !url.hostname || url.username || url.password) return false; } catch { return false; }
 if (source.source_type === 'student_community' || source.kind === 'student_review' || source.kind === 'forum_post') {
  if (source.source_type !== 'student_community' || !source.limitations.trim()) return false;
  if (source.kind === 'student_review') {
   const match = /^https:\/\/course\.sjtu\.plus\/(course|review)\/([1-9][0-9]*)$/.exec(source.url);
   if (!match || source.source_id !== `jcourse-${match[1]}-${match[2]}` || source.entry_id !== source.source_id || source.publisher !== '选课社区（学生社区）') return false;
  } else if (source.kind === 'forum_post') {
   const match = /^https:\/\/shuiyuan\.sjtu\.edu\.cn\/t\/([1-9][0-9]*)$/.exec(source.url);
   if (!match || source.source_id !== `water-topic-${match[1]}` || source.entry_id !== source.source_id || source.publisher !== '水源社区（学生社区）') return false;
  } else return false;
 } else if (!['official','wiki','other'].includes(source.source_type) || !['official_rule','official_web','general_intro','life_advice'].includes(source.kind)) return false;
 const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) && Number.isFinite(Date.parse(v)) && new Date(v).toISOString().slice(0,10) === v;
 if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(source.verified_at) || !date(source.verified_at.slice(0,10)) || !Number.isFinite(Date.parse(source.verified_at))) return false;
 if (!source.scope || !source.validity || typeof source.scope !== 'object' || typeof source.validity !== 'object') return false;
 if (!['campuses', 'populations', 'academic_years', 'colleges'].every(key => {
  const values = source.scope[key as keyof AnswerSource['scope']];
  return Array.isArray(values) && (key === 'academic_years' || values.length > 0) && values.every(v => typeof v === 'string' && v.trim().length > 0);
 })) return false;
 const {from,until,certainty} = source.validity;
 return ['unknown','bounded'].includes(certainty) && (from === null || date(from)) && (until === null || date(until)) && (!from || !until || from <= until) && (certainty !== 'bounded' || !!from || !!until) && (source.attribution == null || typeof source.attribution === 'string');
}
function validClaims(claims: EvidenceClaim[] | undefined): boolean {
 return claims === undefined || (Array.isArray(claims) && claims.length <= 16 && claims.every(claim => claim && typeof claim.text === 'string' && claim.text.trim().length > 0 && Array.isArray(claim.evidence_ids) && claim.evidence_ids.length > 0 && claim.evidence_ids.length <= 12 && claim.evidence_ids.every(id => typeof id === 'string' && id.trim().length > 0)));
}
// Transport and short-term state only. The RPG dialogue view never renders a history list.
export class NpcChat {
 constructor(private readonly npcId: ChatNpcId, private session: string, private context?: () => WorldContext) {}
 private turns: Turn[] = [];
 private unread?: Turn;
 private pending?: PendingMessage;
 private busy = false;
 private error = '';
 private streamText = '';
 private streamStage = '';
 private streamError = '';
 private backendAvailable?: boolean;
 private provider?: Provider;
 private controller?: AbortController;
 private listeners = new Set<() => void>();
 draft = '';
 get snapshot() { return { turns: [...this.turns], unread: this.unread, pending: this.pending?.text, busy: this.busy, error: this.error, provider: this.provider, streamText: this.streamText, streamStage: this.streamStage, backendAvailable: this.backendAvailable }; }
 markRead(turn: Turn) { if (this.unread === turn) this.unread = undefined; }
 subscribe(listener: () => void) { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; }
 private emit() { this.listeners.forEach(listener => listener()); }
 reset(session: string) {
  this.controller?.abort(); this.session = session;
  this.turns = []; this.unread = undefined; this.pending = undefined; this.busy = false; this.error = ''; this.draft = ''; this.provider = undefined; this.streamText = ''; this.streamStage = ''; this.streamError = ''; this.backendAvailable = undefined;
  this.emit();
 }
 async checkHealth() {
  const session = this.session;
  try {
   const response = await fetch('/api/health', { signal: AbortSignal.timeout(5000) });
   if (!response.ok) { this.backendAvailable = false; this.emit(); return false; }
   const data = await response.json();
   // A late health response must not relabel an already received reply.
   if (session === this.session && data.provider === 'openai_compatible') {
    this.backendAvailable = true;
    if (this.turns.length === 0) this.provider = data.provider;
    this.emit();
    return true;
   }
  } catch { /* A failed health check must not prevent a later conversation attempt. */ }
  if (session === this.session) { this.backendAvailable = false; this.emit(); }
  return false;
 }
 submit(text: string, profile: Profile) {
  if (this.busy || this.pending || !text.trim()) return;
  this.pending = { id: crypto.randomUUID(), text: text.trim(), profile: { ...profile }, context: this.context?.() };
  this.draft = ''; void this.send();
 }
 retry() { void this.send(); }
 cancelPending() {
  if (this.busy) return;
  this.draft = this.pending?.text || this.draft; this.pending = undefined; this.error = ''; this.emit();
 }
 private async send() {
  if (this.busy || !this.pending) return;
  const pending = this.pending; const session = this.session;
  const controller = new AbortController(); this.controller = controller;
  const timeout = window.setTimeout(() => controller.abort(), 35000);
  this.busy = true; this.error = ''; this.streamText = ''; this.streamStage = ''; this.streamError = ''; this.emit();
  try {
   const response = await fetch('/api/chat/stream', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal,
    body: JSON.stringify({ session_id: session, npc_id: this.npcId, message: pending.text, profile: pending.profile,
     request_id: pending.id, ...(pending.context ? { world_context: pending.context } : {}) }),
   });
   if (!response.ok) throw new Error('request failed');
   let data: Reply | undefined;
   const contentType = response.headers?.get?.('content-type') || '';
   if (response.body && contentType.includes('text/event-stream')) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
     const chunk = await reader.read();
     buffer += decoder.decode(chunk.value || new Uint8Array(), { stream: !chunk.done });
     let boundary = buffer.indexOf('\n\n');
     while (boundary >= 0) {
      const block = buffer.slice(0, boundary).replace(/\r/g, '');
      buffer = buffer.slice(boundary + 2);
      let event = 'message';
      let payload = '';
      for (const line of block.split('\n')) {
       if (line.startsWith('event:')) event = line.slice(6).trim();
       if (line.startsWith('data:')) payload += line.slice(5).trim();
      }
      if (payload) {
       const parsed = JSON.parse(payload);
       if (session === this.session) {
        if (event === 'stage') { this.streamStage = String(parsed.message || ''); this.emit(); }
        else if (event === 'delta') { this.streamStage = ''; this.streamText += String(parsed.text || ''); this.emit(); }
        else if (event === 'done') data = parsed as Reply;
        else if (event === 'error') this.streamError = String(parsed.message || '');
       }
      }
      boundary = buffer.indexOf('\n\n');
     }
     if (chunk.done) break;
    }
    if (!data) throw new Error('stream ended');
   } else {
    data = await response.json();
   }
   if (!data) throw new Error('missing response');
   if (!data || data.session_id !== session || data.npc_id !== this.npcId || typeof data.reply !== 'string' || !data.reply.trim() || typeof data.grounded !== 'boolean' || data.provider !== 'openai_compatible') throw new Error('invalid response');
   if (!validClaims(data.evidence_claims)) throw new Error('invalid evidence claims');
   if (data.answer_type === 'agent_answer') {
    if (data.expression_path !== 'agent_tools' || !['supported','partial'].includes(data.answer_status || '') || data.grounded !== (data.answer_status === 'supported') || !Array.isArray(data.sources) || data.sources.length < 1 || data.sources.length > 64 || !data.sources.every(validSource) || !Array.isArray(data.evidence_claims) || data.evidence_claims.length < 1) throw new Error('invalid agent response');
   } else {
    if (data.answer_type !== undefined && data.answer_type !== null) throw new Error('invalid answer type');
    if (data.expression_path != null || data.grounded || data.answer_status !== 'ungrounded' ||
        (data.sources !== undefined && (!Array.isArray(data.sources) || data.sources.length)) ||
        (data.evidence_claims !== undefined && data.evidence_claims.length)) throw new Error('invalid general response');
   }
   if (session !== this.session) return;
   this.provider = data.provider;
   this.backendAvailable = true;
   this.streamText = '';
   this.streamStage = '';
   const answer: Turn = { role: 'assistant', text: data.reply, sources: data.sources || [], status: data.answer_status, expressionPath: data.expression_path, provider: data.provider };
   this.turns.push({ role: 'user', text: pending.text }, answer); this.unread = answer;
   this.turns = this.turns.slice(-20); this.pending = undefined;
  } catch {
   if (session !== this.session) return;
   this.error = controller.signal.aborted
    ? '等得有些久了。可以再试一次，或先结束交谈。'
    : publicError(this.streamError) || (this.backendAvailable === false
      ? '本地后端没有连接。请回到启动终端，运行 .\\scripts\\start_demo.ps1 -OpenBrowser，再重新检测。'
      : '回答连接中断，请再试一次。也可以先结束交谈。');
   this.streamStage = '';
  } finally {
   window.clearTimeout(timeout);
   if (session === this.session) { this.busy = false; this.emit(); }
  }
 }
}
