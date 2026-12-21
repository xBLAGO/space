"""Repository status metadata only. Never read untracked files or print their contents."""
import hashlib
import re
import subprocess

def repository_status():
 raw=subprocess.check_output(['git','status','--porcelain=v1','-z','--untracked-files=all']).decode('utf-8','replace').split('\0')
 items=[];i=0
 while i<len(raw):
  row=raw[i];i+=1
  if not row:continue
  status,path=row[:2],row[3:]
  # A filename can itself contain a credential; do not expose such names.
  if re.search(r'hf_[A-Za-z0-9]{12,}|sk-[A-Za-z0-9_-]{12,}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',path):
   path='[redacted-name-sha256:'+hashlib.sha256(path.encode()).hexdigest()+']'
  items.append({'status':status,'path':path})
  if 'R'in status or'C'in status:i+=1
 return {'working_tree_dirty':bool(items),'paths':items,
         'untracked_package_metadata_only':bool(items)and all(x['status']=='??'and'.egg-info/'in x['path']for x in items)}
