"""Controlled localhost transport order; ordinary UI actions, synthetic only."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlsplit
from tools.staging_web import Handler, Scripted, state, web
from tools.staging_help import FLAG, REQUEST


def run(pw,chrome,root,kind):
    root.mkdir();checks=[]
    def check(name,ok,actual):checks.append({'check':name,'status':'PASS' if ok else 'FAIL','actual':actual})
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{FLAG:'synthetic-only'}),patch.object(web,'build_chat_provider',return_value=Scripted()):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);origin='http://127.0.0.1:'+str(server.server_port)
        store,instance=state(Path(tmp)/'new',origin,'synthetic-edit-tabs-invite-123456789')
        server.origin=origin;server.blago_web_app=web.WebApp(store);server.version={'provider':'scripted','source_sha':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(),'instance_id':instance}
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        browser=pw.chromium.launch(executable_path=chrome,headless=True)
        ca,cb=[browser.new_context() for _ in range(2)]
        for ctx in (ca,cb):ctx.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.1' else route.abort())
        a,b=ca.new_page(),cb.new_page()
        from playwright.sync_api import expect
        try:
            for role,page in [('A',a),('B',b)]:
                page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_tabs_'+role);page.locator('#password').fill('synthetic-tabs-password');page.locator('#invite').fill('synthetic-edit-tabs-invite-123456789');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible();page.locator('#help-panel > summary').click();page.locator('#help-refresh').click();expect(page.locator('#help-code')).not_to_be_empty()
            a.locator('#help-text').fill(REQUEST);a.locator('#help-audience').fill(b.locator('#help-code').inner_text());a.locator('#help-draft').click();expect(a.locator('#help-items')).to_contain_text('DRAFT')
            rid=ca.request.get(origin+'/api/v1/help/requests').json()['items'][0]['id']
            def actual():return ca.request.get(origin+'/api/v1/help/requests/'+rid).json()
            a.get_by_role('button',name='Проверить публикацию',exact=True).click();expect(a.locator('#help-approval')).to_be_visible()
            if kind=='lost_ack':
                def lose_ack(route):
                    route.fetch();route.abort()
                ca.route('**/api/v1/help/begin-edit',lose_ack)
                a.locator('#help-edit-back').click();expect(a.locator('#help-edit-status')).to_contain_text('сервер не подтвердил')
                check('lost_ack_does_not_unlock',not a.locator('#help-text').is_editable() and actual()['version']==2,{'text_editable':a.locator('#help-text').is_editable(),'state':actual()})
                a.wait_for_timeout(1200) # More than two polling periods: pending retry must keep its original key/version.
                ca.unroute('**/api/v1/help/begin-edit')
                a.locator('#help-edit-back').click();expect(a.locator('#help-text')).to_be_editable()
                item=actual();check('retry_same_key_one_transition',item['version']==2 and [e['action'] for e in item['events']]==['draft','begin_edit'],item)
                check('recipient_still_private',cb.request.get(origin+'/api/v1/help/requests/'+rid).status==404,'GET404')
            else:
                second=ca.new_page();second.goto(origin+'/app');expect(second.locator('#shell')).to_be_visible();second.locator('#help-panel > summary').click();second.locator('#help-refresh').click();second.get_by_role('button',name='Проверить публикацию',exact=True).click();expect(second.locator('#help-approval')).to_be_visible()
                held=[];ca.route('**/api/v1/help/begin-edit',lambda route:held.append(route))
                a.locator('#help-edit-back').click()
                for _ in range(100):
                    if held:break
                    a.wait_for_timeout(20)
                assert held,'edit request not observed'
                check('inflight_fields_locked',not a.locator('#help-text').is_editable(),a.locator('#help-edit-status').inner_text())
                with second.expect_response(lambda r:r.url.endswith('/api/v1/help/commit')) as published:second.locator('#help-confirm').click()
                assert published.value.status==200
                with a.expect_response(lambda r:r.url.endswith('/api/v1/help/begin-edit')) as rejected:held[0].continue_()
                expect(a.locator('#help-edit-status')).to_contain_text('PUBLISHED');expect(second.locator('#help-edit-status')).to_contain_text('PUBLISHED')
                item=actual();check('publish_wins_edit409',rejected.value.status==409 and item['state']=='PUBLISHED' and item['version']==2 and [e['action'] for e in item['events']]==['draft','publish'],{'edit_status':rejected.value.status,'state':item})
                check('both_tabs_actual_and_locked',not a.locator('#help-text').is_editable() and not second.locator('#help-text').is_editable(),{'tab1':a.locator('#help-edit-status').inner_text(),'tab2':second.locator('#help-edit-status').inner_text()})
                check('only_one_request',len(cb.request.get(origin+'/api/v1/help/requests').json()['items'])==1,'one published request')
                second.screenshot(path=str(root/'second-tab.png'),full_page=True)
            a.screenshot(path=str(root/'author.png'),full_page=True)
        except Exception as exc:
            import traceback
            checks.append({'check':'complete_case','status':'BLOCKED','actual':type(exc).__name__+' at '+traceback.extract_tb(exc.__traceback__)[-1].name})
            a.screenshot(path=str(root/'blocked.png'),full_page=True)
        finally:browser.close();server.shutdown();server.server_close();thread.join()
    result={'case':kind,'checks':checks,'status':'PASS' if all(c['status']=='PASS' for c in checks) else 'FAIL','mode':'controlled synthetic localhost; not HF/live model'}
    (root/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--chrome',required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();args.output.mkdir()
    from xblago.core.sqlite_safety import require_safe_sqlite
    require_safe_sqlite()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:results=[run(pw,args.chrome,args.output/k,k) for k in ('lost_ack','publish_wins')]
    result={'source_sha':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(),'cases':results,'status':'PASS' if all(r['status']=='PASS' for r in results) else 'FAIL'}
    (args.output/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(result['status']);raise SystemExit(0 if result['status']=='PASS' else 1)


if __name__=='__main__':main()
