// Frontend chat transport tests without a browser or external service.
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import ts from 'typescript';

const source = await readFile(new URL('../src/chat.ts', import.meta.url), 'utf8');
const code = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 },
}).outputText;
const { NpcChat } = await import(
  `data:text/javascript;base64,${Buffer.from(code).toString('base64')}`
);

globalThis.window = globalThis;
const profile = { nickname: '匿名', major: '未填写', interests: '', concern: '' };
const citation = {
  entry_id: 'test', source_id: 'source', title: '合成测试', publisher: '测试机构',
  source_type: 'official', url: 'https://example.org/source',
  verified_at: '2026-10-08T00:00:00Z', limitations: '只供测试', kind: 'official_rule',
  scope: {
    campuses: ['minhang'], populations: ['undergraduate'],
    academic_years: [], colleges: ['all'],
  },
  validity: { from: null, until: null, certainty: 'unknown' },
};
const community = {
  ...citation,
  entry_id: 'jcourse-review-901', source_id: 'jcourse-review-901',
  publisher: '选课社区（学生社区）', source_type: 'student_community',
  kind: 'student_review', url: 'https://course.sjtu.plus/review/901',
};

function sourcedReply(body, extra = {}) {
  return {
    session_id: body.session_id,
    npc_id: body.npc_id,
    reply: '学生提到作业需要投入时间。',
    provider: 'openai_compatible',
    grounded: false,
    answer_status: 'partial',
    answer_type: 'agent_answer',
    expression_path: 'agent_tools',
    sources: [community],
    evidence_claims: [{ text: '学生提到作业需要投入时间。', evidence_ids: ['review-901'] }],
    ...extra,
  };
}

function generalReply(body, extra = {}) {
  return {
    session_id: body.session_id,
    npc_id: body.npc_id,
    reply: '我在门口值班。',
    provider: 'openai_compatible',
    grounded: false,
    answer_status: 'ungrounded',
    answer_type: null,
    expression_path: null,
    sources: [],
    evidence_claims: [],
    ...extra,
  };
}

const response = data => ({ ok: true, json: async () => data });
const settle = async () => {
  for (let index = 0; index < 12; index++) await Promise.resolve();
};

test('streaming response updates provisional text before validated completion', async () => {
  const encoder = new TextEncoder();
  const frames = [
    'event: stage\ndata: {"message":"正在想一想"}\n\n',
    'event: delta\ndata: {"text":"你"}\n\n',
    'event: delta\ndata: {"text":"好"}\n\n',
  ];
  let step = 0;
  let sawStream = false;
  globalThis.fetch = async (_, options) => {
    const body = JSON.parse(options.body);
    frames.push(`event: done\ndata: ${JSON.stringify(generalReply(body, { reply: '你好' }))}\n\n`);
    return {
      ok: true,
      headers: { get: () => 'text/event-stream' },
      body: {
        getReader: () => ({
          read: async () => step < frames.length
            ? { done: false, value: encoder.encode(frames[step++]) }
            : { done: true, value: new Uint8Array() },
        }),
      },
    };
  };
  const chat = new NpcChat('library_assistant', 'stream');
  chat.subscribe(() => { if (chat.snapshot.streamText === '你好') sawStream = true; });
  chat.submit('你好', profile);
  await settle();
  assert.equal(sawStream, true);
  assert.equal(chat.snapshot.error, '');
  assert.equal(chat.snapshot.turns.at(-1).text, '你好');
});

test('agent evidence is accepted while a plain social turn clears old sources', async () => {
  let social = false;
  globalThis.fetch = async (_, options) => {
    const body = JSON.parse(options.body);
    return response(social ? generalReply(body, { reply: '我喜欢你这句太突然了，让我缓缓。' }) : sourcedReply(body));
  };
  const chat = new NpcChat('senior_guide', 'mixed');
  chat.submit('高数作业多吗', profile);
  await settle();
  assert.equal(chat.snapshot.turns.at(-1).status, 'partial');
  assert.equal(chat.snapshot.turns.at(-1).sources[0].source_id, community.source_id);

  social = true;
  chat.submit('其实我喜欢你', profile);
  await settle();
  assert.equal(chat.snapshot.turns.at(-1).status, 'ungrounded');
  assert.deepEqual(chat.snapshot.turns.at(-1).sources, []);
  assert.match(chat.snapshot.turns.at(-1).text, /突然/);
});

