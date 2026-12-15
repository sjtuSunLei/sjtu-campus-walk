import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import ts from 'typescript';
const compile = text => ts.transpileModule(text, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const url = text => `data:text/javascript;base64,${Buffer.from(text).toString('base64')}`;
const read = name => readFile(new URL(`../src/${name}`, import.meta.url), 'utf8');
const presentation = url(compile(await read('chatPresentation.ts')));
const goals = url(compile(await read('data/dayGoals.ts')));
const stateStub = url('export const identityLabels={student:"学生",visitor:"参观访客",staff:"教职工"};');
const panels = url(compile(await read('panelViews.ts'))
 .replace("'./chatPresentation'", `'${presentation}'`)
 .replace("'./data/dayGoals'", `'${goals}'`)
 .replace("'./state'", `'${stateStub}'`));
const { dayGoalsMarkup, guardRegistrationMarkup, profileDetailsMarkup, profileEditorMarkup, sourceArticleMarkup } = await import(panels);
const { completedGoalCount, createRunProgress } = await import(goals);
const source = { entry_id:'synthetic',source_id:'source',title:'合成资料',publisher:'测试机构',source_type:'official',kind:'official_rule',url:'https://example.org/test',verified_at:'2026-10-24T00:00:00Z',limitations:'仅合成资料，不能用于校园回答。',attribution:'原作者署名',scope:{campuses:['minhang'],populations:['undergraduate_new'],academic_years:['2026'],colleges:['测试学院']},validity:{from:'2026-01-01',until:'2026-12-31',certainty:'bounded'} };
const text = markup => markup.replace(/<[^>]*>/g,'');

test('profile shows every original field, optional blanks and natural empty-state text without mutations',()=>{
 const profile=Object.freeze({nickname:'小林',identity:'student',college:'自由输入专业',major:'自由输入专业',interests:'',concern:'想探索校园\n也想读书'});
 const html=profileDetailsMarkup(profile);
 for(const value of ['称呼','小林','入校身份','学生','学院或单位','自由输入专业','兴趣','暂未填写','当前困惑','想探索校园\n也想读书'])assert.ok(text(html).includes(value));
 assert.equal((html.match(/<dt>/g)||[]).length,5);
 assert.match(text(profileDetailsMarkup(null)),/新同学/);
 assert.doesNotMatch(text(profileDetailsMarkup(null)),/null|undefined|nickname|major/);
});
test('source presentation preserves type, scope, year, college, validity, restrictions, verification and attribution',()=>{
 const before=JSON.stringify(source),html=sourceArticleMarkup(source),prose=text(html);
 for(const value of ['合成资料','测试机构','官方资料','规定资料','闵行校区','本科新生','2026','测试学院','2026-01-01','2026-12-31','北京时间',source.limitations,source.attribution])assert.ok(prose.includes(value),value);
 assert.match(html,/target="_blank" rel="noopener noreferrer"/);assert.ok(html.includes(`href="${source.url}"`));assert.equal(JSON.stringify(source),before);
});
test('unknown validity and missing date bounds stay visible; Wiki and advice remain distinct from rules',()=>{
 const html=sourceArticleMarkup({...source,source_type:'wiki',kind:'life_advice',validity:{from:null,until:null,certainty:'unknown'}});
 for(const value of ['有效期未知','起始日期未注明','结束日期未注明','Wiki 社区资料','一般建议'])assert.ok(text(html).includes(value));
 assert.doesNotMatch(text(html),/官方资料|规定资料/);
 assert.ok(text(sourceArticleMarkup({...source,kind:'official_web'})).includes('官网实时资料'));
});
test('profile and source data are escaped, including titles, long links and limitations',()=>{
 const hostile='<img src=x onerror="bad">&\'';
 const profile=profileDetailsMarkup({nickname:hostile,identity:'student',college:hostile,major:hostile,interests:hostile,concern:hostile});
 const html=sourceArticleMarkup({...source,title:hostile,publisher:hostile,limitations:hostile,attribution:hostile,url:'https://example.org/?q=" onfocus="bad&x=<x>',scope:{...source.scope,colleges:[hostile]}});
 for(const markup of [profile,html]){assert.doesNotMatch(markup,/<img|\sonfocus="|\sonerror="/);assert.match(markup,/&lt;img/);}
 assert.doesNotMatch(sourceArticleMarkup({...source,url:'javascript:alert(1)'}),/<a\b/);
});
test('first-day goals track real visits, conversations and tool use',()=>{
 const progress=createRunProgress();
 assert.equal(completedGoalCount(progress),0);
 progress.met.add('gate_guard'); progress.visited.add('canteen_1'); progress.used.add('course');
 progress.visited.add('bao_library'); progress.used.add('official'); progress.met.add('repair_worker');
 assert.equal(completedGoalCount(progress),6);
 const html=dayGoalsMarkup(progress);
 assert.equal((html.match(/class="complete"/g)||[]).length,6);
 assert.match(text(html),/已完成 6 \/ 6/);
});
test('standalone profile editor preserves every field and escapes stored values',()=>{
 const hostile='<img src=x onerror="bad">&';
 const html=profileEditorMarkup({nickname:hostile,identity:'student',college:'软件工程',major:'软件工程',interests:'',concern:'想了解\n校园'});
 assert.match(html,/<form id="profile-form"/);
 for(const name of ['nickname','identity','college','interests','concern'])assert.match(html,new RegExp(`name="${name}"`));
 assert.match(html,/maxlength="24"/);assert.match(html,/maxlength="240"/);
 assert.doesNotMatch(html,/<img|\sonerror="/);assert.match(html,/&lt;img/);
 assert.match(html,/想了解\n校园/);
});
test('guard registration asks for identity and college without calling the model',()=>{
 const html=guardRegistrationMarkup({
  nickname:'小林',identity:'student',college:'数学科学学院',major:'数学科学学院',
  interests:'',concern:'',
 });
 for(const value of ['思源门','入校身份','学生','参观访客','教职工','所在学院','数学科学学院'])assert.ok(text(html).includes(value));
 assert.match(html,/name="identity"/);assert.match(html,/name="college"/);
 assert.match(html,/https:\/\/bwc\.sjtu\.edu\.cn\//);
 assert.match(html,/校外车辆不能从思源门/);
});
test('multiple supplied sources retain their order and all differing limitations; no presentation deduplication',()=>{
 const variants=[source,{...source,title:'第二份资料',limitations:'另一条限制'}, {...source,scope:{...source.scope,academic_years:['2025']}}];
 const html=variants.map(sourceArticleMarkup).join('');assert.equal((html.match(/<article>/g)||[]).length,3);
 assert.ok(html.indexOf(source.title)<html.indexOf('第二份资料'));assert.match(text(html),/另一条限制/);assert.match(text(html),/2025/);
});

const pages=url(compile(await read('dialoguePages.ts')));
const dialogueCode=compile(await read('dialogue.ts'))
 .replace(/import \{ portrait \} from ['"]\.\/data\/sprites['"];?/, 'const portrait = () => "";')
 .replace(/import \{ state \} from ['"]\.\/state['"];?/, 'const state = {profile:null};')
 .replace(/import ['"]\.\/chat\.css['"];?/, '')
 .replace("'./panelViews'", `'${panels}'`).replace("'./dialoguePages'", `'${pages}'`);
const {DialogueView}=await import(url(dialogueCode));

test('profile editing is a standalone panel with a local-data clear action',async()=>{
 const ui=await read('ui.ts');
 assert.doesNotMatch(ui,/conversation\(characters\[0\]\)/);
 assert.doesNotMatch(ui,/profileSteps|profileMode|profileKeyIsComposing/);
 assert.match(ui,/guardRegistrationMarkup\(state\.profile/);
 assert.match(ui,/npc\.id === 'gate_guard'[\s\S]*guardRegistration\(\)/);
 assert.match(ui,/state\.profile\) pause\(\)[\s\S]*guardRegistration/);
 assert.match(ui,/clearProfile\(\)/);
 assert.match(ui,/确认清除/);
 assert.match(ui,/addEventListener\('click', \(\) => fn\(\)\)/);
 assert.match(ui,/pause-goals/);assert.match(ui,/day-goals/);
 assert.match(ui,/connectAndGreet/);assert.match(ui,/本地后端服务没有连接/);
 assert.doesNotMatch(ui,/gate_guard: new NpcChat/);
});

test('saved profile can be removed from local storage',async()=>{
 const values=new Map();
 globalThis.localStorage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value),removeItem:key=>values.delete(key)};
 const clock='const createClock=()=>({day:1});const clockReading=()=>({day:1,label:"08:00"});';
 const code=compile(await read('state.ts'))
  .replace(/import \{[\s\S]*?\} from ['"]\.\/game\/gameClock['"];?/,clock)
  .replace("'./data/dayGoals'",`'${goals}'`);
 const {state,saveProfile,clearProfile}=await import(url(code));
 assert.equal(saveProfile({nickname:'测试',identity:'student',college:'工科',major:'工科',interests:'',concern:''}),true);
 assert.equal(values.size,1);
 assert.equal(clearProfile(),true);
 assert.equal(state.profile,null);
 assert.equal(values.size,0);
});

test('the first NPC greeting is generated through the chat request instead of a fixed intro', async()=>{
 const chat = await read('chat.ts');
 const ui = await read('ui.ts');
 assert.doesNotMatch(chat, /\bintro\s*:/);
 assert.match(ui, /chat\.submit\('你好，我刚走到你身边。'/);
});
