import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import sys
from types import SimpleNamespace
from unittest.mock import patch,Mock

from tools.staging_web import settings,build_identity,BASE,Handler,HOST
from tools.staging_publish import validate_bundle,REQUIRED,validate_space,validate_update,PREVIOUS_HF_COMMIT,main as publish


class StagingGuards(unittest.TestCase):
    def test_partitioned_mode_keeps_exact_origin_and_fetch_site_guard(self):
        handler=object.__new__(Handler)
        handler.server=SimpleNamespace(origin='https://'+HOST,version={'provider':'hf'})
        handler.headers={'Origin':'https://'+HOST,'Sec-Fetch-Site':'same-origin'}
        handler._check_origin()
        for headers in ({'Origin':'https://huggingface.co','Sec-Fetch-Site':'cross-site'},
                        {'Origin':'https://'+HOST,'Sec-Fetch-Site':'cross-site'},{}):
            handler.headers=headers
            with self.assertRaises(Exception) as caught:handler._check_origin()
            self.assertEqual(caught.exception.status,403)

    def test_partitioned_cookie_scope_and_logout(self):
        handler=object.__new__(Handler)
        handler.server=SimpleNamespace(origin='https://'+HOST,version={'provider':'hf'})
        for clear in (False,True):
            cookie=handler._cookie('' if clear else 'synthetic',clear)
            for attribute in ('Path=/','HttpOnly','Secure','SameSite=None','Partitioned'):
                self.assertIn(attribute,cookie.split('; '))
            self.assertIn('Max-Age=0' if clear else 'Max-Age=604800',cookie)
            self.assertNotIn('Domain=',cookie)
        with patch.dict(os.environ,{'XBLAGO_COOKIE_SECURE':'false'}):
            for origin,provider in [('http://127.0.0.1:17880','scripted'),('https://'+HOST,'scripted'),('https://example.com','hf')]:
                handler.server=SimpleNamespace(origin=origin,version={'provider':provider})
                self.assertIn('SameSite=Lax',handler._cookie('synthetic'))
                self.assertNotIn('Partitioned',handler._cookie('synthetic'))

    def publisher_case(self,same_token=False,empty_token=False,bad_stage=None,update=False,biography=False,help_enabled=False):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ):
            root=Path(tmp);bundle=root/'bundle';bundle.mkdir()
            required=REQUIRED|({'tools/staging_biography.py'} if biography else set())|({'tools/staging_help.py'} if help_enabled else set())
            for name in required:
                f=bundle/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('unit')
            m={'format':'blago-private-staging-build-1','source_sha':'a'*40,'base_sha':BASE,'files':{n:hashlib.sha256((bundle/n).read_bytes()).hexdigest() for n in required}}
            manifest=bundle/'STAGING_BUILD.json';manifest.write_text(json.dumps(m))
            evidence=root/'evidence.json';evidence.write_text(json.dumps({'source_sha':'a'*40,'docker_smoke':'PASS','context_manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest()}))
            api=Mock();api.space_info.return_value=SimpleNamespace(id='RomanMaloev/blago-staging',author='RomanMaloev',private=True,sdk='docker',sha=PREVIOUS_HF_COMMIT if update else 'initial')
            responses=[api.space_info.return_value,api.space_info.return_value,SimpleNamespace(id='RomanMaloev/blago-staging',author='RomanMaloev',private=True,sdk='docker',sha='test-hf-commit')]
            if bad_stage is not None:
                responses[bad_stage]=SimpleNamespace(id='xBLAGO/blago-staging',author='xBLAGO',private=True,sdk='docker',sha=PREVIOUS_HF_COMMIT if update else 'initial')
            api.space_info.side_effect=responses
            api.list_repo_files.return_value=['README.md'];api.get_space_runtime.return_value=SimpleNamespace(hardware='cpu-basic',requested_hardware='cpu-basic')
            api.upload_folder.return_value=SimpleNamespace(oid='test-hf-commit')
            constructor=Mock(return_value=api)
            run={'head_sha':'a'*40,'conclusion':'success','path':'.github/workflows/staging-build.yml'}
            regression={'head_sha':'a'*40,'conclusion':'success','path':'.github/workflows/tests.yml'}
            argv=['publish','--bundle',str(bundle),'--source','a'*40,'--ci-run','123','--build-evidence',str(evidence),'--receipt',str(root/'receipt.json'),'--publish-private-staging']
            if update:argv+=['--update-from-hf-commit',PREVIOUS_HF_COMMIT]
            if biography:argv+=['--enable-biography-synthetic']
            if help_enabled:argv+=['--enable-help-synthetic']
            with patch('tools.staging_publish.validate_update') as verify_update,patch.object(sys,'argv',argv),patch.object(sys.stdin,'isatty',return_value=True),patch.dict(sys.modules,{'huggingface_hub':SimpleNamespace(HfApi=constructor)}),patch('tools.staging_publish.subprocess.check_output',side_effect=[json.dumps(run).encode(),json.dumps({'workflow_runs':[regression]}).encode()]),patch('getpass.getpass',side_effect=['' if empty_token else 'upload-test','upload-test' if same_token else 'inference-test']),patch('sys.stdout',new_callable=io.StringIO):
                if bad_stage is not None:
                    with self.assertRaises(ValueError):publish()
                    api.add_space_variable.assert_not_called();api.add_space_secret.assert_not_called()
                    if bad_stage<2:api.upload_folder.assert_not_called()
                elif update:
                    publish();verify_update.assert_called_once()
                    api.add_space_secret.assert_not_called()
                    if biography:api.add_space_variable.assert_called_once_with('RomanMaloev/blago-staging',key='BLAGO_STAGING_BIOGRAPHY',value='synthetic-only')
                    elif help_enabled:api.add_space_variable.assert_called_once_with('RomanMaloev/blago-staging',key='BLAGO_STAGING_HELP',value='synthetic-only')
                    else:api.add_space_variable.assert_not_called()
                    self.assertEqual(api.upload_folder.call_args.kwargs['parent_commit'],PREVIOUS_HF_COMMIT)
                    record=json.loads((root/'receipt.json').read_text())
                    self.assertEqual(record['secrets'],'UNCHANGED')
                    self.assertNotIn('test_invitation',record)
                elif empty_token:
                    with self.assertRaises(ValueError):publish()
                    constructor.assert_not_called();api.add_space_secret.assert_not_called()
                elif same_token:
                    with self.assertRaises(ValueError):publish()
                    api.add_space_secret.assert_not_called();api.upload_folder.assert_not_called()
                else:
                    publish();constructor.assert_called_once_with(endpoint='https://huggingface.co',token='upload-test')
                    calls=api.add_space_secret.call_args_list
                    self.assertEqual([c.kwargs['key'] for c in calls],['BLAGO_TEST_HF_TOKEN','BLAGO_STAGING_INVITE'])
                    self.assertEqual(calls[0].kwargs['value'],'inference-test')
                    self.assertTrue(all(c.args[0]=='RomanMaloev/blago-staging' for c in calls))
                    self.assertEqual(api.upload_folder.call_args.kwargs['parent_commit'],'initial')
                    methods=[c[0] for c in api.method_calls]
                    self.assertLess(methods.index('upload_folder'),methods.index('add_space_secret'))
                    raw=(root/'receipt.json').read_text();self.assertNotIn('upload-test',raw);self.assertNotIn('inference-test',raw)
                    self.assertEqual((root/'receipt.json').stat().st_mode&0o777,0o600)

    def test_published_update_preserves_all_secrets_and_uses_cas(self):
        self.publisher_case(update=True)

    def test_biography_activation_is_explicit_and_preserves_secrets(self):
        self.publisher_case(update=True,biography=True)

    def test_help_activation_is_explicit_and_preserves_secrets(self):
        self.publisher_case(update=True,help_enabled=True)

    def test_update_rejects_unexpected_commit_and_manifest(self):
        with self.assertRaises(ValueError):validate_update(Mock(),'wrong',set())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'manifest';p.write_text('{}')
            with patch.dict(sys.modules,{'huggingface_hub':SimpleNamespace(hf_hub_download=Mock(return_value=str(p)))}):
                with self.assertRaises(ValueError):validate_update(Mock(),PREVIOUS_HF_COMMIT,set())

    def test_returned_space_identity_and_privacy_fail_closed(self):
        valid=dict(id='RomanMaloev/blago-staging',author='RomanMaloev',private=True,sdk='docker')
        validate_space(SimpleNamespace(**valid))
        for change in ({'id':'xBLAGO/blago-staging'},{'id':'RomanMaloev/space'},
                       {'author':'someone-else'},{'private':False},{'sdk':'gradio'},{'id':None}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                validate_space(SimpleNamespace(**(valid|change)))

    def test_identity_rechecked_before_upload_and_secrets(self):
        for stage in range(3):
            with self.subTest(stage=stage):self.publisher_case(bad_stage=stage)

    def test_manual_publish_scopes_and_secret_names(self):self.publisher_case()

    def test_manual_publish_requires_separate_tokens_before_writes(self):self.publisher_case(True)

    def test_empty_token_cannot_fall_back_to_cached_hf_credentials(self):self.publisher_case(empty_token=True)

    def test_explicit_mode_and_dedicated_token_no_fallback(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):settings()
        cfg={'BLAGO_STAGING_APPROVED':'synthetic-only','SPACE_ID':'RomanMaloev/blago-staging',
             'BLAGO_TEST_HF_APPROVED':'synthetic-only','BLAGO_TEST_HF_MODEL':'Qwen/Qwen3-14B',
             'HF_TOKEN':'must-not-be-used','BLAGO_STAGING_INVITE':'synthetic-staging-invite'}
        with patch.dict(os.environ,cfg,clear=True):
            with self.assertRaises(ValueError):settings()
            os.environ['BLAGO_TEST_HF_TOKEN']='test-only';self.assertEqual(settings()[0],'hf')
            os.environ['SPACE_ID']='RomanMaloev/space'
            with self.assertRaises(ValueError):settings()

    def test_scripted_cannot_run_in_space_or_external_origin(self):
        cfg={'BLAGO_STAGING_APPROVED':'synthetic-only','BLAGO_STAGING_MODE':'scripted',
             'BLAGO_STAGING_ORIGIN':'http://127.0.0.1:17880','BLAGO_STAGING_INVITE':'synthetic-staging-invite'}
        with patch.dict(os.environ,cfg,clear=True):
            self.assertEqual(settings()[0],'scripted');os.environ['SPACE_ID']='RomanMaloev/blago-staging'
            with self.assertRaises(ValueError):settings()
            del os.environ['SPACE_ID'];os.environ['BLAGO_STAGING_ORIGIN']='https://example.com'
            with self.assertRaises(ValueError):settings()

    def test_payload_and_runtime_drift_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'src').mkdir();p=root/'src/test.py';p.write_text('unit\n')
            for name in REQUIRED:
                f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('unit')
            files={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in REQUIRED|{'src/test.py'}}
            m={'format':'blago-private-staging-build-1','source_sha':'a'*40,'base_sha':BASE,'files':files}
            manifest=root/'STAGING_BUILD.json';manifest.write_text(json.dumps(m))
            self.assertEqual(validate_bundle(root,'a'*40)['base_sha'],BASE)
            self.assertEqual(build_identity(manifest)['source_sha'],'a'*40)
            p.write_text('changed')
            for f in (lambda:validate_bundle(root,'a'*40),lambda:build_identity(manifest)):
                with self.assertRaises(ValueError):f()

    def test_payload_rejects_extra_file_and_wrong_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'STAGING_BUILD.json').write_text(json.dumps({'source_sha':'a'*40,'base_sha':BASE,'files':{}}))
            with self.assertRaises(ValueError):validate_bundle(root,'b'*40)
            (root/'db.sqlite3').write_text('must never upload')
            with self.assertRaises(ValueError):validate_bundle(root,'a'*40)
