"""Non-secure HTTP Chrome: secure random keys, retry pairs and double clicks.

Synthetic DNS mapping lives only in a fresh Chrome process, not system settings.
All positive writes use UI; read-only fetches and stale409 probe are labelled.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlsplit
from tools import closed_pilot as pilot
from tools import staging_web as staging

INIT=r'''(() => {
const original=crypto.getRandomValues.bind(crypto);
window.__failNextHelpKey=false;
crypto.getRandomValues=function(array){if(window.__failNextHelpKey){window.__failNextHelpKey=false;throw Error('synthetic entropy unavailable')}return original(array)};
})();'''


def run(chrome,out,baseline=False):
    from playwright.sync_api import sync_playwright,expect
    out.mkdir(parents=True,exist_ok=False);checks=[];network=[];browser=None
    def check(name,ok,actual):
        checks.append({'check':name,'status':'PASS' if ok else 'FAIL','actual':actual})
        if not ok:raise AssertionError(name)
    def fingerprint(body):
        key=body.get('key');return {'key_type':type(key).__name__,'key_sha256':hashlib.sha256(key.encode()).hexdigest() if isinstance(key,str) else None,'text':body.get('text'),'version':body.get('version')}
    def read(page,path):return page.evaluate("async path=>{const r=await fetch('/api/v1/'+path,{credentials:'same-origin'});return {status:r.status,body:await r.json()}}",path)
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{pilot.FLAG:'synthetic-only','BLAGO_STAGING_HELP':'synthetic-only','BLAGO_STAGING_BIOGRAPHY':'synthetic-only','SPACE_ID':''}),sync_playwright() as pw:
        server=ThreadingHTTPServer(('127.0.0.1',0),pilot.Handler);origin='http://blago.test:'+str(server.server_port)
        store,instance=staging.state(Path(tmp)/'new',origin,'synthetic-http-key-invite-123456789')
        app=pilot.PilotApp(store);app.provider=pilot.SyntheticProvider();server.blago_web_app=app;server.origin=origin
        source=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip();server.version={'source_sha':source,'instance_id':instance,'provider':'scripted'}
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            browser=pw.chromium.launch(executable_path=chrome,headless=True,args=['--host-resolver-rules=MAP blago.test 127.0.0.1','--no-proxy-server'])
            contexts=[browser.new_context(viewport={'width':390,'height':844}) for _ in range(2)];a,b=[c.new_page() for c in contexts]
            for page in (a,b):
                page.context.add_init_script(INIT)
                page.context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='blago.test' else route.abort())
                page.on('response',lambda r:network.append({'path':urlsplit(r.url).path,'status':r.status,'method':r.request.method}) if '/api/v1/' in r.url else None)
            def confirm_double_click(page,label):
                pending=[];page.route('**/api/v1/help/commit',lambda route:pending.append(route))
                page.locator('#help-confirm').dblclick()
                check(label+'_one_inflight',len(pending)==1,len(pending))
                pending[0].continue_();expect(page.locator('#help-approval')).to_be_hidden();expect(page.locator('#help-confirm')).to_be_enabled()
                page.unroute('**/api/v1/help/commit')
            def register(page,role):
                page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_http_key_'+role);page.locator('#password').fill('synthetic-http-key-password');page.locator('#invite').fill('synthetic-http-key-invite-123456789');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible();page.locator('#help-panel > summary').click();page.locator('#help-refresh').click();expect(page.locator('#help-code')).not_to_be_empty()
            register(a,'A');register(b,'B')
            api=a.evaluate('({secure:isSecureContext,uuid:typeof crypto.randomUUID,random:typeof crypto.getRandomValues})')
            check('actual_non_secure_HTTP_without_randomUUID',api=={'secure':False,'uuid':'undefined','random':'function'},api)
            text='Синтетическая просьба: помочь поправить цепь велосипеда.';code=b.locator('#help-code').inner_text();a.locator('#help-text').fill(text);a.locator('#help-audience').fill(code)
            if baseline:
                a.locator('#help-draft').click();expect(a.locator('#notice')).to_contain_text('randomUUID')
                with a.expect_response('**/api/v1/help/drafts') as retry:a.locator('#help-draft').click()
                check('baseline_second_attempt_sends_invalid_key',retry.value.status==400 and retry.value.request.post_data_json['key'] is None,{'status':retry.value.status,'key_type':'None'})
                check('baseline_no_draft_created',read(a,'help/requests')['body']['items']==[],True)
                a.screenshot(path=str(out/'baseline-error.png'),full_page=True);status='REPRODUCED'
            else:
                before=sum(x['path']=='/api/v1/help/drafts' for x in network)
                a.evaluate('window.__failNextHelpKey=true');a.locator('#help-draft').click();expect(a.locator('#notice')).to_contain_text('synthetic entropy unavailable')
                check('failed_key_generation_sends_nothing',sum(x['path']=='/api/v1/help/drafts' for x in network)==before and read(a,'help/requests')['body']['items']==[],True)
                check('text_and_audience_preserved_after_entropy_failure',a.locator('#help-text').input_value()==text and a.locator('#help-audience').input_value()==code,True)
                held=[];a.route('**/api/v1/help/drafts',lambda route:held.append(route));a.locator('#help-draft').dblclick()
                check('create_double_click_one_inflight',len(held)==1,{'requests':len(held)})
                first=held.pop();body1=first.request.post_data_json;response=first.fetch(url=first.request.url.replace('blago.test','127.0.0.1'),headers=first.request.all_headers());assert response.status==201
                first.fulfill(status=503,content_type='application/json',body='{"error":"synthetic response lost after commit"}')
                expect(a.locator('#help-draft')).to_be_enabled();check('first_create_committed_once_despite_lost_response',len(read(a,'help/requests')['body']['items'])==1,True)
                a.locator('#help-draft').dblclick();check('retry_double_click_one_inflight',len(held)==1,len(held));retry=held.pop();body2=retry.request.post_data_json
                check('same_create_text_and_key_after_unknown_result',body1==body2 and isinstance(body1['key'],str) and len(body1['key'])==32,{'first':fingerprint(body1),'retry':fingerprint(body2)})
                retry.continue_();expect(a.locator('#help-items')).to_contain_text('DRAFT');a.unroute('**/api/v1/help/drafts')
                feed=read(a,'help/requests')['body']['items'];rid=feed[0]['id'];path='help/requests/'+rid
                check('one_draft_one_event',len(feed)==1 and [e['action'] for e in feed[0]['events']]==['draft'],feed[0]['events'])
                with a.expect_response('**/api/v1/help/prepare') as old:a.get_by_role('button',name='Проверить публикацию',exact=True).click()
                old_challenge=old.value.json()['challenge']
                a.evaluate('window.__failNextHelpKey=true');a.locator('#help-edit-back').click();expect(a.locator('#help-edit-status')).to_contain_text('Не удалось создать ключ')
                check('failed_edit_key_never_unlocks',not a.locator('#help-text').is_editable() and read(a,path)['body']['version']==1,True)
                held=[];a.route('**/api/v1/help/begin-edit',lambda route:held.append(route));a.locator('#help-edit-back').dblclick();check('begin_edit_double_click_one_inflight',len(held)==1,len(held))
                first=held.pop();edit1=first.request.post_data_json;response=first.fetch(url=first.request.url.replace('blago.test','127.0.0.1'),headers=first.request.all_headers());assert response.status==200
                first.fulfill(status=503,content_type='application/json',body='{"error":"synthetic edit response lost"}')
                expect(a.locator('#help-edit-status')).to_contain_text('сервер не подтвердил переход');expect(a.locator('#help-edit-back')).to_be_enabled()
                check('unknown_edit_stays_locked',not a.locator('#help-text').is_editable() and read(a,path)['body']['version']==2,True)
                a.locator('#help-edit-back').dblclick();check('edit_retry_one_inflight',len(held)==1,len(held));retry=held.pop();edit2=retry.request.post_data_json
                check('same_edit_target_version_and_key',edit1==edit2 and len(edit1['key'])==32,{'first':fingerprint(edit1),'retry':fingerprint(edit2)})
                retry.continue_();expect(a.locator('#help-text')).to_be_editable();a.unroute('**/api/v1/help/begin-edit')
                item=read(a,path)['body'];check('one_begin_edit_transition',item['version']==2 and [e['action'] for e in item['events']]==['draft','begin_edit'],item['events'])
                stale=a.evaluate("""async challenge=>{const me=await (await fetch('/api/v1/me')).json();const r=await fetch('/api/v1/help/commit',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':me.csrf},body:JSON.stringify({challenge,confirmation:'ПОДТВЕРЖДАЮ'})});return r.status}""",old_challenge)
                check('separate_stale_confirmation_probe_409',stale==409,stale)
                final=text+' Время согласуем отдельно.';a.locator('#help-text').fill(final);a.get_by_role('button',name='Изменить текст и аудиторию',exact=True).click();confirm_double_click(a,'revise_double_click')
                a.get_by_role('button',name='Проверить публикацию',exact=True).click();expect(a.locator('#help-approval')).to_be_visible();expect(a.locator('#help-preview')).to_contain_text(final)
                a.screenshot(path=str(out/'edited-preview-A.png'),full_page=True);confirm_double_click(a,'publish_double_click');expect(a.locator('#help-items')).to_contain_text('PUBLISHED')
                b.locator('#help-refresh').click();expect(b.locator('#help-items')).to_contain_text(final)
                actual=read(b,path)['body'];check('edit_and_publish_exact_text_no_duplicates',actual['text']==final and len(read(a,'help/requests')['body']['items'])==1,{'approved':final,'recipient':actual['text']})
                b.screenshot(path=str(out/'received-B.png'),full_page=True);status='PASS'
        except Exception as exc:
            import traceback
            checks.append({'check':'complete_case','status':'FAIL','error':type(exc).__name__,'detail':str(exc).splitlines()[0][:300],'location':traceback.extract_tb(exc.__traceback__)[-1].name});status='FAIL'
            if browser:
                try:a.screenshot(path=str(out/'blocked.png'),full_page=True,mask=[a.locator('#password,#invite,#pilot-invite-result')])
                except Exception:pass
        finally:
            if browser:browser.close()
            server.shutdown();server.server_close();thread.join()
    result={'status':status,'source_sha':source,'worktree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],text=True).strip()),'checks':checks,'network_metadata':network,'baseline':baseline,'scope':'isolated synthetic Chrome, genuine non-secure HTTP origin; not physical phone','tokens_cookies_passwords_in_report':False}
    (out/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':status,'checks':len(checks),'source_sha':source}));return status


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--chrome',required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--baseline',action='store_true');args=parser.parse_args()
    from xblago.core.sqlite_safety import require_safe_sqlite
    require_safe_sqlite();status=run(args.chrome,args.output,args.baseline);raise SystemExit(0 if status==('REPRODUCED' if args.baseline else 'PASS') else 1)


if __name__=='__main__':main()
