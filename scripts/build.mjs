import fs from 'node:fs/promises';
import path from 'node:path';
import {embeddingInput,embeddingKey} from './embedding-cache.mjs';
import {execFileSync} from 'node:child_process';
import {build} from 'esbuild';

const root=path.resolve(import.meta.dirname,'..');process.chdir(root);
execFileSync('python',['scripts/prepare_data.py','--check'],{stdio:'inherit'});
const config=JSON.parse(await fs.readFile('config.json','utf8'));
const catalog=JSON.parse(await fs.readFile('mandats/index.json','utf8'));
const semantic=!process.argv.includes('--lexical');
await fs.rm('dist',{recursive:true,force:true});await fs.mkdir('dist/assets',{recursive:true});
await fs.cp('web','dist',{recursive:true,filter:p=>!p.endsWith('.mjs')});
for(const suffix of ['.mjs','.wasm','.jsep.mjs','.jsep.wasm'])await fs.copyFile('node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded'+suffix,'dist/assets/ort-wasm-simd-threaded'+suffix);
await fs.writeFile('dist/.nojekyll','');

// The model and text cache are shared; every published corpus and index is isolated.
let extractor,totalReused=0,totalComputed=0,totalChunks=0;
const published=[];
try{
 for(const mandate of catalog.mandats){
  if(!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(mandate.id))throw Error('Identifiant de mandat invalide');
  const source=path.join('mandats',mandate.id,'data/normalized');
  const corpus=JSON.parse(await fs.readFile(path.join(source,'manifest.json'),'utf8'));
  const chunks=JSON.parse(await fs.readFile(path.join(source,'chunks.json'),'utf8'));
  const destination=path.join('dist/mandats',mandate.id);
  await fs.mkdir(path.join(destination,'rag'),{recursive:true});
  const site=JSON.parse(await fs.readFile(path.join(source,'site.json'),'utf8'));
  await fs.writeFile(path.join(destination,'data.json'),JSON.stringify({...site,mandateId:mandate.id,mandate}));
  const hasSemantic=semantic&&chunks.length>0;
  const manifest={...corpus,mandateId:mandate.id,indexVersion:3,semantic:hasSemantic,embedding:hasSemantic?config.embedding:null};
  await fs.writeFile(path.join(destination,'rag/chunks.json'),JSON.stringify(chunks));
  let reused=0,computed=0;
  if(hasSemantic){
   const options=config.embedding;
   if(!extractor){
    const {pipeline,env}=await import('@huggingface/transformers');
    env.cacheDir=path.join(root,'.cache/models');
    extractor=await pipeline('feature-extraction',options.model,{revision:options.revision,dtype:options.dtype,device:'cpu',session_options:{intraOpNumThreads:2,interOpNumThreads:1}});
    await fs.mkdir('.cache/vectors',{recursive:true});
   }
   const vectors=[];
   for(let i=0;i<chunks.length;i++){
    const input=embeddingInput(chunks[i],options),key=embeddingKey(chunks[i],options);
    const cache=path.join('.cache/vectors',key+'.json');let vector;
    try{vector=JSON.parse(await fs.readFile(cache,'utf8'));reused++}catch{
     computed++;
     const tokens=await extractor.tokenizer(input,{truncation:false});
     if(tokens.input_ids.dims.at(-1)>512)throw Error('Passage trop long pour E5 : '+mandate.id+'/'+chunks[i].id);
     const tensor=await extractor(input,{pooling:options.pooling,normalize:options.normalize});
     vector=Array.from(tensor.data);tensor.dispose();
     await fs.writeFile(cache,JSON.stringify(vector));
    }
    if(vector.length!==options.dimensions||vector.some(x=>!Number.isFinite(x)))throw Error('Vecteur invalide : '+mandate.id+'/'+chunks[i].id);
    vectors.push(vector);
    if(i%500===0)console.log(`${mandate.id} : embeddings ${i}/${chunks.length}`);
   }
   const compact=new Float32Array(vectors.flat());
   await fs.writeFile(path.join(destination,'rag/vectors.bin'),Buffer.from(compact.buffer));
  }
  await fs.writeFile(path.join(destination,'rag/manifest.json'),JSON.stringify(manifest));
  published.push({...mandate,measureCount:corpus.counts.mesures,sourceCount:corpus.counts.sources,assessedCount:corpus.counts.bilans,corpusVersion:corpus.corpusVersion,dataUrl:`mandats/${mandate.id}/data.json`,ragBase:`mandats/${mandate.id}/rag/`});
  totalReused+=reused;totalComputed+=computed;totalChunks+=chunks.length;
  console.log(JSON.stringify({mandateId:mandate.id,chunks:chunks.length,embeddingsReused:reused,embeddingsComputed:computed}));
 }
}finally{await extractor?.dispose()}
await fs.writeFile('dist/mandats.json',JSON.stringify({version:catalog.version,defaultMandat:catalog.defaultMandat,mandats:published}));
await build({entryPoints:['web/rag.mjs'],outdir:'dist/assets',bundle:true,format:'esm',splitting:true,platform:'browser',target:'es2022',minify:true,entryNames:'rag',chunkNames:'[name]-[hash]',external:[]});
console.log(JSON.stringify({semantic,mandats:published.length,chunks:totalChunks,embeddingsReused:totalReused,embeddingsComputed:totalComputed}));
