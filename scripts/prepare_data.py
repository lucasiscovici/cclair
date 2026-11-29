"""Convert the authoritative workbook into deterministic, validated records and readable files.

No network access, no inference and no invented verdicts. Generated paths are owned by
this script. Hand-written documents belong under documents/, never under content/.
"""
from __future__ import annotations
import argparse
import hashlib
import html
import json
import re
import shutil
import tempfile
import sys
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT/'scripts') not in sys.path:sys.path.insert(0,str(ROOT/'scripts'))
SHEETS = {
    'Mesures': ('mesures', ['ID mesure', 'Mesure', 'Thématique']),
    'Bilan': ('bilans', ['ID mesure', 'Verdict', 'Justification', 'Limites ou incertitudes']),
    'Preuves': ('preuves', ['ID preuve', 'ID mesure', 'ID source', 'Fait établi']),
    'Citations': ('citations', ['ID mesure', 'ID source', 'Citation exacte']),
    'Sources': ('sources', ['ID source', 'Titre']),
    'Méthode': ('methode', ['Rubrique', 'Convention']),
    'Par thématique': ('thematiques', ['Thématique', 'ID mesure']),
}
ID_PATTERNS = {'ID mesure': r'M-\d+', 'ID source': r'SRC-\d+', 'ID preuve': r'P-\d+'}

def clean(v):
    if isinstance(v, (datetime, date)): return v.isoformat()
    if isinstance(v, str): return v.strip() or None
    return v

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(text): return hashlib.sha256(text.encode('utf-8')).hexdigest()

def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')

def read_workbook(path,validate_links=True):
    values = openpyxl.load_workbook(path, data_only=True, read_only=True)
    formulas = openpyxl.load_workbook(path, data_only=False, read_only=True)
    result, warnings = {}, []
    for name, (_, required) in SHEETS.items():
        if name not in values.sheetnames:
            if name == 'Mesures': raise ValueError('Feuille obligatoire absente : Mesures')
            warnings.append(f'Feuille absente : {name}')
            result[name] = []
            continue
        rows = list(values[name].values)
        header_idx = next((i for i,r in enumerate(rows) if all(k in [clean(c) for c in r] for k in required)), None)
        if header_idx is None: raise ValueError(f'{name} : colonnes obligatoires absentes : {required}')
        heads = [clean(c) for c in rows[header_idx]]
        named = [h for h in heads if h]
        if len(named) != len(set(named)): raise ValueError(f'{name} : en-têtes en double')
        out=[]
        formula_rows=list(formulas[name].iter_rows())
        for rownum, row in enumerate(rows[header_idx+1:], header_idx+2):
            if not any(v is not None for v in row): continue
            item={str(k):clean(v) for k,v in zip(heads,row) if k}
            if not item.get(required[0]): raise ValueError(f'{name}, ligne {rownum} : identifiant ou rubrique absent')
            for col,cell in enumerate(formula_rows[rownum-1]):
                if col < len(heads) and heads[col] and cell.data_type=='f' and row[col] is None:
                    raise ValueError(f'{name}, {cell.coordinate} : formule sans valeur calculée. Enregistrer le classeur après recalcul.')
            for field, pattern in ID_PATTERNS.items():
                if field in item:
                    value=item[field]
                    if not isinstance(value,str) or not re.fullmatch(pattern,value):
                        raise ValueError(f'{name}, ligne {rownum} : {field} invalide : {value!r}')
            if name=='Mesures' and not item.get('Mesure'):
                raise ValueError(f'{name}, ligne {rownum} : intitulé absent')
            if name=='Citations' and not item.get('ID citation'):
                item['ID citation']='C-'+digest(canonical(item))[:16]
            out.append(item)
        result[name]=sorted(out, key=lambda r:(str(r.get(required[0]) or ''),canonical(r)))
    values.close(); formulas.close()
    if validate_links:validate(result)
    return result,warnings

