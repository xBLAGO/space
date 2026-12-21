"""Synthetic draft-integrity acceptance on real HTTP/IdentityRuntime/SQLite and Chrome."""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.async_api import async_playwright,expect
from tools.integration_fixture import create
from tools.personal02.provenance import repository_status
from tools.personal02.runtime import PersonalRuntime
from tools.personal02.server import handler
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp

async def viewport(width,root,out,chrome,observe):
 cfg=create(root,context_fencing=True,lifecycle=True);checks=[]
 with patch.dict(os.environ,cfg|{'BLAGO_PERSONAL02':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'synthetic-only-022'}):
  web=WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3'))
  password=secrets.token_urlsafe(24);web.register('fictional_a',password,'synthetic-only-022')
  server=ThreadingHTTPServer(('127.0.0.1',0),handler(PersonalRuntime(web)))
  host=f'127.0.0.1:{server.server_port}';server.allowed_hosts={host};thread=Thread(target=server.serve_forever,daemon=True);thread.start();url='http://'+host+'/'
  async with async_playwright() as pw:
   browser=await pw.chromium.launch(executable_path=chrome,headless=True)
   context=await browser.new_context(viewport={'width':width,'height':900});p=await context.new_page()
   async def api(name,body=None):
    return await p.evaluate("""async ({name,body})=>{const m=await (await fetch('/api/me')).json();let r=await fetch('/api/'+name,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-CSRF-Token':m.csrf}:{},body:body?JSON.stringify(body):undefined});return {status:r.status,data:await r.json()}}""",{'name':name,'body':body})
   async def today():return (await api('today'))['data']['cases']
   async def active():return await p.evaluate('preview && preview.preview_id')
   def card(c):return p.locator(f'article[data-case-id="{c["id"]}"]')
   async def confirm():
    await p.locator('#confirm').click();await expect(p.locator('#preview')).to_be_hidden()
   async def prompted(button,text):
    p.once('dialog',lambda d:d.accept(text));await button.click();await expect(p.locator('#confirm')).to_be_enabled()
   async def create_case(label):
    await p.locator('#message').fill(label);await p.locator('[data-choice="plan"]').click();await expect(p.locator('#confirm')).to_be_enabled();await confirm()
    return next(c for c in await today()if c['text']==label)
   async def initial(c):
    await prompted(card(c).get_by_role('button',name='Подтвердить результат',exact=True),'Результат ремонта')
    await p.locator('#editEconomics').click();await expect(p.locator('#part')).to_be_enabled()
    for key,value in {'alternative':'3000','alternativeSource':'fictional-quote','budget':'1000','budgetSource':'fictional-budget','part':'400','partSource':'fictional-part','modelCost':'20','modelSource':'fictional-model','minutes':'40'}.items():await p.locator('#'+key).fill(value)
    await p.locator('#allExpenses').check();await p.locator('#calculate').click();await expect(p.locator('#confirm')).to_be_enabled()
   async def edit_text(text):await prompted(p.locator('#editPreviewText'),text)
   async def view():return await p.evaluate('JSON.parse(JSON.stringify(preview))')
   def metric(v):
    e=v.get('economics');return None if e is None else {k:e[k]for k in ('expenses','estimated_saving','budget_remaining','work_minutes','currency')}
   def record(name,ok,**data):checks.append({'case':name,'status':'PASS'if ok else'FAIL',**data})
   try:
    await p.goto(url);await p.locator('#username').fill('fictional_a');await p.locator('#password').fill(password);await p.locator('#login').click();await expect(p.locator('#workspace')).to_be_visible()
    c=await create_case('Ремонт A');await initial(c);await confirm();c=next(x for x in await today()if x['id']==c['id'])
    await prompted(card(c).get_by_role('button',name='Исправить',exact=True),'Результат A')
    await p.locator('#editEconomics').click();await expect(p.locator('#part')).to_be_enabled();await p.locator('#part').fill('500');await p.locator('#calculate').click();await expect(p.locator('#confirm')).to_be_enabled()
    original=await view();old=await active();await edit_text('Исправленное описание A');v=await view()
    record('A-repriced-then-text',v.get('economics')==original.get('economics')and metric(v)=={'expenses':'520','estimated_saving':'2480','budget_remaining':'480','work_minutes':40,'currency':'RUB'},observed=metric(v))
    assert (await api('confirm',{'preview_id':old}))['status']==409
    await confirm();saved=next(x for x in await today()if x['id']==c['id'])
    record('A-saved-state',saved['text']=='Исправленное описание A'and saved.get('economics')==original.get('economics'),observed=metric(saved))
    await p.screenshot(path=str(out/f'{width}-A.png'),full_page=True)
    c=await create_case('Ремонт B');await initial(c);original=await view();await edit_text('Первый результат B');v=await view()
    record('B-first-calculation-then-text',v.get('economics')==original.get('economics')and v.get('economics')is not None,observed=metric(v))
    await confirm()
    c=await create_case('Ремонт C');await initial(c);await confirm();c=next(x for x in await today()if x['id']==c['id'])
    await prompted(card(c).get_by_role('button',name='Исправить',exact=True),'Результат C');await p.locator('#removeEconomics').click();await expect(p.locator('#confirm')).to_be_enabled();await edit_text('Расчёт удалён по моему решению');v=await view()
    record('C-remove-then-text',v.get('economics')is None and v.get('economics_action')=='remove',observed=metric(v),action=v.get('economics_action'))
    await confirm();saved=next(x for x in await today()if x['id']==c['id']);record('C-saved-removal',saved.get('economics')is None)
    for text,part in [('Ремонт велосипеда','неисправно'),('Инструмент у соседа','инструменты')]:
     await p.locator('#message').fill(text);await p.locator('[data-choice="talk"]').click();await expect(p.locator('#status')).to_contain_text(part)
    await p.locator('#command').fill('Составить план');await p.locator('#sendCommand').click();await expect(p.locator('#confirm')).to_be_enabled()
    await edit_text('Проверить велосипед');v=await view();record('D-exact-plan-edit',v['text']=='Проверить велосипед',observed=v['text'])
    if not observe:
     await edit_text('Проверить ещё раз');await edit_text('Проверить велосипед')
     # Cancel the input dialog, not the whole draft: all unconfirmed state must survive.
     p.once('dialog',lambda d:d.dismiss());await p.locator('#editPreviewText').click();await expect(p.locator('#confirm')).to_be_enabled()
     assert (await view())['text']=='Проверить велосипед'
    await confirm();saved=next(x for x in await today()if 'Проверить велосипед'in x['text']);record('D-saved-exact-text',saved['text']=='Проверить велосипед')
    if not observe:
     await prompted(card(saved).get_by_role('button',name='Исправить',exact=True),'Не сохранять эту правку');await p.locator('#cancel').click();await expect(p.locator('#preview')).to_be_hidden();await p.reload();await expect(card(saved)).to_be_visible()
     assert await card(saved).locator('[data-field="description"]').inner_text()=='Проверить велосипед'
    c=await create_case('Ремонт E');await initial(c);await confirm();c=next(x for x in await today()if x['id']==c['id'])
    await prompted(card(c).get_by_role('button',name='Исправить',exact=True),'Неизвестный бюджет');await p.locator('#editEconomics').click();await expect(p.locator('#budget')).to_be_enabled();await p.locator('#budget').fill('')
    async with p.expect_response('**/api/prepare') as response:await p.locator('#calculate').click()
    r=await response.value;body=await r.json()
    record('E-unknown-budget',r.status==200 and metric(body)=={'expenses':'420','estimated_saving':'2580','budget_remaining':'UNKNOWN','work_minutes':40,'currency':'RUB'},http_status=r.status,observed=metric(body))
    if r.status==200:
     await expect(p.locator('#confirm')).to_be_enabled();await confirm();saved=next(x for x in await today()if x['id']==c['id']);assert saved['economics']['budget_remaining']=='UNKNOWN'
     if await card(c).locator('details').get_attribute('open') is None:await card(c).locator('summary').click()
     for key,expected in {'expenses':'420','estimated_saving':'2580','budget_remaining':'UNKNOWN'}.items():assert await card(c).locator(f'[data-field="{key}"]').inner_text()==expected
    else:await p.locator('#cancel').click();await expect(p.locator('#preview')).to_be_hidden()
    if not observe:
     c=await create_case('Ремонт F: сетевые отказы');await initial(c);await confirm()
     for path in ('begin-edit','preview-edit'):
      await prompted(card(c).get_by_role('button',name='Исправить',exact=True),'Поправка с потерей ответа')
      old=await active();captured={}
      async def lost(route):
       response=await route.fetch();captured.update(await response.json());await route.abort()
      await p.route('**/api/'+path,lost,times=1)
      if path=='preview-edit':p.once('dialog',lambda d:d.accept('Новая поправка'))
      await p.locator('#editPreviewText').click();await expect(p.locator('#status')).to_contain_text('Новый предпросмотр не подтверждён')
      await expect(p.locator('#confirm')).to_be_disabled()
      assert (await api('confirm',{'preview_id':old}))['status']==409
      await p.locator('#cancel').click();await expect(p.locator('#preview')).to_be_hidden()
      if path=='begin-edit':
       assert (await api('preview-edit',{'edit_id':captured['edit_id'],'editor_revision':captured['editor_revision'],'text':'Запоздалая поправка'}))['status']==409
      else:assert (await api('confirm',{'preview_id':captured['preview_id']}))['status']==409
      assert next(x for x in await today()if x['id']==c['id'])['version']==2
      record('lost-'+path+'-then-cancel',True)
    await p.screenshot(path=str(out/f'{width}-E.png'),full_page=True)
    assert await p.evaluate('document.documentElement.scrollWidth <= innerWidth')
   finally:
    (out/f'{width}-checks.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
    await browser.close();server.shutdown();server.server_close();thread.join()
 return {'width':width,'checks':checks,'status':'PASS'if all(r['status']=='PASS'for r in checks)else'FAIL'}

async def main(a):
 a.output.mkdir(parents=True,exist_ok=True);a.new_root.mkdir(mode=0o700,parents=False,exist_ok=False)
 report={'format':'personal022-browser-1','sha':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'working_tree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],text=True).strip()),'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in Path(__file__).parent.iterdir()if p.is_file()},'repository_before':repository_status(),'mode':'OBSERVATION'if a.observe else'ACCEPTANCE','results':[]}
 try:
  for width in (360,1280):report['results'].append(await viewport(width,a.new_root/str(width),a.output,a.chrome,a.observe))
  report['status']='PASS'if all(r['status']=='PASS'for r in report['results'])else'FAIL'
 except Exception as e:
  import traceback
  report.update(status='FAIL',error_type=type(e).__name__,error_frames=[{'function':f.name,'line':f.lineno}for f in traceback.extract_tb(e.__traceback__)])
 finally:
  report['repository_after']=repository_status()
  before={(x['status'],x['path'])for x in report['repository_before']['paths']}
  report['paths_created_or_changed_during_test']=[x for x in report['repository_after']['paths']if(x['status'],x['path'])not in before]
  (a.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 if report['status']!='PASS'and not a.observe:raise SystemExit(1)

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--synthetic',action='store_true',required=True);p.add_argument('--new-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--chrome',required=True);p.add_argument('--observe',action='store_true');asyncio.run(main(p.parse_args()))
