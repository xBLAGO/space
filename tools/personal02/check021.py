"""Real loopback HTTP/Identity/SQLite/Chrome acceptance. Only clock and transport faults are injected."""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.async_api import async_playwright, expect
from tools.integration_fixture import create
from tools.personal02.provenance import repository_status
from tools.personal02.runtime import PersonalRuntime
from tools.personal02.server import handler
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp

class Clock:
    value=0
    def __call__(self):return self.value

async def viewport(width,root,out,chrome):
    cfg=create(root,context_fencing=True,lifecycle=True)
    results=[]
    with patch.dict(os.environ,cfg|{'BLAGO_PERSONAL02':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'synthetic-only-021'}):
        web=WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3'))
        passwords={u:secrets.token_urlsafe(24)for u in ('fictional_a','fictional_b')}
        for u,pw in passwords.items():web.register(u,pw,'synthetic-only-021')
        clock=Clock();app=PersonalRuntime(web,clock=clock)
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(app));host=f'127.0.0.1:{server.server_port}'
        server.allowed_hosts={host};thread=Thread(target=server.serve_forever,daemon=True);thread.start();url='http://'+host+'/'
        def snapshot():
            with web.store._connect() as db:
                rows={t:[tuple(r)for r in db.execute('SELECT * FROM '+t+' ORDER BY 1')]for t in ('memory_facts','semantic_memory','dialogue_turns','blago_needs')}
            return hashlib.sha256(json.dumps(rows,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(executable_path=chrome,headless=True)
            context=await browser.new_context(viewport={'width':width,'height':900});page=await context.new_page()
            async def login(user='fictional_a'):
                await page.goto(url);await page.locator('#username').fill(user);await page.locator('#password').fill(passwords[user]);await page.locator('#login').click();await expect(page.locator('#workspace')).to_be_visible()
            async def api(name,body=None):
                return await page.evaluate("""async ({name,body})=>{const m=await (await fetch('/api/me')).json();const r=await fetch('/api/'+name,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-CSRF-Token':m.csrf}:{},body:body?JSON.stringify(body):undefined});return {status:r.status,data:await r.json()}}""",{'name':name,'body':body})
            async def today():return (await api('today'))['data']['cases']
            async def active():return await page.evaluate('preview && preview.preview_id')
            async def confirm():
                await page.locator('#confirm').click();await expect(page.locator('#preview')).to_be_hidden()
            async def create_case(text,kind='plan'):
                await page.locator('#message').fill(text);await page.locator(f'[data-choice="{kind}"]').click();await expect(page.locator('#confirm')).to_be_enabled();await confirm()
                return next(c for c in await today() if c['text']==text)
            def card(c):return page.locator(f'article[data-case-id="{c["id"]}"]')
            async def prompt_button(button,text):
                page.once('dialog',lambda d:d.accept(text));await button.click();await expect(page.locator('#preview')).to_be_visible();await expect(page.locator('#confirm')).to_be_enabled()
            async def fields(part='400'):
                await page.locator('#editEconomics').click();await expect(page.locator('#part')).to_be_enabled()
                for k,v in {'alternative':'3000','alternativeSource':'fictional-quote','budget':'1000','budgetSource':'fictional-allocation','part':part,'partSource':'fictional-part','modelCost':'20','modelSource':'fictional-model','minutes':'40'}.items():await page.locator('#'+k).fill(v)
                await page.locator('#allExpenses').check()
            async def calculate():
                await page.locator('#calculate').click();await expect(page.locator('#confirm')).to_be_enabled()
            async def check_metrics(c,expense,saving,remaining):
                actual=next(x for x in await today() if x['id']==c['id']);e=actual['economics']
                expected={'expenses':expense,'estimated_saving':saving,'budget_remaining':remaining,'work_minutes':40,'currency':'RUB'}
                assert {k:e[k]for k in expected}==expected
                assert e['alternative']['amount']=='3000' and e['dedicated_budget_before']['amount']=='1000'
                assert [v['amount']for v in e['expense_lines']]==[str(int(expense)-20),'20']
                # 02.4 keeps sources/economics in user-opened details; inspect the visible fields.
                detail=card(c).locator('details')
                if await detail.get_attribute('open') is None:await detail.locator('summary').click()
                for k in ('expenses','estimated_saving','budget_remaining','work_minutes'):
                    assert await card(c).locator(f'[data-field="{k}"]').inner_text()==str(expected[k])
                assert json.loads(await card(c).locator('[data-testid="sources"]').inner_text())==e
                return actual
            try:
                await login()
                # Cancel an edit with the main message empty, for all three record kinds.
                for kind in ('diary','plan','result'):
                    c=await create_case('Запись для отмены '+kind,'diary' if kind=='diary' else 'plan')
                    if kind=='result':
                        await prompt_button(card(c).get_by_role('button',name='Подтвердить результат',exact=True),'Исходный результат');await confirm();c=next(x for x in await today()if x['id']==c['id'])
                    await page.locator('#logout').click();await expect(page.locator('#auth')).to_be_visible();await login()
                    assert await page.locator('#message').input_value()==''
                    await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Отменённая правка '+kind)
                    old=await active();before=snapshot();await page.locator('#cancel').click();await expect(page.locator('#preview')).to_be_hidden()
                    assert snapshot()==before and (await api('confirm',{'preview_id':old}))['status']==409
                    assert (await api('command',{'text':'Подтверждаю сохранение','editor_id':await page.evaluate('editorId')}))['status']==409
                    results.append({'case':'cancel-'+kind,'status':'PASS','unchanged_snapshot':before})
                # Two sequential text confirmations and idempotent retry of the same ID.
                for text in ('Дневник подряд один','Дневник подряд два'):
                    await page.locator('#message').fill(text);await page.locator('[data-choice="talk"]').click();await expect(page.locator('#status')).to_contain_text('Что именно')
                    await page.locator('#command').fill('Оставить в дневнике');await page.locator('#sendCommand').click();await expect(page.locator('#confirm')).to_be_enabled();ident=await active()
                    await page.locator('#command').fill('Подтверждаю сохранение');await page.locator('#sendCommand').click();await expect(page.locator('#preview')).to_be_hidden()
                    assert (await api('confirm',{'preview_id':ident}))['status']==200
                assert len([c for c in await today()if c['text'].startswith('Дневник подряд')])==2
                results.append({'case':'two-diary-saves','status':'PASS'})
                # Expiry: exact controlled time, with real UI/HTTP and normal sessions.
                for command in ('Оставить в дневнике','Составить план'):
                    for delta in (899,900,901):
                        base=clock.value+1000;clock.value=base
                        await page.locator('#message').fill('Временная реплика');await page.locator('[data-choice="talk"]').click();await expect(page.locator('#status')).to_contain_text('Что именно')
                        clock.value=base+delta;await page.locator('#command').fill(command);await page.locator('#sendCommand').click()
                        if delta<900:
                            await expect(page.locator('#confirm')).to_be_enabled();old=await active();clock.value=base+900
                            assert (await api('confirm',{'preview_id':old}))['status']==409
                            await page.locator('#cancel').click();await expect(page.locator('#preview')).to_be_hidden()
                        else:await expect(page.locator('#status')).to_contain_text('Временный текст недоступен')
                results.append({'case':'expiry-899-900-901','status':'PASS'})
                c=await create_case('Ремонт велосипеда с расчётом')
                await prompt_button(card(c).get_by_role('button',name='Подтвердить результат',exact=True),'Велосипед починен')
                await fields();await calculate();await confirm();c=await check_metrics(c,'420','2580','580');original=c['economics']
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Исправлен только текст')
                assert json.loads(await page.locator('#resultEstimate').inner_text())==original
                await expect(page.locator('#guide')).to_contain_text('без изменения');await confirm();await page.reload();await expect(card(c)).to_be_visible()
                c=await check_metrics(c,'420','2580','580');assert c['economics']==original
                results.append({'case':'text-only-economics','status':'PASS','economics':original})
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Цена детали исправлена')
                old=await active();await page.locator('#editEconomics').click();await expect(page.locator('#part')).to_be_enabled();await page.locator('#part').fill('500')
                await expect(page.locator('#confirm')).to_be_disabled();await expect(page.locator('#sendCommand')).to_be_disabled()
                assert (await api('confirm',{'preview_id':old}))['status']==409
                assert (await api('command',{'text':'Подтверждаю сохранение','editor_id':await page.evaluate('editorId')}))['status']==409
                await calculate();await confirm();c=await check_metrics(c,'520','2480','480')
                results.append({'case':'price-change','status':'PASS','economics':c['economics']})
                # A different case must start empty, even in this same tab.
                book=await create_case('Отнести книгу в библиотеку');await prompt_button(card(book).get_by_role('button',name='Подтвердить результат',exact=True),'Книга возвращена')
                for k in ('alternative','alternativeSource','budget','budgetSource','part','partSource','modelCost','modelSource','minutes'):assert await page.locator('#'+k).input_value()==''
                assert not await page.locator('#allExpenses').is_checked()
                await page.locator('#cancel').click();await expect(page.locator('#preview')).to_be_hidden()
                results.append({'case':'case-form-isolation','status':'PASS'})
                # Lost cancel response: actual server cancels first, then only response is dropped.
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Правка с потерей ответа отмены');old=await active();before=snapshot()
                async def lose_cancel(route):await route.fetch();await route.abort()
                await page.route('**/api/cancel',lose_cancel,times=1)
                await page.locator('#cancel').click();await expect(page.locator('#status')).to_contain_text('неизвестно')
                await expect(page.locator('#preview')).to_be_visible();await expect(page.locator('#confirm')).to_be_disabled()
                assert (await api('confirm',{'preview_id':old}))['status']==409
                await page.locator('#cancel').click();await expect(page.locator('#preview')).to_be_hidden();assert snapshot()==before
                results.append({'case':'lost-cancel-response','status':'PASS'})
                # Lost confirmation response: cancel/status must show the already committed version.
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Сохранено, ответ потерян')
                async def lose_confirm(route):await route.fetch();await route.abort()
                await page.route('**/api/confirm',lose_confirm,times=1)
                await page.locator('#confirm').click();await expect(page.locator('#status')).to_contain_text('потерян')
                await page.locator('#cancel').click();await expect(page.locator('#preview')).to_be_hidden();await expect(page.locator('#status')).to_contain_text('уже состоялось')
                results.append({'case':'lost-confirm-response','status':'PASS'})
                # Two real tabs share authentication but carry independent editor revisions.
                c=next(x for x in await today()if x['id']==c['id'])
                tab=await context.new_page();await tab.goto(url);await expect(tab.locator('#workspace')).to_be_visible()
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Первая вкладка сохранила')
                tab.once('dialog',lambda d:d.accept('Вторая вкладка устарела'))
                await tab.locator(f'article[data-case-id="{c['id']}"]').get_by_role('button',name='Исправить',exact=True).click()
                await expect(tab.locator('#confirm')).to_be_enabled();await confirm()
                await tab.locator('#confirm').click();await expect(tab.locator('#status')).to_contain_text('предпросмотр недоступен')
                await expect(tab.locator(f'article[data-case-id="{c['id']}"]')).to_have_attribute('data-version',str(c['version']+1))
                await expect(tab.locator(f'article[data-case-id="{c['id']}"] [data-field="description"]')).to_have_text('Первая вкладка сохранила')
                await tab.locator('#cancel').click();await expect(tab.locator('#preview')).to_be_hidden();await tab.close()
                results.append({'case':'two-tabs-cas','status':'PASS'})
                # Late old calculation response cannot re-open or overwrite a newer editor.
                c=next(x for x in await today()if x['id']==c['id'])
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Поздний ответ')
                await page.locator('#editEconomics').click();await expect(page.locator('#part')).to_be_enabled()
                started=asyncio.Event();release=asyncio.Event();old_result={}
                async def delayed(route):
                    response=await route.fetch();old_result.update(await response.json());started.set();await release.wait();await route.fulfill(response=response)
                await page.route('**/api/prepare',delayed,times=1)
                await page.locator('#part').fill('400')
                await page.locator('#calculate').click();await asyncio.wait_for(started.wait(),timeout=20);await page.locator('#cancel').click();await expect(page.locator('#preview')).to_be_hidden()
                await prompt_button(card(c).get_by_role('button',name='Исправить',exact=True),'Новая версия после задержки')
                await page.locator('#editEconomics').click();await expect(page.locator('#part')).to_be_enabled()
                await page.locator('#part').fill('500');await calculate();new_id=await active()
                release.set();await asyncio.sleep(.2)
                await expect(page.locator('#previewText')).to_have_text('Новая версия после задержки')
                assert old_result['economics']['expenses']=='420'
                assert json.loads(await page.locator('#resultEstimate').inner_text())['expenses']=='520'
                assert await active()==new_id
                assert (await api('confirm',{'preview_id':old_result['preview_id']}))['status']==409
                await confirm();await check_metrics(c,'520','2480','480')
                results.append({'case':'late-calculation-response','status':'PASS','late_expenses':'420','current_expenses':'520'})
                await page.screenshot(path=str(out/f'{width}-today.png'),full_page=True)
                assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                await page.locator('#logout').click();await expect(page.locator('#auth')).to_be_visible();await login('fictional_b')
                assert await today()==[]
                for k in ('part','modelCost','minutes'):assert await page.locator('#'+k).input_value()==''
                results.append({'case':'logout-other-profile','status':'PASS'})
            except BaseException:
                (out/f'{width}-partial.json').write_text(json.dumps({'width':width,'completed_checks':results,'status':'FAIL'},ensure_ascii=False,indent=2)+'\n')
                await page.screenshot(path=str(out/f'{width}-failure.png'),full_page=True)
                raise
            finally:
                await browser.close();server.shutdown();server.server_close();thread.join()
    return {'width':width,'checks':results,'status':'PASS'}

async def main(args):
    args.output.mkdir(parents=True,exist_ok=True);args.new_root.mkdir(mode=0o700,parents=False,exist_ok=False)
    report={'format':'personal021-browser-1','sha':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(), 'working_tree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],text=True).strip()), 'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in Path(__file__).parent.iterdir()if p.is_file()},'synthetic':True,'repository_before':repository_status(),'physical_devices':'NOT EXECUTED','results':[]}
    try:
        for width in (360,1280):report['results'].append(await viewport(width,args.new_root/str(width),args.output,args.chrome))
        report['status']='PASS'
    except Exception as e:
        report['status']='FAIL';report['error_type']=type(e).__name__
        import traceback
        report['error_frames']=[{'function':f.name,'line':f.lineno}for f in traceback.extract_tb(e.__traceback__)]
        # Do not publish a Playwright call log that could contain a credential input.
    finally:
        report['repository_after']=repository_status()
        (args.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    if report['status']!='PASS':raise SystemExit(1)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--synthetic',action='store_true',required=True);p.add_argument('--new-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--chrome',required=True);asyncio.run(main(p.parse_args()))