def validate(s):
    def unique(sheet,key):
        vals=[r[key] for r in s.get(sheet,[])]
        if len(vals)!=len(set(vals)): raise ValueError(f'{sheet} : {key} en double')
        return set(vals)
    measures=unique('Mesures','ID mesure')
    if not measures: raise ValueError('Aucune mesure')
    sources=unique('Sources','ID source')
    proofs=unique('Preuves','ID preuve')
    unique('Bilan','ID mesure'); unique('Citations','ID citation')
    proof_map={p['ID preuve']:p for p in s.get('Preuves',[])}
    for sheet in ['Bilan','Preuves','Citations','Par thématique']:
        for r in s.get(sheet,[]):
            if r['ID mesure'] not in measures: raise ValueError(f'{sheet} : mesure inconnue {r["ID mesure"]}')
    for sheet in ['Preuves','Citations']:
        for r in s.get(sheet,[]):
            if r['ID source'] not in sources: raise ValueError(f'{sheet} : source inconnue {r["ID source"]}')
    for b in s.get('Bilan',[]):
        for pid in re.findall(r'P-\d+', str(b.get('Preuves retenues') or '')):
            if pid not in proofs: raise ValueError(f'Bilan : preuve inconnue {pid}')
            if proof_map[pid]['ID mesure']!=b['ID mesure']: raise ValueError(f'Bilan : {pid} rattachée à une autre mesure')
        for key,value in b.items():
            if key.startswith('Source de bilan') or key=='Toutes les sources du bilan':
                for sid in re.findall(r'SRC-\d+',str(value or '')):
                    if sid not in sources: raise ValueError(f'Bilan : source inconnue {sid}')

def md(value):
    # Escape imported HTML; raw corpus remains unchanged in JSON.
    return html.escape(str(value or ''),quote=False)

def source_link(source):
    for key in ['URL de la capture','URL originale','Lien de l’exemplaire alternatif']:
        u=source.get(key)
        if isinstance(u,str) and urlparse(u).scheme in ('http','https'): return u
    return None

