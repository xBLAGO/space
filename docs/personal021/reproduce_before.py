import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import argparse
from urllib.parse import urlsplit
parser=argparse.ArgumentParser(description='Reproduce only on a fresh synthetic baseline fixture')
parser.add_argument('--url',required=True);parser.add_argument('--credentials',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
opts=parser.parse_args();url=opts.url
if urlsplit(url).hostname not in ('127.0.0.1','localhost'):parser.error('Loopback only')
cfg=json.loads((opts.credentials.parent/'public-config.json').read_text())
if cfg.get('XBLAGO_INTEGRATION_MODE')!='synthetic':parser.error('Synthetic fixture required')
out=opts.output;out.mkdir(parents=True,exist_ok=True)
accounts=json.loads(opts.credentials.read_text())
observations={}
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless=True)
 for width in (360,1280):
  ctx=browser.new_context(viewport={'width':width,'height':900});p=ctx.new_page();p.goto(url)
  p.locator('#username').fill('fictional_a');p.locator('#password').fill(accounts['fictional_a']);p.locator('#login').click();p.locator('#workspace').wait_for(state='visible')
  def api(name,body=None):
   return p.evaluate("""async ({name,body})=>{const m=await (await fetch('/api/me')).json();let r=await fetch('/api/'+name,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-CSRF-Token':m.csrf}:{},body:body?JSON.stringify(body):undefined});return {status:r.status,data:await r.json()}}""",{'name':name,'body':body})
  def record(text,choice='plan'):
   x=api('prepare',{'text':text,'choice':choice})['data'];return api('confirm',{'preview_id':x['preview_id']})['data']
  # Reset only the newly created baseline fixture between viewport runs, via ordinary API.
  for c in api('today')['data']['cases']:api('withdraw',{'case_id':c['id'],'version':c['version']})
  c=record('Хочу починить велосипед');api('login',{'username':'fictional_a','password':accounts['fictional_a']});p.reload();p.locator('#cases article').wait_for(state='visible')
  p.once('dialog',lambda d:d.accept('Скрытая отменённая правка'))
  p.get_by_role('button',name='Исправить',exact=True).click();p.locator('#preview').wait_for(state='visible')
  old=p.evaluate('preview.preview_id');p.locator('#cancel').click()
  expect(p.locator('#status')).to_contain_text('Введите')
  hidden=api('command',{'text':'Подтверждаю сохранение'})
  observations[str(width)+'_cancel']={'hidden':p.locator('#preview').is_hidden(),'command_status':hidden['status'],'version':hidden['data'].get('case',{}).get('version')}
  # Fresh session: no other previews, two confirmed diary entries.
  api('login',{'username':'fictional_a','password':accounts['fictional_a']});p.reload();p.locator('#workspace').wait_for(state='visible')
  for text in ('Дневник один','Дневник два'):
   api('command',{'text':text});r=api('command',{'text':'Оставить в дневнике'});r=api('command',{'text':'Подтверждаю сохранение'})
  observations[str(width)+'_second_diary']={'status':r['status'],'error':r['data'].get('error')}
  # Original result UI; select the bicycle card only.
  p.reload();p.locator('#workspace').wait_for(state='visible')
  p.once('dialog',lambda d:d.accept('Велосипед починен'))
  p.get_by_role('button',name='Подтвердить результат',exact=True).click();p.locator('#resultFields').wait_for(state='visible')
  for k,v in {'alternative':'3000','alternativeSource':'fictional-quote','budget':'1000','budgetSource':'fictional-budget','part':'400','partSource':'fictional-part','modelCost':'20','modelSource':'fictional-model','minutes':'40'}.items():p.locator('#'+k).fill(v)
  p.locator('#allExpenses').check();p.locator('#calculate').click();expect(p.locator('#resultEstimate')).to_contain_text('2580')
  p.locator('#part').fill('500');oldcalc=p.evaluate('preview.economics');p.locator('#confirm').click();expect(p.locator('#cases')).to_contain_text('Велосипед починен')
  result=next(c for c in api('today')['data']['cases'] if c['kind']=='result')
  observations[str(width)+'_changed_amount']={'field':'500','preview_expenses':oldcalc['expenses'],'saved_expenses':result['economics']['expenses']}
  card=p.locator('#cases article').filter(has_text='Велосипед починен');p.once('dialog',lambda d:d.accept('Исправлен только текст'));card.get_by_role('button',name='Исправить',exact=True).click();p.locator('#preview').wait_for(state='visible');p.locator('#confirm').click();expect(p.locator('#cases')).to_contain_text('Исправлен только текст')
  r=next(c for c in api('today')['data']['cases'] if c['id']==result['id'])
  observations[str(width)+'_text_only']={'version':r['version'],'economics':r.get('economics')}
  c=record('Отнести книгу в библиотеку');p.locator('#refresh').click();card=p.locator('#cases article').filter(has_text='Отнести книгу в библиотеку');p.once('dialog',lambda d:d.accept('Книга возвращена'));card.get_by_role('button',name='Подтвердить результат',exact=True).click();p.locator('#resultFields').wait_for(state='visible')
  observations[str(width)+'_new_case_same_tab']={'part':p.locator('#part').input_value()}
  p.screenshot(path=str(out/f'{width}-baseline.png'),full_page=True);ctx.close()
 browser.close()
(out/'observations.json').write_text(json.dumps(observations,ensure_ascii=False,indent=2)+'\n')
