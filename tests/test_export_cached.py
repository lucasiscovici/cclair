import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import dataset
import export_cached as exporter

class CachedExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        (self.root/'config.json').write_text(json.dumps({'source':'data/source/programme.xlsx'}))
        source=self.root/'data/source/programme.xlsx';source.parent.mkdir(parents=True);source.write_bytes(b'untouched original source')
        rows={name:[] for name in dataset.SHEETS}
        rows['Mesures']=[{'ID mesure':'M-001','Mesure':'Une mesure','Thématique':'Santé'}]
        dataset._save(self.root,dataset._normalize(rows),{}, {})
    def test_cache_reuse_then_changed_data_regeneration(self):
        real=dataset.export_excel
        with patch.object(dataset,'export_excel',wraps=real) as generate:
            first=exporter.export_cached(root=self.root)
            old=Path(first['output']).read_bytes()
            second=exporter.export_cached(root=self.root)
            self.assertEqual(first['status'],'generated');self.assertEqual(second['status'],'reused')
            self.assertEqual(generate.call_count,1)
            self.assertEqual(old,Path(second['output']).read_bytes())
            dataset.apply_operations([{'action':'update','table':'mesures','id':'M-001','changes':{'Mesure':'Titre modifié'}}],apply=True,root=self.root)
            third=exporter.export_cached(root=self.root)
            self.assertEqual(third['status'],'generated');self.assertNotEqual(third['fingerprint'],first['fingerprint'])
            self.assertEqual(generate.call_count,2)
    def test_dependency_change_invalidates_cache(self):
        first=exporter.export_cached(root=self.root)
        (self.root/'requirements.txt').write_text('openpyxl==3.1.5\n')
        second=exporter.export_cached(root=self.root)
        self.assertEqual(second['status'],'generated');self.assertNotEqual(first['fingerprint'],second['fingerprint'])
    def test_corrupt_cache_regenerates_and_protects_source(self):
        first=exporter.export_cached(root=self.root)
        cache=self.root/'.cache/exports'/f'{first["fingerprint"]}.xlsx';cache.write_bytes(b'broken')
        self.assertEqual(exporter.export_cached(root=self.root)['status'],'generated')
        before=(self.root/'data/source/programme.xlsx').read_bytes()
        with self.assertRaisesRegex(ValueError,'en dehors'):exporter.export_cached('data/source/programme.xlsx',root=self.root)
        self.assertEqual(before,(self.root/'data/source/programme.xlsx').read_bytes())
    def test_unsynced_changes_do_not_publish(self):
        first=exporter.export_cached(root=self.root);before=Path(first['output']).read_bytes()
        csv=self.root/'data/csv/mesures.csv';csv.write_text(csv.read_text().replace('Une mesure','Autre mesure'))
        with self.assertRaisesRegex(ValueError,'non synchronisées'):exporter.export_cached(root=self.root)
        self.assertEqual(before,Path(first['output']).read_bytes())

if __name__=='__main__':unittest.main()
