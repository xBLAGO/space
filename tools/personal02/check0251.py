import asyncio,json,os,secrets,tempfile
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.async_api import async_playwright,expect
from tools.integration_fixture import create
from tools.personal02.agent025_runtime import PersonalAgentRuntime
from tools.personal02.server import handler
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp
STORY='В детстве я слушал сказки, которые дедушка записал на кассеты. Хочу, чтобы мои дети услышали его голос. Лёша — мой двоюродный брат. Может быть, он поможет. У меня есть магнитофон, я умею монтировать звук и могу выделять по полчаса в воскресенье.'
async def run(width, output, chrome):
 with tempfile.TemporaryDirectory(prefix='blago025-ui-smoke-') as tmp:
  cfg=create(Path(tmp)/'new',context_fencing=True,lifecycle=True)
  with patch.dict(os.environ,cfg|{'BLAGO_PERSONAL02':'synthetic-only','BLAGO_PERSONAL_AGENT025':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'synthetic-ui'}):
   web=WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3'));pw=secrets.token_urlsafe(24);web.register('fictional_a',pw,'synthetic-ui')
   app=PersonalAgentRuntime(web);server=ThreadingHTTPServer(('127.0.0.1',0),handler(app));server.allowed_hosts={f'127.0.0.1:{server.server_port}'}
   t=Thread(target=server.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{server.server_port}/'
   async with async_playwright() as api:
    browser=await api.chromium.launch(executable_path=chrome,headless=True)
    p=await browser.new_page(viewport={'width':width,'height':900});errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    try:
     await p.goto(url);await p.locator('#username').fill('fictional_a');await p.locator('#password').fill(pw);await p.locator('#login').click()
     await expect(p.locator('#agentMode')).to_be_visible()
     async def send(text):
      await p.locator('#message').fill(text);await p.locator('#sendCommand').click();await expect(p.locator('#sendCommand')).to_be_enabled()
     async def choose(fragment):
      await p.get_by_test_id('memory-candidates').click();await expect(p.get_by_test_id('memory-preview')).to_be_visible()
      found=False
      for row in reversed(await p.locator('#agentMemoryDraft article[data-candidate-id]').all()):
       if not found and fragment in await row.locator('[data-field="value"]').input_value():
        await row.locator('[data-field="include"]').check();await row.locator('[data-field="future"]').check();found=True
      await p.get_by_test_id('memory-preview').click();await expect(p.get_by_test_id('memory-confirm')).to_be_enabled()
     await send('У меня есть магнитофон.');await choose('магнитофон');await p.get_by_test_id('memory-confirm').click();await expect(p.locator('#agentRecords article')).to_have_count(1)
     await send('Магнитофон я отдал. Хочу научиться рисовать.');await choose('рисовать')
     assert 'Будет заменена' not in await p.locator('#agentMemoryDraft').inner_text()
     await p.get_by_test_id('memory-confirm').click();await expect(p.locator('#agentRecords article')).to_have_count(2)
     assert await p.locator('#agentRecords article').filter(has_text='У меня есть магнитофон.').count()==1
     await send('Магнитофон я отдал.');await choose('отдал')
     await expect(p.locator('#agentMemoryDraft')).to_contain_text('Будет заменена запись «У меня есть магнитофон.» (версия 1)')
     await p.screenshot(path=str(output/f'replacement-{width}.png'))
     await p.get_by_test_id('memory-cancel').click();await expect(p.locator('#agentMemoryDraft')).to_be_hidden()
     assert await p.locator('#agentRecords article').filter(has_text='У меня есть магнитофон.').count()==1
     await send('Магнитофон я отдал.');await choose('отдал')
     async def lose_ack(route):
      await route.fetch();await route.abort()
     await p.route('**/api/confirm',lose_ack);await p.get_by_test_id('memory-confirm').click();await expect(p.get_by_test_id('memory-check')).to_be_enabled()
     await p.unroute('**/api/confirm');await p.get_by_test_id('memory-check').click()
     await expect(p.locator('#agentRecords article').filter(has_text='Магнитофон я отдал.')).to_have_count(1)
     await expect(p.locator('#agentRecords article')).to_have_count(2)
     await send('На что я могу опереться?');answer=await p.locator('#agentMessages [data-role="assistant"]').last.inner_text()
     assert 'У меня есть магнитофон' not in answer,answer
     await p.screenshot(path=str(output/f'memory-{width}.png'),full_page=True)
     assert not errors,errors
     return {'width':width,'status':'PASS','errors':errors,'answer':answer,'browser':browser.version}
    finally:await browser.close();server.shutdown();server.server_close();t.join()
async def main():
 import argparse,subprocess,hashlib
 parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--chrome',default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
 results=[await run(w,args.output,args.chrome) for w in (360,1280)]
 report={'schema':'personal0251-browser-1','head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'results':results,'scope':'real clicks: unrelated fragment, visible old value/version, cancel, lost ACK and exact status recovery','live_model':'NOT EXECUTED','physical_phone':'NOT EXECUTED'}
 (args.output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'status':'PASS','widths':[r['width'] for r in results]}))
asyncio.run(main())
