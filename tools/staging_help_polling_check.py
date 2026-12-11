"""Synthetic localhost Chrome: interrupted editing read, same/new version and publish.

Three disposable copies; no provider, HF, user profile, cookies or secrets in evidence.
Separate stale HTTP probes are labelled; state-changing human path uses UI buttons.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile
import threading
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlsplit
from tools.staging_web import Handler, Scripted, state, web
from tools.staging_help import FLAG,REQUEST

BASE='006c655d2f5e25c5a254b756c00feb50e5b78bb3'
EDITED=REQUEST+'. Поправка остаётся в локальном черновике.'


def run(pw,chrome,root,kind):
    root.mkdir();checks=[];steps=[];network=[];browser_version=None
    def check(name,ok,actual):checks.append({'check':name,'status':'PASS' if ok else 'FAIL','actual':actual})
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{FLAG:'synthetic-only'}),patch.object(web,'build_chat_provider',return_value=Scripted()):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);origin='http://127.0.0.1:'+str(server.server_port)
        store,instance=state(Path(tmp)/'new',origin,'synthetic-poll-invite-123456789')
        head=subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()
        server.origin=origin;server.blago_web_app=web.WebApp(store);server.version={'provider':'scripted','source_sha':head,'instance_id':instance}
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        browser=pw.chromium.launch(executable_path=chrome,headless=True);browser_version=browser.version
        contexts=[browser.new_context() for _ in range(3)];pages=[x.new_page() for x in contexts];a,b,c=pages;ca,cb,cc=contexts
        for context in contexts:context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.1' else route.abort())
        from playwright.sync_api import expect
        try:
            for role,page in zip(('A','B','C'),pages):
                page.on('response',lambda r,role=role:network.append({'role':role,'path':urlsplit(r.url).path,'method':r.request.method,'status':r.status}) if '/api/v1/' in r.url else None)
                page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_poll_'+role);page.locator('#password').fill('synthetic-poll-password');page.locator('#invite').fill('synthetic-poll-invite-123456789');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible();page.locator('#help-panel > summary').click();page.locator('#help-refresh').click();expect(page.locator('#help-code')).not_to_be_empty()
            code_b=b.locator('#help-code').inner_text();code_c=c.locator('#help-code').inner_text()
            a.locator('#help-text').fill(REQUEST);a.locator('#help-audience').fill(code_b);a.locator('#help-draft').click();expect(a.locator('#help-items')).to_contain_text('DRAFT')
            rid=ca.request.get(origin+'/api/v1/help/requests').json()['items'][0]['id'];path='/api/v1/help/requests/'+rid
            def item():return ca.request.get(origin+path).json()
            def snapshot(label):
                value={'step':label,'text':a.locator('#help-text').input_value(),'audience':a.locator('#help-audience').input_value(),'editable':a.locator('#help-text').is_editable(),'status':a.locator('#help-edit-status').inner_text(),'server':item()};steps.append(value);return value
            with a.expect_response(lambda r:r.url.endswith('/api/v1/help/prepare')) as initial:a.get_by_role('button',name='Проверить публикацию',exact=True).click()
            old=initial.value.json()['challenge'];a.locator('#help-edit-back').click();expect(a.locator('#help-text')).to_be_editable()
            a.locator('#help-text').fill(EDITED);a.locator('#help-audience').fill(code_c);before=snapshot('editing_v2_before_failure')
            check('editing_private_v2',before['server']['state']=='DRAFT' and before['server']['version']==2 and before['editable'],before)
            if kind!='same_version':
                second=ca.new_page();second.goto(origin+'/app');expect(second.locator('#shell')).to_be_visible();second.locator('#help-panel > summary').click();second.locator('#help-refresh').click()
                with second.expect_response(lambda r:r.url.endswith('/api/v1/help/prepare')) as earlier:second.get_by_role('button',name='Проверить публикацию',exact=True).click()
                old=earlier.value.json()['challenge']
            # Fault applies only to first tab's background GET, not setup or the second tab.
            a.route('**'+path,lambda route:route.fulfill(status=503,content_type='application/json',body='{"error":"synthetic interrupted read"}'))
            expect(a.locator('#help-edit-status')).to_contain_text('не подтверждено сервером')
            down=snapshot('GET503_fields_locked');check('failed_read_locks_without_discard',not down['editable'] and down['text']==EDITED and down['audience']==code_c,down)
            a.screenshot(path=str(root/'interrupted-A.png'),full_page=True)
            if kind=='new_draft':
                second.locator('#help-edit-back').click();expect(second.locator('#help-text')).to_be_editable();assert item()['version']==3
            elif kind=='published':
                with second.expect_response(lambda r:r.url.endswith('/api/v1/help/prepare')):second.get_by_role('button',name='Проверить публикацию',exact=True).click()
                second.locator('#help-confirm').click();expect(second.locator('#help-items')).to_contain_text('PUBLISHED');assert item()['version']==3
            a.unroute('**'+path)
            # Two real successful background observations, then stable DOM observation.
            for _ in range(2):
                with a.expect_response(lambda r:r.url.endswith(path) and r.status==200):a.wait_for_timeout(650)
            a.wait_for_timeout(150)
            recovered=snapshot('successful_GET_after_failure')
            check('local_text_and_audience_preserved',recovered['text']==EDITED and recovered['audience']==code_c,recovered)
            if kind=='same_version':
                check('same_version_editing_resumes',recovered['editable'] and a.locator('#help-audience').is_editable(),recovered)
                check('same_version_status_recovers','Связь восстановлена' in recovered['status'] and 'не подтверждено сервером' not in recovered['status'] and recovered['server']['version']==2,recovered)
            else:
                expected='DRAFT' if kind=='new_draft' else 'PUBLISHED'
                check('changed_state_stays_locked_and_factual',not recovered['editable'] and expected in recovered['status'] and 'версия 3' in recovered['status'],recovered)
                if kind=='new_draft':check('fresh_transition_required',a.locator('#help-edit-back').is_visible(),recovered['status'])
            csrf=ca.request.get(origin+'/api/v1/me').json()['csrf']
            probe=ca.request.post(origin+'/api/v1/help/commit',data={'challenge':old,'confirmation':'ПОДТВЕРЖДАЮ'},headers={'Origin':origin,'X-CSRF-Token':csrf})
            check('separate_stale_HTTP_probe_409',probe.status==409,{'status':probe.status,'body':probe.json()})
            for role,ctx in [('B',cb),('C',cc)]:
                response=ctx.request.get(origin+path);expected=200 if role=='B' and kind=='published' else 404
                check('visibility_'+role,response.status==expected,{'status':response.status,'expected':expected})
            a.screenshot(path=str(root/'recovered-A.png'),full_page=True)
        except Exception as exc:
            import traceback
            checks.append({'check':'complete_case','status':'BLOCKED','actual':type(exc).__name__+' at '+traceback.extract_tb(exc.__traceback__)[-1].name})
            a.screenshot(path=str(root/'blocked-A.png'),full_page=True)
        finally:browser.close();server.shutdown();server.server_close();thread.join()
    result={'case':kind,'status':'FAIL' if any(x['status']!='PASS' for x in checks) else 'PASS','checks':checks,'steps':steps,'network_metadata':network,'chrome':browser_version,'HF_iframe':'NOT EXECUTED','live_provider':'NOT EXECUTED'}
    (root/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--baseline',action='store_true');a=p.parse_args();a.output.mkdir()
    if a.baseline:subprocess.run(['git','diff','--exit-code',BASE,'HEAD','--','src','tools/staging_help.py','tools/staging_web.py','tools/staging_help_edit.py'],check=True)
    from xblago.core.sqlite_safety import require_safe_sqlite
    require_safe_sqlite()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:results=[run(pw,a.chrome,a.output/k,k) for k in ('same_version','new_draft','published')]
    result={'source_sha':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(),'baseline':BASE,'baseline_product_unchanged':a.baseline,'python':platform.python_version(),'cases':{r['case']:r['status'] for r in results},'status':'PASS' if all(r['status']=='PASS' for r in results) else 'FAIL'}
    (a.output/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result));raise SystemExit(0 if result['status']=='PASS' else 1)


if __name__=='__main__':main()