class TextHTML(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'): self.skip+=1
        if tag in ('p','br','div','h1','h2','h3','li'): self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip: self.skip-=1
    def handle_data(self,text):
        if not self.skip:self.parts.append(text)

def split_passages(text,limit=1000):
    # Conservative size for multilingual tokenizers; never exceed embedding window silently.
    text=re.sub(r'[ \t]+',' ',text).strip()
    blocks=[]; current=''
    for para in re.split(r'\n\s*\n',text):
        if len(current)+len(para)+2<=limit: current=(current+'\n\n'+para).strip(); continue
        if current: blocks.append(current);current=''
        while len(para)>limit:
            cut=para.rfind(' ',0,limit)
            if cut<limit//2:cut=limit
            blocks.append(para[:cut]);para=para[cut:].strip()
        current=para
    if current:blocks.append(current)
    return blocks

def extract_documents(root,sources,warnings):
    aliases=json.loads((root/'data/aliases.json').read_text()).get('Sources',{}) if (root/'data/aliases.json').exists() else {}
    documents=[]; manifest=[]
    for folder in sorted((root/'documents').glob('SRC-*')):
        if not folder.is_dir():continue
        source_id=aliases.get(folder.name,folder.name)
        if source_id not in sources:
            warnings.append(f'Document ignoré : source supprimée {folder.name}')
            continue
        # Prefer curated transcription; don't index both the PDF and its transcription.
        candidates=sorted(p for p in folder.iterdir() if p.suffix.lower() in ('.txt','.md','.pdf','.html','.htm') and p.name.lower()!='readme.md')
        chosen=[p for p in candidates if p.suffix.lower() in ('.txt','.md')] or candidates
        for path in chosen:
            if path.is_symlink():raise ValueError(f'Lien symbolique interdit : {path}')
            sha=hashlib.sha256(path.read_bytes()).hexdigest()
            if path.suffix.lower()=='.pdf':
                from pypdf import PdfReader
                pages=[(i+1,p.extract_text() or '') for i,p in enumerate(PdfReader(path).pages)]
            else:
                text=path.read_text(encoding='utf-8')
                if path.suffix.lower() in ('.html','.htm'):
                    parser=TextHTML();parser.feed(text);text=''.join(parser.parts)
                pages=[(None,text)]
            if not any(text.strip() for _,text in pages):
                raise ValueError(f'Aucun texte extractible dans {path.name} : fournir une transcription/OCR.')
            manifest.append({'source_id':source_id,'path':str(path.relative_to(root)),'sha256':sha})
            for page,text in pages:
                for i,part in enumerate(split_passages(text)):
                    documents.append({'id':'DOC-'+digest(f'{folder.name}:{sha}:{page}:{i}')[:16],
                      'kind':'document','measureId':'','sourceId':source_id,'title':sources[source_id]['Titre'],
                      'text':part,'locator':f'{path.name}'+(f' · page {page}' if page else f' · passage {i+1}'),
                      'url':source_link(sources[source_id]) or '', 'theme':'','verdict':''})
    return documents,manifest

def generate(source,root):
    if (root/'data/csv/mesures.csv').exists():
        from dataset import read_csv, _check_rows
        s=read_csv(root);_check_rows(s);warnings=[]
    else:s,warnings=read_workbook(source)
    aliases=json.loads((root/'data/aliases.json').read_text()) if (root/'data/aliases.json').exists() else {}
    config=json.loads((root/'config.json').read_text())
    source_map={r['ID source']:r for r in s['Sources']}
    bilan={r['ID mesure']:r for r in s['Bilan']}
    citations={};proofs={}
    for r in s['Citations']:citations.setdefault(r['ID mesure'],[]).append(r)
    for r in s['Preuves']:proofs.setdefault(r['ID mesure'],[]).append(r)
    chunks=[]; generated={}
    def add(kind,id,m,text,source_id='',locator='',url=''):
        if not text.strip():return
        chunks.append({'id':id,'kind':kind,'measureId':m['ID mesure'],'sourceId':source_id,
          'title':m['Mesure'],'text':text,'theme':m.get('Thématique') or '',
          'verdict':bilan.get(m['ID mesure'],{}).get('Verdict') or 'Non évalué',
          'locator':locator,'url':url or source_link(source_map.get(source_id,{})) or ''})
    for m in s['Mesures']:
        mid=m['ID mesure'];b=bilan.get(mid,{})
        parts=[f'# {mid} — {md(m["Mesure"])}','> Fiche générée depuis les CSV. Modifier les données, puis régénérer.', '## Engagement']
        fields=['Thématique','Sous-thème','Nature','Public ou périmètre','Cible exprimée','Valeur cible','Unité','Échéance annoncée','Critère de réussite proposé','Réserve ou variante']
        text=[f'{k} : {m[k]}' for k in fields if m.get(k) is not None]
        parts.extend(f'**{md(k)} :** {md(m[k])}\n' for k in fields if m.get(k) is not None)
        add('mesure',mid,m,'\n'.join(text))
        parts.append('## Bilan')
        if b:
            bp=[f'{k} : {v}' for k,v in b.items() if k not in ('ID mesure','Mesure') and v is not None]
            parts.extend(md(t)+'\n' for t in bp)
            add('bilan','B-'+mid,m,'\n'.join(bp))
        else:parts.append('Aucun bilan renseigné. Cela ne constitue pas un verdict « Non tenu ».')
        parts.append('## Preuves')
        for p in proofs.get(mid,[]):
            pid=p['ID preuve'];sid=p['ID source']
            pt='\n'.join(f'{k} : {v}' for k,v in p.items() if k not in ('ID preuve','ID mesure','ID source','Source en ligne','Copie locale') and v is not None)
            parts.extend([f'### {pid}',md(pt),f'[Source {sid}](../sources/{sid}.md)'])
            add('preuve',pid,m,pt,sid,p.get('Emplacement') or '',p.get('Source en ligne') or '')
        parts.append('## Citations du programme')
        for c in citations.get(mid,[]):
            sid=c['ID source'];cid=c['ID citation']
            parts.extend([f'### {cid}',md(c['Citation exacte']),f'{md(c.get("Emplacement"))} — [Source {sid}](../sources/{sid}.md)'])
            add('citation',cid,m,c['Citation exacte'] or '',sid,c.get('Emplacement') or '',c.get('URL de la capture') or '')
        generated[f'content/mesures/{mid}.md']='\n\n'.join(parts)+'\n'
    for sid,src in source_map.items():
        parts=[f'# {sid} — {md(src["Titre"])}','> Notice générée depuis les CSV.']
        parts.extend(f'**{md(k)} :** {md(v)}\n' for k,v in src.items() if k not in ('ID source','Titre') and v is not None)
        ids=sorted({r['ID mesure'] for rows in [s['Citations'],s['Preuves']] for r in rows if r['ID source']==sid})
        parts.extend(['## Mesures reliées', '\n'.join(f'- [{mid}](../mesures/{mid}.md)' for mid in ids) or 'Aucune mesure reliée.'])
        generated[f'content/sources/{sid}.md']='\n\n'.join(parts)+'\n'
    docs,doc_manifest=extract_documents(root,source_map,warnings);chunks.extend(docs)
    if not doc_manifest:warnings.append('Aucun document original fourni : le RAG porte sur les textes contenus dans le classeur.')
    split=[]
    for c in chunks:
        pieces=split_passages(c['text'],900)
        for i,part in enumerate(pieces):
            split.append({**c,'id':c['id'] if len(pieces)==1 else c['id']+f'-{i+1}',
                          'parentId':c['id'],'text':part})
    chunks=sorted(split,key=lambda c:c['id'])
    for name,(slug,_) in SHEETS.items():
        generated[f'data/normalized/{slug}.json']=json.dumps(s[name],ensure_ascii=False,indent=2)+'\n'
    generated['data/normalized/chunks.json']=json.dumps(chunks,ensure_ascii=False,indent=2)+'\n'
    config_source={k:v for k,v in config.items() if k!='embedding'}
    version=digest(canonical({'sheets':s,'documents':doc_manifest,'config':config_source,'chunks':chunks,'aliases':aliases}))
    report={'schemaVersion':1,'corpusVersion':version,'sourceFile':'data/source/programme.xlsx',
      'sourceSha256':digest(canonical(s)),'example':bool(config['example']),
      'counts':{slug:len(s[name]) for name,(slug,_) in SHEETS.items()},'chunks':len(chunks),
      'documents':doc_manifest,'warnings':warnings}
    generated['data/normalized/manifest.json']=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    # Site compatibility projection, not a second manually maintained source.
    generated['data/normalized/site.json']=json.dumps({'name':source.name,'corpusVersion':version,'example':bool(config['example']),'aliases':aliases,'sheets':s},ensure_ascii=False,separators=(',',':'))+'\n'
    return generated,report

def apply_generated(root,files):
    """Reconcile a complete snapshot: add, modify, delete; leave unchanged files alone."""
    existing={str(p.relative_to(root)) for top in ['data/normalized','content/mesures','content/sources'] for p in (root/top).rglob('*') if p.is_file()}
    changes={k:[] for k in ['added','modified','deleted','unchanged']}
    for name,text in files.items():
        path=root/name
        if path.exists() and path.read_text(encoding='utf-8')==text:
            changes['unchanged'].append(name);continue
        changes['modified' if path.exists() else 'added'].append(name)
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(text,encoding='utf-8');temp.replace(path)
    for old in sorted(existing-set(files)):
        (root/old).unlink();changes['deleted'].append(old)
    return changes

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');args=ap.parse_args()
    cfg=json.loads((ROOT/'config.json').read_text());source=ROOT/cfg['source']
    if not args.check:
        from dataset import sync
        sync(ROOT)
    files,report=generate(source,ROOT)  # all validation happens before any output is changed
    existing={str(p.relative_to(ROOT)) for top in ['data/normalized','content/mesures','content/sources'] for p in (ROOT/top).rglob('*') if p.is_file()}
    if args.check:
        mismatch=[name for name,text in files.items() if not (ROOT/name).exists() or (ROOT/name).read_text(encoding='utf-8')!=text]
        mismatch.extend(sorted(existing-set(files)))
        if mismatch:raise SystemExit('Fichiers générés à mettre à jour : '+', '.join(mismatch[:15]))
        print('Données générées à jour.');return
    changes=apply_generated(ROOT,files)
    report['files']={k:len(v) for k,v in changes.items()}
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
