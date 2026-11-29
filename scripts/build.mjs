import fs from 'node:fs/promises';
import path from 'node:path';
import {embeddingInput,embeddingKey} from './embedding-cache.mjs';
import {execFileSync} from 'node:child_process';
import {build} from 'esbuild';

const root=path.resolve(import.meta.dirname,'..');process.chdir(root);
execFileSync('python',['scripts/prepare_data.py','--check'],{stdio:'inherit'});
const config=JSON.parse(await fs.readFile('config.json','utf8'));
const corpus=JSON.parse(await fs.readFile('data/normalized/manifest.json','utf8'));
const chunks=JSON.parse(await fs.readFile('data/normalized/chunks.json','utf8'));
const semantic=!process.argv.includes('--lexical');
await fs.rm('dist',{recursive:true,force:true});await fs.mkdir('dist/rag',{recursive:true});
await fs.cp('web','dist',{recursive:true,filter:p=>!p.endsWith('.mjs')});
await fs.copyFile('data/normalized/site.json','dist/data.json');
await fs.mkdir('dist/assets',{recursive:true});
for(const suffix of ['.mjs','.wasm','.jsep.mjs','.jsep.wasm'])await fs.copyFile('node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded'+suffix,'dist/assets/ort-wasm-simd-threaded'+suffix);
await fs.writeFile('dist/.nojekyll','');
const manifest={...corpus,indexVersion:2,semantic,embedding:semantic?config.embedding:null};
await fs.writeFile('dist/rag/chunks.json',JSON.stringify(chunks));
if(semantic){
  const {pipeline,env}=await import('@huggingface/transformers');
  env.cacheDir=path.join(root,'.cache/models');
  const options=config.embedding;
  const extractor=await pipeline('feature-extraction',options.model,{revision:options.revision,dtype:options.dtype,device:'cpu',session_options:{intraOpNumThreads:2,interOpNumThreads:1}});
  await fs.mkdir('.cache/vectors',{recursive:true});
  const vectors=[];let reused=0,computed=0;
  for(let i=0;i<chunks.length;i++){
    const input=embeddingInput(chunks[i],options);
    const key=embeddingKey(chunks[i],options);
    const cache=path.join('.cache/vectors',key+'.json');let v;
    try{v=JSON.parse(await fs.readFile(cache,'utf8'));reused++}catch{
      computed++;
      const tokens=await extractor.tokenizer(input,{truncation:false});
      if(tokens.input_ids.dims.at(-1)>512)throw Error('Passage trop long pour E5 : '+chunks[i].id);
      const tensor=await extractor(input,{pooling:options.pooling,normalize:options.normalize});
      v=Array.from(tensor.data);tensor.dispose();
      await fs.writeFile(cache,JSON.stringify(v));
    }
    if(v.length!==options.dimensions||v.some(x=>!Number.isFinite(x)))throw Error('Vecteur invalide : '+chunks[i].id);
    vectors.push(v);
    if(i%100===0)console.log(`Embeddings ${i}/${chunks.length}`);
  }
  await extractor.dispose();
  console.log(JSON.stringify({embeddingsReused:reused,embeddingsComputed:computed}));
  const compact=new Float32Array(vectors.flat());
  await fs.writeFile('dist/rag/vectors.bin',Buffer.from(compact.buffer));
}
await fs.writeFile('dist/rag/manifest.json',JSON.stringify(manifest));
await build({entryPoints:['web/rag.mjs'],outdir:'dist/assets',bundle:true,format:'esm',splitting:true,platform:'browser',target:'es2022',minify:true,entryNames:'rag',chunkNames:'[name]-[hash]',external:[]});
console.log(JSON.stringify({semantic,chunks:chunks.length,corpusVersion:corpus.corpusVersion}));
