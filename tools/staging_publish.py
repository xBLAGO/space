"""Manual operator-only upload to ONE existing PRIVATE Docker Space.

Uses hidden prompts, never cached credentials; no automatic create/billing.
Run only after reviewing a pinned source bundle and its CI Docker result.
"""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

SPACE='RomanMaloev/blago-staging'
PREVIOUS_HF_COMMIT='66435b7baf09a0f338902dd5dceee96c42a56412'
PREVIOUS_MANIFEST_SHA256='1bf1f204ca0002374d39709170a1e03def9629c883ad610bb161244a8fa3c3f9'
REQUIRED={'Dockerfile','README.md','pyproject.toml','requirements-integration.lock','src/xblago/integrations/web.py','tools/staging_web.py','tools/integration_fixture.py'}


def validate_space(info):
    # Validate the returned identity as well as the fixed API destination.
    if getattr(info,'id',None)!=SPACE or getattr(info,'author',None)!='RomanMaloev':
        raise ValueError('Exact Space owner/name required: '+SPACE)
    if getattr(info,'private',None) is not True or getattr(info,'sdk',None)!='docker':
        raise ValueError('Existing PRIVATE Docker Space required; no visibility changes performed')


def validate_update(api,commit,names):
    if commit!=PREVIOUS_HF_COMMIT:raise ValueError('Only the observed previous staging HF commit may be updated')
    from huggingface_hub import hf_hub_download
    path=hf_hub_download(SPACE,'STAGING_BUILD.json',repo_type='space',revision=commit,
        token=api.token,endpoint='https://huggingface.co')
    raw=Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PREVIOUS_MANIFEST_SHA256:raise ValueError('Previous staging manifest mismatch')
    old=json.loads(raw)
    if old['source_sha']!='fd82ea4806f6ae76532a4fcb0b8d4f09c3a60634':raise ValueError('Unexpected previous runtime')
    if names-{'STAGING_BUILD.json','.gitattributes'}!=set(old['files']):raise ValueError('Unexpected remote files; inspect manually')


