"""Readiness audit, not a product fix. Synthetic localhost; exit nonzero on FAIL.

Human path uses ordinary UI buttons. Two SEPARATE disposable copies submit the
old challenge as negative HTTP probes; they are not represented as human clicks.
No cookie, csrf, password, invite or challenge values enter evidence.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlsplit
from tools.staging_web import Handler,Scripted,state,web
from tools.staging_help import FLAG,REQUEST

BASE='4c353b93f09901000438b39e06d97959c9e47a84'
OLD_LAST='Встреча нужна вечером.'
FINAL=REQUEST+'. Время занятия согласуем отдельно.'


def run_case(pw,chrome,root,kind,fixed=False):
    root.mkdir();rows=[];checks=[];metadata=[];snapshots={};rid=None
    def check(name,condition,expected,actual):
        checks.append({'check':name,'status':'PASS' if condition else 'FAIL','expected':expected,'actual':actual})
    def step(name,role,display,request,response):
        rows.append({'step':name,'role':role,'display':display,'state':request.get('state','UNKNOWN') if request else 'NONE','request_version':request.get('version') if request else None,'response_fragment':response})
    class Provider(Scripted):
        def generate(self,context):return 'Синтетический ответ; не живая модель.'
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{FLAG:'synthetic-only'}),patch.object(web,'build_chat_provider',return_value=Provider()):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);origin='http://127.0.0.1:'+str(server.server_port)
        store,instance=state(Path(tmp)/'new',origin,'synthetic-consent-audit-invite-123456789')
        server.origin=origin;server.blago_web_app=web.WebApp(store);server.version={'provider':'scripted','source_sha':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip() if fixed else BASE,'instance_id':instance}
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        browser=pw.chromium.launch(executable_path=chrome,headless=True)
        contexts=[browser.new_context() for _ in range(3)];pages=[c.new_page() for c in contexts]
        for role,context,page in zip(('A','B','C'),contexts,pages):
            context.route('**/*',lambda r:r.continue_() if urlsplit(r.request.url).hostname=='127.0.0.1' else r.abort())
            def observe(response,role=role):
                path=urlsplit(response.url).path
                if path.startswith('/api/v1/'):
                    metadata.append({'role':role,'method':response.request.method,'path':path,'status':response.status,'type':response.headers.get('content-type'),'redirect':300<=response.status<400})
            page.on('response',observe)
        from playwright.sync_api import expect
        a,b,c=pages;ca,cb,cc=contexts
        def get(ctx,path):
            r=ctx.request.get(origin+path);return r.status,r.json()
        def item():return get(ca,'/api/v1/help/requests/'+rid)[1]
        def private_snapshot(label):
            owner=item();data={}
            for role,ctx,page in [('B',cb,b),('C',cc,c)]:
                page.locator('#help-refresh').click();expect(page.locator('#help-items')).to_be_empty()
                status,feed=get(ctx,'/api/v1/help/requests');direct,body=get(ctx,'/api/v1/help/requests/'+rid)
                data[role]={'feed':feed,'get_status':direct,'get_body':body}
                check(label+'_'+role+'_private',feed['items']==[] and direct==404,'empty feed + GET404',data[role])
                step(label,role,'Список обращений пуст',owner,{'items':feed['items'],'get_status':direct,'get_body':body})
            snapshots[label]=data
        def prepare(action_label):
            with a.expect_response(lambda r:r.url.endswith('/api/v1/help/prepare')) as response:a.get_by_role('button',name=action_label,exact=True).click()
            assert response.value.status==200
            expect(a.locator('#help-approval')).to_be_visible()
            return response.value.json(),json.loads(a.locator('#help-preview').inner_text())
        def commit_ui():
            with a.expect_response(lambda r:r.url.endswith('/api/v1/help/commit')) as response:a.locator('#help-confirm').click()
            assert response.value.status==200
            expect(a.locator('#help-approval')).to_be_hidden()
            return response.value.json()
        def old_probe(challenge):
            csrf=get(ca,'/api/v1/me')[1]['csrf']
            response=ca.request.post(origin+'/api/v1/help/commit',data={'challenge':challenge,'confirmation':'ПОДТВЕРЖДАЮ'},headers={'Origin':origin,'X-CSRF-Token':csrf})
            return response.status,response.json()
        try:
            for role,page in zip(('A','B','C'),pages):
                page.goto(origin+'/app');page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_consent_'+role)
                page.locator('#password').fill('synthetic-consent-password');page.locator('#invite').fill('synthetic-consent-audit-invite-123456789');page.locator('#auth-submit').click();expect(page.locator('#shell')).to_be_visible()
                page.locator('#help-panel > summary').click();page.locator('#help-refresh').click();expect(page.locator('#help-code')).not_to_be_empty()
            code_b=b.locator('#help-code').inner_text();code_c=c.locator('#help-code').inner_text()
            a.locator('#chat-input').fill('Я живу в Туле')
            with a.expect_response(lambda r:r.url.endswith('/api/v1/chat/messages') and r.request.method=='POST'):a.locator('#send-btn').click()
            assert get(ca,'/api/v1/memory')[1]['facts']['city']=='Туле'
            a.locator('#help-text').fill(REQUEST+'. '+OLD_LAST);a.locator('#help-audience').fill(code_b);a.locator('#help-use-city').check()
            expect(a.locator('#help-text')).to_have_value(REQUEST+'. '+OLD_LAST+'\nГород: Туле.')
            a.locator('#help-draft').click();expect(a.locator('#help-items')).to_contain_text('DRAFT')
            owned=get(ca,'/api/v1/help/requests')[1]['items'];assert len(owned)==1;rid=owned[0]['id']
            initial,preview=prepare('Проверить публикацию');old_challenge=initial['challenge'];prepared_at=time.monotonic()
            snapshots['initial_preview']=preview
            check('initial_preview_B_city',preview['текст']==REQUEST+'. '+OLD_LAST+'\nГород: Туле.' and preview['аудитория']==[code_b],'old exact text, B code, city',preview)
            step('01_initial_publish_preview','A',preview,item(),{'id':rid,'state':'DRAFT','version':1,'text':preview['текст']})
            private_snapshot('02_before_publish')
            second=None
            if fixed and kind=='main':
                second=ca.new_page();second.goto(origin+'/app');expect(second.locator('#shell')).to_be_visible()
                second.locator('#help-panel > summary').click();second.locator('#help-refresh').click()
                second.get_by_role('button',name='Проверить публикацию',exact=True).click()
                expect(second.locator('#help-approval')).to_be_visible()
                # Freeze background polling in this tab only, so the stale
                # confirmation reaches the server instead of being hidden first.
                second.evaluate('for(let i=1;i<10000;i++)clearInterval(i)')
            if fixed:
                expect(a.locator('#help-text')).to_have_attribute('readonly','')
                if kind=='main':
                    # Server failure must never unlock fields. This is controlled
                    # localhost transport injection, not a provider/live test.
                    ca.route('**/api/v1/help/begin-edit',lambda route:route.fulfill(status=503,content_type='application/json',body='{"error":"synthetic transition unavailable"}'))
                    a.locator('#help-edit-back').click()
                    expect(a.locator('#help-edit-status')).to_contain_text('сервер не подтвердил')
                    check('unconfirmed_transition_fields_locked',not a.locator('#help-text').is_editable() and item()['version']==1,'readonly and unchanged v1',a.locator('#help-edit-status').inner_text())
                    ca.unroute('**/api/v1/help/begin-edit')
                with a.expect_response(lambda r:r.url.endswith('/api/v1/help/begin-edit')) as transition:a.locator('#help-edit-back').click()
                assert transition.value.status==200
                expect(a.locator('#help-text')).to_be_editable()
                check('server_cancel_before_fields_editable',item()['state']=='DRAFT' and item()['version']==2,'DRAFT v2 before fields editable',item())
                step('02_server_edit_ack','A',a.locator('#help-edit-status').inner_text(),item(),transition.value.json())
                if second:
                    with second.expect_response(lambda r:r.url.endswith('/api/v1/help/commit')) as stale:second.locator('#help-confirm').click()
                    expect(second.locator('#help-edit-status')).to_contain_text('DRAFT')
                    check('two_tabs_edit_wins_stale_click_409',stale.value.status==409 and item()['state']=='DRAFT','HTTP409, both tabs DRAFT',{'status':stale.value.status,'tab1':a.locator('#help-edit-status').inner_text(),'tab2':second.locator('#help-edit-status').inner_text()})
                    second.screenshot(path=str(root/'stale-second-tab.png'),full_page=True)
                    second.close()
            if kind!='audience_only_probe':
                a.locator('#help-use-city').uncheck();expect(a.locator('#help-approval')).to_be_hidden()
                a.locator('#help-text').fill(FINAL);expect(a.locator('#help-approval')).to_be_hidden()
            if kind!='text_only_probe':
                a.locator('#help-audience').fill(code_c);expect(a.locator('#help-approval')).to_be_hidden()
            fields={'text':a.locator('#help-text').input_value(),'audience':a.locator('#help-audience').input_value(),'preview_visible':a.locator('#help-approval').is_visible(),'city_checkbox':a.locator('#help-use-city').is_checked()}
            check('old_UI_confirmation_hidden',not fields['preview_visible'],'old confirmation not visible',fields)
            step('03_local_edits','A',fields,item(),{'id':rid,'state':item()['state'],'version':item()['version'],'text':item()['text'],'note':'server DRAFT has not been revised yet'})
            if kind!='main':
                # Explicit negative probe on a DIFFERENT new DB, not a UI action.
                age=time.monotonic()-prepared_at
                snapshots['old_challenge_age_seconds']=round(age,3)
                if age>=110:raise RuntimeError('probe outside bounded freshness window')
                status,receipt=old_probe(old_challenge);now=item()
                check('old_server_confirmation_rejected_after_local_'+kind,status==409,'HTTP409, still private DRAFT',{'status':status,'receipt':receipt,'request':now})
                step('04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE','A','Отдельный API-пробник, не обычное действие UI',now,{'status':status,'receipt':receipt,'text':now['text']})
                for role,ctx,page in [('B',cb,b),('C',cc,c)]:
                    page.locator('#help-refresh').click()
                    s,body=get(ctx,'/api/v1/help/requests/'+rid)
                    step('05_probe_visibility',role,page.locator('#help-items').inner_text(),now,{'status':s,'body':body})
                a.screenshot(path=str(root/'probe-A.png'),full_page=True)
            if kind=='main' or fixed:
                if fixed and kind!='main':
                    private_snapshot('05_old_permission_denied')
                    a.locator('#help-use-city').uncheck()
                    a.locator('#help-text').fill(FINAL);a.locator('#help-audience').fill(code_c)
                # Save the change using the existing canonical revise ceremony.
                check('revise_path_available',a.get_by_role('button',name='Изменить текст и аудиторию',exact=True).count()==1,'normal revise button',True)
                revised,rev_preview=prepare('Изменить текст и аудиторию')
                check('revise_preview_exact',rev_preview['текст']==FINAL and rev_preview['аудитория']==[code_c],'new exact text + C code',rev_preview)
                step('04_revise_preview','A',rev_preview,item(),{'action':'revise','text':revised['request']['text'],'audience':revised['request']['audience']})
                commit=commit_ui();expect(a.locator('#help-items')).to_contain_text('DRAFT')
                check('revision_is_private_not_publish',commit['state']=='DRAFT' and 'Просьба отправлена' not in a.locator('#chat-stream').inner_text(),'DRAFT, no sent notice',commit)
                step('05_revision_saved','A',a.locator('#help-items').inner_text(),item(),commit)
                private_snapshot('06_after_revision')
                denied,error=old_probe(old_challenge)
                check('old_confirmation_rejected_AFTER_saved_revision',denied==409,'HTTP409',{'status':denied,'body':error})
                step('07_old_confirmation_after_revision','A','Отдельная отрицательная API-проверка',item(),{'status':denied,'body':error})
                final,final_preview=prepare('Проверить публикацию');snapshots['final_preview']=final_preview
                check('final_preview_full_text_and_C',final_preview['текст']==FINAL and final_preview['аудитория']==[code_c] and code_b not in final_preview['аудитория'],'new full text, code exactly C, not B',final_preview)
                step('08_FINAL_publish_preview','A',final_preview,item(),{'action':'publish','text':final['request']['text'],'audience':final['request']['audience'],'version':final['request']['version']})
                a.locator('#help-preview').scroll_into_view_if_needed();a.screenshot(path=str(root/'final-preview-A.png'),full_page=True)
                private_snapshot('09_before_final_confirmation')
                receipt=commit_ui();expect(a.locator('#help-items')).to_contain_text('PUBLISHED')
                c.locator('#help-refresh').click();expect(c.locator('#help-items')).to_contain_text(FINAL)
                status,c_body=get(cc,'/api/v1/help/requests/'+rid)
                card=c.locator('[data-help-id="'+rid+'"] h3');dom=card.text_content();visible=card.inner_text()
                texts={'A_final_preview':final_preview['текст'],'C_card_textContent':dom,'C_card_visible_innerText':visible,'C_API_text':c_body.get('text')}
                snapshots['exact_text_comparison']=texts;snapshots['C_actual_response']=c_body
                check('exact_same_text_for_same_request',status==200 and c_body['id']==rid and all(v==FINAL for v in texts.values()),'all exact strings equal FINAL, same id',texts)
                check('removed_city_and_old_phrase_absent','Туле' not in json.dumps(c_body,ensure_ascii=False) and OLD_LAST not in json.dumps(c_body,ensure_ascii=False) and 'Город:' not in visible,'no removed text in C payload/card',{'text':c_body['text'],'visible':visible})
                step('10_published_C','C',visible,c_body,{'status':status,'id':c_body['id'],'text':c_body['text'],'state':c_body['state'],'version':c_body['version']})
                c.locator('[data-help-id="'+rid+'"]').scroll_into_view_if_needed();c.screenshot(path=str(root/'published-C.png'),full_page=True)
                b.locator('#help-refresh').click();expect(b.locator('#help-items')).to_be_empty()
                bs,bfeed=get(cb,'/api/v1/help/requests');denied,bbody=get(cb,'/api/v1/help/requests/'+rid)
                check('B_list_and_ID_denied',bfeed['items']==[] and denied==404,'empty B feed + GET404',{'feed':bfeed,'id_status':denied,'id_body':bbody})
                step('11_B_denied','B','Список обращений пуст',item(),{'feed':bfeed,'get_status':denied,'get_body':bbody})
                metadata_fields={k:v for k,v in c_body.items() if k!='text'};snapshots['service_fields_separate']=metadata_fields
                check('service_fields_no_old_payload',metadata_fields['audience']==[] and metadata_fields['owner'] is False and [e['action'] for e in metadata_fields['events']]==(['draft','begin_edit','revise','publish'] if fixed else ['draft','revise','publish']) and 'Туле' not in json.dumps(metadata_fields,ensure_ascii=False) and OLD_LAST not in json.dumps(metadata_fields,ensure_ascii=False),'role-scoped fields, 3 event summaries, no old content',metadata_fields)
            report={'case':kind,'baseline_sha':BASE,'role_codes':{'B':code_b,'C':code_c},'request_id':rid,'checks':checks,'steps':rows,'snapshots':snapshots,'network_metadata':metadata,'live_model':'NOT EXECUTED','actual_HF':'NOT EXECUTED'}
        except Exception as exc:
            checks.append({'check':'complete_case','status':'BLOCKED','expected':'complete UI path','actual':type(exc).__name__+' at '+__import__('traceback').extract_tb(exc.__traceback__)[-1].name+'; last checkpoint '+(rows[-1]['step'] if rows else 'registration')})
            report={'case':kind,'baseline_sha':BASE,'checks':checks,'steps':rows,'snapshots':snapshots,'network_metadata':metadata}
        finally:browser.close();server.shutdown();server.server_close();thread.join()
    report['status']='FAIL' if any(c['status']=='FAIL' for c in checks) else 'BLOCKED' if any(c['status']=='BLOCKED' for c in checks) else 'PASS'
    (root/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixed',action='store_true');p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir()
    if not a.fixed:subprocess.run(['git','diff','--exit-code',BASE,'HEAD','--','src','tools/staging_web.py','tools/staging_help.py','tools/staging_biography.py'],check=True)
    from xblago.core.sqlite_safety import require_safe_sqlite
    require_safe_sqlite()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        reports=[run_case(pw,a.chrome,a.output/name,name,a.fixed) for name in ('main','text_only_probe','audience_only_probe')]
    result={'baseline_sha':BASE,'audit_head':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(),'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'cases':{r['case']:r['status'] for r in reports},'independent_DeepSeek_verdict':'NOT EXECUTED','product_changed':a.fixed}
    result['status']='FAIL' if any(r['status']=='FAIL' for r in reports) else 'BLOCKED' if any(r['status']=='BLOCKED' for r in reports) else 'PASS'
    (a.output/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    lines=['# Короткий срез для DeepSeek','',f'Baseline {BASE}; audit HEAD {result["audit_head"]}. Только localhost/synthetic; исправление: {a.fixed}.','']
    for r in reports:
        lines+=['## '+r['case']+' — '+r['status'],'','| Шаг | Роль | Что отображалось | Состояние | Фактический ответ (фрагмент) |','|---|---|---|---|---|']
        for s in r['steps']:
            def cell(v):return (v if isinstance(v,str) else json.dumps(v,ensure_ascii=False)).replace('|','\\|').replace('\n','<br>')
            lines.append('| '+' | '.join(cell(v) for v in (s['step'],s['role'],s['display'],s['state'],s['response_fragment']))+' |')
        lines+=['','Проверки:']+[f'- {c["status"]}: {c["check"]}; ожидалось '+str(c['expected'])+'; фактически '+json.dumps(c['actual'],ensure_ascii=False) for c in r['checks']]+['']
    lines+=['Независимый вердикт DeepSeek: NOT EXECUTED. Этот срез подготовлен для передачи; отдельного канала DeepSeek нет.','']
    (a.output/'FULL_STEPS.md').write_text('\n'.join(lines))
    short=['# Срез для DeepSeek','',f'Baseline {BASE}; audit HEAD {result["audit_head"]}. Исправление: {a.fixed}. Только synthetic/localhost.','', 'Обычный UI-путь — case main. Пробы старого challenge выполнены отдельно на двух новых копиях базы; это не действия человека через UI.','', '| Копия / шаг | Роль | Отображение / состояние | Фактический фрагмент |','|---|---|---|---|']
    wanted={'01_initial_publish_preview','03_local_edits','05_revision_saved','07_old_confirmation_after_revision','08_FINAL_publish_preview','10_published_C','11_B_denied','04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE'}
    for r in reports:
        for row in r['steps']:
            if row['step'] not in wanted:continue
            if r['case']!='main' and row['step']!='04_SEPARATE_HTTP_OLD_CHALLENGE_PROBE':continue
            fragment=row['response_fragment'];display=row['display']
            if isinstance(display,dict):display={k:v for k,v in display.items() if k in ('text','текст','preview_visible','действие')}
            def compact(x):return json.dumps(x,ensure_ascii=False).replace('|','\\|').replace('\n','<br>')
            short.append('| '+r['case']+'/'+row['step']+' | '+row['role']+' | '+compact(display)+'; '+row['state']+' | '+compact(fragment)+' |')
        short+=['']+[c['status']+': '+c['check'] for c in r['checks']]
    short+=['','Полные ответы, роль-коды и точное сравнение text: main/report.json. Служебные поля отдельно: snapshots.service_fields_separate. Имена получателей UI не показывает, только их коды; в main проверяется точное совпадение с кодом C (В).','Независимый вердикт DeepSeek: NOT EXECUTED; срез подготовлен для передачи, прямого канала DeepSeek нет.']
    (a.output/'DEEPSEEK_SLICE.md').write_text('\n'.join(short)+'\n')
    print(json.dumps(result,ensure_ascii=False))
    raise SystemExit(0 if result['status']=='PASS' else 1)


if __name__=='__main__':main()
