#!/usr/bin/env python3
"""Clair's local editor: preview immutable changes before writing canonical CSV."""
from __future__ import annotations
import argparse
import copy
import io
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import tempfile
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
import webbrowser
import zipfile
import dataset
import prepare_data

ROOT=Path(__file__).resolve().parents[1]
MAX_BODY=20*1024*1024
PREVIEW_TTL=15*60
MAX_PREVIEWS=20
STATIC={'/editor/':('index.html','text/html; charset=utf-8'),
        '/editor/index.html':('index.html','text/html; charset=utf-8'),
        '/editor/editor.js':('editor.js','text/javascript; charset=utf-8'),
        '/editor/editor.css':('editor.css','text/css; charset=utf-8')}

class EditorError(ValueError):
    def __init__(self,message,code='invalid_request',status=400):
        super().__init__(message);self.code=code;self.status=status

def _fold(value):
    return ''.join(c for c in unicodedata.normalize('NFD',str(value)).casefold() if not unicodedata.combining(c))

def _source_relative(root):
    path=dataset._source(root).resolve()
    if not path.is_relative_to(root.resolve()/'data/source'):
        raise EditorError('Le classeur source doit être situé dans data/source.','invalid_configuration')
    return path.relative_to(root.resolve())

def _copy_inputs(root,target,documents=False):
    """Copy only known dataset files; never credentials, Git data, or executable code."""
    (target/'config.json').write_bytes((root/'config.json').read_bytes())
    for folder in ('data/csv','data/normalized'):
        src=root/folder
        if src.exists():shutil.copytree(src,target/folder)
    for name in ('data/input-state.json','data/aliases.json'):
        src=root/name
        if src.exists():
            (target/name).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target/name)
    relative=_source_relative(root);src=root/relative
    if src.exists():
        (target/relative).parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,target/relative)
    if documents and (root/'documents').exists():shutil.copytree(root/'documents',target/'documents')

def _saved_data(root):
    if (root/'data/csv/mesures.csv').exists():
        data=dataset.read_csv(root);dataset._check_rows(data);return data
    return dataset._normalize(dataset.read_workbook(dataset._source(root))[0])

def _details(before,after):
    result=[]
    for name,(slug,_) in dataset.SHEETS.items():
        old={dataset.row_key(name,r):r for r in before[name]};new={dataset.row_key(name,r):r for r in after[name]}
        for key in sorted(old.keys()|new.keys()):
            a,b=old.get(key,{}),new.get(key,{})
            fields=[{'field':field,'before':a.get(field),'after':b.get(field)} for field in dict.fromkeys([*a,*b]) if a.get(field)!=b.get(field)]
            if key not in old or key not in new or fields:
                result.append({'table':slug,'id':key,'action':'add' if key not in old else 'delete' if key not in new else 'update','fields':fields})
    return result

