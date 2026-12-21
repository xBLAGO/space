"""Real HTTP/IdentityRuntime/PrivacyControl/SQLite and isolated Chrome; synthetic only."""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import tempfile
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from playwright.async_api import async_playwright, expect
from tools.integration_fixture import create
from tools.personal02.runtime import PersonalRuntime
from tools.personal02.server import handler
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp

async def run(width, root, output, chrome, baseline=False):
    cfg=create(root,context_fencing=True,lifecycle=True)
    results=[]
    with patch.dict(os.environ,cfg|{'BLAGO_PERSONAL02':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'synthetic-024'}):
        web=WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3'))
        password=secrets.token_urlsafe(24)
        web.register('fictional_a',password,'synthetic-024')
        app=PersonalRuntime(web)
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(app))
        server.allowed_hosts={f'127.0.0.1:{server.server_port}'}
        url=f'http://127.0.0.1:{server.server_port}/'
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(executable_path=chrome,headless=True)
            context=await browser.new_context(viewport={'width':width,'height':900})
            p=await context.new_page()
            try:
                await p.goto(url)
                await p.locator('#username').fill('fictional_a');await p.locator('#password').fill(password)
                await p.locator('#login').click();await expect(p.locator('#workspace')).to_be_visible()
                await p.locator('#message').fill('За электричество заплатил больше обычного. Хочу завтра выяснить почему')
                await p.locator('[data-choice="talk"]').click()
                await expect(p.locator('#status')).not_to_be_empty()
                await asyncio.sleep(.3)
                reply=await p.locator('#status').inner_text()
                results.append({'scenario':'electricity-reply','observed':reply,'pass':'велосипед' not in reply})
                await p.locator('[data-choice="plan"]').click();await expect(p.locator('#confirm')).to_be_enabled()
                await p.locator('#confirm').click();await expect(p.locator('article[data-case-id]')).to_have_count(1)
                await asyncio.sleep(.3)
                await p.evaluate('window.scrollTo(0,0)')
                box=await p.locator('article[data-case-id]').bounding_box()
                results.append({'scenario':'first-viewport','card_y':box['y'],'pass':box['y']<900})
                await p.screenshot(path=str(output/f'first-{width}.png'))
                # Queue callbacks before awaiting network, so overlapping reads cannot consume the same fault.
                queue=[];releases=[]
                async def dispatch(route):
                    if queue: await queue.pop(0)(route)
                    else: await route.continue_()
                await p.route('**/api/today',dispatch)
                for name,auto,old_error,new_error in [('manual-old-error',False,True,False),('auto-old-error',True,True,False),('new-error',False,False,True),('both-success',False,False,False),('both-errors',False,True,True)]:
                    ready,release,done=asyncio.Event(),asyncio.Event(),asyncio.Event();releases.append(release)
                    async def delayed(route):
                        r=await route.fetch();ready.set();await release.wait()
                        if old_error:await route.abort()
                        else:await route.fulfill(response=r)
                        done.set()
                    async def latest(route):
                        if new_error:await route.abort()
                        else:await route.continue_()
                    queue.extend([delayed,latest])
                    if auto:
                        await p.locator('#message').fill('Вторая личная запись')
                        await p.locator('[data-choice="diary"]').click();await expect(p.locator('#confirm')).to_be_enabled()
                        await p.locator('#confirm').click()
                    else:await p.locator('#refresh').click()
                    await asyncio.wait_for(ready.wait(),10)
                    await p.locator('#refresh').click();await asyncio.sleep(.4)
                    newer=await p.locator('#status').inner_text()
                    release.set();await asyncio.wait_for(done.wait(),10);await asyncio.sleep(.4)
                    older=await p.locator('#status').inner_text()
                    results.append({'scenario':name,'after_newer':newer,'after_older':older,'pass':newer==older and ('не обновлён' in newer)==new_error})
                for name,new_error in [('old-first-success',False),('old-first-latest-error',True)]:
                    ready,release,done,new_ready,new_release,new_done=[asyncio.Event() for _ in range(6)]
                    async def delayed_old(route):
                        await route.fetch();ready.set();await release.wait();await route.abort();done.set()
                    async def delayed_new(route):
                        r=await route.fetch();new_ready.set();await new_release.wait()
                        if new_error:await route.abort()
                        else:await route.fulfill(response=r)
                        new_done.set()
                    queue.extend([delayed_old,delayed_new]);before=await p.locator('#status').inner_text()
                    await p.locator('#refresh').click();await asyncio.wait_for(ready.wait(),10)
                    await p.locator('#refresh').click();await asyncio.wait_for(new_ready.wait(),10)
                    release.set();await asyncio.wait_for(done.wait(),10);await asyncio.sleep(.2)
                    interim=await p.locator('#status').inner_text()
                    new_release.set();await asyncio.wait_for(new_done.wait(),10);await asyncio.sleep(.3)
                    final=await p.locator('#status').inner_text()
                    results.append({'scenario':name,'before':before,'after_stale':interim,'after_current':final,'pass':before==interim and ('не обновлён' in final)==new_error})
                # A known commit cannot leave an older actionable card while its read is delayed.
                first=p.locator('article[data-case-id]').first
                p.once('dialog',lambda d:d.accept('Уточнённая цель'))
                await first.get_by_role('button',name='Исправить',exact=True).click()
                await expect(p.locator('#confirm')).to_be_enabled()
                ready,release,done=asyncio.Event(),asyncio.Event(),asyncio.Event()
                async def hold_current(route):
                    r=await route.fetch();ready.set();await release.wait();await route.fulfill(response=r);done.set()
                queue.append(hold_current)
                await p.locator('#confirm').click();await asyncio.wait_for(ready.wait(),10)
                await expect(first.get_by_role('button',name='Исправить',exact=True)).to_be_disabled()
                release.set();await asyncio.wait_for(done.wait(),10)
                await expect(first.get_by_role('button',name='Исправить',exact=True)).to_be_enabled()
                await expect(first.locator('[data-field="description"]')).to_have_text('Уточнённая цель')
                results.append({'scenario':'commit-retires-rendered-versions','pass':True})
                # A delayed date suggestion must not overwrite a later manual date choice.
                first=p.locator('article[data-case-id]').first
                p.once('dialog',lambda d:d.accept('Уточнённая цель'))
                await first.get_by_role('button',name='Исправить',exact=True).click()
                await expect(p.locator('#confirm')).to_be_enabled();await p.locator('#editCalendar').click()
                await expect(p.locator('#stepDate')).to_be_editable()
                await p.locator('#stepZone').fill('UTC');await p.locator('#nextStep').fill('Проверить наблюдение')
                ready,release,done=asyncio.Event(),asyncio.Event(),asyncio.Event()
                async def date_delay(route):
                    r=await route.fetch();ready.set();await release.wait();await route.fulfill(response=r);done.set()
                await p.route('**/api/calendar-date',date_delay)
                await p.locator('#tomorrow').click();await asyncio.wait_for(ready.wait(),10)
                await p.locator('#stepDate').fill('2026-12-30')
                release.set();await asyncio.wait_for(done.wait(),10);await asyncio.sleep(.2)
                actual=await p.locator('#stepDate').input_value()
                results.append({'scenario':'late-tomorrow-vs-manual-date','expected':'2026-12-30','actual':actual,'pass':actual=='2026-12-30'})
                await p.locator('#cancel').click();await expect(p.locator('#preview')).to_be_hidden();await asyncio.sleep(.2)
                # Leave the latest read failed and check the visible retry status, independently of saved receipt.
                async def unavailable(route):await route.abort()
                queue.append(unavailable);await p.locator('#refresh').click();await asyncio.sleep(.3)
                await p.screenshot(path=str(output/f'error-visible-{width}.png'))
                status_box=await p.locator('#status').bounding_box()
                results.append({'scenario':'current-error-visible','pass':0<=status_box['y']<900,'box':status_box})
                await p.unroute_all(behavior='wait')
                if not baseline:assert all(r['pass'] for r in results),results
            finally:
                await browser.close();server.shutdown();server.server_close();thread.join()
    return {'width':width,'results':results,'chrome':browser.version}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--synthetic',action='store_true',required=True);ap.add_argument('--baseline',action='store_true');ap.add_argument('--chrome',default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    report={'head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'at':datetime.now(timezone.utc).isoformat(),'baseline':args.baseline,'source_hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__),Path(__file__).with_name('ui.js'),Path(__file__).with_name('runtime.py'))},'runs':[]}
    try:
        with tempfile.TemporaryDirectory(prefix='blago-personal024-refresh-state-') as root:
            for width in (360,1280):report['runs'].append(asyncio.run(run(width,Path(root)/str(width),args.output,args.chrome,args.baseline)))
    finally:(args.output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
