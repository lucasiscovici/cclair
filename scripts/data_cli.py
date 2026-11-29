#!/usr/bin/env python3
"""Simple validated editor for Clair. Writes require --apply."""
import argparse,json
from pathlib import Path
import dataset

def main():
    ap=argparse.ArgumentParser(description=__doc__);commands=ap.add_subparsers(dest='command',required=True)
    commands.add_parser('sync',help='Synchroniser Excel/CSV et reconnaître les renommages exacts')
    commands.add_parser('schema',help='Lister tables, colonnes et clés')
    commands.add_parser('revision',help='Empreinte pour éviter une écriture concurrente')
    show=commands.add_parser('show');show.add_argument('table');show.add_argument('--query',default='');show.add_argument('--limit',type=int,default=50)
    edit=commands.add_parser('edit');edit.add_argument('--operations',required=True,type=Path);edit.add_argument('--apply',action='store_true');edit.add_argument('--expected-revision')
    imp=commands.add_parser('import-excel');imp.add_argument('path',type=Path);imp.add_argument('--apply',action='store_true')
    exp=commands.add_parser('export-excel');exp.add_argument('path',type=Path)
    a=ap.parse_args()
    if a.command=='sync':result=dataset.sync()
    elif a.command=='schema':result=dataset.schema()
    elif a.command=='revision':result={'revision':dataset.revision()}
    elif a.command=='show':result=dataset.get_rows(a.table,a.query,a.limit)
    elif a.command=='edit':
        operations=json.loads(a.operations.read_text(encoding='utf-8'))
        result=dataset.apply_operations(operations,apply=a.apply,expected_revision=a.expected_revision)
    elif a.command=='import-excel':result=dataset.import_excel(a.path,apply=a.apply)
    elif a.command=='export-excel':result=dataset.export_excel(a.path)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError) as e:raise SystemExit(str(e))
