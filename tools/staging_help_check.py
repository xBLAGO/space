"""Three synthetic browser contexts: canonical Help01 chat cycle; no HF/LLM."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit
from unittest.mock import patch
from tools.staging_web import Handler,Scripted,state,web
from tools.staging_help import FLAG,REQUEST

TEXT='Хочу научиться паять, ищу человека, который покажет основы'


def run(chrome,out):
    from playwright.sync_api import sync_playwright,expect
    class Provider(Scripted):
        def generate(self,context):return 'Начни с безопасности: вентиляция, защитные очки и учебная плата. Затем потренируйся на ненужных деталях.'
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{FLAG:'synthetic-only'}),patch.object(web,'build_chat_provider',return_value=Provider()),sync_playwright() as pw:
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);origin='http://127.0.0.1:'+str(server.server_port)
        store,instance=state(Path(tmp)/'new-help',origin,'synthetic-help-chat-invite-123456789')
        server.origin=origin;server.blago_web_app=web.WebApp(store);server.version={'provider':'scripted','source_sha':'synthetic-help-chat-lab','instance_id':instance}
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        browser=pw.chromium.launch(executable_path=chrome,headless=True)
        contexts=[browser.new_context() for _ in range(3)];pages=[c.new_page() for c in contexts];metadata=[]
        for role,context,page in zip(('A','B','C'),contexts,pages):
            context.route('**/*',lambda r:r.continue_() if urlsplit(r.request.url).hostname=='127.0.0.1' else r.abort())
            def observe(response,role=role):
                path=urlsplit(response.url).path
                if path.startswith('/api/v1/'):
                    metadata.append({'role':role,'path':path,'method':response.request.method,'status':response.status,'type':response.headers.get('content-type'),'redirect':300<=response.status<400})
            page.on('response',observe)
        def send(page,text):
            page.locator('#chat-input').fill(text)
            with page.expect_response(lambda r:r.url.endswith('/api/v1/chat/messages') and r.request.method=='POST') as response:page.locator('#send-btn').click()
            assert response.value.status==200
            return response.value.json()
        def action(page,name):
            page.get_by_role('button',name=name,exact=True).first.click();expect(page.locator('#help-approval')).to_be_visible()
            page.locator('#help-confirm').click();expect(page.locator('#help-approval')).to_be_hidden()
        try:
            for page,role in zip(pages,('A','B','C')):
                page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_help_chat_'+role)
                page.locator('#password').fill('synthetic-help-chat-password');page.locator('#invite').fill('synthetic-help-chat-invite-123456789');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible()
                page.locator('#help-panel > summary').click();page.locator('#help-refresh').click();expect(page.locator('#help-code')).not_to_be_empty()
            a,b,c=pages;ca,cb,cc=contexts;code=b.locator('#help-code').inner_text()
            send(a,'Я живу в Туле');assert ca.request.get(origin+'/api/v1/memory').json()['facts']['city']=='Туле'
            advice=send(a,'Как научиться паять?');assert 'help_suggestion' not in advice and 'безопасности' in advice['reply']
            assert ca.request.get(origin+'/api/v1/help/requests').json()['items']==[]
            direct=send(a,'Ищу человека, который научит паять');assert direct['help_suggestion']['text']==REQUEST
            result=send(a,TEXT);assert result['help_suggestion']['text']==REQUEST and 'Туле' not in str(result)
            assert ca.request.get(origin+'/api/v1/help/requests').json()['items']==[]
            a.get_by_role('button',name='Подготовить черновик',exact=True).last.click()
            expect(a.locator('#help-text')).to_have_value(REQUEST);assert not a.locator('#help-use-city').is_checked()
            held=[]
            a.route('**/api/v1/memory',lambda r:held.append(r))
            with a.expect_request('**/api/v1/memory'):a.locator('#help-use-city').check()
            a.locator('#help-use-city').uncheck()
            assert held
            held[0].fulfill(status=200,content_type='application/json',body='{"facts":{"city":"Туле"}}')
            a.unroute('**/api/v1/memory')
            a.evaluate('()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
            expect(a.locator('#help-text')).to_have_value(REQUEST)
            a.locator('#help-use-city').check();expect(a.locator('#help-text')).to_have_value(REQUEST+'\nГород: Туле.')
            a.locator('#help-use-city').uncheck();expect(a.locator('#help-text')).to_have_value(REQUEST)
            a.locator('#help-audience').fill(code)
            a.screenshot(path=str(out/'draft-preview.png'),full_page=True)
            a.locator('#help-draft').dblclick();expect(a.locator('#help-items')).to_contain_text('DRAFT')
            a.locator('#help-draft').click();expect(a.locator('#help-items')).to_contain_text('DRAFT')
            feed=ca.request.get(origin+'/api/v1/help/requests').json();assert len(feed['items'])==1
            rid=feed['items'][0]['id'];assert feed['items'][0]['text']==REQUEST
            for page,context in ((b,cb),(c,cc)):
                page.locator('#help-refresh').click();expect(page.locator('#help-items')).to_be_empty()
                assert context.request.get(origin+'/api/v1/help/requests/'+rid).status==404
            assert 'Просьба отправлена' not in a.locator('#chat-stream').inner_text()
            a.get_by_role('button',name='Проверить публикацию',exact=True).click();expect(a.locator('#help-approval')).to_be_visible()
            expect(a.locator('#help-preview')).to_contain_text(REQUEST);assert 'Туле' not in a.locator('#help-preview').inner_text()
            # Controlled pre-backend HTTP failure: not a real disk-failure claim.
            a.route('**/api/v1/help/commit',lambda r:r.fulfill(status=503,content_type='application/json',body='{"error":"synthetic storage unavailable"}'))
            with a.expect_response(lambda r:r.url.endswith('/api/v1/help/commit')) as failed:a.locator('#help-confirm').click()
            assert failed.value.status==503
            expect(a.locator('#help-confirm')).to_be_enabled()
            assert 'Просьба отправлена' not in a.locator('#chat-stream').inner_text()
            assert ca.request.get(origin+'/api/v1/help/requests').json()['items'][0]['state']=='DRAFT'
            a.unroute('**/api/v1/help/commit')
            a.locator('#help-confirm').dblclick();expect(a.locator('#help-items')).to_contain_text('PUBLISHED')
            expect(a.locator('#chat-stream')).to_contain_text('Просьба отправлена')
            a.locator('#help-draft').click();expect(a.locator('#help-items')).to_contain_text('PUBLISHED')
            published=ca.request.get(origin+'/api/v1/help/requests').json()['items'];assert len(published)==1
            assert [e['action'] for e in published[0]['events']]==['draft','publish']
            b.locator('#help-refresh').click();expect(b.locator('#help-items')).to_contain_text(REQUEST)
            assert len(cb.request.get(origin+'/api/v1/help/requests').json()['items'])==1
            assert 'Туле' not in b.locator('#help-items').inner_text()
            c.locator('#help-refresh').click();expect(c.locator('#help-items')).to_be_empty()
            assert cc.request.get(origin+'/api/v1/help/requests/'+rid).status==404
            action(b,'Предложить помощь');a.locator('#help-refresh').click();expect(a.locator('#help-items')).to_contain_text('OFFERED')
            action(a,'Принять это предложение');action(a,'Подтвердить результат');expect(a.locator('#help-items')).to_contain_text('AWAITING_CONFIRMATION')
            b.locator('#help-refresh').click();action(b,'Подтвердить результат');expect(b.locator('#help-items')).to_contain_text('COMPLETED')
            a.locator('#help-refresh').click();expect(a.locator('#help-items')).to_contain_text('COMPLETED');expect(a.locator('#help-stats')).to_contain_text('1')
            completed=ca.request.get(origin+'/api/v1/help/requests').json()['items'][0]
            assert [e['action'] for e in completed['events']]==['draft','publish','offer','accept','confirm','confirm']
            assert cc.request.get(origin+'/api/v1/help/requests').json()['items']==[]
            a.locator('#help-items').scroll_into_view_if_needed();a.screenshot(path=str(out/'completed-A.png'),full_page=True)
            b.screenshot(path=str(out/'completed-B.png'),full_page=True);c.screenshot(path=str(out/'outside-C.png'),full_page=True)
            server.blago_web_app=web.WebApp(__import__('xblago.core.integration',fromlist=['preflight']).preflight(store.path))
            a.reload();expect(a.locator('#shell')).to_be_visible();a.locator('#help-panel > summary').click();a.locator('#help-refresh').click();expect(a.locator('#help-items')).to_contain_text('COMPLETED')
            report={'format':'blago-staging-help-chat-1','result':'PASS','provider':'CONTROLLED SYNTHETIC, NOT LIVE QWEN','scenarios':{'advice_not_request':'PASS','direct_request_suggestion':'PASS','exact_editable_draft':'PASS','city_opt_in_only':'PASS','late_city_response_after_uncheck':'PASS','owner_only_before_confirm':'PASS','duplicate_click_one_request':'PASS','no_success_on_503':'PASS','selected_B_only':'PASS','outside_C_404':'PASS','offer_accept_mutual_confirm':'PASS','restart_retains_completed':'PASS'},'request_text':REQUEST,'final_state':completed['state'],'events':completed['events'],'actual_HF_new_code':'NOT EXECUTED','live_Qwen':'NOT EXECUTED','http':metadata}
            (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        finally:browser.close();server.shutdown();server.server_close();worker.join()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir();run(a.chrome,a.output)


if __name__=='__main__':main()
