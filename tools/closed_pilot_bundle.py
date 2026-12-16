"""Pinned synthetic Docker source export. No publisher, remote state or credentials."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

BASE='293fec22b75d804a31b035b59559afee931bb797'
TOOLS={'tools/build_sqlite.py','tools/integration_fixture.py','tools/staging_web.py','tools/staging_biography.py','tools/staging_help.py','tools/staging_help_edit.py','tools/closed_pilot.py','tools/closed_pilot_acceptance.html'}


def build(source,output):
    root=Path(__file__).resolve().parents[1];output=Path(output)
    if not re.fullmatch('[0-9a-f]{40}',source) or output.exists():raise ValueError('Exact SHA and NEW output required')
    subprocess.run(['git','merge-base','--is-ancestor',BASE,source],cwd=root,check=True)
    subprocess.run(['git','diff','--exit-code',BASE,source,'--','src','Dockerfile','pyproject.toml','requirements-integration.lock'],cwd=root,check=True)
    files={}
    with tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['git','archive',source],cwd=root))) as tar:
        for item in tar:
            if item.isfile() and (item.name.startswith('src/') or item.name in TOOLS|{'Dockerfile','README.md','pyproject.toml','requirements-integration.lock'}):files[item.name]=tar.extractfile(item).read()
    if not TOOLS<=files.keys():raise ValueError('Incomplete candidate')
    original_cmd=b'CMD [\"xblago-integration\"]\n'
    if files['Dockerfile'].count(original_cmd)!=1:raise ValueError('Canonical Docker entrypoint changed')
    files['Dockerfile']=files['Dockerfile'].replace(original_cmd,b'')
    files['Dockerfile']+=('\nCOPY Dockerfile /app/Dockerfile\nCOPY tools /app/tools\nCOPY PILOT_BUILD.json /app/PILOT_BUILD.json\nENV PYTHONPATH=/app:/app/src\n'
        f'LABEL org.opencontainers.image.revision="{source}"\nUSER 1000\n'
        'CMD ["python","-m","tools.closed_pilot","--root","/tmp/blago-closed-pilot/state","--port","7860"]\n').encode()
    metadata={'format':'blago-closed-help-build-1','source_sha':source,'base_sha':BASE,'production':'NO-GO','files':{name:hashlib.sha256(data).hexdigest() for name,data in sorted(files.items())}}
    files['PILOT_BUILD.json']=(json.dumps(metadata,sort_keys=True,indent=2)+'\n').encode()
    output.mkdir(mode=0o700,parents=True)
    for name,data in files.items():
        path=output/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    return metadata


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(build(a.source,a.output),indent=2))