test('official live-web sources are accepted by the response protocol', async () => {
  const officialWeb = {
    ...citation,
    kind: 'official_web',
    title: '官网实时资料',
  };
  globalThis.fetch = async (_, options) => response(sourcedReply(
    JSON.parse(options.body),
    {
      grounded: true,
      answer_status: 'supported',
      sources: [officialWeb],
      evidence_claims: [{
        text: '官网页面写明了办理方式。',
        evidence_ids: [officialWeb.source_id],
      }],
    },
  ));
  const chat = new NpcChat('official_notice', 'official-web');
  chat.submit('这个规定怎么说', profile);
  await settle();
  assert.equal(chat.snapshot.turns.at(-1).status, 'supported');
  assert.equal(chat.snapshot.turns.at(-1).sources[0].kind, 'official_web');
});

test('grounded data without evidence claims is rejected', async () => {
  const malformed = [
    { evidence_claims: [] },
    { sources: [] },
    { grounded: true },
    { expression_path: 'controlled_template' },
  ];
  for (const extra of malformed) {
    globalThis.fetch = async (_, options) => response(
      sourcedReply(JSON.parse(options.body), extra)
    );
    const chat = new NpcChat('senior_guide', 'bad-source');
    chat.submit('查课程', profile);
    await settle();
    assert.equal(chat.snapshot.turns.length, 0);
    assert.ok(chat.snapshot.error);
    assert.equal(chat.snapshot.busy, false);
  }
});

test('general replies must not smuggle grounded sources or agent provenance', async () => {
  for (const extra of [
    { grounded: true },
    { sources: [citation] },
    { evidence_claims: [{ text: '伪造结论', evidence_ids: ['source'] }] },
    { expression_path: 'agent_tools' },
    { answer_type: 'agent_answer' },
  ]) {
    globalThis.fetch = async (_, options) => response(
      generalReply(JSON.parse(options.body), extra)
    );
    const chat = new NpcChat('roommate', 'bad-general');
    chat.submit('今天有点累', profile);
    await settle();
    assert.equal(chat.snapshot.turns.length, 0);
    assert.ok(chat.snapshot.error);
  }
});

test('failure keeps retry identity and double submission sends once', async () => {
  const requests = [];
  let fail = true;
  globalThis.fetch = async (_, options) => {
    const body = JSON.parse(options.body);
    requests.push(body);
    return fail ? { ok: false } : response(generalReply(body));
  };
  const chat = new NpcChat('roommate', 'retry');
  chat.submit('第一问', profile);
  chat.submit('第二问', profile);
  await settle();
  assert.equal(requests.length, 1);
  assert.ok(chat.snapshot.error);
  assert.equal(chat.snapshot.turns.length, 0);

  fail = false;
  chat.retry();
  await settle();
  assert.equal(requests[0].request_id, requests[1].request_id);
  assert.equal(chat.snapshot.turns.at(-1).text, '我在门口值班。');
});

test('reset while awaiting discards a late answer from the old game', async () => {
  let deliver;
  globalThis.fetch = (_, options) => new Promise(resolve => {
    const body = JSON.parse(options.body);
    deliver = () => resolve(response(sourcedReply(body)));
  });
  const chat = new NpcChat('senior_guide', 'old');
  chat.submit('高数作业多吗', profile);
  chat.reset('new');
  deliver();
  await settle();
  assert.equal(chat.snapshot.turns.length, 0);
  assert.equal(chat.snapshot.busy, false);
  assert.equal(chat.snapshot.error, '');
});

