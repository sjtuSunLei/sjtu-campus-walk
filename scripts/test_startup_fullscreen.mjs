import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import ts from 'typescript';
const load = async file => import('data:text/javascript;base64,' + Buffer.from(ts.transpileModule(await readFile(new URL(file, import.meta.url), 'utf8'), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText).toString('base64'));
const { StartupGate, waitForFont } = await load('../src/startup.ts');
const { setupFullscreen } = await load('../src/fullscreen.ts');
const defer = () => { let resolve, reject; const promise = new Promise((a,b) => {resolve=a;reject=b;}); return {promise,resolve,reject}; };
const tick = () => new Promise(r => setImmediate(r));

test('startup stays preparing until real preparation completes; repeated start shares one boot', async () => {
 const gate=new StartupGate(),done=defer(),states=[];let calls=0;
 gate.subscribe(()=>states.push(gate.status));const a=gate.start(()=>{calls++;return done.promise;});const b=gate.start(()=>{calls++;return Promise.resolve();});
 assert.equal(a,b);await tick();assert.equal(calls,1);assert.equal(gate.status,'preparing');gate.stage('加载资源');assert.equal(gate.message,'加载资源');
 done.resolve();await a;assert.equal(gate.status,'ready');assert.equal(gate.message,'');await gate.start(()=>{calls++;return Promise.resolve();});assert.equal(calls,1);assert.equal(states.at(-1),'ready');
});
test('detectable boot failure is sticky, observable and does not auto-retry or become ready', async () => {
 const gate=new StartupGate(),done=defer();const original=console.error;const errors=[];console.error=(...args)=>errors.push(args);
 try {const run=gate.start(()=>done.promise);done.reject(new Error('synthetic missing asset'));await run;assert.equal(gate.status,'failed');assert.match(gate.message,/重新加载/);assert.equal(errors.length,1);gate.stage('late');assert.match(gate.message,/失败/);}
 finally {console.error=original;}
 const other=new StartupGate();const wait=defer(),run=other.start(()=>wait.promise);other.fail();wait.resolve();await run;assert.equal(other.status,'failed');
});
test('optional font succeeds, rejects, is missing or remains pending without blocking campus forever', async () => {
 assert.equal(await waitForFont(()=>Promise.resolve([{}]),10),true);
 assert.equal(await waitForFont(()=>Promise.reject(new Error('font only')),10),false);
 assert.equal(await waitForFont(()=>Promise.resolve([]),10),false);
 assert.equal(await waitForFont(()=>{throw new Error('font API');},10),false);
 const late=defer();assert.equal(await waitForFont(()=>late.promise,5),false);late.reject(new Error('late rejection handled'));await tick();
});

function fixture({supported=true}={}) {
 class Element extends EventTarget { constructor(){super();this.attrs={};this.isConnected=true;this.dataset={};this.textContent='';} setAttribute(k,v){this.attrs[k]=v;} focus(){doc.activeElement=this;} }
 const doc=new EventTarget(),win=new EventTarget();doc.defaultView=win;doc.fullscreenEnabled=supported;doc.fullscreenElement=null;doc.createElement=()=>new Element();
 const target=new Element(),game=new Element(),input=new Element();target.ownerDocument=doc;target.dataset.phase='title';target.children=[];target.append=(...els)=>target.children.push(...els);doc.getElementById=id=>id==='game'?game:null;doc.activeElement=input;
 let enter=0,exit=0,stops=0;const pending=defer();
 target.requestFullscreen=()=>{enter++;return pending.promise;};doc.exitFullscreen=async()=>{exit++;doc.fullscreenElement=null;doc.dispatchEvent(new Event('fullscreenchange'));};
 const controller=setupFullscreen(target,()=>stops++);const [button,notice]=target.children;
 return {doc,win,target,game,input,button,notice,pending,controller,counts:()=>({enter,exit,stops}),activate:()=>{doc.fullscreenElement=target;doc.dispatchEvent(new Event('fullscreenchange'));pending.resolve();}};
}
test('fullscreen labels follow actual API state; duplicate actions cannot duplicate requests', async () => {
 const f=fixture();assert.equal(f.button.textContent,'全屏');f.button.dispatchEvent(new Event('click'));f.button.dispatchEvent(new Event('click'));
 assert.equal(f.counts().enter,1);assert.equal(f.button.textContent,'全屏');assert.equal(f.button.disabled,true);
 f.activate();await tick();assert.equal(f.button.textContent,'退出全屏');assert.equal(f.button.attrs['aria-pressed'],'true');assert.equal(f.doc.activeElement,f.input);
 f.target.dataset.phase='exploring';f.button.dispatchEvent(new Event('click'));await tick();assert.equal(f.counts().exit,1);assert.equal(f.button.textContent,'全屏');assert.equal(f.doc.activeElement,f.game);assert.equal(f.target.dataset.phase,'exploring');
});
test('unsupported fullscreen hides control; rejection remains usable and does not claim fullscreen', async () => {
 const unsupported=fixture({supported:false});assert.equal(unsupported.button.hidden,true);
 const f=fixture();f.button.dispatchEvent(new Event('click'));f.pending.reject(new Error('synthetic denial'));await tick();assert.equal(f.button.disabled,false);assert.equal(f.button.textContent,'全屏');assert.match(f.notice.textContent,/普通窗口/);assert.equal(f.doc.fullscreenElement,null);assert.equal(f.target.dataset.phase,'title');
});
test('fullscreen Esc consumes game handling without clearing dialogue, and ordinary Esc resumes afterward', async () => {
 const f=fixture();f.button.dispatchEvent(new Event('click'));f.activate();await tick();f.target.dataset.phase='dialogue';
 assert.equal(f.controller.consumeEscape({key:'m'}),false);assert.equal(f.controller.consumeEscape({key:'Escape',isComposing:true}),false);assert.equal(f.counts().exit,0);assert.equal(f.controller.consumeEscape({key:'Escape',repeat:false}),true);await tick();
 assert.equal(f.counts().exit,1);assert.equal(f.target.dataset.phase,'dialogue');assert.equal(f.doc.activeElement,f.input);
 assert.equal(f.controller.consumeEscape({key:'Escape',repeat:true}),true);
 // Browser may swallow keyup: a later ordinary Esc must still work.
 await new Promise(r=>setTimeout(r,270));assert.equal(f.controller.consumeEscape({key:'Escape',repeat:false}),false);
});
test('native fullscreen exit that precedes keydown has a bounded guard, without touching game state', async () => {
 const f=fixture();f.activate();await tick();f.target.dataset.phase='overview';f.doc.fullscreenElement=null;f.doc.dispatchEvent(new Event('fullscreenchange'));
 assert.equal(f.controller.consumeEscape({key:'Escape',repeat:false}),true);assert.equal(f.target.dataset.phase,'overview');assert.equal(f.counts().exit,0);
 await new Promise(r=>setTimeout(r,270));assert.equal(f.controller.consumeEscape({key:'Escape',repeat:false}),false);
});
