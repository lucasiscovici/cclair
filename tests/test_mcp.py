"""Exercise the MCP wire protocol against a disposable checkout, never live data."""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HAS_MCP=importlib.util.find_spec('mcp') is not None

def result_json(result):
    if result.isError:
        raise AssertionError(str(result.content))
    return result.structuredContent or json.loads(next(c.text for c in result.content if c.type=='text'))

@unittest.skipUnless(HAS_MCP, 'Installer requirements-mcp.txt pour les tests MCP optionnels')
class MCPProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_tools_preview_and_revision_guard(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            shutil.copy2(ROOT/'config.json',root/'config.json')
            shutil.copytree(ROOT/'data',root/'data',ignore=shutil.ignore_patterns('exports'))
            before={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}
            params=StdioServerParameters(command=sys.executable,args=[str(ROOT/'scripts/mcp_server.py'),'--root',str(root)],cwd=str(ROOT))
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as client:
                    initialized=await client.initialize()
                    self.assertEqual(initialized.serverInfo.name,'Clair data')
                    tools=await client.list_tools()
                    names={t.name for t in tools.tools}
                    self.assertTrue({'clair_schema','clair_rows','clair_preview_changes','clair_apply_changes','clair_export_excel'}<=names)
                    schemas=result_json(await client.call_tool('clair_schema',{}))
                    self.assertIn('mesures',schemas['tables'])
                    readback=result_json(await client.call_tool('clair_rows',{'table':'mesures','limit':1}))
                    row=readback['rows'][0];mid=row['ID mesure']
                    ops=[{'action':'update','table':'mesures','id':mid,'changes':{'Mesure':row['Mesure']+' (test temporaire)'}}]
                    preview=result_json(await client.call_tool('clair_preview_changes',{'operations':ops}))
                    self.assertFalse(preview['applied'])
                    self.assertTrue(preview['revision'])
                    rejected=await client.call_tool('clair_apply_changes',{'operations':ops,'expected_revision':'revision-perimee'})
                    self.assertTrue(rejected.isError)
                    after_preview={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file() and not p.name.endswith('.lock')}
                    self.assertEqual({k:v for k,v in before.items() if not k.endswith('.lock')},after_preview)
                    applied=result_json(await client.call_tool('clair_apply_changes',{'operations':ops,'expected_revision':preview['revision']}))
                    self.assertTrue(applied['applied'])
                    new=result_json(await client.call_tool('clair_rows',{'table':'mesures','query':mid,'limit':200}))
                    self.assertEqual(next(r for r in new['rows'] if r['ID mesure']==mid)['Mesure'],ops[0]['changes']['Mesure'])
                    exported=result_json(await client.call_tool('clair_export_excel',{'filename':'test-export.xlsx'}))
                    self.assertTrue((root/exported['path']).is_file())
                    invalid=await client.call_tool('clair_export_excel',{'filename':'../../outside.xlsx'})
                    self.assertTrue(invalid.isError)
                    resources=await client.list_resources()
                    self.assertTrue({'clair://guide','clair://schema'}<={str(r.uri).rstrip('/') for r in resources.resources})

if __name__=='__main__':unittest.main()
