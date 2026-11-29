import copy,csv,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dataset
import mandates
import prepare_data

class MandatesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.meta={'id':'ville-a-2020-2026','title':'Ville A — 2020–2026','person':'Camille Martin','office':'Maire','territory':'Ville A','startYear':2020,'endYear':2026,'assessmentDate':'','description':''}
    def create(self,id=None):
        metadata={**self.meta,**({'id':id} if id else {})};mandates.create_mandate(self.root,metadata)
        return mandates.resolve(self.root,metadata['id'])
    def test_creation_empty_full_headers_and_generation(self):
        bundle=self.create();self.assertEqual(mandates.resolve(self.root),bundle)
        self.assertEqual(mandates.catalog(self.root)['defaultMandat'],self.meta['id'])
        self.assertEqual(mandates.list_mandates(self.root),[self.meta])
        self.assertEqual(set(dataset.read_csv(bundle)),set(dataset.SHEETS))
        self.assertTrue(all(not rows for rows in dataset.read_csv(bundle).values()))
        self.assertEqual(dataset.schema(bundle)['tables']['sources']['fields'],mandates.DEFAULT_HEADERS['Sources'])
        self.assertIn('Sous-thème',dataset.schema(bundle)['tables']['mesures']['fields'])
        state=json.loads((bundle/'data/input-state.json').read_text());self.assertEqual(state['version'],2)
        files,report=prepare_data.generate(bundle);self.assertEqual(report['chunks'],0);self.assertEqual(report['mandateId'],self.meta['id'])
        self.assertEqual(json.loads(files['data/normalized/site.json'])['sheets']['Mesures'],[])
    def test_template_preserves_additional_headers(self):
        first=self.create();path=first/'data/csv/mesures.csv'
        path.write_text(path.read_text().rstrip('\n')+';Champ personnalisé\n')
        dataset.sync(first);second=self.create('depute-a-2024-2029')
        self.assertIn('Champ personnalisé',dataset.schema(second)['tables']['mesures']['fields'])
        dataset.apply_operations([{'action':'add','table':'mesures','row':{'ID mesure':'M-001','Mesure':'Test','Thématique':'Santé','Champ personnalisé':'Disponible'}}],apply=True,root=second)
        self.assertEqual(dataset.read_csv(second)['Mesures'][0]['Champ personnalisé'],'Disponible')
    def test_identical_ids_and_rename_delete_are_isolated(self):
        first=self.create();second=self.create('region-b-2021-2028')
        ops=[{'action':'add','table':'mesures','row':{'ID mesure':'M-001','Mesure':'Même engagement','Thématique':'Mobilité'}},
             {'action':'add','table':'sources','row':{'ID source':'SRC-001','Titre':'Même titre'}},
             {'action':'add','table':'preuves','row':{'ID preuve':'P-001','ID mesure':'M-001','ID source':'SRC-001','Fait établi':'Un constat'}}]
        for bundle in (first,second):dataset.apply_operations(ops,apply=True,root=bundle)
        second_rev=dataset.revision(second);second_files={p.name:p.read_bytes() for p in (second/'data/csv').glob('*.csv')}
        dataset.apply_operations([{'action':'update','table':'mesures','id':'M-001','changes':{'ID mesure':'M-002'}}],apply=True,root=first)
        dataset.apply_operations([{'action':'delete','table':'mesures','id':'M-002','cascade':True}],apply=True,root=first)
        self.assertEqual(dataset.read_csv(first)['Mesures'],[]);self.assertEqual(dataset.read_csv(second)['Preuves'][0]['ID mesure'],'M-001')
        self.assertEqual(dataset.revision(second),second_rev)
        self.assertEqual(second_files,{p.name:p.read_bytes() for p in (second/'data/csv').glob('*.csv')})
        self.assertEqual(json.loads((second/'data/aliases.json').read_text())['Mesures'],{})
    def test_metadata_revision_guard_and_nullable_end(self):
        first=self.create();revision=dataset.revision(first)
        index=mandates.catalog(self.root);index['mandats'][0]['description']='Texte corrigé'
        (self.root/'mandats/index.json').write_text(json.dumps(index))
        self.assertNotEqual(dataset.revision(first),revision)
        with self.assertRaisesRegex(ValueError,'Révision périmée'):dataset.apply_operations([],apply=True,expected_revision=revision,root=first)
        item=mandates.create_mandate(self.root,{**self.meta,'id':'mandat-en-cours','endYear':None})
        self.assertIsNone(item['endYear'])
    def test_legacy_resolution_and_unknown_ids(self):
        self.assertEqual(mandates.resolve(self.root),self.root);self.assertEqual(mandates.list_mandates(self.root),[])
        with self.assertRaisesRegex(ValueError,'catalogue'):mandates.resolve(self.root,'unknown')
        self.create()
        with self.assertRaisesRegex(ValueError,'inconnu'):mandates.resolve(self.root,'unknown')
    def test_invalid_metadata_duplicate_and_path_exclusions(self):
        self.create()
        for changes in ({'id':'../outside'},{'id':'/tmp/outside'},{'id':'UPPER'},{'endYear':2019},{'startYear':True},{'title':''},{'office':'x'*201},{'assessmentDate':'2024-02-31'},{'unknown':'value'}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):mandates.create_mandate(self.root,{**self.meta,'id':'new-mandate',**changes})
        with self.assertRaisesRegex(ValueError,'déjà utilisé'):self.create()
        for name in ('../outside','/tmp/outside','a/b'):
            with self.assertRaises(ValueError):mandates.resolve(self.root,name)
        self.assertEqual(len(mandates.list_mandates(self.root)),1)
    def test_symlink_bundle_data_and_catalog_are_rejected(self):
        bundle=self.create();data=bundle/'data';data.rename(bundle/'real-data');data.symlink_to(bundle/'real-data',target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symbolique'):mandates.resolve(self.root)
        data.unlink();(bundle/'real-data').rename(data)
        bundle.rename(bundle.with_name('original'));bundle.symlink_to(bundle.with_name('original'),target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symbolique'):mandates.resolve(self.root)
        index=self.root/'mandats/index.json';index.rename(index.with_name('real-index.json'));index.symlink_to(index.with_name('real-index.json'))
        with self.assertRaisesRegex(ValueError,'symbolique'):mandates.catalog(self.root)
    def test_creation_rolls_back_when_catalog_write_fails(self):
        original=dataset._transaction
        def transaction(root,files):
            if 'mandats/index.json' in files:raise OSError('simulated disk failure')
            return original(root,files)
        with patch.object(dataset,'_transaction',side_effect=transaction),self.assertRaises(OSError):self.create()
        self.assertEqual(mandates.list_mandates(self.root),[])
        self.assertFalse((self.root/'mandats'/self.meta['id']).exists())
        self.assertFalse(list((self.root/'mandats').glob('.new-mandate-*')))

if __name__=='__main__':unittest.main()
