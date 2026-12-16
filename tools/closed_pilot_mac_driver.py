"""Explicit Mac test setup: CPython 3.12.10 SQLite extension, isolated output only.

Uses the already SHA-verified library from tools.build_sqlite. Does not replace
system Python/SQLite or relax runtime_evidence(). Linux uses LD_LIBRARY_PATH.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import ssl
import subprocess
import sysconfig
import urllib.request
import certifi

COMMIT='0cc81280367df838c4b199f8f0378837165071c2'

def build(prefix,sqlite_prefix):
    if platform.system()!='Darwin' or platform.python_version()!='3.12.10':raise ValueError('This setup is pinned to macOS CPython 3.12.10')
    prefix=prefix.resolve();lib=sqlite_prefix.resolve()
    if prefix.exists():raise ValueError('NEW output directory required')
    evidence=json.loads((lib/'build-evidence.json').read_text())
    if hashlib.sha256((lib/'libsqlite3.0.dylib').read_bytes()).hexdigest()!=evidence['library_sha256']:raise ValueError('SQLite library hash mismatch')
    prefix.mkdir(mode=0o700,parents=True);src=prefix/'source';src.mkdir()
    ctx=ssl.create_default_context(cafile=certifi.where())
    def get(url):
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'BLAGO-isolated-test-build'}),context=ctx,timeout=60) as r:return r.read()
    provenance={}
    for suffix in ('','/clinic'):
        folder=src/suffix.lstrip('/');folder.mkdir(exist_ok=True)
        rows=json.loads(get('https://api.github.com/repos/python/cpython/contents/Modules/_sqlite'+suffix+'?ref='+COMMIT))
        for row in rows:
            if row['type']!='file' or not row['name'].endswith(('.c','.h')):continue
            data=get(row['download_url'])
            if hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=row['sha']:raise ValueError('CPython Git blob hash mismatch')
            (folder/row['name']).write_bytes(data);provenance[str((folder/row['name']).relative_to(src))]=row['sha']
    inc=sysconfig.get_path('include')
    command=['cc','-bundle','-undefined','dynamic_lookup','-O2','-fPIC','-DMODULE_NAME="sqlite3"','-DPy_BUILD_CORE_MODULE','-I'+inc,'-I'+inc+'/internal','-I'+str(lib/'include'),*[str(p) for p in sorted(src.glob('*.c'))],'-L'+str(lib),'-lsqlite3','-Wl,-rpath,'+str(lib),'-o',str(prefix/('_sqlite3'+sysconfig.get_config_var('EXT_SUFFIX')))]
    if not (lib/'libsqlite3.dylib').exists():(lib/'libsqlite3.dylib').symlink_to('libsqlite3.0.dylib')
    subprocess.run(command,check=True)
    (prefix/'build.json').write_text(json.dumps({'cpython_commit':COMMIT,'sources_git_blob_sha1':provenance,'command':command,'sqlite':evidence},indent=2)+'\n')
    return prefix

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prefix',type=Path,required=True);p.add_argument('--sqlite-prefix',type=Path,required=True);a=p.parse_args();print(build(a.prefix,a.sqlite_prefix))
