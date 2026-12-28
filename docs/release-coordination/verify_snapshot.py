"""Offline consistency of recorded evidence. Not a current GitHub approval check."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parent
def read(n):return json.loads((ROOT/n).read_text())
def git(*args):return subprocess.check_output(['git',*args],text=True).strip()
def ancestor(a,b):return subprocess.run(['git','merge-base','--is-ancestor',a,b]).returncode==0
def main():
 graph=read('branch-graph.json');obs=read('github-observations.json');review=read('upload-removal-review.json');gates=read('gates.json')
 assert graph['main_sha']==obs['main_sha']==gates['main_sha']=='3c218dc5757879c26b3aec520af3636b2d702715'
 assert graph['guard40_sha']==obs['pr40_sha']==review['head_sha']==gates['guard40_sha']=='5ff156dd1c68195162d32e52c0df6f6778c7f96d'
 for p in graph['prs']:
  assert p['head_ancestor_of_53']==ancestor(p['head_sha'],'006c655d2f5e25c5a254b756c00feb50e5b78bb3')
  assert p['base_ancestor_of_head']==ancestor(p['base_sha'],p['head_sha'])
 for branch in graph['branches']:assert branch['ancestor_of_53']==ancestor(branch['sha'],'006c655d2f5e25c5a254b756c00feb50e5b78bb3')
 assert not graph['guard40_ancestor_of_53'] and not graph['candidate_created']
 assert obs['workflow']['state']=='disabled_manually'
 assert obs['legacy_runs']['total_count']==obs['legacy_runs']['returned']==39 and obs['legacy_runs']['active']==[]
 assert all(c['head_sha']==graph['guard40_sha'] and c['name']=='Release guard / baseline' and c['app_id']==15368 and c['conclusion']=='success' for c in obs['checks'])
 assert obs['reviews']==[] and obs['owner_attestations']==[]
 assert gates['main_merge']==gates['deployment']=='NO-GO'
 assert not git('diff',graph['main_sha'],graph['guard40_sha'],'--','src','Dockerfile','pyproject.toml','deploy')
 workflow=json.loads(git('show',graph['guard40_sha']+':.github/workflows/huggingface-space.yml'))
 assert set(workflow['on'])=={'workflow_dispatch'}
 assert all(s not in json.dumps(workflow) for s in ('HF_TOKEN','huggingface_hub','upload_folder'))
 result={'snapshot_consistency':'PASS','live_settings_rechecked':False,'main_merge':'NO-GO','deployment':'NO-GO','source_graph_nodes':len(graph['prs']),'branches':len(graph['branches'])}
 print(json.dumps(result))
 return result
if __name__=='__main__':main()
