"""Synthetic two-browser biography consent check; no live HF/model credentials."""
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
from tools.staging_biography import FLAG

TEXT='Меня зовут Антон, мне 34 года, я живу в Туле. Изучаю астрономию и электронику. Могу научить паять. Хочу открыть мастерскую'


def run(chrome,out,text=TEXT,sharing=False):
    from playwright.sync_api import sync_playwright,expect
    events=[]
    class Provider(Scripted):
        def generate(self,context):
            events.append({'purpose':context.purpose,'memory_keys':sorted(context.memory)})
            return 'В доступной памяти нет этих сведений.'
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{FLAG:'synthetic-only'}),patch.object(web,'build_chat_provider',return_value=Provider()),sync_playwright() as pw:
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        origin='http://127.0.0.1:'+str(server.server_port)
        store,instance=state(Path(tmp)/'new',origin,'synthetic-biography-invite-123456789')
        server.origin=origin;server.blago_web_app=web.WebApp(store)
        server.version={'provider':'scripted','source_sha':'synthetic-biography-lab','instance_id':instance}
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        browser=pw.chromium.launch(executable_path=chrome,headless=True)
        ca=browser.new_context();cb=browser.new_context()
        for c in (ca,cb):c.route('**/*',lambda r:r.continue_() if urlsplit(r.request.url).hostname=='127.0.0.1' else r.abort())
        a=ca.new_page();b=cb.new_page();metadata=[]
        def observe(response):
            path=urlsplit(response.url).path
            if path.startswith('/api/v1/'):
                metadata.append({'path':path,'status':response.status,'type':response.headers.get('content-type'),'redirect':300<=response.status<400})
        a.on('response',observe);b.on('response',observe)
        def register(page,user):
            page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill(user)
            page.locator('#password').fill('synthetic-biography-password');page.locator('#invite').fill('synthetic-biography-invite-123456789');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible()
        def tab(page,name):
            page.locator('#tools-toggle').click();page.locator('.nav-btn[data-tab='+name+']').click()
        def send(page,text):
            page.locator('#chat-input').fill(text)
            with page.expect_response(lambda r:r.url.endswith('/api/v1/chat/messages') and r.request.method=='POST') as response:page.locator('#send-btn').click()
            assert response.value.status==200
            return response.value.json()
        try:
            register(a,'synthetic_biography_A');register(b,'synthetic_biography_B')
            draft=send(a,text)
            expect(a.locator('#biography-consent')).to_be_visible()
            assert ca.request.get(origin+'/api/v1/memory').json()['facts']=={}
            a.locator('input[data-bio-key="city"]').check()
            expected={'city':'Туле'}
            if sharing:
                expect(a.locator('[data-bio-source=city]')).to_contain_text('«я живу в Туле»')
                unknown=a.locator('[data-bio-unresolved]');expect(unknown).to_have_count(1)
                expect(unknown).to_contain_text(draft['biography_draft']['unresolved'][0]['quote'])
                unknown.get_by_role('button',name='Уточнить',exact=True).click()
                unknown.get_by_role('button',name='Пропустить эту часть',exact=True).click()
                expect(unknown).to_contain_text('Пропущено')
                assert a.locator('input[data-bio-key="city"]').is_checked()
                assert a.locator('input[data-bio-key="skill:teaching"]').count()==0
                unknown.scroll_into_view_if_needed();a.screenshot(path=str(out/'unresolved.png'))
            else:
                a.locator('input[data-bio-key="skill:teaching"]').check();expected['skill:teaching']='научить паять'
            assert not a.locator('input[data-bio-key="age"]').is_checked()
            a.locator('#biography-consent').scroll_into_view_if_needed()
            a.screenshot(path=str(out/'draft.png'))
            with a.expect_response(lambda r:r.url.endswith('/api/v1/biography/confirm')) as response:a.locator('[data-testid="biography-confirm"]').click()
            assert response.value.status==200
            expect(a.locator('#biography-consent')).to_have_count(0)
            assert ca.request.get(origin+'/api/v1/memory').json()['facts']==expected
            tab(a,'profile');expect(a.locator('#memory-list')).to_contain_text('Туле');
            if not sharing:expect(a.locator('#memory-list')).to_contain_text('научить паять')
            assert '34' not in a.locator('#memory-list').inner_text()
            a.locator('#logout').click();expect(a.locator('#auth')).to_be_visible()
            a.locator('#auth-toggle').click() # registration mode from first login, switch to ordinary login
            a.locator('#username').fill('synthetic_biography_A');a.locator('#password').fill('synthetic-biography-password');a.locator('#auth-submit').click();expect(a.locator('#shell')).to_be_visible()
            # Current tab is profile after same-document logout/login.
            expect(a.locator('#memory-list')).to_contain_text('Туле');a.screenshot(path=str(out/'memory-after-login.png'))
            tab(a,'chat');answer=send(a,'Откуда ты знаешь, где я живу?')['reply']
            assert '«я живу в Туле»' in answer,answer
            expect(a.locator('#chat-stream')).to_contain_text('«я живу в Туле»');a.locator('#chat-stream .bubble').last.scroll_into_view_if_needed();a.screenshot(path=str(out/'source.png'))
            tab(b,'profile');assert not any(v in b.locator('#memory-list').inner_text() for v in ('Туле','паять'))
            assert cb.request.get(origin+'/api/v1/memory').json()['facts']=={}
            tab(b,'chat');before=len(events);reply=send(b,'Где я живу и чему могу научить?')['reply']
            assert 'Туле' not in reply and 'паять' not in reply
            assert events[before:] and all(not e['memory_keys'] for e in events[before:])
            veto=send(b,'Не запоминай. '+text)
            assert 'biography_draft' not in veto and cb.request.get(origin+'/api/v1/memory').json()['facts']=={}
            result={'format':'blago-biography-browser-1','result':'PASS','provider':'CONTROLLED SYNTHETIC, NOT LIVE QWEN','scenarios':{'draft_no_write':'PASS','per_field_selection_age_skipped':'PASS','unknown_not_saved_or_published':'PASS' if sharing else 'N/A','logout_login_memory':'PASS','original_city_phrase':'PASS','B_memory_profile_reply_isolation':'PASS','do_not_remember':'PASS'},'saved':expected,'source_answer':answer,'source_turn_id':draft['biography_draft']['turn_id'],'http':metadata,'live_qwen':'NOT EXECUTED','actual_HF_current_Chrome':'NOT EXECUTED'}
            (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        finally:
            browser.close();server.shutdown();server.server_close();worker.join()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir();run(a.chrome,a.output)
    for name,wording in [('sharing','Могу поделиться этими знаниями с кем угодно'),('unfamiliar','Иногда мастерю необычные штуки по выходным')]:
        case=a.output/name;case.mkdir();run(a.chrome,case,TEXT.replace('Могу научить паять',wording),sharing=True)


if __name__=='__main__':main()
