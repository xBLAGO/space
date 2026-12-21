"""One-command next local calendar day journey: Chrome UI, two cold server processes, one new SQLite.
Only product time is controlled. No live model or existing store. Credentials never enter evidence.
"""
import argparse
import asyncio
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from playwright.async_api import async_playwright, expect

async def run(width,root,out,chrome):
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}/';process=None;pids=[];records=[]
    def start(at,init=False):
        nonlocal process
        cmd=[sys.executable,'-m','tools.personal02.server','--synthetic','--root',str(root),'--port',str(port),'--calendar-at',at]
        if init:cmd.append('--init')
        process=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);pids.append(process.pid)
        for _ in range(300):
            if process.poll() is not None:raise RuntimeError('Synthetic server exited during startup')
            try:
                with urllib.request.urlopen(url,timeout=.5) as r:
                    if r.status==200:return
            except OSError:time.sleep(.1)
        raise RuntimeError('Synthetic startup timeout')
    def stop():
        if process and process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:process.wait(10)
            except subprocess.TimeoutExpired:process.terminate();process.wait(10)
    start('2026-12-22T20:58:00+00:00',True)
    passwords=json.loads((root/'operator-private.json').read_text())
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=chrome,headless=True)
        async def login(name='fictional_a'):
            ctx=await browser.new_context(viewport={'width':width,'height':900},timezone_id='Europe/Moscow' if len(pids)==1 else 'America/Los_Angeles')
            p=await ctx.new_page();await p.goto(url)
            await p.locator('#username').fill(name);await p.locator('#password').fill(passwords[name]);await p.locator('#login').click()
            await expect(p.locator('#workspace')).to_be_visible()
            return ctx,p
        async def today(ctx):
            r=await ctx.request.get(url+'api/today');assert r.status==200;return await r.json()
        async def checkpoint(label,p,ctx):
            data=await today(ctx)
            records.append({'step':label,'cases':data['cases'],'groups':data['groups'],'calendar_now':data['calendar_now'],'status':await p.locator('#status').inner_text()})
            await p.screenshot(path=str(out/f'{width}-{label}.png'))
            assert await p.evaluate('document.documentElement.scrollWidth <= innerWidth')
        async def confirm(p):
            await expect(p.locator('#confirm')).to_be_enabled();await p.locator('#confirm').click()
            await expect(p.locator('#preview')).to_be_hidden();await asyncio.sleep(.2)
        async def calendar(p,day,step=None):
            if step is not None:await p.locator('#nextStep').fill(step)
            await p.locator('#stepDate').fill(day)
            await p.locator('#previewCalendar').click();await expect(p.locator('#confirm')).to_be_enabled()
        try:
            ctx,p=await login()
            await checkpoint('empty-first',p,ctx)
            text='За электричество заплатил больше обычного. Хочу завтра выяснить почему'
            await p.locator('#message').fill(text);await p.locator('[data-choice="talk"]').click()
            await expect(p.locator('#message')).to_be_editable();await asyncio.sleep(.2)
            assert 'велосипед' not in await p.locator('#status').inner_text()
            assert (await today(ctx))['cases']==[]
            await p.locator('[data-choice="plan"]').click();await expect(p.locator('#confirm')).to_be_enabled()
            old=await p.evaluate('preview.preview_id')
            await p.locator('#editCalendar').click();await expect(p.locator('#nextStep')).to_be_editable()
            await p.locator('#nextStep').fill('Сравнить расход в кВт·ч за два одинаковых периода')
            await p.locator('#stepZone').fill('Europe/Moscow');await p.locator('#tomorrow').click()
            await expect(p.locator('#stepDate')).to_have_value('2026-12-23')
            await calendar(p,'2026-12-23')
            await checkpoint('evening-preview',p,ctx)
            # Both old button and phrase are unauthorized on the server after beginning edit.
            me=await (await ctx.request.get(url+'api/me')).json()
            headers={'Origin':url.rstrip('/'),'X-CSRF-Token':me['csrf']}
            assert (await ctx.request.post(url+'api/confirm',data={'preview_id':old},headers=headers)).status==409
            assert (await ctx.request.post(url+'api/command',data={'text':'Подтверждаю сохранение','preview_id':old,'editor_id':await p.evaluate('editorId')},headers=headers)).status==409
            await confirm(p);await p.evaluate('window.scrollTo(0,0)');await checkpoint('evening-saved',p,ctx)
            saved=(await today(ctx))['cases'][0];ident=saved['id']
            assert (await today(ctx))['groups']['future']==[ident]
            await ctx.close();stop();start('2026-12-22T21:01:00+00:00')
            ctx,p=await login();await p.evaluate('window.scrollTo(0,0)');await checkpoint('morning-first',p,ctx)
            state=await today(ctx);assert state['cases']==[saved] and state['groups']['today']==[ident]
            button=p.locator(f'article[data-case-id="{ident}"]').get_by_role('button',name='Подтвердить результат',exact=True)
            box=await button.bounding_box();assert box['y']+box['height']<=900,box
            # Focusable primary action and a genuine DOM visibility event refresh.
            await button.focus();assert await button.evaluate('(e)=>e===document.activeElement')
            async with p.expect_response('**/api/today'):
                await p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            assert (await today(ctx))['cases']==[saved]
            await p.locator('#message').fill('Было 210 кВт·ч, стало 270. Причину пока не выяснил')
            await p.locator('[data-choice="talk"]').click();await asyncio.sleep(.3)
            assert (await today(ctx))['cases']==[saved]
            card=p.locator(f'article[data-case-id="{ident}"]')
            await card.get_by_role('button',name='Перенести',exact=True).click();await expect(p.locator('#nextStep')).to_be_editable()
            await calendar(p,'2026-12-24');await checkpoint('reschedule-preview',p,ctx);await confirm(p)
            moved=(await today(ctx))['cases'][0]
            assert moved['id']==ident and moved['version']==2 and moved['calendar']['date']=='2026-12-24' and not moved.get('economics')
            await card.get_by_role('button',name='Шаг выполнен, цель ещё открыта',exact=True).click()
            await expect(p.locator('#nextStep')).to_have_value('');await calendar(p,'');await confirm(p)
            open_case=(await today(ctx))['cases'][0];assert open_case['status']=='open' and open_case['calendar']['date'] is None
            await card.get_by_role('button',name='Перенести',exact=True).click();await expect(p.locator('#nextStep')).to_be_editable()
            await calendar(p,'2026-12-23','Проверить показания счётчика');await confirm(p)
            p.once('dialog',lambda d:d.accept('Сравнил периоды и проверил показания. Причину выяснил.'))
            await card.get_by_role('button',name='Подтвердить результат',exact=True).click();await expect(p.locator('#confirm')).to_be_enabled()
            await checkpoint('result-preview',p,ctx)
            preview_id=await p.evaluate('preview.preview_id')
            await confirm(p);done=(await today(ctx))['cases'][0]
            assert done['id']==ident and done['version']==5 and done['status']=='done'
            assert not (await today(ctx))['groups']['today'] and not done.get('economics')
            me=await (await ctx.request.get(url+'api/me')).json();headers['X-CSRF-Token']=me['csrf']
            r=await ctx.request.post(url+'api/confirm',data={'preview_id':preview_id},headers=headers);assert r.status==200 and await r.json()==done
            p.once('dialog',lambda d:d.accept('Уточнение результата: проверил показания счётчика.'))
            await card.get_by_role('button',name='Исправить',exact=True).click();await expect(p.locator('#confirm')).to_be_enabled();await confirm(p)
            corrected=(await today(ctx))['cases'][0];assert corrected['id']==ident and corrected['version']==6
            assert corrected['source_text']==corrected['text'] and corrected['calendar']==done['calendar']
            await card.locator('summary').click()
            await expect(card.locator('details')).to_contain_text('Источник: реплика №'+str(corrected['source_turn_id'])+' — «'+corrected['text']+'»')
            await p.evaluate('window.scrollTo(0,0)');await checkpoint('result-corrected',p,ctx)
            other,q=await login('fictional_b');assert (await today(other))['cases']==[];await other.close()
            # Diary-only and canceled plans remain absent from task projections after another cold restart.
            await p.locator('#message').fill(text);await p.locator('[data-choice="diary"]').click();await expect(p.locator('#confirm')).to_be_enabled();await confirm(p)
            await p.locator('#message').fill('Отменённое дело');await p.locator('[data-choice="plan"]').click();await expect(p.locator('#confirm')).to_be_enabled()
            await p.locator('#cancel').click();await expect(p.locator('#preview')).to_be_hidden()
            before=(await today(ctx));assert len(before['cases'])==2 and len(before['groups']['diary'])==1
            await ctx.close();stop();start('2026-12-23T21:01:00+00:00')
            ctx,p=await login();after=await today(ctx);assert after['cases']==before['cases'] and not after['groups']['today']
            await checkpoint('day-three-controls',p,ctx);await ctx.close()
            return {'width':width,'status':'PASS','distinct_processes':len(set(pids))==3,'same_database':True,'steps':records,'chrome':browser.version}
        finally:await browser.close();stop()

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--synthetic',action='store_true',required=True);ap.add_argument('--new-root',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--chrome',default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');a=ap.parse_args()
    if a.new_root.exists():ap.error('Use a NEW isolated root')
    a.new_root.mkdir(parents=True,exist_ok=False)
    a.output.mkdir(parents=True,exist_ok=True)
    report={'format':'personal024-nextday-1','head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'source_hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__),Path(__file__).with_name('runtime.py'),Path(__file__).with_name('ui.js'),Path(__file__).with_name('index.html'),Path(__file__).with_name('server.py'))},'runs':[],'physical_phone':'NOT EXECUTED','real_calendar_wait':'NOT EXECUTED','clock':'CONTROLLED_PRODUCT_TIME_ONLY','live_model':'NOT EXECUTED'}
    try:
        for width in (360,1280):report['runs'].append(asyncio.run(run(width,a.new_root/str(width),a.output,a.chrome)))
    finally:(a.output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print('PASS: next local day, cold restart, same case, source, calendar, result and owner isolation at 360/1280')
if __name__=='__main__':main()
