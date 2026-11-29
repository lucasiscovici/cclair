"""HTTP integration tests for the local editor, using only temporary fixtures."""
from __future__ import annotations
import copy
import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.parse
import zipfile
from pathlib import Path
import openpyxl

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import dataset as ds
import editor_server


def workbook_bytes(rows):
    workbook=openpyxl.Workbook();workbook.remove(workbook.active)
    for name,items in rows.items():
        sheet=workbook.create_sheet(name);fields=ds._fields(name,items);sheet.append(fields)
        for item in items:sheet.append([item.get(field) for field in fields])
    stream=io.BytesIO();workbook.save(stream);return stream.getvalue()


def fixture(root):
    (root/'config.json').write_text(json.dumps({'source':'data/source/programme.xlsx','example':False,'inputFormat':'csv'}))
    rows={
      'Mesures':[
        {'ID mesure':'M-001','Mesure':'Élargir la télémédecine','Thématique':'Santé'},
        {'ID mesure':'M-002','Mesure':'Développer les écoles','Thématique':'Éducation'}],
      'Sources':[{'ID source':'SRC-001','Titre':'Une source partagée'},{'ID source':'SRC-002','Titre':'Une seconde source'}],
      'Preuves':[
        {'ID preuve':'P-001','ID mesure':'M-001','ID source':'SRC-001','Fait établi':'Texte; avec "guillemets"\net deux lignes.'},
        {'ID preuve':'P-002','ID mesure':'M-002','ID source':'SRC-001','Fait établi':'Une preuve de la seconde mesure'}],
      'Bilan':[
        {'ID mesure':'M-001','Verdict':'Tenu','Justification':'Une justification','Limites ou incertitudes':'Une réserve','Preuves retenues':'P-001','Toutes les sources du bilan':'SRC-001'},
        {'ID mesure':'M-002','Verdict':'Partiellement tenu','Justification':'Autre justification','Limites ou incertitudes':None,'Preuves retenues':'P-002','Toutes les sources du bilan':'SRC-001'}],
      'Citations':[
        {'ID mesure':'M-001','ID source':'SRC-001','Citation exacte':'Une citation'},
        {'ID mesure':'M-002','ID source':'SRC-001','Citation exacte':'Une autre citation'}],
      'Méthode':[{'Rubrique':'Périmètre','Convention':'Conserver les réserves.'}],
      'Par thématique':[{'Thématique':'Santé','ID mesure':'M-001'},{'Thématique':'Éducation','ID mesure':'M-002'}]}
    source=root/'data/source/programme.xlsx';source.parent.mkdir(parents=True);source.write_bytes(workbook_bytes(rows));ds.sync(root)
    return rows


class EditorHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.data=fixture(self.root)
        self.assets=self.root/'editor-assets';self.assets.mkdir();(self.assets/'index.html').write_text('<!doctype html><title>Test editor</title>')
        self.server=editor_server.make_server(self.root,port=0,assets_root=self.assets)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.close_server)
        self.port=self.server.server_address[1];self.origin=f'http://127.0.0.1:{self.port}'
        self.token=self.state()['token']

    def close_server(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)

    def request(self,method,path,payload=None,headers=None,raw=None):
        body=raw if raw is not None else (json.dumps(payload,ensure_ascii=False).encode() if payload is not None else None)
        defaults={}
        if method=='POST':
            defaults={'Origin':self.origin,'X-Clair-Token':getattr(self,'token',''),'Content-Type':'application/json'}
        defaults.update(headers or {})
        connection=http.client.HTTPConnection('127.0.0.1',self.port,timeout=15)
        try:
            connection.request(method,path,body=body,headers=defaults)
            response=connection.getresponse();blob=response.read();status=response.status;ctype=response.getheader('Content-Type','')
            return status,json.loads(blob) if 'application/json' in ctype else blob
        finally:connection.close()

    def ok(self,method,path,payload=None,**kwargs):
        status,result=self.request(method,path,payload,**kwargs);self.assertEqual(status,200,result);return result

    def state(self):return self.ok('GET','/api/state')

    def rows(self,table='mesures',**params):
        if 'query' in params:params['q']=params.pop('query')
        return self.ok('GET','/api/rows?'+urllib.parse.urlencode({'table':table,**params}))

    def preview(self,operations):
        return self.ok('POST','/api/preview',{'operations':operations,'expected_revision':self.state()['revision']})

    def apply(self,preview):return self.ok('POST','/api/apply',{'preview_id':preview['preview_id']})

    def protected_files(self):
        return {str(p.relative_to(self.root)):p.read_bytes() for folder in ('data','content') for p in (self.root/folder).rglob('*') if p.is_file()}

    def update(self,id,title):return [{'action':'update','table':'mesures','id':id,'changes':{'Mesure':title}}]

    def test_state_pagination_and_accent_insensitive_search(self):
        state=self.state();self.assertEqual(len(state['tables']),7);self.assertFalse(state['demo']);self.assertEqual(state['tables']['mesures']['count'],2)
        first=self.rows(page=1,page_size=1);second=self.rows(page=2,page_size=1)
        self.assertEqual(first['total'],2);self.assertEqual(len(first['rows']),1);self.assertNotEqual(first['rows'][0]['ID mesure'],second['rows'][0]['ID mesure'])
        match=self.rows(query='TELEMEDECINE');self.assertEqual(match['total'],1);self.assertEqual(match['rows'][0]['ID mesure'],'M-001')
        self.assertEqual(self.rows(query='introuvable')['total'],0)

    def test_add_update_delete_preview_is_read_only(self):
        before=self.protected_files();rev=self.state()['revision']
        preview=self.preview([{'action':'add','table':'mesures','row':{'ID mesure':'M-003','Mesure':'Une troisième mesure','Thématique':'Santé'}}])
        self.assertEqual(preview['revision'],rev);self.assertEqual(before,self.protected_files());self.assertEqual(preview['changes']['mesures']['added'],['M-003'])
        applied=self.apply(preview);self.assertTrue(applied['generated']);self.assertEqual(self.rows(query='M-003')['total'],1)
        generated=json.loads((self.root/'data/normalized/mesures.json').read_text())
        self.assertTrue(any(r['ID mesure']=='M-003' for r in generated))
        self.assertIn('Une troisième mesure',(self.root/'content/mesures/M-003.md').read_text())
        preview=self.preview(self.update('M-003','Une mesure corrigée'));self.apply(preview)
        self.assertEqual(self.rows(query='corrigee')['rows'][0]['Mesure'],'Une mesure corrigée')
        self.apply(self.preview([{'action':'delete','table':'mesures','id':'M-003'}]));self.assertEqual(self.rows(query='M-003')['total'],0)

    def test_preview_cannot_be_replaced_by_tampered_operations(self):
        preview=self.preview(self.update('M-001','Titre approuvé'))
        status,result=self.request('POST','/api/apply',{'preview_id':preview['preview_id'],'operations':self.update('M-001','Titre injecté'),'expected_revision':'autre'})
        if status==400:self.apply(preview)
        else:self.assertEqual(status,200,result)
        self.assertEqual(self.rows(query='M-001')['rows'][0]['Mesure'],'Titre approuvé')
        status,_=self.request('POST','/api/apply',{'preview_id':preview['preview_id']});self.assertNotEqual(status,200)
        status,_=self.request('POST','/api/apply',{'preview_id':'preview-inconnu'});self.assertNotEqual(status,200)

    def test_expired_preview_cannot_be_applied(self):
        preview=self.preview(self.update('M-001','Texte expiré'));before=self.protected_files()
        self.server.service.previews[preview['preview_id']]['expires_at']=0
        status,result=self.request('POST','/api/apply',{'preview_id':preview['preview_id']})
        self.assertEqual(status,409,result);self.assertEqual(result['code'],'preview_expired');self.assertEqual(before,self.protected_files())

    def test_generation_failure_reports_saved_data_without_claiming_generated_success(self):
        from unittest.mock import patch
        preview=self.preview(self.update('M-001','Texte enregistré'))
        with patch.object(editor_server.prepare_data,'generate',side_effect=ValueError('Erreur de génération simulée')):
            result=self.apply(preview)
        self.assertTrue(result['applied']);self.assertFalse(result['generated']);self.assertIn('enregistrées',result['generation_error'])
        self.assertEqual(self.rows(query='M-001')['rows'][0]['Mesure'],'Texte enregistré')

    def test_stale_revision_rejects_preview_and_apply(self):
        preview=self.preview(self.update('M-001','Modification ancienne'))
        self.apply(self.preview(self.update('M-002','Modification concurrente')))
        before=self.protected_files()
        status,_=self.request('POST','/api/apply',{'preview_id':preview['preview_id']});self.assertEqual(status,409)
        status,_=self.request('POST','/api/preview',{'operations':self.update('M-001','Autre texte'),'expected_revision':preview['revision']});self.assertEqual(status,409)
        self.assertEqual(before,self.protected_files())

    def test_exact_identifier_rename_repairs_foreign_keys(self):
        preview=self.preview([{'action':'update','table':'mesures','id':'M-001','changes':{'ID mesure':'M-009'}}])
        self.assertEqual(preview['changes']['mesures']['renamed'],{'M-001':'M-009'});self.apply(preview)
        for name in ('bilans','preuves','citations','thematiques'):
            rows=self.rows(name,page_size=100)['rows']
            self.assertTrue(any(r.get('ID mesure')=='M-009' for r in rows),name)
            self.assertFalse(any(r.get('ID mesure')=='M-001' for r in rows),name)
        aliases=json.loads((self.root/'data/aliases.json').read_text());self.assertEqual(aliases['Mesures']['M-001'],'M-009')

    def test_delete_cascade_requires_opt_in_and_preserves_shared_sources(self):
        before=self.protected_files()
        status,_=self.request('POST','/api/preview',{'operations':[{'action':'delete','table':'mesures','id':'M-001'}],'expected_revision':self.state()['revision']});self.assertEqual(status,400)
        self.assertEqual(before,self.protected_files())
        preview=self.preview([{'action':'delete','table':'mesures','id':'M-001','cascade':True}]);self.apply(preview)
        self.assertEqual(self.rows('sources')['total'],2)
        proof=self.rows('preuves')['rows'];self.assertEqual(len(proof),1);self.assertEqual(proof[0]['ID mesure'],'M-002');self.assertEqual(proof[0]['ID source'],'SRC-001')
        for name in ('bilans','citations','thematiques'):self.assertEqual(self.rows(name)['total'],1)

    def test_excel_and_csv_zip_exports_keep_multiline_values(self):
        self.preview(self.update('M-001','Brouillon non appliqué'))
        excel=self.ok('GET','/api/export.xlsx');workbook=openpyxl.load_workbook(io.BytesIO(excel),read_only=True,data_only=True)
        self.assertEqual(set(workbook.sheetnames),set(self.data))
        measures=list(workbook['Mesures'].values);self.assertEqual(measures[1][measures[0].index('Mesure')],self.data['Mesures'][0]['Mesure'])
        sheet=list(workbook['Preuves'].values);headers=sheet[0]
        self.assertEqual(sheet[1][headers.index('Fait établi')],self.data['Preuves'][0]['Fait établi']);workbook.close()
        archive=zipfile.ZipFile(io.BytesIO(self.ok('GET','/api/export.csv.zip')))
        names=archive.namelist();self.assertEqual(len([n for n in names if n.endswith('.csv')]),7)
        import csv
        name=next(n for n in names if n.split('/')[-1]=='preuves.csv')
        rows=list(csv.DictReader(io.StringIO(archive.read(name).decode('utf-8-sig')),delimiter=';'))
        self.assertEqual(rows[0]['Fait établi'],self.data['Preuves'][0]['Fait établi'])

    def import_preview(self,rows,revision=None):
        return self.request('POST','/api/import-preview?filename=nouveau.xlsx',raw=workbook_bytes(rows),headers={'Content-Type':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','X-Clair-Revision':revision or self.state()['revision']})

    def test_complete_import_preview_and_apply(self):
        updated=copy.deepcopy(self.data);updated['Mesures'][0]['Mesure']='Titre venant du classeur'
        before=self.protected_files();status,preview=self.import_preview(updated);self.assertEqual(status,200,preview);self.assertEqual(before,self.protected_files())
        self.assertEqual(preview['changes']['mesures']['modified'],['M-001']);self.apply(preview)
        self.assertEqual(self.rows(query='M-001')['rows'][0]['Mesure'],'Titre venant du classeur')
        self.assertEqual(self.rows('sources')['total'],2)

    def test_import_requires_complete_workbook_and_current_revision(self):
        incomplete=copy.deepcopy(self.data);del incomplete['Sources'];before=self.protected_files()
        status,_=self.import_preview(incomplete);self.assertEqual(status,400);self.assertEqual(before,self.protected_files())
        changed=copy.deepcopy(self.data);changed['Mesures'][0]['Mesure']='Import périmé';status,preview=self.import_preview(changed);self.assertEqual(status,200)
        self.apply(self.preview(self.update('M-002','Mise à jour concurrente')));before=self.protected_files()
        status,_=self.request('POST','/api/apply',{'preview_id':preview['preview_id']});self.assertEqual(status,409)
        status,_=self.import_preview(changed,revision=preview['revision']);self.assertEqual(status,409)
        self.assertEqual(before,self.protected_files())

    def test_host_origin_token_and_path_boundaries(self):
        status,_=self.request('GET','/api/state',headers={'Host':'attacker.example'});self.assertEqual(status,403)
        payload={'operations':self.update('M-001','Titre malveillant'),'expected_revision':self.state()['revision']}
        for headers in ({'Origin':'https://attacker.example'},{'Origin':'null'},{'X-Clair-Token':'incorrect'},{'X-Clair-Token':''}):
            status,_=self.request('POST','/api/preview',payload,headers=headers);self.assertEqual(status,403,headers)
        for path in ('/../config.json','/%2e%2e/config.json','/data/source/programme.xlsx','/api/export.xlsx?path=../../config.json'):
            status,result=self.request('GET',path)
            if path.startswith('/api/export.xlsx?'):
                # Query parameters must never turn a fixed export endpoint into file access.
                if status==200:self.assertTrue(result.startswith(b'PK'))
                else:self.assertIn(status,(400,404))
            else:self.assertIn(status,(400,403,404),path)
        self.assertEqual(self.rows(query='M-001')['rows'][0]['Mesure'],self.data['Mesures'][0]['Mesure'])

    def test_demo_applies_only_to_its_disposable_copy(self):
        original=self.protected_files();demo=editor_server.make_server(self.root,port=0,demo=True,assets_root=self.assets)
        thread=threading.Thread(target=demo.serve_forever,daemon=True);thread.start()
        port=self.port;token=self.token;origin=self.origin
        try:
            self.port=demo.server_address[1];self.origin=f'http://127.0.0.1:{self.port}';state=self.state();self.token=state['token'];self.assertTrue(state['demo'])
            self.apply(self.preview(self.update('M-001','Texte de démonstration')))
            self.assertEqual(self.rows(query='M-001')['rows'][0]['Mesure'],'Texte de démonstration')
            self.assertEqual(original,self.protected_files())
        finally:
            self.port=port;self.token=token;self.origin=origin;demo.shutdown();demo.server_close();thread.join(timeout=3)

if __name__=='__main__':unittest.main()
