"""Three fresh mobile Chrome contexts; all positive mutations through UI.

Read-only HTTP observations and separately labelled negative/replay probes are
not substituted for participant clicks. No passwords, invitation or cookies in evidence.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit


def run(chrome,out):
    from playwright.sync_api import sync_playwright,expect
    out.mkdir(parents=True,exist_ok=False)
    results=[];steps=[];network=[];server=None;browser=None
    def check(name,ok,observed):
        results.append({'check':name,'status':'PASS' if ok else 'FAIL','observed':observed})
        if not ok:raise AssertionError(name)
    def snap(label,role,page,server_state=None):
        # Never capture invite/password fields or auth requests.
        page.screenshot(path=str(out/(label+'-'+role+'.png')),full_page=True,mask=[page.locator('#pilot-invite-result')])
        steps.append({'step':label,'role':role,'visible_help':page.locator('#help-items').inner_text() if page.locator('#help-items').count() else 'NOT OPENED','server':server_state})
    with tempfile.TemporaryDirectory(prefix='blago-closed-e2e-') as tmp,sync_playwright() as pw:
        state=Path(tmp)/'synthetic-state'
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        origin='http://127.0.0.1:'+str(port)
        env=dict(os.environ,BLAGO_CLOSED_HELP_PILOT='synthetic-only')
        logs=[]
        def start():
            child=subprocess.Popen([sys.executable,'-u','-m','tools.closed_pilot','--root',str(state),'--port',str(port)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            line=child.stdout.readline()
            if not line:
                raise RuntimeError('Sandbox startup failed: '+child.stderr.read()[-1600:])
            version=json.loads(line);logs.append(version);return child,version
        def stop(child):
            child.terminate()
            try:child.wait(timeout=10)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        try:
            server,version=start();operator=json.loads((state.parent/(state.name+'-operator.json')).read_text())
            browser=pw.chromium.launch(executable_path=chrome,headless=True)
            contexts=[browser.new_context(viewport={'width':390,'height':844}) for _ in range(3)]
            pages=[c.new_page() for c in contexts];a,b,c=pages;ca,cb,cc=contexts
            for role,context,page in zip(('A','B','C'),contexts,pages):
                context.route('**/*',lambda r:r.continue_() if urlsplit(r.request.url).hostname=='127.0.0.1' else r.abort())
                page.on('pageerror',lambda error,role=role:steps.append({'role':role,'browser_error':str(error)}))
                page.on('response',lambda r,role=role:network.append({'role':role,'path':urlsplit(r.url).path,'method':r.request.method,'status':r.status,'content_type':r.headers.get('content-type')}) if '/api/v1/' in r.url else None)
            def register(page,role,invite):
                page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_closed_'+role);page.locator('#password').fill('synthetic-closed-password-only');page.locator('#invite').fill(invite);page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible()
                page.locator('#help-panel > summary').click();page.locator('#help-refresh').click();expect(page.locator('#help-code')).not_to_be_empty()
            def send(page,text):
                page.locator('#chat-input').fill(text)
                with page.expect_response(lambda r:r.url.endswith('/api/v1/chat/messages') and r.request.method=='POST') as res:page.locator('#send-btn').click()
                payload=res.value.json();expect(page.locator('#send-btn')).to_be_enabled();check('chat_http_200',res.value.status==200,{'status':res.value.status,'reply':payload.get('reply')});return payload
            def feed(ctx):return ctx.request.get(origin+'/api/v1/help/requests').json()['items']
            def action(page,name):
                page.get_by_role('button',name=name,exact=True).click();expect(page.locator('#help-approval')).to_be_visible();page.locator('#help-confirm').click();expect(page.locator('#help-approval')).to_be_hidden()
            def tab(page,name):page.locator('#tools-toggle').click();page.locator('.nav-btn[data-tab='+name+']').click()
            register(a,'A',operator['invite'])
            a.locator('#pilot-invite-open').click();expect(a.locator('#pilot-invite-result')).to_be_visible();invite=a.locator('#pilot-invite-code').inner_text()
            check('A_issues_existing_model_invitation_in_UI',bool(invite) and a.locator('#pilot-entry-url').get_attribute('href')=='/app',{'model':'existing shared invitation','token':'REDACTED'})
            a.locator('#pilot-invite-hide').click();register(b,'B',invite);register(c,'C',invite)
            check('three_distinct_profiles',len({ctx.request.get(origin+'/api/v1/me').json()['profile']['blago_user_id'] for ctx in contexts})==3,True)
            # Exact source and explicit per-field memory consent; no automatic write.
            draft=send(a,'Я живу в Туле')
            expect(a.locator('#biography-consent')).to_be_visible()
            check('fact_waits_for_explicit_consent',ca.request.get(origin+'/api/v1/memory').json()['facts']=={},True)
            a.locator('input[data-bio-key=city]').check();a.locator('[data-testid=biography-confirm]').click();expect(a.locator('#biography-consent')).to_have_count(0)
            check('confirmed_city_saved',ca.request.get(origin+'/api/v1/memory').json()['facts']=={'city':'Туле'},True)
            answer=send(a,'Откуда ты знаешь, где я живу?')['reply'];check('exact_source_phrase','«Я живу в Туле»' in answer,answer)
            advice=send(a,'Как самому починить велосипед?');check('advice_not_help_request','help_suggestion' not in advice and bool(advice['reply']) and feed(ca)==[],advice['reply'])
            request=send(a,'Ищу человека, который поможет починить велосипед');check('request_is_suggestion_only','help_suggestion' in request and feed(ca)==[],request.get('help_suggestion'))
            a.get_by_role('button',name='Подготовить черновик',exact=True).last.click();expect(a.locator('#help-text')).to_have_value('Ищу человека, который поможет починить велосипед.')
            code=b.locator('#help-code').inner_text();a.locator('#help-audience').fill(code);a.locator('#help-use-city').check();expect(a.locator('#help-text')).to_have_value('Ищу человека, который поможет починить велосипед.\nГород: Туле.')
            a.locator('#help-draft').dblclick();expect(a.locator('#help-items')).to_contain_text('DRAFT');rid=feed(ca)[0]['id'];path='/api/v1/help/requests/'+rid
            check('one_private_draft',len(feed(ca))==1 and cb.request.get(origin+path).status==404 and cc.request.get(origin+path).status==404,True)
            with a.expect_response('**/api/v1/help/prepare') as old:a.get_by_role('button',name='Проверить публикацию',exact=True).click()
            old_challenge=old.value.json()['challenge'];snap('initial-preview','A',a,feed(ca)[0])
            a.locator('#help-edit-back').click();expect(a.locator('#help-text')).to_be_editable()
            final='Ищу соседа, который покажет, как поправить цепь детского велосипеда. Время согласуем отдельно.'
            a.locator('#help-use-city').uncheck();a.locator('#help-text').fill(final)
            # Controlled network outage on background read in the editing tab.
            a.route('**'+path,lambda r:r.fulfill(status=503,content_type='application/json',body='{"error":"synthetic interrupted read"}'))
            expect(a.locator('#help-edit-status')).to_contain_text('не подтверждено сервером');expect(a.locator('#help-text')).not_to_be_editable();a.unroute('**'+path)
            expect(a.locator('#help-text')).to_be_editable();expect(a.locator('#help-edit-status')).to_contain_text('Связь восстановлена')
            check('interrupted_edit_preserves_text_and_recipient',a.locator('#help-text').input_value()==final and a.locator('#help-audience').input_value()==code,True)
            csrf=ca.request.get(origin+'/api/v1/me').json()['csrf']
            stale=ca.request.post(origin+'/api/v1/help/commit',data={'challenge':old_challenge,'confirmation':'ПОДТВЕРЖДАЮ'},headers={'Origin':origin,'X-CSRF-Token':csrf})
            check('separate_stale_confirmation_probe_409',stale.status==409 and feed(ca)[0]['state']=='DRAFT' and cb.request.get(origin+path).status==404,{'status':stale.status})
            action(a,'Изменить текст и аудиторию')
            with a.expect_response('**/api/v1/help/prepare') as last:a.get_by_role('button',name='Проверить публикацию',exact=True).click()
            preview=last.value.json();check('complete_new_preview',preview['request']['text']==final and preview['request']['audience']==[code],{'text':preview['request']['text'],'audience_matches_B':preview['request']['audience']==[code]});snap('final-preview','A',a)
            with a.expect_response('**/api/v1/help/commit') as published:a.locator('#help-confirm').dblclick()
            receipt=published.value.json();expect(a.locator('#help-items')).to_contain_text('PUBLISHED');expect(a.locator('#chat-stream')).to_contain_text('Просьба отправлена')
            b.locator('#help-refresh').click();expect(b.locator('#help-items')).to_contain_text(final)
            item=cb.request.get(origin+path).json();check('preview_recipient_API_exact',item['text']==final and len(feed(ca))==len(feed(cb))==1 and 'Туле' not in item['text'],{'preview':final,'recipient_text':item['text']})
            check('C_feed_and_by_ID_denied',feed(cc)==[] and cc.request.get(origin+path).status==404,True);snap('received','B',b,item);snap('outside','C',c,{'GET':404,'feed':[]})
            replay=ca.request.post(origin+'/api/v1/help/commit',data={'challenge':preview['challenge'],'confirmation':'ПОДТВЕРЖДАЮ'},headers={'Origin':origin,'X-CSRF-Token':csrf});check('separate_publish_replay_same_receipt',replay.status==200 and replay.json()==receipt,{'status':replay.status})
            action(b,'Предложить помощь');a.locator('#help-refresh').click();expect(a.locator('#help-items')).to_contain_text('OFFERED');action(a,'Принять это предложение');action(a,'Подтвердить результат');expect(a.locator('#help-items')).to_contain_text('AWAITING_CONFIRMATION')
            b.locator('#help-refresh').click();action(b,'Подтвердить результат');expect(b.locator('#help-items')).to_contain_text('COMPLETED');a.locator('#help-refresh').click();expect(a.locator('#help-items')).to_contain_text('COMPLETED')
            completed=feed(ca)[0];check('mutual_confirmation_single_result',completed['state']=='COMPLETED' and sum(e['action']=='confirm' for e in completed['events'])==2 and len(feed(ca))==1,completed)
            snap('completed','A',a,completed);snap('completed','B',b,feed(cb)[0])
            veto=send(b,'Не запоминай, я живу в Омске');check('do_not_remember',cb.request.get(origin+'/api/v1/memory').json()['facts']=={} and 'biography_draft' not in veto,True)
            b_reply=send(b,'Откуда ты знаешь, где я живу?')['reply'];check('B_cannot_read_A_fact','Туле' not in b_reply and cb.request.get(origin+'/api/v1/memory').json()['facts']=={},b_reply)
            for page in pages:
                tab(page,'profile');page.locator('#logout').click();expect(page.locator('#auth')).to_be_visible()
            check('logout_me_401',all(ctx.request.get(origin+'/api/v1/me').status==401 for ctx in contexts),True)
            stop(server);server,after=start();check('real_process_restart_same_lineage',after['instance_id']==version['instance_id'],{'same_instance_id':True})
            for role,page in zip(('A','B','C'),pages):
                page.goto(origin+'/app');expect(page.locator('#auth')).to_be_visible();page.locator('#username').fill('synthetic_closed_'+role);page.locator('#password').fill('synthetic-closed-password-only');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible();page.locator('#help-panel > summary').click();page.locator('#help-refresh').click()
            check('restart_preserves_completed_and_visibility',feed(ca)[0]['state']==feed(cb)[0]['state']=='COMPLETED' and feed(cc)==[],True)
            tab(a,'profile');expect(a.locator('#memory-list')).to_contain_text('Туле');tab(a,'chat');source=send(a,'Откуда ты знаешь, где я живу?')['reply'];check('restart_preserves_memory_and_source','«Я живу в Туле»' in source,source)
            tab(b,'profile');check('B_profile_empty',not any(x in b.locator('#memory-list').inner_text() for x in ('Туле','Омске')),True)
            check('C_still_denied_after_restart',cc.request.get(origin+path).status==404,True)
            status='PASS'
        except Exception as exc:
            import traceback
            results.append({'check':'complete_UI_cycle','status':'FAIL','error':type(exc).__name__,'details':str(exc)[-1800:],'location':traceback.extract_tb(exc.__traceback__)[-1].name});status='FAIL'
            if browser:
                for role,page in zip(('A','B','C'),pages):
                    try:snap('blocked',role,page)
                    except Exception:pass
        finally:
            if browser:browser.close()
            if server and server.poll() is None:stop(server)
    report={'status':status,'source':logs[0] if logs else None,'browser':browser.version if browser else None,'checks':results,'steps':steps,'network_metadata':network,'live_model':{'status':'NOT EXECUTED','blocker':'Dedicated BLAGO_TEST_HF_TOKEN and synthetic approval absent; scripted responses are not model evidence'},'physical_Android_iPhone':'NOT EXECUTED','HF_iframe':'NOT EXECUTED','positive_mutations':'browser buttons only; operator A seed invitation read from NEW local state; A hands same code to B/C through UI','separate_HTTP_probes':'read-only visibility; stale 409; idempotent committed publish replay'}
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':status,'checks':len(results),'output':str(out)}));return status


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();raise SystemExit(0 if run(a.chrome,a.output)=='PASS' else 1)


if __name__=='__main__':main()
