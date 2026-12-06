"""Prepare exact Git source as a Docker/HF context; never publishes or reads data."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

BASE='3596fc67da794b8f5e550bd2ef5de08e2c64538e'
ROOT=Path(__file__).resolve().parents[1]
TOOLS={'tools/build_sqlite.py','tools/integration_fixture.py','tools/staging_web.py','tools/staging_biography.py','tools/staging_help.py','tools/staging_help_edit.py'}


def build(output,source):
    if not re.fullmatch('[0-9a-f]{40}',source):raise ValueError('Exact 40-character source SHA required')
    output=Path(output)
    if output.exists():raise ValueError('New output directory required')
    subprocess.run(['git','merge-base','--is-ancestor',BASE,source],cwd=ROOT,check=True)
    subprocess.run(['git','diff','--exit-code',BASE,source,'--','src','Dockerfile','pyproject.toml','requirements-integration.lock'],cwd=ROOT,check=True)
    raw=subprocess.check_output(['git','archive',source],cwd=ROOT)
    files={}
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for item in archive:
            name=item.name
            if item.isfile() and (name.startswith('src/') or name in TOOLS|{'Dockerfile','pyproject.toml','requirements-integration.lock'}):
                files[name]=archive.extractfile(item).read()
    if not TOOLS<=files.keys():raise ValueError('Source lacks staging launcher')
    files['Dockerfile']+=('\nCOPY tools /app/tools\nCOPY STAGING_BUILD.json /app/STAGING_BUILD.json\n'
        f'LABEL org.opencontainers.image.revision="{source}"\n'
        'USER 1000\nCMD ["python","-m","tools.staging_web"]\n').encode()
    files['README.md']=(f'---\ntitle: BLAGO private staging\nsdk: docker\napp_port: 7860\nbase_path: /app\n---\n'
        f'Synthetic-only staging. Source `{source}`; agent base `{BASE}`. No production data.\n').encode()
    metadata={'format':'blago-private-staging-build-1','source_sha':source,'base_sha':BASE,
              'files':{n:hashlib.sha256(b).hexdigest() for n,b in sorted(files.items())}}
    files['STAGING_BUILD.json']=(json.dumps(metadata,sort_keys=True,indent=2)+'\n').encode()
    output.mkdir(mode=0o700)
    for name,data in files.items():
        p=output/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    return metadata


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(build(a.output,a.source),indent=2))


if __name__=='__main__':main()