class EditorService:
    def __init__(self,root=ROOT,demo=False,assets_root=None):
        self.root=Path(root).resolve();self.demo=bool(demo);self.assets_root=Path(assets_root or ROOT/'editor').resolve()
        self.token=secrets.token_urlsafe(32);self.previews={};self._mutex=threading.RLock()
        _source_relative(self.root)

    def _expire(self):
        now=time.monotonic()
        for key,value in list(self.previews.items()):
            if value['expires_at']<=now:del self.previews[key]

    def _check_revision(self,expected):
        if not isinstance(expected,str) or not expected:raise EditorError('La révision des données est requise. Rechargez les données.','revision_required')
        if expected!=dataset.revision(self.root):raise EditorError('Les données ont changé depuis la lecture. Rechargez-les et vérifiez un nouvel aperçu.','stale_revision',409)

    def state(self):
        with self._mutex,dataset._lock(self.root):
            data=_saved_data(self.root);pending={};pending_error=None
            try:pending=dataset._plan(self.root)[2]
            except ValueError as error:pending_error=str(error)
            result={'revision':dataset.revision(self.root),'token':self.token,'demo':self.demo,
              'tables':{slug:{'name':name,'key':dataset.KEYS[name],'fields':dataset._fields(name,data[name]),'required':required,'count':len(data[name])} for name,(slug,required) in dataset.SHEETS.items()},
              'pending_input_changes':pending}
            ledger=dataset._baseline(self.root);aliases=dataset._json(self.root/'data/aliases.json',{})
            for name,field in dataset.PRIMARY.items():
                ids=set(ledger.get('retired',{}).get(name,[]))|set(aliases.get(name,{}))|set(aliases.get(name,{}).values())|{r[field] for r in data[name]}
                numbers=[int(identifier.rsplit('-',1)[1]) for identifier in ids if isinstance(identifier,str) and re.fullmatch(dataset.ID_PATTERNS[field],identifier)]
                prefix={'Mesures':'M','Sources':'SRC','Preuves':'P'}[name]
                result['tables'][dataset.SHEETS[name][0]]['suggested_id']=f'{prefix}-{max(numbers,default=0)+1:03d}'
            if pending_error:result['pending_input_error']=pending_error
            return result

    def rows(self,table,q='',page=1,page_size=40):
        name=dataset._table(table)
        try:page=int(page);page_size=int(page_size)
        except (TypeError,ValueError):raise EditorError('Pagination invalide.')
        if page<1 or page_size<1 or page_size>200:raise EditorError('page doit être positive et page_size compris entre 1 et 200.')
        with self._mutex,dataset._lock(self.root):
            rows=_saved_data(self.root)[name];query=_fold(q)
            selected=[r for r in rows if query in _fold(dataset.canonical(r))]
            return {'table':dataset.SHEETS[name][0],'rows':selected[(page-1)*page_size:page*page_size],
              'total':len(selected),'page':page,'page_size':page_size,'revision':dataset.revision(self.root)}

    def related(self,table,id):
        name=dataset._table(table)
        with self._mutex,dataset._lock(self.root):
            data=_saved_data(self.root);tables={}
            if name=='Mesures':
                for child in ('Bilan','Preuves','Citations','Par thématique'):
                    rows=[r for r in data[child] if r.get('ID mesure')==id]
                    tables[dataset.SHEETS[child][0]]={'count':len(rows),'rows':rows}
                source_ids={r['ID source'] for child in ('Preuves','Citations') for r in tables[dataset.SHEETS[child][0]]['rows']}
                rows=[r for r in data['Sources'] if r['ID source'] in source_ids]
                tables['sources']={'count':len(rows),'rows':rows}
            elif name=='Sources':
                for child in ('Preuves','Citations'):
                    rows=[r for r in data[child] if r.get('ID source')==id]
                    tables[dataset.SHEETS[child][0]]={'count':len(rows),'rows':rows}
                measure_ids={r['ID mesure'] for child in ('Preuves','Citations') for r in tables[dataset.SHEETS[child][0]]['rows']}
                rows=[r for r in data['Mesures'] if r['ID mesure'] in measure_ids]
                tables['mesures']={'count':len(rows),'rows':rows}
            else:
                row=next((r for r in data[name] if dataset.row_key(name,r)==id),{})
                for child,field in (('Mesures','ID mesure'),('Sources','ID source')):
                    rows=[r for r in data[child] if row.get(field) and r.get(field)==row[field]]
                    tables[dataset.SHEETS[child][0]]={'count':len(rows),'rows':rows}
            return {'tables':tables}

    def _snapshot(self,target,expected):
        # Release the dataset lock before calling dataset's own locked operations.
        with dataset._lock(self.root):
            self._check_revision(expected);_copy_inputs(self.root,target)
            self._check_revision(expected)

    def _store_preview(self,stage,before,revision,result,kind='edit',excel=False):
        self._check_revision(revision);self._expire()
        if len(self.previews)>=MAX_PREVIEWS:raise EditorError('Trop d’aperçus en attente. Réessayez après leur expiration.','preview_limit')
        after=_saved_data(stage);files={}
        for slug,_ in dataset.SHEETS.values():
            name=f'data/csv/{slug}.csv';files[name]=(stage/name).read_bytes()
        for name in ('data/input-state.json','data/aliases.json'):files[name]=(stage/name).read_bytes()
        if excel:
            name=str(_source_relative(stage));files[name]=(stage/name).read_bytes()
        key=secrets.token_urlsafe(24)
        payload={**result,'applied':False,'preview_id':key,'revision':revision,'type':kind,
            'details':_details(before,after),'expires_in':PREVIEW_TTL}
        self.previews[key]={'expires_at':time.monotonic()+PREVIEW_TTL,'revision':revision,'files':files,'payload':copy.deepcopy(payload)}
        return copy.deepcopy(payload)

    def preview(self,operations,expected_revision):
        if not isinstance(operations,list) or not operations or len(operations)>500:raise EditorError('Fournir entre 1 et 500 opérations.')
        if any(not isinstance(op,dict) for op in operations):raise EditorError('Chaque opération doit être un objet JSON.')
        with self._mutex,tempfile.TemporaryDirectory(prefix='clair-preview-') as folder:
            stage=Path(folder);self._snapshot(stage,expected_revision);before=_saved_data(stage)
            dry=dataset.apply_operations(copy.deepcopy(operations),apply=False,root=stage)
            dataset.apply_operations(copy.deepcopy(operations),apply=True,root=stage)
            return self._store_preview(stage,before,expected_revision,dry)

    def import_preview(self,blob,filename,expected_revision=None):
        if not isinstance(blob,bytes) or not blob or len(blob)>MAX_BODY:raise EditorError('Le classeur doit faire entre 1 octet et 20 Mo.','invalid_upload')
        if not isinstance(filename,str) or not filename.lower().endswith('.xlsx'):raise EditorError('Choisir un classeur .xlsx complet.','invalid_upload')
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                if len(archive.infolist())>10000 or sum(i.file_size for i in archive.infolist())>200*1024*1024:raise EditorError('Classeur décompressé trop volumineux.','invalid_upload')
        except zipfile.BadZipFile:raise EditorError('Le fichier n’est pas un classeur .xlsx valide.','invalid_upload')
        with self._mutex,tempfile.TemporaryDirectory(prefix='clair-import-') as folder:
            stage=Path(folder);self._snapshot(stage,expected_revision);before=_saved_data(stage)
            uploaded=stage/'upload.xlsx';uploaded.write_bytes(blob)
            import openpyxl
            try:
                workbook=openpyxl.load_workbook(uploaded,read_only=True,data_only=True)
                missing=[name for name in dataset.SHEETS if name not in workbook.sheetnames];workbook.close()
            except Exception as error:raise EditorError('Impossible de lire ce classeur .xlsx.','invalid_upload') from error
            if missing:raise EditorError('Importer le classeur complet avec les 7 feuilles. Feuilles absentes : '+', '.join(missing),'incomplete_workbook')
            dry=dataset.import_excel(uploaded,apply=False,root=stage)
            dataset.import_excel(uploaded,apply=True,root=stage)
            dry.setdefault('pending_input_changes',{})
            return self._store_preview(stage,before,expected_revision,dry,kind='import',excel=True)

    def apply(self,preview_id):
        with self._mutex,dataset._lock(self.root):
            self._expire();preview=self.previews.get(preview_id)
            if not preview:raise EditorError('Cet aperçu a expiré ou a déjà été appliqué. Créez un nouvel aperçu.','preview_expired',409)
            self._check_revision(preview['revision'])
            dataset._transaction(self.root,preview['files'])
            del self.previews[preview_id]
            result={**copy.deepcopy(preview['payload']),'applied':True,'revision':dataset.revision(self.root)}
            try:
                generated,report=prepare_data.generate(dataset._source(self.root),self.root)
                changes=prepare_data.apply_generated(self.root,generated)
                result.update(generated=True,generated_files={key:len(value) for key,value in changes.items()})
            except Exception as error:
                result.update(generated=False,generation_error='Les données sont enregistrées, mais les fiches n’ont pas été régénérées : '+str(error))
            return result

    def export_csv_zip(self):
        with self._mutex,dataset._lock(self.root):
            data=_saved_data(self.root);out=io.BytesIO()
            with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as archive:
                for path,blob in dataset._csv_bytes(data).items():archive.writestr(Path(path).name,blob)
            return out.getvalue()

    def export_xlsx(self):
        with self._mutex,tempfile.TemporaryDirectory(prefix='clair-export-') as folder:
            stage=Path(folder)
            with dataset._lock(self.root):
                _copy_inputs(self.root,stage);saved=_saved_data(stage)
            # Export persisted CSV only, even if an external Excel import is pending.
            dataset._save(stage,saved,dataset._json(stage/'data/aliases.json',{}),dataset._baseline(stage).get('retired',{}))
            output=stage/'export.xlsx';dataset.export_excel(output,root=stage)
            return output.read_bytes()