test('late answers remain isolated by NPC and player session', async () => {
  const deliveries = [];
  globalThis.fetch = (_, options) => new Promise(resolve => {
    const body = JSON.parse(options.body);
    deliveries.push(() => resolve(response(generalReply(body, {
      reply: `${body.session_id}/${body.npc_id}`,
    }))));
  });
  const library = new NpcChat('library_assistant', 'one');
  const roommate = new NpcChat('roommate', 'one');
  const anotherPlayer = new NpcChat('library_assistant', 'two');
  library.submit('图书馆怎么走', profile);
  roommate.submit('宿舍怎么相处', profile);
  anotherPlayer.submit('图书馆怎么走', profile);
  deliveries[1]();
  await settle();
  assert.equal(library.snapshot.unread, undefined);
  assert.equal(anotherPlayer.snapshot.unread, undefined);
  assert.equal(roommate.snapshot.unread.text, 'one/roommate');
  deliveries[2]();
  deliveries[0]();
  await settle();
  assert.equal(library.snapshot.unread.text, 'one/library_assistant');
  assert.equal(anotherPlayer.snapshot.unread.text, 'two/library_assistant');
});

test('world position and activity are sent with the question', async () => {
  let body;
  globalThis.fetch = async (_, options) => {
    body = JSON.parse(options.body);
    return response(generalReply(body, { reply: '我在公告栏旁整理通知。' }));
  };
  const context = {
    place: '东区教学楼公告栏', activity: '在公告栏旁回答办事流程问题',
    game_day: 1, game_minute: 600,
  };
  const chat = new NpcChat('official_notice', 'notice', () => context);
  chat.submit('你在做什么？', profile);
  await settle();
  assert.deepEqual(body.world_context, context);
  assert.equal(chat.snapshot.error, '');
});

test('presentation distinguishes tool-backed answers from casual conversation', async () => {
  const presentation = await readFile(
    new URL('../src/chatPresentation.ts', import.meta.url), 'utf8'
  );
  const compiled = ts.transpileModule(presentation, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 },
  }).outputText;
  const { dialogueReply, dialogueMode } = await import(
    `data:text/javascript;base64,${Buffer.from(compiled).toString('base64')}`
  );
  assert.equal(dialogueMode('openai_compatible', 'agent_tools'), '校园工具检索 · 模型综合');
  assert.match(dialogueMode('openai_compatible'), /一般交谈/);
  assert.equal(dialogueReply('合成台词', 'openai_compatible'), '合成台词');
});

test('new game clears unread answers and ignores a pending old completion', async () => {
  const deliveries = [];
  globalThis.fetch = (_, options) => new Promise(resolve => {
    const body = JSON.parse(options.body);
    deliveries.push(() => resolve(response(generalReply(body, { reply: body.session_id }))));
  });
  const chat = new NpcChat('roommate', 'old');
  chat.submit('旧回答', profile);
  deliveries.shift()();
  await settle();
  assert.equal(chat.snapshot.unread.text, 'old');
  chat.submit('旧会话尚未完成', profile);
  chat.reset('new');
  assert.equal(chat.snapshot.unread, undefined);
  deliveries.shift()();
  await settle();
  assert.equal(chat.snapshot.turns.length, 0);
});

test('health check exposes whether the local backend is available', async () => {
  globalThis.fetch = async () => ({ ok: false });
  const down = new NpcChat('roommate', 'health-down');
  assert.equal(await down.checkHealth(), false);
  assert.equal(down.snapshot.backendAvailable, false);

  globalThis.fetch = async () => response({
    status: 'ok', provider: 'openai_compatible', grounded: false,
  });
  const up = new NpcChat('roommate', 'health-up');
  assert.equal(await up.checkHealth(), true);
  assert.equal(up.snapshot.backendAvailable, true);
  assert.equal(up.snapshot.provider, 'openai_compatible');
});
