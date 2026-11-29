#!/usr/bin/env python3
"""Export canonical CSV to Excel, reusing the exact workbook when inputs are unchanged."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import zipfile
import openpyxl
import dataset

ROOT=dataset.ROOT

def fingerprint(root=ROOT):
    root=Path(root)
    inputs={}
    for slug,_ in sorted(dataset.SHEETS.values()):
        path=root/'data/csv'/f'{slug}.csv'
        if not path.is_file():raise ValueError('CSV absent : lancer python scripts/data_cli.py sync avant l’export.')
        inputs[f'csv/{slug}.csv']=hashlib.sha256(path.read_bytes()).hexdigest()
    for name in ('dataset.py','prepare_data.py','export_cached.py'):
        inputs[f'scripts/{name}']=hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
    requirements=root/'requirements.txt'
    inputs['requirements.txt']=hashlib.sha256(requirements.read_bytes()).hexdigest() if requirements.exists() else None
    inputs['openpyxl_version']=openpyxl.__version__
    return hashlib.sha256(json.dumps(inputs,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def _valid_workbook(path):
    if not path.is_file() or path.is_symlink():return False
    try:
        with zipfile.ZipFile(path) as archive:
            return '[Content_Types].xml' in archive.namelist() and 'xl/workbook.xml' in archive.namelist() and archive.testzip() is None
    except (OSError,zipfile.BadZipFile):return False

def _atomic_copy(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=target.name+'.',suffix='.tmp',dir=target.parent)
    os.close(fd)
    try:
        shutil.copyfile(source,name)
        os.replace(name,target)
    finally:Path(name).unlink(missing_ok=True)

def export_cached(output=None,root=ROOT):
    root=Path(root).resolve();output=Path(output) if output else root/'build/exports/programme.xlsx'
    if not output.is_absolute():output=root/output
    output=output.resolve()
    protected=[(root/'data/source').resolve(),(root/'data/csv').resolve()]
    if output.suffix.lower()!='.xlsx' or any(output.is_relative_to(folder) for folder in protected):
        raise ValueError('Exporter vers un fichier .xlsx en dehors des sources et des CSV, par exemple build/exports/programme.xlsx.')
    with dataset._lock(root):
        state=dataset._json(root/'data/input-state.json',{})
        if state.get('excelSha256')!=dataset._sha(dataset._source(root)) or state.get('csvSha256')!=dataset._csv_hash(root):
            raise ValueError('Données non synchronisées : lancer python scripts/data_cli.py sync avant l’export.')
        key=fingerprint(root);cache=root/'.cache/exports'/f'{key}.xlsx'
        if output==cache.resolve():raise ValueError('Le fichier de sortie doit être distinct du cache.')
        reused=_valid_workbook(cache)
        if not reused:
            cache.parent.mkdir(parents=True,exist_ok=True)
            fd,name=tempfile.mkstemp(prefix=key+'.',suffix='.xlsx',dir=cache.parent);os.close(fd)
            temp=Path(name)
            try:
                dataset.export_excel(temp,root=root)
                if not _valid_workbook(temp):raise ValueError('L’export Excel produit est invalide.')
                os.replace(temp,cache)
            finally:temp.unlink(missing_ok=True)
        _atomic_copy(cache,output)
    return {'status':'reused' if reused else 'generated','fingerprint':key,'output':str(output)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Par défaut : build/exports/programme.xlsx')
    args=parser.parse_args()
    print(json.dumps(export_cached(args.output),ensure_ascii=False))

if __name__=='__main__':
    try:main()
    except ValueError as error:raise SystemExit(str(error))
