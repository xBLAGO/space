"""Standalone evidence checker; reads JSON/files only, imports no BLAGO runtime."""
import argparse,hashlib,json
from pathlib import Path

def verify(root):
    manifest=json.loads((root/'manifest.json').read_text());assert manifest['schema']=='personal025-evidence-1'
    for name,digest in manifest['files'].items():
        path=(root/name).resolve();assert path.is_relative_to(root.resolve()) and path.is_file(),name
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,name
    browser=json.loads((root/'browser/report.json').read_text());assert {x['width'] for x in browser['results']}=={360,1280}
    for row in browser['results']:
        assert row['status']=='PASS' and not row['errors']
        assert (root/f"browser/memory-{row['width']}.png").stat().st_size>1000
    cold=json.loads((root/'restart.json').read_text());assert cold['status']=='PASS' and cold['distinct_processes'] and cold['same_selected_memory'] and cold['replay_no_duplicate']
    return {'status':'PASS','scope':'bundle consistency, browser status and restart invariants; not independent execution or human review','files':len(manifest['files'])}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('bundle',type=Path);args=p.parse_args();print(json.dumps(verify(args.bundle)))
