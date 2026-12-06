"""Reproducible destination overlay; no upload or state access."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tools.staging_bundle import build as build_runtime,ROOT
from tools.staging_help53 import SPACE,ORIGIN,RUNTIME


def build(output,source):
    if not re.fullmatch('[0-9a-f]{40}',source):raise ValueError('Exact overlay SHA required')
    subprocess.run(['git','merge-base','--is-ancestor',RUNTIME,source],cwd=ROOT,check=True)
    subprocess.run(['git','diff','--exit-code',RUNTIME,source,'--','src','Dockerfile','pyproject.toml','requirements-integration.lock','tools/staging_web.py','tools/staging_help.py','tools/staging_help_edit.py','tools/staging_biography.py'],cwd=ROOT,check=True)
    root=Path(output);manifest=build_runtime(root,RUNTIME)
    (root/'tools/staging_help53.py').write_bytes(subprocess.check_output(['git','show',source+':tools/staging_help53.py'],cwd=ROOT))
    docker=(root/'Dockerfile').read_text();assert docker.endswith('CMD ["python","-m","tools.staging_web"]\n')
    docker=docker.rsplit('CMD ',1)[0]+('ENV BLAGO_HELP53_APPROVED=synthetic-only BLAGO_STAGING_APPROVED=synthetic-only BLAGO_STAGING_HELP=synthetic-only BLAGO_STAGING_BIOGRAPHY=synthetic-only BLAGO_STAGING_MODE=scripted BLAGO_STAGING_ORIGIN='+ORIGIN+'\n')+'CMD ["python","-m","tools.staging_help53"]\n'
    (root/'Dockerfile').write_text(docker+f'LABEL blago.destination.source="{source}"\n')
    (root/'README.md').write_text('---\ntitle: BLAGO Help53 synthetic sandbox\nsdk: docker\napp_port: 7860\nbase_path: /app\n---\nPrivate scripted synthetic Help sandbox. No external delivery, no live model, no real participants.\nRuntime '+RUNTIME+'; destination overlay '+source+'; empty separate ephemeral state.\n')
    manifest.update(source_sha=source,runtime_source_sha=RUNTIME,destination_space=SPACE,provider='scripted NOT LIVE')
    manifest['files']={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob('*')) if p.is_file() and p.name!='STAGING_BUILD.json'}
    (root/'STAGING_BUILD.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(build(a.output,a.source),indent=2))


if __name__=='__main__':main()
