"""Consent-target acceptance: real loopback HTTP, IdentityRuntime, PrivacyControl, SQLite and Chrome.

Transport faults affect only request/response delivery; application handlers and UI are unmodified.
No credentials, cookies, database copies or browser storage are exported.
"""
import argparse
import asyncio
import hashlib
from datetime import datetime, timezone
import json
import os
import secrets
import sqlite3
import subprocess
import sys
from importlib.metadata import version
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.async_api import async_playwright, expect
from tools.integration_fixture import create
from tools.personal02.check021 import Clock
from tools.personal02.provenance import repository_status
from tools.personal02.runtime import PersonalRuntime
from tools.personal02.server import handler
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp


SCENARIOS = ('cancel-delay', 'same-delay', 'lost-create', 'button-control', 'on-time',
             'commit-before-cancel', 'lost-commit', 'expiry', 'two-tabs', 'sources',
             'recalculate', 'remove', 'lost-before-delivery')


async def viewport(width, root, out, chrome, observe, scenario):
    cfg = create(root, context_fencing=True, lifecycle=True)
    checks = []
    with patch.dict(os.environ, cfg | {'BLAGO_PERSONAL02': 'synthetic-only', 'XBLAGO_WEB_INVITE_CODE': 'synthetic-023'}):
        web = WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR']) / 'blago.sqlite3'))
        password = secrets.token_urlsafe(24)
        web.register('fictional_a', password, 'synthetic-023')
        clock = Clock()
        app = PersonalRuntime(web, clock=clock)
        events = []
        class ObservedHandler(handler(app)):
            def do_GET(self):
                events.append({'path': self.path.split('?')[0], 'method': 'GET', 'stage': 'entered'})
                return super().do_GET()
            def do_POST(self):
                events.append({'path': self.path.split('?')[0], 'method': 'POST', 'stage': 'entered'})
                return super().do_POST()
            def send(self, status, value, *args, **kwargs):
                events.append({'path': self.path.split('?')[0], 'stage': 'response', 'status': status})
                return super().send(status, value, *args, **kwargs)
        class SandboxServer(ThreadingHTTPServer):
            # Privacy configuration is process environment. Drain all old handlers
            # before leaving its patch or initializing another isolated fixture.
            daemon_threads = False
        server = SandboxServer(('127.0.0.1', 0), ObservedHandler)
        server.allowed_hosts = {f'127.0.0.1:{server.server_port}'}
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f'http://127.0.0.1:{server.server_port}/'

        def snapshot():
            with web.store._connect() as db:
                rows = {t: [tuple(r) for r in db.execute('SELECT * FROM ' + t + ' ORDER BY 1')]
                        for t in ('memory_facts', 'semantic_memory', 'dialogue_turns', 'blago_needs')}
            return {'counts': {k: len(v) for k, v in rows.items()},
                    'sha256': hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=chrome, headless=True)
            browser_version = browser.version
            try:
                for scenario in (scenario,):
                    print(f'BEGIN width={width} scenario={scenario}', flush=True)
                    context = await browser.new_context(viewport={'width': width, 'height': 900})
                    p = await context.new_page()
                    await p.goto(url)
                    await p.locator('#username').fill('fictional_a')
                    await p.locator('#password').fill(password)
                    async with p.expect_response('**/api/login') as login_response:
                        await p.locator('#login').click()
                    login_response = await login_response.value
                    login_observation = {'case': scenario, 'width': width, 'http_status': login_response.status,
                                         'content_type': login_response.headers.get('content-type'),
                                         'json_fields': sorted((await login_response.json()).keys())}
                    # Record names/status only, never the successful login's CSRF value.
                    (out / f'{width}-last-login.json').write_text(json.dumps(login_observation, indent=2) + '\n')
                    await expect(p.locator('#workspace')).to_be_visible()

                    async def api(name, body=None, page=None):
                        return await asyncio.wait_for((page or p).evaluate("""async ({name,body})=>{
                          const request=(path,options={})=>fetch(path,{...options,signal:AbortSignal.timeout(10000)});
                          const m=await (await request('/api/me')).json();
                          const r=await request('/api/'+name,{method:body?'POST':'GET',
                            headers:body?{'Content-Type':'application/json','X-CSRF-Token':m.csrf}:{},
                            body:body?JSON.stringify(body):undefined});
                          return {status:r.status,data:await r.json()};} """, {'name': name, 'body': body}), 15)

                    async def today(): return (await api('today'))['data']['cases']
                    async def view(): return await p.evaluate('JSON.parse(JSON.stringify(preview))')
                    async def plan(text, kind='plan'):
                        await p.locator('#message').fill(text)
                        await p.locator(f'[data-choice="{kind}"]').click()
                        await expect(p.locator('#confirm')).to_be_enabled()
                        return await view()

                    async def command(text):
                        await p.locator('#command').fill(text)
                        await p.locator('#sendCommand').click()

                    async def edit(text):
                        p.once('dialog', lambda d: d.accept(text))
                        await p.locator('#editPreviewText').click()
                        await expect(p.locator('#previewText')).to_have_text(text)

                    before = snapshot()
                    captured = {}
                    ok = True
                    details = {}
                    if scenario in ('cancel-delay', 'same-delay', 'button-control'):
                        first = await plan('A — сверить список')
                        arrived, release, done = asyncio.Event(), asyncio.Event(), asyncio.Event()
                        path = 'confirm' if scenario == 'button-control' else 'command'

                        async def delay(route):
                            captured['request'] = route.request.post_data_json
                            arrived.set()
                            await release.wait()
                            r = await route.fetch()
                            captured.update(http_status=r.status, response=await r.json())
                            await route.fulfill(response=r)
                            done.set()

                        await p.route('**/api/' + path, delay, times=1)
                        if path == 'confirm': await p.locator('#confirm').click()
                        else: await command('Подтверждаю сохранение')
                        await asyncio.wait_for(arrived.wait(), 10)
                        if scenario == 'same-delay': await edit('B — исправленный текст')
                        else:
                            await p.locator('#cancel').click()
                            await expect(p.locator('#preview')).to_be_hidden()
                            await plan('B — запись в дневнике', 'diary')
                        second = await view()
                        release.set()
                        await asyncio.wait_for(done.wait(), 10)
                        ok = captured['http_status'] == 409 and snapshot() == before
                        details = {'first': first, 'second': second, **captured}
                    elif scenario in ('lost-create', 'lost-before-delivery'):
                        await command('Временная реплика о велосипеде')
                        await expect(p.locator('#status')).to_contain_text('Что именно')

                        async def lost_create(route):
                            if scenario == 'lost-create':
                                r = await route.fetch()
                                captured.update(http_status=r.status, preview=await r.json())
                            await route.abort()

                        await p.route('**/api/command', lost_create, times=1)
                        await command('Составить план')
                        await (expect(p.locator('#sendCommand')).to_be_enabled() if observe else expect(p.locator('#checkState')).to_be_visible())
                        hidden = await p.locator('#preview').is_hidden()
                        if observe:
                            await command('Подтверждаю сохранение')
                            if scenario == 'lost-create': await expect(p.locator('#status')).to_contain_text('Сохранено')
                            rejection = None
                        else:
                            rejection = await api('command', {'text': 'Подтверждаю сохранение', 'editor_id': await p.evaluate('editorId')})
                        ok = snapshot() == before and (rejection is not None and rejection['status'] == 409)
                        details = {'unshown_preview': captured, 'preview_hidden_after_loss': hidden, 'unbound_confirmation': rejection,
                                   'before_recovery': snapshot()}
                        if not observe:
                            await p.locator('#checkState').click()
                            if scenario == 'lost-before-delivery':
                                await expect(p.locator('#preview')).to_be_hidden()
                                assert snapshot() == before
                                # An old delayed request cannot appear after recovery declared it absent.
                                r = await api('command', {'text': 'Составить план', 'editor_id': await p.evaluate('editorId'), 'editor_revision': 0})
                                assert r['status'] == 409 and snapshot() == before
                                details['late_request'] = r
                            else:
                                await expect(p.locator('#confirm')).to_be_enabled()
                                recovered = await view()
                                assert recovered['preview_id'] == captured['preview']['preview_id']
                                await command('Подтверждаю сохранение')
                                await expect(p.locator('#preview')).to_be_hidden()
                                saved = next(x for x in await today() if x['operation'] == recovered['preview_id'])
                                assert saved['text'] == recovered['text'] and saved['version'] == 1
                                details['recovered_and_explicitly_saved'] = saved
                    elif scenario in ('on-time', 'commit-before-cancel', 'lost-commit'):
                        first = await plan('Контроль ' + scenario)
                        if scenario != 'on-time':
                            done, release = asyncio.Event(), asyncio.Event()

                            async def after_commit(route):
                                captured['request'] = route.request.post_data_json
                                r = await route.fetch()
                                captured.update(http_status=r.status, response=await r.json())
                                done.set()
                                if scenario == 'lost-commit': await route.abort()
                                else:
                                    await release.wait()
                                    await route.fulfill(response=r)

                            await p.route('**/api/command', after_commit, times=1)
                        await command('Подтверждаю сохранение')
                        if scenario != 'on-time':
                            await asyncio.wait_for(done.wait(), 10)
                            if scenario == 'lost-commit':
                                await expect(p.locator('#checkState')).to_be_visible()
                                await p.locator('#checkState').click()
                            else:
                                await p.locator('#cancel').click()
                                release.set()
                            await expect(p.locator('#status')).to_contain_text('фактическое состояние')
                        await expect(p.locator('#preview')).to_be_hidden()
                        rows = [x for x in await today() if x['operation'] == first['preview_id']]
                        after = snapshot()
                        retry = await api('command', {'text': 'Подтверждаю сохранение', 'editor_id': await p.evaluate('editorId'), 'preview_id': first['preview_id']})
                        # The original implementation cannot replay text confirmation by exact ID.
                        ok = len(rows) == 1 and rows[0]['text'] == first['text'] and rows[0]['version'] == 1 and retry['status'] == 200 and snapshot() == after
                        details = {'first': first, 'retry': retry, **captured}
                    elif scenario == 'expiry':
                        first = await plan('Просроченная запись')
                        clock.value += 900
                        r = await api('command', {'text': 'Подтверждаю сохранение', 'editor_id': await p.evaluate('editorId'), 'preview_id': first['preview_id']})
                        ok = r['status'] == 409 and snapshot() == before
                        details = {'response': r}
                    elif scenario == 'two-tabs':
                        await p.locator('#message').fill('A — велосипед')
                        await p.locator('[data-choice="talk"]').click()
                        await expect(p.locator('#status')).to_contain_text('Что именно')
                        q = await context.new_page()
                        await q.goto(url)
                        await expect(q.locator('#workspace')).to_be_visible()
                        await q.locator('#message').fill('B — вернуть книгу')
                        await q.locator('[data-choice="plan"]').click()
                        await expect(q.locator('#confirm')).to_be_enabled()
                        text = await q.locator('#previewText').inner_text()
                        ok = text == 'B — вернуть книгу' and snapshot() == before
                        details = {'second_tab_preview': text}
                    else:
                        first = await plan('Ремонт ' + scenario)
                        await p.locator('#confirm').click()
                        await expect(p.locator('#preview')).to_be_hidden()
                        card = p.locator(f'article[data-case-id="{first["case_id"]}"]')
                        p.once('dialog', lambda d: d.accept('Результат ремонта'))
                        await card.get_by_role('button', name='Подтвердить результат', exact=True).click()
                        await expect(p.locator('#confirm')).to_be_enabled()
                        await p.locator('#editEconomics').click()
                        await expect(p.locator('#part')).to_be_enabled()
                        if scenario != 'sources':
                            for k, v in {'part': '400', 'partSource': 'fictional-part', 'modelCost': '20', 'modelSource': 'fictional-model',
                                         'alternative': '3000', 'alternativeSource': 'fictional-quote', 'budget': '1000', 'budgetSource': 'fictional-budget', 'minutes': '40'}.items():
                                await p.locator('#' + k).fill(v)
                        await p.locator('#allExpenses').check()
                        await p.locator('#calculate').click()
                        await expect(p.locator('#confirm')).to_be_enabled()
                        first = await view()
                        stable = snapshot()
                        if scenario == 'sources':
                            await p.locator('#editEconomics').click()
                            await expect(p.locator('#part')).to_be_enabled()
                            auto = [await p.locator('#' + k).input_value() for k in ('partSource', 'modelSource')]
                            await p.locator('#part').fill('400')
                            await p.locator('#modelCost').fill('20')
                            await p.locator('#calculate').click()
                            await (expect(p.locator('#status')).to_contain_text('источник') if not observe else expect(p.locator('#confirm')).to_be_enabled())
                            ok = auto == ['', ''] and snapshot() == stable and await p.locator('#confirm').is_disabled()
                            details = {'source_inputs': auto, 'ui_status': await p.locator('#status').inner_text()}
                            rejected = await api('prepare', {'text': 'Результат без источника', 'choice': 'result', 'case_id': first['case_id'],
                                'expected_version': 1, 'editor_id': await p.evaluate('editorId'), 'editor_revision': await p.evaluate('editorRevision'),
                                'economics': {'expenses': [{'value': '400', 'source': 'UNKNOWN:part'}], 'expenses_complete': True}})
                            details['server_source_check'] = rejected
                            ok = ok and rejected['status'] == 409 and snapshot() == stable
                        else:
                            if scenario == 'recalculate':
                                await p.locator('#editEconomics').click()
                                await expect(p.locator('#part')).to_be_enabled()
                                await p.locator('#part').fill('500')
                                await p.locator('#calculate').click()
                            else: await p.locator('#removeEconomics').click()
                            await expect(p.locator('#confirm')).to_be_enabled()
                            v = await view()
                            r = await api('command', {'text': 'Подтверждаю сохранение', 'editor_id': await p.evaluate('editorId'), 'preview_id': first['preview_id']})
                            ok = r['status'] == 409 and snapshot() == stable
                            details = {'stale_response': r, 'new_preview': v}
                            if not observe:
                                await command('Подтверждаю сохранение')
                                await expect(p.locator('#preview')).to_be_hidden()
                                saved = next(x for x in await today() if x['id'] == v['case_id'])
                                assert saved['version'] == 2 and saved['text'] == v['text'] and saved['economics'] == v['economics']
                                if scenario == 'recalculate': assert {k: saved['economics'][k] for k in ('expenses', 'estimated_saving', 'budget_remaining', 'work_minutes')} == {'expenses': '520', 'estimated_saving': '2480', 'budget_remaining': '480', 'work_minutes': 40}
                                else: assert saved['economics'] is None
                                details['saved'] = saved
                    details.update(before=before, after=snapshot(), cases=await today(), ui_status=await p.locator('#status').inner_text())
                    checks.append({'case': scenario, 'status': 'PASS' if ok else 'FAIL', **details})
                    print(f'END width={width} scenario={scenario} verdict={"PASS" if ok else "FAIL"}', flush=True)
                    await p.screenshot(path=str(out / f'{width}-{scenario}.png'), full_page=True)
                    assert await p.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    await context.close()
            except Exception as error:
                diagnostic={'at':datetime.now(timezone.utc).isoformat(),'width':width,'scenario':scenario,
                            'error_type':type(error).__name__,
                            'reason':next((label for needle,label in [('Failed to fetch','FETCH_FAILED'),('AbortSignal','ABORT_SIGNAL'),('Timeout','TIMEOUT'),('context was destroyed','CONTEXT_DESTROYED'),('Target page','TARGET_CLOSED')] if needle in str(error)),'UNKNOWN'),
                            'http_tail':events[-20:],'database':snapshot()}
                try:
                    diagnostic['editor']=await asyncio.wait_for(p.evaluate("({phase,editorRevision,generation,preview_id:preview?.preview_id??null,status:document.querySelector('#status').textContent})"),2)
                except Exception as inspection_error:diagnostic['editor_unavailable']=type(inspection_error).__name__
                (out/f'{width}-{scenario}-failure-diagnostic.json').write_text(json.dumps(diagnostic,ensure_ascii=False,indent=2)+'\n')
                raise
            finally:
                (out / f'{width}-{scenario}-checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=2) + '\n')
                (out / f'{width}-{scenario}-http.json').write_text(json.dumps(events, indent=2) + '\n')
                await browser.close()
                server.shutdown()
                server.server_close()
                thread.join()
    return {'width': width, 'browser_version': browser_version, 'checks': checks, 'status': 'PASS' if len(checks) == 1 and all(x['status'] == 'PASS' for x in checks) else 'FAIL'}


async def main(a):
    a.output.mkdir(parents=True, exist_ok=True)
    a.new_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    report = {'format': 'personal023-browser-1', 'sha': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'mode': 'OBSERVATION' if a.observe else 'ACCEPTANCE', 'repository_before': repository_status(),
              'environment': {'python': sys.version, 'sqlite': sqlite3.sqlite_version, 'playwright': version('playwright')},
              'requested_widths': a.widths, 'requested_scenarios': a.scenarios,
              'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.iterdir() if p.is_file()}, 'results': []}
    try:
        for width in a.widths:
            directory=a.new_root / str(width);directory.mkdir(mode=0o700)
            current={'width':width,'checks':[],'status':'INCOMPLETE'};report['results'].append(current)
            for scenario in a.scenarios:
                result=await viewport(width,directory/scenario,a.output,a.chrome,a.observe,scenario)
                current['checks'].extend(result['checks']);current['browser_version']=result['browser_version']
            current['status']='PASS' if len(current['checks'])==len(a.scenarios) and all(c['status']=='PASS' for c in current['checks']) else 'FAIL'
            (a.output/f'{width}-checks.json').write_text(json.dumps(current['checks'],ensure_ascii=False,indent=2)+'\n')
        report['status'] = 'PASS' if all(r['status'] == 'PASS' for r in report['results']) else 'FAIL'
    except Exception as e:
        import traceback
        report.update(status='FAIL', error_type=type(e).__name__, error_frames=[{'function': f.name, 'line': f.lineno} for f in traceback.extract_tb(e.__traceback__)])
    finally:
        report['repository_after'] = repository_status()
        (a.output / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    if report['status'] != 'PASS' and not a.observe: raise SystemExit(1)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--synthetic', action='store_true', required=True)
    p.add_argument('--new-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--chrome', required=True)
    p.add_argument('--observe', action='store_true')
    p.add_argument('--widths', type=int, nargs='+', choices=(360, 1280), default=(360, 1280))
    p.add_argument('--scenarios', nargs='+', choices=SCENARIOS, default=SCENARIOS)
    asyncio.run(main(p.parse_args()))
