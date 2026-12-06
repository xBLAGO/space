"""One-off user-authorized deployment to exact NEW private synthetic Space."""
import hashlib,json,os,secrets,subprocess,tarfile
from pathlib import Path
from huggingface_hub import HfApi
SPACE='RomanMaloev/blago-staging-help53';OLD='RomanMaloev/blago-staging'
INITIAL='47e14a31e7758b1941a74a4e9175e73f0d9d8696';OLD_SHA='47184eeebcac0dd7b7203303c3e089a64a741303'
SOURCE='0066c929bbb2c76ac271a4fe56684b3c7a5ccaa4';RUNTIME='65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79';RUN='47704357562'
ROOT=Path('/Users/roman/Library/Application Support/BLAGO/help53-new-private-space')
PACKAGE=Path('/tmp/blago-help53-ci-package')

def target(api):
    info=api.space_info(SPACE)
    if info.id!=SPACE or info.author!='RomanMaloev' or info.private is not True or info.sdk!='docker':raise ValueError('destination mismatch')
    return info

def main():
    run=json.loads(subprocess.check_output(['gh','api','repos/xBLAGO/space/actions/runs/'+RUN]))
    assert run['head_sha']==SOURCE and run['conclusion']=='success' and run['path']=='.github/workflows/help53-private-build.yml'
    evidence=json.loads((PACKAGE/'build-evidence.json').read_text());assert evidence['source_sha']==SOURCE and evidence['runtime_source_sha']==RUNTIME and evidence['destination']==SPACE and evidence['docker']==evidence['regression']=='PASS'
    context=PACKAGE/'context';context.mkdir()
    with tarfile.open(PACKAGE/'source.tar.gz') as archive:archive.extractall(context,filter='data')
    m=json.loads((context/'STAGING_BUILD.json').read_text())
    assert m['source_sha']==SOURCE and m['runtime_source_sha']==RUNTIME and m['destination_space']==SPACE
    assert hashlib.sha256((context/'STAGING_BUILD.json').read_bytes()).hexdigest()==evidence['manifest_sha256']
    files={str(p.relative_to(context)):hashlib.sha256(p.read_bytes()).hexdigest() for p in context.rglob('*') if p.is_file()}
    assert set(files)==set(m['files'])|{'STAGING_BUILD.json'} and all(files[n]==h for n,h in m['files'].items())
    local=Path('/tmp/blago-help53-new-context');localfiles={str(p.relative_to(local)):hashlib.sha256(p.read_bytes()).hexdigest() for p in local.rglob('*') if p.is_file()};assert files==localfiles,'CI and local reconstruction mismatch'
    api=HfApi(endpoint='https://huggingface.co',token=True)
    assert api.whoami()['name']=='RomanMaloev'
    info=target(api);assert info.sha==INITIAL
    assert set(api.list_repo_files(SPACE,repo_type='space'))<={'README.md','.gitattributes'}
    runtime=api.get_space_runtime(SPACE);assert runtime.hardware in (None,'cpu-basic') and runtime.requested_hardware in (None,'cpu-basic')
    assert api.space_info(OLD).sha==OLD_SHA
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=False)
    invitation='synthetic-help53-'+secrets.token_urlsafe(24)
    private={'space':SPACE,'source_sha':SOURCE,'runtime_source_sha':RUNTIME,'invitation':invitation,'accounts':{},'status':'PREPARED'}
    receipt=ROOT/'operator-private.json'
    with os.fdopen(os.open(receipt,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:json.dump(private,f,indent=2)
    # Empty exact private destination: no previous application can read this new invitation.
    assert target(api).sha==INITIAL
    api.add_space_secret(SPACE,key='BLAGO_STAGING_INVITE',value=invitation)
    assert target(api).sha==INITIAL
    result=api.upload_folder(repo_id=SPACE,repo_type='space',folder_path=context,parent_commit=INITIAL,commit_message='Authorized new synthetic Help53 sandbox '+SOURCE)
    assert target(api).sha==result.oid
    assert api.space_info(OLD).sha==OLD_SHA
    private.update(status='UPLOADED',hf_commit=result.oid)
    with receipt.open('w') as f:json.dump(private,f,indent=2)
    public={'space':SPACE,'private_verified':True,'source_sha':SOURCE,'runtime_source_sha':RUNTIME,'hf_commit':result.oid,'ci_run':RUN,'manifest_sha256':evidence['manifest_sha256'],'old_space_commit_before':OLD_SHA,'old_space_commit_after':api.space_info(OLD).sha,'provider':'SCRIPTED NOT LIVE','empty_separate_state':True,'previous_accounts':'NOT IMPORTED; original Space not changed','credentials_file':str(receipt),'runtime_acceptance':'PENDING'}
    (PACKAGE/'upload-receipt.json').write_text(json.dumps(public,indent=2)+'\n');print(json.dumps(public))

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(json.dumps({'deployment_error_type':type(exc).__name__,'status':getattr(getattr(exc,'response',None),'status_code',None),'action':'STOP; preserve private receipt; do not retry blindly'}));raise SystemExit(1)
