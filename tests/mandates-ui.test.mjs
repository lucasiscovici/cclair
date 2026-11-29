import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync('web/app.js','utf8').replace(/\ninit\(\);\s*$/,'');
class Element {
 constructor(){this.value='';this._text='';this.innerHTML='';this.children=[];this.dataset={};this.attributes={};this.hidden=false;this.open=false;this.classList={toggle(){}};this.listeners={}}
 set textContent(value){this._text=String(value);this.children=[]}get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 append(...children){this.children.push(...children)}replaceChildren(...children){this.children=children}setAttribute(key,value){this.attributes[key]=value}querySelectorAll(){return []}querySelector(){return null}focus(){}showModal(){this.open=true}close(){this.open=false}addEventListener(key,fn){this.listeners[key]=fn}scrollIntoView(){}
}
const catalog={defaultMandat:'mandat-a',mandats:[{id:'mandat-a',title:'Équipe A · 2020–2026',office:'Maire',territory:'Ville A',startYear:2020,endYear:2026,measureCount:1},{id:'mandat-b',title:'Équipe B · 2022–2027',office:'Député',territory:'Territoire B',startYear:2022,endYear:2027,measureCount:1}]};
const dataFor=id=>({mandateId:id,corpusVersion:'same-version',name:'CSV',aliases:{},sheets:{Mesures:[{'ID mesure':'M-001',Mesure:'École '+id,Thématique:'Éducation'}],Bilan:[],Preuves:[],Citations:[],Sources:[]}});
function setup(fetcher){
 const nodes=new Map(),storage=new Map(),events=[];const node=key=>{if(!nodes.has(key))nodes.set(key,new Element());return nodes.get(key)};
 const location=new URL('https://example.test/cclerc/?mandat=mandat-a');const history={replaceState:(a,b,url)=>{location.href=new URL(url,location).href},pushState:(a,b,url)=>{location.href=new URL(url,location).href}};
 const document={querySelector:node,querySelectorAll:()=>[],addEventListener(){},createElement:()=>new Element(),title:''};
 const window={addEventListener(){},dispatchEvent:event=>events.push(event.type),scrollTo(){}};
 const context={document,window,location,history,console,URL,URLSearchParams,AbortController,Event,CustomEvent:class extends Event{constructor(type,opts){super(type);this.detail=opts?.detail}},localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)},fetch:fetcher|| (async path=>({ok:true,json:async()=>dataFor(path.split('/')[1])})),setTimeout,clearTimeout};
 vm.createContext(context);vm.runInContext(source+`\nrenderSide=()=>{};render=()=>publishContext();globalThis.testing={chooseMandate,loadData,openMeasure,toggleFavorite,renderMandates,setCatalog:value=>{mandateCatalog=value},get data(){return data},get favorites(){return [...favorites]},get storeKey(){return storeKey},get active(){return activeMandate}}`,context);context.testing.setCatalog(catalog);
 return {testing:context.testing,window,location,document,node,storage,events};
}
const deferred=()=>{let resolve;return {promise:new Promise(r=>resolve=r),resolve}};
test('A late data fetch cannot replace the selected mandate, even with the same corpus version and local ID',async()=>{
 const slow=deferred();const env=setup(async path=>path.includes('mandat-a/')?slow.promise:{ok:true,json:async()=>dataFor('mandat-b')});
 const pending=env.testing.chooseMandate('mandat-a');await env.testing.chooseMandate('mandat-b');slow.resolve({ok:true,json:async()=>dataFor('mandat-a')});await pending;
 assert.equal(env.testing.data.mandateId,'mandat-b');assert.equal(env.window.clairMandateId,'mandat-b');assert.equal(env.window.clairContext.mandateId,'mandat-b');assert.match(env.window.clairContext.label,/Équipe B/);assert.equal(env.location.search,'?mandat=mandat-b');
});
test('Favorites are stable within a mandate and never copied to another local M-001',async()=>{
 const env=setup();await env.testing.chooseMandate('mandat-a');env.testing.toggleFavorite('M-001');assert.deepEqual(Array.from(env.testing.favorites),['M-001']);await env.testing.chooseMandate('mandat-b');assert.equal(env.testing.favorites.length,0);await env.testing.chooseMandate('mandat-a');assert.deepEqual(Array.from(env.testing.favorites),['M-001']);assert.equal(env.testing.storeKey,'clair-favorites:mandat:mandat-a');
});
test('Measure deep links retain their mandate and cross-mandate passage links cannot open the wrong M-001',async()=>{
 const env=setup();await env.testing.chooseMandate('mandat-b');env.testing.openMeasure('M-001','mandat-a');assert.equal(env.node('#detail').open,false);env.testing.openMeasure('M-001','mandat-b');assert.equal(env.node('#detail').open,true);assert.equal(env.location.search,'?mandat=mandat-b');assert.equal(env.location.hash,'#mesure=M-001');assert.match(env.node('#detail-eyebrow').textContent,/Équipe B/);
});
test('Unknown mandate IDs produce an explicit choice instead of silently displaying another mandate',async()=>{
 const env=setup();await env.testing.chooseMandate('inconnu');assert.equal(env.testing.data,null);assert.equal(env.window.clairMandateId,'');assert.match(env.node('#content').innerHTML,/Ce mandat n’est pas disponible/);assert.equal(env.node('#download-csv').disabled,true);
});
test('The mandate picker searches accents, territories, offices and periods',async()=>{
 const env=setup();env.node('#mandate-search').value='depute 2027';env.testing.renderMandates();const list=env.node('#mandate-list');assert.equal(list.children.length,1);assert.match(list.children[0].textContent,/Équipe B/);env.node('#mandate-search').value='ville a';env.testing.renderMandates();assert.equal(list.children.length,1);assert.match(list.children[0].textContent,/Équipe A/);
});
