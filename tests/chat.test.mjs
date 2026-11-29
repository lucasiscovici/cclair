import vm from 'node:vm';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
const source=fs.readFileSync('web/rag.mjs','utf8').replace(/^import[^\n]+\n/,'');
class Element {
 constructor(tag='div'){this.tagName=tag;this.children=[];this.dataset={};this.attributes={};this.className='';this.value='';this.hidden=false;this._text='';this.listeners={};this.scrollTop=0;this.scrollHeight=100;}
 set textContent(v){this._text=String(v);this.children=[]} get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 append(...els){for(const e of els){e.parent=this;this.children.push(e)}} replaceChildren(...els){this.children=[];this._text='';this.append(...els)}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(c=>c!==this)}
 setAttribute(k,v){this.attributes[k]=v} removeAttribute(k){delete this.attributes[k]} focus(){} addEventListener(k,f){this.listeners[k]=f}
 querySelectorAll(q){return this.children.flatMap(c=>[...(c.className.split(' ').includes(q.slice(1))?[c]:[]),...c.querySelectorAll(q)])} querySelector(q){return this.querySelectorAll(q)[0]||null}
}
function setup(saved,sessionFactory){
 const ids={};for(const [,id]of fs.readFileSync('web/index.html','utf8').matchAll(/id="([^"]+)"/g))ids[id]=new Element();
 ids['ask-mode'].value='fulltext';const scroll=new Element();const listeners={};let stored=saved||null,quota=Infinity;
 const calls=[];const records=[{id:'chunk-1',title:'Une mesure',kind:'mesure',measureId:'M-001',sourceId:'SRC-001',text:'Une preuve précise.',locator:'p. 1',embedding:[1,2,3]}];
 const language={availability:async()=> 'available',create:async opts=>sessionFactory?sessionFactory(opts):({prompt:async()=> 'Réponse [1].',destroy(){}})};
 const window={clairCorpusVersion:'v1',clairContext:{label:'Santé',count:1,measureIds:['M-001'],counts:{Tenu:1}},LanguageModel:language,addEventListener:(e,f)=>(listeners[e]??=[]).push(f),dispatchEvent:e=>(listeners[e.type]||[]).forEach(f=>f(e)),openMeasure(){},openSource(){}};
 const document={baseURI:'https://example.test/',querySelector:q=>q.startsWith('#')?ids[q.slice(1)]:q==='.chat-scroll'?scroll:ids['chat-history'].querySelector(q),createElement:tag=>new Element(tag)};
 const sandbox={window,document,console:{warn(){}},sessionStorage:{getItem:()=>stored,setItem:(k,v)=>{if(v.length>quota)throw new DOMException('quota','QuotaExceededError');stored=v}},LanguageModel:language,crypto:webcrypto,DOMException,AbortController,structuredClone,Event,URL,Float32Array,requestAnimationFrame:f=>f(),fetch:async path=>({ok:true,json:async()=>path.includes('manifest')?{chunks:1,semantic:true,corpusVersion:'v1'}:records}),createIndex:x=>x,retrieve:(db,q,opts)=>{calls.push({q,opts});return [{document:records[0]}]}};
 vm.createContext(sandbox);vm.runInContext(source+'\nglobalThis.testing={chat,saveChats,switchChat,previousTurns,get chats(){return chats},get active(){return activeRequest},get currentChatId(){return currentChatId}}',sandbox);
 return {ids,window,language,calls,testing:sandbox.testing,stored:()=>stored,setQuota:q=>{quota=q},send:async q=>{ids['ask-question'].value=q;return ids['ask-form'].onsubmit({preventDefault(){}})}};
}
const deferred=()=>{let resolve;return {promise:new Promise(r=>resolve=r),resolve}};
const tick=async()=>{await new Promise(setImmediate)};
// Deltas must concatenate, including repeated prefixes; user edits survive final cleanup.
{
 const pause=deferred();const env=setup(null,()=>({async *promptStreaming(){yield 'La ';await pause.promise;yield 'La mesure [1].'},destroy(){}}));
 const request=env.send('Que dit la mesure ?');await tick();assert.equal(env.testing.active.answerTarget.textContent,'La ');env.ids['ask-question'].value='Mon nouveau brouillon';pause.resolve();await request;
 assert.equal(env.testing.chat().turns[0].answer,'La La mesure [1].');assert.equal(env.ids['ask-question'].value,'Mon nouveau brouillon');const saved=JSON.parse(env.stored());assert.equal(saved.schemaVersion,1);assert.equal(saved.chats[0].turns[0].records[0].embedding,undefined);
 const restored=setup(env.stored());assert.equal(restored.testing.chat().turns[0].records[0].locator,'p. 1');assert.match(restored.ids['chat-history'].textContent,/La La mesure \[1\]/);assert.match(restored.ids['chat-history'].textContent,/SRC-001/);
}
// Basic prompt() fallback and unchanged draft cleanup happen only after completion.
{
 const pause=deferred();const env=setup(null,()=>({prompt:()=>pause.promise,destroy(){}}));const request=env.send('Une question');await tick();assert.equal(env.ids['ask-question'].value,'Une question');pause.resolve('Une réponse [1].');await request;assert.equal(env.ids['ask-question'].value,'');
 assert.equal(env.testing.chat().turns[0].kind,'answer');
}
// A previous stream finishing after switching chats cannot clobber a newer request.
{
 const old=deferred(),fresh=deferred();let count=0;const env=setup(null,()=>{const gate=++count===1?old:fresh;return {async *promptStreaming(){yield 'Début ';await gate.promise;yield 'fin [1].'},destroy(){}}});
 const request=env.send('Ancienne question');await tick();const oldId=env.testing.currentChatId;env.ids['chat-new'].onclick();assert.notEqual(env.testing.currentChatId,oldId);assert.equal(env.testing.active,null);
 const newRequest=env.send('Question actuelle');await tick();const active=env.testing.active;old.resolve();await request;assert.equal(env.testing.active,active);assert.equal(env.ids['ask-search'].disabled,true);fresh.resolve();await newRequest;assert.equal(env.testing.chat().turns[0].question,'Question actuelle');assert.equal(env.testing.chat().turns[0].answer,'Début fin [1].');
 env.testing.switchChat(oldId);assert.equal(env.testing.chat().turns[0].kind,'interrupted');assert.doesNotMatch(env.ids['chat-history'].textContent,/Début fin/);
}
// Invalid references never become follow-up history, and old corpus/context turns stay out.
{
 let response='Fait [99].';let prompts=[];const env=setup(null,()=>({prompt:async p=>{prompts.push(p);return response},destroy(){}}));await env.send('Question invalide');assert.equal(env.testing.chat().turns[0].kind,'error');assert.equal(env.ids['ask-question'].value,'Question invalide');response='Fait [1, 1].';await env.send('Question valide');assert.doesNotMatch(prompts.at(-1),/Question précédente : Question invalide/);
 await env.send('Et pourquoi ?');assert.match(prompts.at(-1),/Question précédente : Question valide/);
 env.window.clairContext={...env.window.clairContext,label:'Éducation'};env.window.dispatchEvent(new Event('clair:context'));await env.send('Autre contexte');assert.doesNotMatch(prompts.at(-1),/Question précédente/);
 const data=JSON.parse(env.stored());data.chats[0].turns.forEach(t=>t.corpusVersion='v0');const restored=setup(JSON.stringify(data),()=>({prompt:async p=>{prompts.push(p);return 'Réponse [1].'},destroy(){}}));assert.match(restored.ids['chat-history'].textContent,/ancienne version/);await restored.send('Nouvelles données');assert.doesNotMatch(prompts.at(-1),/Question précédente/);
}
// Session limits and quota recovery without throwing or deleting the active discussion.
{
 const env=setup();for(let i=0;i<9;i++)await env.send('Combien de mesures '+i+' ?');assert.equal(env.testing.chat().turns.length,8);assert.equal(env.ids['chat-history'].querySelectorAll('.chat-turn').length,8);
 for(let i=0;i<11;i++){env.ids['chat-new'].onclick();await env.send('Combien de mesures dans la sélection '+i+' ?')}
 assert.equal(env.testing.chats.length,10);assert.equal(JSON.parse(env.stored()).chats.length,10);
 env.setQuota(1500);env.testing.saveChats();const persisted=JSON.parse(env.stored());assert.ok(persisted.chats.some(c=>c.id===env.testing.currentChatId));assert.match(env.ids['chat-storage'].textContent,/moins d’anciens/);
 env.setQuota(1);env.testing.saveChats();assert.match(env.ids['chat-storage'].textContent,/Espace insuffisant/);
}
// Navigation changes abort a pending stream and preserve the question for a retry.
{
 const pause=deferred();const env=setup(null,()=>({async *promptStreaming(){yield 'Début ';await pause.promise;yield '[1]';},destroy(){}}));const pending=env.send('Question contextuelle');await tick();env.window.clairContext.label='Autre sélection';env.window.dispatchEvent(new Event('clair:context'));pause.resolve();await pending;assert.equal(env.testing.active,null);assert.equal(env.testing.chat().turns[0].kind,'interrupted');assert.equal(env.ids['ask-question'].value,'Question contextuelle');
}
console.log('OK — streaming deltas, fallback, draft preservation, chat switch races, citation restore/validation, context/corpus isolation, caps and quota recovery.');
