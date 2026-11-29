import sys,unittest,tempfile,json,copy,csv,io
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dataset as ds
from prepare_data import SHEETS
import openpyxl

class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        (self.root/'config.json').write_text(json.dumps({'source':'data/source/programme.xlsx'}))
        self.rows={
          'Mesures':[{'ID mesure':'M-001','Mesure':'Une mesure','Thématique':'Santé','Valeur cible':2},{'ID mesure':'M-002','Mesure':'Une autre mesure','Thématique':'Santé','Valeur cible':None}],
          'Sources':[{'ID source':'SRC-001','Titre':'Un document'},{'ID source':'SRC-002','Titre':'Second document'}],
          'Preuves':[{'ID preuve':'P-001','ID mesure':'M-001','ID source':'SRC-001','Fait établi':'Texte; avec "guillemets"\net deux lignes.'}],
          'Bilan':[{'ID mesure':'M-001','Verdict':'Tenu','Justification':'Justification','Limites ou incertitudes':None,'Preuves retenues':'P-001','Toutes les sources du bilan':'SRC-001'}],
          'Citations':[{'ID mesure':'M-001','ID source':'SRC-001','Citation exacte':'Une citation'}],
          'Méthode':[{'Rubrique':'A','Convention':'B'}],
          'Par thématique':[{'Thématique':'Santé','ID mesure':'M-001'}]}
        self.excel(self.root/'data/source/programme.xlsx',self.rows);ds.sync(self.root)
    def excel(self,path,data):
        path.parent.mkdir(parents=True,exist_ok=True);w=openpyxl.Workbook();w.remove(w.active)
        for name,rows in data.items():
            s=w.create_sheet(name);fields=ds._fields(name,rows);s.append(fields)
            for r in rows:s.append([r.get(k) for k in fields])
        w.save(path)
    def edit(self,ops,apply=True,**kwargs):return ds.apply_operations(ops,apply=apply,root=self.root,**kwargs)
    def test_csv_round_trip_and_noop(self):
        data=ds.read_csv(self.root)
        self.assertEqual(data['Preuves'][0]['Fait établi'],self.rows['Preuves'][0]['Fait établi'])
        rev=ds.revision(self.root);stamp=(self.root/'data/csv/mesures.csv').stat().st_mtime_ns
        result=ds.sync(self.root);self.assertEqual(rev,result['revision']);self.assertEqual(stamp,(self.root/'data/csv/mesures.csv').stat().st_mtime_ns)
        self.assertEqual(result['changes']['mesures']['unchanged'],2)
    def test_preview_does_not_write(self):
        rev=ds.revision(self.root)
        r=self.edit([{'action':'update','table':'mesures','id':'M-001','changes':{'Mesure':'Nouveau titre'}}],apply=False)
        self.assertFalse(r['applied']);self.assertEqual(rev,ds.revision(self.root));self.assertEqual(r['changes']['mesures']['modified'],['M-001'])
    def test_add_update_delete(self):
        self.edit([{'action':'add','table':'mesures','row':{'ID mesure':'M-003','Mesure':'Troisième','Thématique':'École'}}])
        self.edit([{'action':'update','table':'mesures','id':'M-003','changes':{'Mesure':'Troisième bis'}}])
        self.assertEqual(ds.get_rows('mesures','Troisième bis',root=self.root)['total'],1)
        self.edit([{'action':'delete','table':'mesures','id':'M-003'}]);self.assertEqual(ds.get_rows('mesures','Troisième',root=self.root)['total'],0)
        with self.assertRaisesRegex(ValueError,'historique'):self.edit([{'action':'add','table':'mesures','row':{'ID mesure':'M-003','Mesure':'Autre identité','Thématique':'École'}}])
    def test_rename_measure_references_and_chain(self):
        result=self.edit([{'action':'update','table':'mesures','id':'M-001','changes':{'ID mesure':'M-009'}}])
        self.assertEqual(result['changes']['mesures']['renamed'],{'M-001':'M-009'})
        data=ds.read_csv(self.root)
        for table in ['Bilan','Preuves','Citations','Par thématique']:self.assertEqual(data[table][0]['ID mesure'],'M-009')
        self.edit([{'action':'update','table':'mesures','id':'M-009','changes':{'ID mesure':'M-010'}}])
        self.assertEqual(json.loads((self.root/'data/aliases.json').read_text())['Mesures']['M-001'],'M-010')
        self.assertEqual(ds.sync(self.root)['changes']['mesures']['renamed'],{})
    def test_rename_source_and_proof_cross_references(self):
        self.edit([{'action':'update','table':'sources','id':'SRC-001','changes':{'ID source':'SRC-009'}}])
        self.edit([{'action':'update','table':'preuves','id':'P-001','changes':{'ID preuve':'P-009'}}])
        data=ds.read_csv(self.root);self.assertEqual(data['Bilan'][0]['Preuves retenues'],'P-009');self.assertEqual(data['Bilan'][0]['Toutes les sources du bilan'],'SRC-009')
        self.assertEqual(data['Preuves'][0]['ID source'],'SRC-009')
    def test_ambiguous_rename_fails(self):
        self.edit([{'action':'add','table':'mesures','row':{'ID mesure':'M-003','Mesure':'Une autre mesure','Thématique':'Santé'}}])
        rev=ds.revision(self.root)
        with self.assertRaisesRegex(ValueError,'ambigu'):self.edit([
          {'action':'update','table':'mesures','id':'M-002','changes':{'ID mesure':'M-020'}},
          {'action':'update','table':'mesures','id':'M-003','changes':{'ID mesure':'M-030'}}])
        self.assertEqual(rev,ds.revision(self.root))
    def test_deletion_cascade_and_atomic_failure(self):
        rev=ds.revision(self.root)
        with self.assertRaisesRegex(ValueError,'mesure inconnue'):self.edit([{'action':'delete','table':'mesures','id':'M-001'}])
        self.assertEqual(rev,ds.revision(self.root))
        self.edit([{'action':'delete','table':'mesures','id':'M-001','cascade':True}])
        data=ds.read_csv(self.root);self.assertEqual(data['Preuves'],[]);self.assertEqual(len(data['Sources']),2)
    def test_revision_guard(self):
        with self.assertRaisesRegex(ValueError,'Révision périmée'):self.edit([],expected_revision='stale')
    def test_excel_changed_and_csv_conflict(self):
        rows=copy.deepcopy(self.rows);rows['Mesures'][0]['Mesure']='Titre Excel';self.excel(self.root/'data/source/programme.xlsx',rows)
        p=self.root/'data/csv/mesures.csv';p.write_text(p.read_text().replace('Une autre mesure','Titre CSV'))
        with self.assertRaisesRegex(ValueError,'Conflit'):ds.sync(self.root)
    def test_excel_rename_without_fk_changes(self):
        rows=copy.deepcopy(self.rows);rows['Mesures'][0]['ID mesure']='M-100';self.excel(self.root/'data/source/programme.xlsx',rows)
        result=ds.sync(self.root);self.assertEqual(result['changes']['mesures']['renamed'],{'M-001':'M-100'})
        self.assertEqual(ds.read_csv(self.root)['Preuves'][0]['ID mesure'],'M-100')
    def test_export_reimport_no_semantic_change(self):
        path=self.root/'export.xlsx';ds.export_excel(path,root=self.root);before=ds.read_csv(self.root)
        result=ds.import_excel(path,apply=True,root=self.root)
        self.assertEqual(before,ds.read_csv(self.root));self.assertFalse(any(v['modified'] for v in result['changes'].values()))
    def test_unknown_column_fails(self):
        with self.assertRaisesRegex(ValueError,'colonnes inconnues'):self.edit([{'action':'update','table':'mesures','id':'M-001','changes':{'Verict':'Tenu'}}])

if __name__=='__main__':unittest.main()
