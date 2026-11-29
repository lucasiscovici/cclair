import { create, insertMultiple, search, save, load } from '@orama/orama';

export const schema = {id:'string',parentId:'string',kind:'string',measureId:'string',sourceId:'string',title:'string',text:'string',theme:'string',verdict:'string',locator:'string',url:'string'};
export function createIndex(chunks, vectors=null, dimensions=384) {
  const db=create({schema:vectors?{...schema,embedding:`vector[${dimensions}]`}:schema,language:'french'});
  insertMultiple(db,chunks.map((c,i)=>vectors?{...c,embedding:vectors[i]}:c));
  return db;
}
export function restoreIndex(snapshot, semantic=false, dimensions=384) {
  const db=create({schema:semantic?{...schema,embedding:`vector[${dimensions}]`}:schema,language:'french'});
  load(db,snapshot); return db;
}
export const serializeIndex=save;
export function retrieve(db, question, {vector=null,theme='',limit=12}={}) {
  const base={term:question,properties:['title','text','measureId','sourceId'],boost:{title:2,measureId:4,sourceId:3},tolerance:1,limit,where:theme?{theme}:undefined};
  // Avoid generic question words drowning out the documentary terms.
  const stop=new Set('le la les de du des un une et est sont a au aux en dans pour sur que quel quelle quels quelles comment pourquoi combien ce cette ces il elle ont t on dit bilan sujet propos'.split(' '));
  const terms=question.toLocaleLowerCase('fr').replace(/[’']/g,' ').split(/\s+/).filter(w=>!stop.has(w));
  base.term=terms.join(' ')||question;
  if(vector)return search(db,{...base,mode:'hybrid',vector:{value:vector,property:'embedding'},similarity:0.55,includeVectors:false}).hits;
  return search(db,{...base,mode:'fulltext'}).hits;
}
export function validCitationIds(answer,selected){
  const allowed=new Set(selected.map(c=>c.id));
  return [...answer.matchAll(/\[([^\]\n]+)\]/g)].map(m=>m[1]).filter(id=>allowed.has(id));
}