class EditorHTTPServer(ThreadingHTTPServer):
    daemon_threads=True
    def server_close(self):
        super().server_close()
        if getattr(self,'_demo_tmp',None):self._demo_tmp.cleanup();self._demo_tmp=None

class EditorHandler(BaseHTTPRequestHandler):
    server_version='ClairEditor/1'
    def log_message(self,format,*args):pass
    def _secure(self,mutating=False):
        if self.client_address[0]!='127.0.0.1':raise EditorError('Accès local uniquement.','forbidden',403)
        host=self.headers.get('Host','');port=self.server.server_address[1]
        if len(self.headers.get_all('Host',[]))!=1 or host not in {f'127.0.0.1:{port}',f'localhost:{port}'}:raise EditorError('Hôte non autorisé.','forbidden_host',403)
        origin=self.headers.get('Origin')
        if origin and origin!=f'http://{host}':raise EditorError('Origine non autorisée.','forbidden_origin',403)
        if mutating:
            if origin!=f'http://{host}':raise EditorError('Origine locale requise.','forbidden_origin',403)
            if not secrets.compare_digest(self.headers.get('X-Clair-Token',''),self.server.service.token):raise EditorError('Jeton de session invalide. Rechargez l’éditeur.','forbidden_token',403)
    def _send(self,status,blob,content_type='application/json; charset=utf-8',filename=None,location=None):
        self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(blob)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        if location:self.send_header('Location',location)
        self.end_headers();self.wfile.write(blob)
    def _json(self,status,value):self._send(status,json.dumps(value,ensure_ascii=False).encode())
    def _error(self,error):
        if isinstance(error,EditorError):self._json(error.status,{'error':str(error),'code':error.code})
        elif isinstance(error,(ValueError,KeyError,TypeError)):self._json(400,{'error':str(error),'code':'invalid_data'})
        else:self._json(500,{'error':'Une erreur interne empêche cette opération. Les données enregistrées doivent être revérifiées.','code':'internal_error'})
    def _body(self):
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:raise EditorError('Taille de requête requise.','invalid_body')
        try:size=int(self.headers['Content-Length'])
        except ValueError:raise EditorError('Taille de requête invalide.','invalid_body')
        if size<0 or size>MAX_BODY:raise EditorError('La requête dépasse la limite de 20 Mo.','body_too_large')
        value=self.rfile.read(size)
        if len(value)!=size:raise EditorError('Requête incomplète.','invalid_body')
        return value
    def do_GET(self):
        try:
            self._secure();url=urlsplit(self.path);query=parse_qs(url.query);get=lambda name,default='':query.get(name,[default])[0];service=self.server.service
            if url.path=='/':self._send(302,b'',location='/editor/');return
            if url.path in STATIC:
                filename,kind=STATIC[url.path];path=service.assets_root/filename
                if not path.is_file() or path.is_symlink():raise EditorError('Interface locale introuvable.','not_found',404)
                self._send(200,path.read_bytes(),kind);return
            if url.path=='/api/state':self._json(200,service.state())
            elif url.path=='/api/rows':self._json(200,service.rows(get('table'),get('q'),get('page','1'),get('page_size','40')))
            elif url.path=='/api/related':self._json(200,service.related(get('table'),get('id')))
            elif url.path=='/api/export.xlsx':self._send(200,service.export_xlsx(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','programme.xlsx')
            elif url.path=='/api/export.csv.zip':self._send(200,service.export_csv_zip(),'application/zip','clair-csv.zip')
            else:raise EditorError('Ressource introuvable.','not_found',404)
        except Exception as error:self._error(error)
    def do_POST(self):
        try:
            self._secure(mutating=True);url=urlsplit(self.path);body=self._body();service=self.server.service
            if url.path=='/api/import-preview':
                query=parse_qs(url.query);result=service.import_preview(body,query.get('filename',[''])[0],self.headers.get('X-Clair-Revision'))
            else:
                try:payload=json.loads(body)
                except (ValueError,UnicodeError):raise EditorError('JSON invalide.','invalid_json')
                if not isinstance(payload,dict):raise EditorError('Un objet JSON est requis.','invalid_json')
                if url.path=='/api/preview':result=service.preview(payload.get('operations'),payload.get('expected_revision'))
                elif url.path=='/api/apply':
                    if set(payload)!={'preview_id'} or not isinstance(payload.get('preview_id'),str):raise EditorError('L’application attend uniquement preview_id.','invalid_request')
                    result=service.apply(payload['preview_id'])
                else:raise EditorError('Ressource introuvable.','not_found',404)
            self._json(200,result)
        except Exception as error:self._error(error)
    def do_OPTIONS(self):self._json(403,{'error':'Les appels depuis un autre site ne sont pas autorisés.','code':'forbidden_origin'})

def make_server(root=ROOT,port=0,demo=False,assets_root=None):
    root=Path(root).resolve();temporary=None
    if demo:
        temporary=tempfile.TemporaryDirectory(prefix='clair-demo-');stage=Path(temporary.name)
        with dataset._lock(root):_copy_inputs(root,stage,documents=True)
        root=stage
    try:
        service=EditorService(root,demo=demo,assets_root=assets_root)
        server=EditorHTTPServer(('127.0.0.1',int(port)),EditorHandler);server.service=service;server.csrf_token=service.token;server._demo_tmp=temporary
        return server
    except Exception:
        if temporary:temporary.cleanup()
        raise

def create_server(root=ROOT,host='127.0.0.1',port=0,demo=False,assets_root=None):
    if host!='127.0.0.1':raise ValueError('L’éditeur accepte uniquement une écoute sur 127.0.0.1.')
    return make_server(root,port=port,demo=demo,assets_root=assets_root)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--port',type=int,default=int(os.environ.get('PORT','8765')));parser.add_argument('--no-open',action='store_true');parser.add_argument('--demo',action='store_true')
    # Local development runners pass these flags; the listener always stays on loopback.
    parser.add_argument('--host',choices=['127.0.0.1'],default='127.0.0.1')
    parser.add_argument('--strictPort',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args();server=make_server(args.root,port=args.port,demo=args.demo)
    url=f'http://127.0.0.1:{server.server_address[1]}/editor/'
    print(('Éditeur de démonstration — copie isolée : ' if args.demo else 'Éditeur local : ')+url,flush=True)
    if not args.no_open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()

if __name__=='__main__':main()