def validate_bundle(root,source):
    root=Path(root);manifest=json.loads((root/'STAGING_BUILD.json').read_text())
    if manifest.get('format')!='blago-private-staging-build-1' or not REQUIRED<=set(manifest['files']):raise ValueError('Incomplete staging payload')
    if manifest['source_sha']!=source or manifest['base_sha']!='3596fc67da794b8f5e550bd2ef5de08e2c64538e':raise ValueError('Source mismatch')
    expected=set(manifest['files'])|{'STAGING_BUILD.json'}
    actual={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}
    if actual!=expected or any(p.is_symlink() for p in root.rglob('*')):raise ValueError('Unexpected payload files/symlinks')
    for name,digest in manifest['files'].items():
        if '..' in Path(name).parts or Path(name).is_absolute():raise ValueError('Invalid payload path')
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('Payload drift')
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--source',required=True);p.add_argument('--ci-run',required=True)
    p.add_argument('--build-evidence',type=Path,required=True)
    p.add_argument('--update-from-hf-commit',help='Explicit CAS update of the known published synthetic staging; preserves Secrets')
    p.add_argument('--enable-biography-synthetic',action='store_true',help='Explicitly enable only the synthetic staging biography feature after guarded update')
    p.add_argument('--enable-help-synthetic',action='store_true',help='Explicitly enable canonical Help on a separate NEW EMPTY synthetic staging state')
    p.add_argument('--receipt',type=Path,required=True);p.add_argument('--publish-private-staging',action='store_true',required=True)
    a=p.parse_args();validate_bundle(a.bundle,a.source)
    if a.enable_biography_synthetic and not a.update_from_hf_commit:raise ValueError('Biography activation requires the pinned update mode')
    if a.enable_biography_synthetic and 'tools/staging_biography.py' not in validate_bundle(a.bundle,a.source)['files']:raise ValueError('Biography payload missing')
    if a.enable_help_synthetic and (not a.update_from_hf_commit or 'tools/staging_help.py' not in validate_bundle(a.bundle,a.source)['files']):raise ValueError('Help activation requires pinned update and Help payload')
    evidence=json.loads(a.build_evidence.read_text())
    if evidence.get('source_sha')!=a.source or evidence.get('docker_smoke')!='PASS' or evidence.get('context_manifest_sha256')!=hashlib.sha256((a.bundle/'STAGING_BUILD.json').read_bytes()).hexdigest():
        raise ValueError('Successful matching Docker build evidence required')
    if not a.ci_run.isdigit():raise ValueError('Exact successful GitHub run ID required')
    run=json.loads(subprocess.check_output(['gh','api','repos/xBLAGO/space/actions/runs/'+a.ci_run],timeout=30))
    if run.get('head_sha')!=a.source or run.get('conclusion')!='success' or run.get('path')!='.github/workflows/staging-build.yml':
        raise ValueError('Pinned staging build run not successful')
    checks=json.loads(subprocess.check_output(['gh','api','repos/xBLAGO/space/actions/runs?head_sha='+a.source+'&per_page=100'],timeout=30))
    if not any(r.get('head_sha')==a.source and r.get('path')=='.github/workflows/tests.yml' and r.get('conclusion')=='success' for r in checks['workflow_runs']):
        raise ValueError('Full baseline regression CI must also succeed on exact source')
    if a.receipt.exists():raise ValueError('Receipt destination must be NEW')
    if not sys.stdin.isatty():raise ValueError('Interactive operator Terminal required')
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
    os.environ['HF_DEBUG']='0'
    # Optional tooling dependency, absent from image/application requirements.
    from huggingface_hub import HfApi
    upload_token=getpass.getpass('HF token: WRITE only RomanMaloev/blago-staging (hidden): ')
    inference_token=None
    try:
        if not upload_token.strip():raise ValueError('Dedicated upload token required; cached credentials never used')
        api=HfApi(endpoint='https://huggingface.co',token=upload_token)
        info=api.space_info(SPACE)
        validate_space(info)
        initial_sha=info.sha;names=set(api.list_repo_files(SPACE,repo_type='space'))
        if a.update_from_hf_commit:
            if initial_sha!=a.update_from_hf_commit:raise ValueError('HF commit changed; refusing update')
            validate_update(api,initial_sha,names)
        elif names-{'README.md','.gitattributes'}:
            raise ValueError('Space is not an empty template; inspect manually before any overwrite')
        runtime=api.get_space_runtime(SPACE)
        if runtime.hardware not in (None,'cpu-basic') or runtime.requested_hardware not in (None,'cpu-basic'):
            raise ValueError('Only included CPU Basic allowed; paid resource requires separate decision')
        if a.update_from_hf_commit:
            before=api.space_info(SPACE);validate_space(before)
            if before.sha!=initial_sha:raise ValueError('HF commit changed before update')
            result=api.upload_folder(repo_id=SPACE,repo_type='space',folder_path=a.bundle,
                commit_message='Manual synthetic staging cookie fix '+a.source,parent_commit=initial_sha)
            deployed=api.space_info(SPACE);validate_space(deployed)
            if deployed.sha!=result.oid:raise ValueError('Unexpected update commit')
            if a.enable_biography_synthetic:api.add_space_variable(SPACE,key='BLAGO_STAGING_BIOGRAPHY',value='synthetic-only')
            if a.enable_help_synthetic:api.add_space_variable(SPACE,key='BLAGO_STAGING_HELP',value='synthetic-only')
            record={'space':SPACE,'source_sha':a.source,'ci_run':a.ci_run,'hf_commit':result.oid,
                'previous_hf_commit':initial_sha,'url':'https://huggingface.co/spaces/'+SPACE,
                'secrets':'UNCHANGED','live_acceptance':'NOT EXECUTED','storage':'EPHEMERAL: old test accounts may be lost on rebuild'}
            record['biography']='synthetic-only' if a.enable_biography_synthetic else 'NOT ENABLED BY UPDATER'
            record['help']='synthetic-only; NEW EMPTY STATE, previous accounts are not imported' if a.enable_help_synthetic else 'NOT ENABLED BY UPDATER'
            with os.fdopen(os.open(a.receipt,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as out:json.dump(record,out,indent=2)
            print('Manual update complete; Secrets unchanged. Receipt:',a.receipt)
            print(record['url']);print('Source:',a.source)
            return
        # No subscriptions/hardware/persistent volumes are created or purchased.
        inference_token=getpass.getpass('Separate Inference Providers test token (hidden): ')
        if not inference_token or inference_token==upload_token:raise ValueError('Two distinct dedicated tokens required')
        invitation='blago-staging-'+secrets.token_urlsafe(24)
        variables={'BLAGO_STAGING_APPROVED':'synthetic-only','BLAGO_STAGING_MODE':'hf',
            'BLAGO_STAGING_ORIGIN':'https://romanmaloev-blago-staging.hf.space',
            'BLAGO_TEST_HF_MODEL':'Qwen/Qwen3-14B','BLAGO_TEST_HF_APPROVED':'synthetic-only'}
        # Guard visibility again immediately before code upload.
        before=api.space_info(SPACE)
        validate_space(before)
        if not before.private or before.sha!=initial_sha:raise ValueError('Privacy/source changed; refusing publication')
        result=api.upload_folder(repo_id=SPACE,repo_type='space',folder_path=a.bundle,
            commit_message='Manual synthetic staging '+a.source, parent_commit=initial_sha)
        deployed=api.space_info(SPACE)
        validate_space(deployed)
        if not deployed.private or deployed.sha!=result.oid:raise ValueError('Unexpected commit/privacy; do not attach test secrets')
        # A previous/unreviewed Dockerfile must never receive the new secrets.
        # The trusted launcher fails closed until ALL configuration is present.
        for key,value in variables.items():api.add_space_variable(SPACE,key=key,value=value)
        api.add_space_secret(SPACE,key='BLAGO_TEST_HF_TOKEN',value=inference_token)
        api.add_space_secret(SPACE,key='BLAGO_STAGING_INVITE',value=invitation)
        record={'space':SPACE,'private_verified':True,'source_sha':a.source,'ci_run':a.ci_run,
                'hf_commit':result.oid,'url':'https://huggingface.co/spaces/'+SPACE,
                'test_invitation':invitation,'live_acceptance':'NOT EXECUTED','production':'UNCHANGED'}
        with os.fdopen(os.open(a.receipt,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as out:json.dump(record,out,indent=2)
        print('Manual upload complete. Private receipt (includes test invitation):',a.receipt)
        print(record['url']);print('Build/live acceptance still require verification. Source:',a.source)
    finally:
        upload_token=None;inference_token=None


if __name__=='__main__':main()
