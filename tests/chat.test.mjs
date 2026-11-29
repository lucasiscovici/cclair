import vm from 'node:vm';
import test from 'node:test';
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
function setup(saved,sessionFactory,fetcher){
 const ids={};for(const [,id]of fs.readFileSync('web/index.html','utf8').matchAll(/id="([^"]+)"/g))ids[id]=new Element();
 ids['ask-mode'].value='fulltext';const scroll=new Element();const listeners={};const storage=new Map(saved?[['clair.chats.mandat.v1:mandat-a',saved]]:[]);let quota=Infinity;
 const calls=[];const records=[{id:'chunk-1',title:'Une mesure',kind:'mesure',measureId:'M-001',sourceId:'SRC-001',text:'Une preuve précise.',locator:'p. 1',embedding:[1,2,3]}];
 const language={availability:async()=> 'available',create:async opts=>sessionFactory?sessionFactory(opts):({prompt:async()=> 'Réponse [1].',destroy(){}})};
 const window={clairMandateId:'mandat-a',clairRagBase:'mandats/mandat-a/rag/',clairCorpusVersion:'v1',clairContext:{mandateId:'mandat-a',mandateTitle:'Mandat A',label:'Santé',count:1,measureIds:['M-001'],counts:{Tenu:1}},LanguageModel:language,addEventListener:(e,f)=>(listeners[e]??=[]).push(f),dispatchEvent:e=>(listeners[e.type]||[]).forEach(f=>f(e)),openMeasure(){},openSource(){}};
 const document={baseURI:'https://example.test/',querySelector:q=>q.startsWith('#')?ids[q.slice(1)]:q==='.chat-scroll'?scroll:ids['chat-history'].querySelector(q),createElement:tag=>new Element(tag)};
 const sandbox={window,document,console:{warn(){}},sessionStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>{if(v.length>quota)throw new DOMException('quota','QuotaExceededError');storage.set(k,v)}},LanguageModel:language,crypto:webcrypto,DOMException,AbortController,structuredClone,Event,URL,Float32Array,requestAnimationFrame:f=>f(),fetch:fetcher|| (async path=>({ok:true,json:async()=>path.includes('manifest')?{chunks:1,semantic:true,corpusVersion:'v1',mandateId:window.clairMandateId}:records})),createIndex:x=>x,retrieve:(db,q,opts)=>{calls.push({q,opts});return db.map(document=>({document}))}};
 vm.createContext(sandbox);vm.runInContext(source+'\nglobalThis.testing={chat,saveChats,switchChat,previousTurns,get chats(){return chats},get active(){return activeRequest},get currentChatId(){return currentChatId},init,get manifest(){return manifest}}',sandbox);
 return {ids,window,language,calls,testing:sandbox.testing,stored:()=>storage.get('clair.chats.mandat.v1:'+window.clairMandateId),allStored:storage,setQuota:q=>{quota=q},send:async q=>{ids['ask-question'].value=q;return ids['ask-form'].onsubmit({preventDefault(){}})}};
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

function changeMandate(env,id,title=id){env.window.clairMandateId=id;env.window.clairRagBase='mandats/'+id+'/rag/';env.window.clairCorpusVersion='v1';env.window.clairContext={mandateId:id,mandateTitle:title,label:'Même filtre Santé',count:1,measureIds:['M-001'],counts:{Tenu:1}};env.window.dispatchEvent(new Event('clair:data'))}
const mandateRecord=id=>({id:'chunk-1',title:'Mesure '+id,kind:'mesure',measureId:'M-001',sourceId:'SRC-001',text:'Preuve propre à '+id,locator:'p. 1'});
function responseFor(path){const id=path.split('/')[1];return {ok:true,json:async()=>path.includes('manifest')?{chunks:1,semantic:false,corpusVersion:'v1',mandateId:id}:[mandateRecord(id)]}}
test('Same local IDs keep separate chat histories, passages and follow-up context in two mandates',async()=>{
 const prompts=[];const env=setup(null,()=>({prompt:async p=>{prompts.push(p);return 'Fait [1].'},destroy(){}}),async path=>responseFor(path));
 await env.send('Question dans A');assert.equal(env.testing.chat().turns[0].records[0].text,'Preuve propre à mandat-a');assert.equal(env.testing.chat().turns[0].records[0].mandateId,'mandat-a');
 changeMandate(env,'mandat-b','Mandat B');assert.equal(env.testing.chat().turns.length,0);await env.send('Et dans B ?');assert.equal(env.testing.chat().turns[0].records[0].text,'Preuve propre à mandat-b');assert.doesNotMatch(prompts.at(-1),/Question dans A|Preuve propre à mandat-a/);
 assert.ok(env.allStored.has('clair.chats.mandat.v1:mandat-a'));assert.ok(env.allStored.has('clair.chats.mandat.v1:mandat-b'));
 changeMandate(env,'mandat-a','Mandat A');assert.equal(env.testing.chat().turns[0].question,'Question dans A');assert.doesNotMatch(env.ids['chat-history'].textContent,/Et dans B/);
});
test('A pending stream cannot finish into the next mandate with the same measure ID',async()=>{
 const pause=deferred();let destroyed=0;const env=setup(null,()=>({async *promptStreaming(){yield 'Ancien mandat ';await pause.promise;yield 'fin [1].'},destroy(){destroyed++}}),async path=>responseFor(path));
 const pending=env.send('Question A');await tick();changeMandate(env,'mandat-b');pause.resolve();await pending;assert.equal(env.testing.active,null);assert.equal(env.testing.chat().turns.length,0);assert.doesNotMatch(env.ids['chat-history'].textContent,/Ancien mandat/);assert.ok(destroyed);
 changeMandate(env,'mandat-a');assert.equal(env.testing.chat().turns[0].kind,'interrupted');
});
test('A delayed old index response cannot replace the new mandate index',async()=>{
 const old=deferred();const env=setup(null,null,async path=>path==='mandats/mandat-a/rag/chunks.json'?old.promise:responseFor(path));
 const pending=env.send('Question A');await tick();changeMandate(env,'mandat-b');await env.send('Question B');assert.equal(env.testing.manifest.mandateId,'mandat-b');old.resolve(responseFor('mandats/mandat-a/rag/chunks.json'));await pending;
 assert.equal(env.testing.manifest.mandateId,'mandat-b');assert.equal(env.testing.chat().turns.length,1);assert.equal(env.testing.chat().turns[0].records[0].text,'Preuve propre à mandat-b');
});
test('An index advertising another mandate is rejected even if its corpus version matches',async()=>{
 const env=setup(null,null,async path=>({ok:true,json:async()=>({chunks:1,semantic:false,corpusVersion:'v1',mandateId:'mandat-b'})}));await env.send('Question A');assert.equal(env.testing.chat().turns[0].kind,'error');assert.equal(env.calls.length,0);
});
