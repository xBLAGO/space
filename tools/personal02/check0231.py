"""02.3.1 acceptance on original HTTP/IdentityRuntime/PrivacyControl/SQLite and Chrome.

Only transport delivery is faulted. New store per case. No credentials, cookies or DB export.
"""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
from http.server import ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.async_api import async_playwright, expect
from tools.integration_fixture import create
from tools.personal02.provenance import repository_status
from tools.personal02.runtime import PersonalRuntime
from tools.personal02.server import handler
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp

SCENARIOS = ('saved-button-request', 'saved-button-response', 'saved-command-request', 'saved-command-response',
             'recover-old-snapshot', 'recover-old-empty', 'advance-request-lost', 'advance-response-lost',
             'competing-recoveries', 'competing-oldest-first', 'old-recovery-error', 'old-committed-status', 'canceled-today-loss',
             'refresh-unknown-commit')


async def run_case(width, name, directory, output, chrome, observe):
    cfg = create(directory, context_fencing=True, lifecycle=True)
    evidence = {'case': name, 'width': width, 'status': 'INCOMPLETE'}
    events = []
    with patch.dict(os.environ, cfg | {'BLAGO_PERSONAL02': 'synthetic-only', 'XBLAGO_WEB_INVITE_CODE': 'synthetic-0231'}):
        web = WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR']) / 'blago.sqlite3'))
        password = secrets.token_urlsafe(24)
        web.register('fictional_a', password, 'synthetic-0231')
        app = PersonalRuntime(web)
        class Observed(handler(app)):
            def send(self, status, value, *args, **kwargs):
                events.append({'path': self.path.split('?')[0], 'status': status})
                return super().send(status, value, *args, **kwargs)
        class Server(ThreadingHTTPServer):
            daemon_threads = False  # Drain handlers before changing environment for next fixture.
        server = Server(('127.0.0.1', 0), Observed)
        server.allowed_hosts = {f'127.0.0.1:{server.server_port}'}
        url = f'http://127.0.0.1:{server.server_port}/'
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def snapshot():
            with web.store._connect() as db:
                rows = {t: [tuple(r) for r in db.execute('SELECT * FROM ' + t + ' ORDER BY 1')]
                        for t in ('memory_facts', 'semantic_memory', 'dialogue_turns', 'blago_needs')}
            return {'counts': {k: len(v) for k, v in rows.items()},
                    'sha256': hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=chrome, headless=True)
            evidence['chrome'] = browser.version
            context = await browser.new_context(viewport={'width': width, 'height': 900})
            p = await context.new_page()
            inflight = set()
            p.on('request', lambda request: inflight.add(request))
            p.on('requestfinished', lambda request: inflight.discard(request))
            p.on('requestfailed', lambda request: inflight.discard(request))
            faults = {}; release_events = []
            def arm(path, callback, count=1): faults[path] = [callback] * count
            async def dispatch(route):
                path = route.request.url.split('/api/', 1)[1]
                queue = faults.get(path, [])
                if queue:
                    callback = queue.pop(0)
                    await callback(route)
                else: await route.continue_()
            await p.route('**/api/**', dispatch)
            async def api(path, body=None):
                # Independent read/assertion, same real browser session. Not a UI action.
                if body is None:
                    response = await context.request.get(url + 'api/' + path)
                else:
                    me = await context.request.get(url + 'api/me')
                    csrf = (await me.json())['csrf']
                    response = await context.request.post(url + 'api/' + path, data=body,
                        headers={'Origin': url.rstrip('/'), 'X-CSRF-Token': csrf})
                return {'status': response.status, 'data': await response.json()}
            async def state():
                return await p.evaluate("({phase,revision:editorRevision,preview_id:preview?.preview_id??null,text:document.querySelector('#previewText').textContent,status:document.querySelector('#status').textContent})")
            async def plan(text='А — личный план', choice='plan'):
                await p.locator('#message').fill(text)
                await p.locator(f'[data-choice="{choice}"]').click()
                await expect(p.locator('#confirm')).to_be_enabled()
                return await p.evaluate('JSON.parse(JSON.stringify(preview))')
            async def settle():
                # Navigation's previously reached networkidle is not completion
                # of a later fetch. Observe current requests and queued UI work.
                async def quiet():
                    while True:
                        if inflight:
                            await asyncio.sleep(.05)
                            continue
                        await asyncio.sleep(.1)
                        await p.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
                        if not inflight: return
                await asyncio.wait_for(quiet(), 20)
            async def refresh_list():
                async with p.expect_response('**/api/today') as read:
                    await p.locator('#refresh').click()
                response = await read.value
                assert response.status == 200
                await response.body()
                await settle()
            async def uncertain(delivered):
                captured = {}
                async def lost(route):
                    if delivered:
                        r = await route.fetch(); captured.update(await r.json())
                    await route.abort()
                arm('prepare', lost, 1)
                await p.locator('#message').fill('А — скрытый черновик')
                await p.locator('[data-choice="plan"]').click()
                await expect(p.locator('#checkState')).to_be_visible()
                return captured
            async def cancel_and_b():
                await p.locator('#cancel').click()
                await expect(p.locator('#preview')).to_be_hidden()
                return await plan('Б — новый дневник', 'diary')
            try:
                await p.goto(url)
                await p.locator('#username').fill('fictional_a')
                await p.locator('#password').fill(password)
                await p.locator('#login').click()
                await expect(p.locator('#workspace')).to_be_visible()
                before = snapshot()
                if name.startswith('saved-'):
                    draft = await plan()
                    stopped = asyncio.Event()
                    async def lost_today(route):
                        if name.endswith('response'): await route.fetch()
                        await route.abort(); stopped.set()
                    arm('today', lost_today, 1)
                    path = 'command' if '-command-' in name else 'confirm'
                    async with p.expect_response('**/api/' + path) as post:
                        if path == 'command':
                            await p.locator('#command').fill('Подтверждаю сохранение')
                            await p.locator('#sendCommand').click()
                        else: await p.locator('#confirm').click()
                    response = await post.value
                    assert response.status == 200
                    await asyncio.wait_for(stopped.wait(), 10); await settle()
                    ui = await state(); cases = (await api('today'))['data']['cases']
                    assert len(cases) == 1 and cases[0]['operation'] == draft['preview_id']
                    assert cases[0]['text'] == draft['text'] and cases[0]['version'] == 1 and cases[0]['kind'] == 'plan'
                    saved = snapshot()
                    assert (await api('confirm', {'preview_id': draft['preview_id']}))['status'] == 200
                    assert snapshot() == saved
                    ok = 'Сохранено' in ui['status'] and 'не обнов' in ui['status'] and 'Пока не сохранено' not in ui['status']
                    evidence.update(post_status=200, after_lost_read=ui, saved=cases[0], saved_snapshot=saved)
                    await refresh_list()
                    await expect(p.locator(f'article[data-case-id="{cases[0]["id"]}"]')).to_be_visible()
                    await settle()
                    retried = await state()
                    ok = ok and 'Сегодня» обновлён' in retried['status'] and 'не обновлён' not in retried['status']
                    evidence['after_successful_retry'] = retried
                elif name in ('recover-old-snapshot', 'recover-old-empty', 'old-recovery-error'):
                    hidden = await uncertain(name != 'recover-old-empty')
                    ready, release, done = asyncio.Event(), asyncio.Event(), asyncio.Event()
                    release_events.append(release)
                    captured = {}
                    async def delay(route):
                        r = await route.fetch(); captured.update(await r.json()); ready.set()
                        await release.wait()
                        if name == 'old-recovery-error': await route.fulfill(status=503, content_type='application/json', body='{"error":"Synthetic read unavailable"}')
                        else: await route.fulfill(response=r)
                        done.set()
                    arm('recover-preview', delay, 1)
                    await p.locator('#checkState').click(); await asyncio.wait_for(ready.wait(), 10)
                    b = await cancel_and_b(); b_ui = await state()
                    release.set(); await asyncio.wait_for(done.wait(), 10); await settle()
                    ui = await state(); actual = await api('preview-status', {'preview_id': b['preview_id']})
                    ok = ui == b_ui and actual['data']['state'] == 'ACTIVE' and snapshot() == before
                    evidence.update(hidden=hidden, delayed=captured, b=b, before_delayed_response=b_ui, after_delayed_response=ui, b_server_state=actual)
                    if not observe:
                        await p.locator('#confirm').click(); await expect(p.locator('#preview')).to_be_hidden()
                        cases = (await api('today'))['data']['cases']
                        assert len(cases) == 1 and cases[0]['kind'] == 'diary' and cases[0]['text'] == b['text'] and cases[0]['operation'] == b['preview_id']
                elif name.startswith('advance-'):
                    await uncertain(False)
                    lost = asyncio.Event()
                    async def lose_advance(route):
                        if name == 'advance-response-lost': await route.fetch()
                        await route.abort(); lost.set()
                    arm('editor-advance', lose_advance, 1)
                    await p.locator('#checkState').click(); await asyncio.wait_for(lost.wait(), 10); await settle()
                    ui = await state()
                    ok = 'неизвестно' in ui['status'] and 'отозван' not in ui['status'] and ui['phase'] == 'uncertain'
                    assert snapshot() == before and await p.locator('#confirm').is_disabled()
                    evidence.update(after_loss=ui, server_revisions=list(app.editors.values()))
                    await p.locator('#cancel').click(); await expect(p.locator('#preview')).to_be_hidden(); await settle()
                    ui = await state(); assert ui['revision'] == 1 and list(app.editors.values()) == [1] and snapshot() == before
                    evidence['after_retry'] = ui
                elif name in ('competing-recoveries', 'competing-oldest-first'):
                    hidden = await uncertain(True)
                    ready = [asyncio.Event(), asyncio.Event()]; release = [asyncio.Event(), asyncio.Event()]; done = [asyncio.Event(), asyncio.Event()]
                    issued = []; release_events.extend(release)
                    async def competing(route):
                        index = len(issued); issued.append(index)
                        r = await route.fetch(); ready[index].set(); await release[index].wait()
                        await route.fulfill(response=r); done[index].set()
                    arm('recover-preview', competing, 2)
                    await p.locator('#checkState').click(); await asyncio.wait_for(ready[0].wait(), 10)
                    await p.locator('#checkState').click(); await asyncio.wait_for(ready[1].wait(), 10)
                    if name == 'competing-oldest-first':
                        release[0].set(); await asyncio.wait_for(done[0].wait(), 10)
                        # The newest read is still held; older data must not acquire authority.
                        await p.evaluate('new Promise(resolve=>setTimeout(resolve,75))')
                        interim = await state()
                        evidence['after_oldest_while_latest_pending'] = interim
                        ok = interim['phase'] == 'uncertain' and interim['preview_id'] is None
                        release[1].set(); await asyncio.wait_for(done[1].wait(), 10)
                        await expect(p.locator('#confirm')).to_be_enabled()
                        assert (await state())['preview_id'] == hidden['preview_id'] and snapshot() == before
                        evidence['after_latest'] = await state()
                    else:
                        release[1].set(); await asyncio.wait_for(done[1].wait(), 10)
                        await expect(p.locator('#confirm')).to_be_enabled()
                        p.once('dialog', lambda d: d.accept('А — актуальная правка после сверки'))
                        await p.locator('#editPreviewText').click(); await expect(p.locator('#previewText')).to_have_text('А — актуальная правка после сверки')
                        current = await state()
                        release[0].set(); await asyncio.wait_for(done[0].wait(), 10); await settle()
                        ui = await state(); ok = ui == current and snapshot() == before
                        assert (await api('confirm', {'preview_id': hidden['preview_id']}))['status'] == 409
                        evidence.update(after_latest=current, after_oldest=ui)
                elif name == 'old-committed-status':
                    a = await plan()
                    async def lost_confirm(route): await route.abort()
                    arm('confirm', lost_confirm, 1)
                    await p.locator('#confirm').click(); await expect(p.locator('#checkState')).to_be_visible()
                    saved = await api('confirm', {'preview_id': a['preview_id']}); assert saved['status'] == 200
                    ready, release, done = asyncio.Event(), asyncio.Event(), asyncio.Event()
                    release_events.append(release)
                    async def status_delay(route):
                        r = await route.fetch(); ready.set(); await release.wait(); await route.fulfill(response=r); done.set()
                    arm('preview-status', status_delay, 1)
                    await p.locator('#command').fill('Новая неподанная реплика')
                    await p.locator('#checkState').click(); await asyncio.wait_for(ready.wait(), 10)
                    b = await cancel_and_b(); expected = await state(); stable = snapshot()
                    release.set(); await asyncio.wait_for(done.wait(), 10); await settle()
                    ui = await state(); ok = ui == expected and snapshot() == stable
                    unsent = await p.locator('#command').input_value()
                    ok = ok and unsent == 'Новая неподанная реплика'
                    evidence.update(saved_a=saved['data'], b=b, before_delayed_status=expected, after_delayed_status=ui)
                    evidence['unsent_command_preserved'] = unsent
                elif name == 'refresh-unknown-commit':
                    a = await plan()
                    async def lost_receipt(route):
                        r = await route.fetch(); assert r.status == 200
                        await route.abort()
                    arm('confirm', lost_receipt)
                    await p.locator('#confirm').click(); await expect(p.locator('#checkState')).to_be_visible()
                    saved = (await api('today'))['data']['cases']
                    assert len(saved) == 1 and saved[0]['operation'] == a['preview_id']
                    stable = snapshot()
                    await refresh_list()
                    ui = await state()
                    ok = 'не сохранялся' not in ui['status'] and 'Сегодня» обновлён' in ui['status']
                    assert ui['phase'] == 'uncertain' and await p.locator('#confirm').is_disabled()
                    evidence.update(saved=saved[0], after_list_read=ui)
                    await p.locator('#checkState').click(); await expect(p.locator('#preview')).to_be_hidden(); await settle()
                    assert snapshot() == stable
                    evidence['after_exact_reconciliation'] = await state()
                elif name == 'canceled-today-loss':
                    a = await plan(); done = asyncio.Event()
                    async def lost(route): await route.fetch(); await route.abort(); done.set()
                    arm('today', lost, 1)
                    await p.locator('#cancel').click(); await asyncio.wait_for(done.wait(), 10); await settle()
                    ui = await state()
                    ok = 'Отмена подтверждена' in ui['status'] and 'не обнов' in ui['status'] and ui['phase'] == 'idle'
                    assert (await api('confirm', {'preview_id': a['preview_id']}))['status'] == 409 and snapshot() == before
                    evidence['after_lost_read'] = ui
                evidence.update(status='PASS' if ok else 'FAIL', before=before, after=snapshot(), ui=await state())
                await p.screenshot(path=str(output / f'{width}-{name}.png'), full_page=True)
                assert await p.evaluate('document.documentElement.scrollWidth <= innerWidth')
            except Exception as exc:
                import traceback
                evidence.update(status='ERROR', error_type=type(exc).__name__, frames=[{'function': f.name, 'line': f.lineno} for f in traceback.extract_tb(exc.__traceback__)])
            finally:
                (output / f'{width}-{name}.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n')
                (output / f'{width}-{name}-http.json').write_text(json.dumps(events, indent=2) + '\n')
                for event in release_events: event.set()
                try:
                    await p.unroute_all(behavior='wait')
                    await browser.close()
                finally:
                    server.shutdown(); server.server_close(); thread.join()
    return evidence


async def main(a):
    a.new_root.mkdir(mode=0o700, parents=False, exist_ok=False)
    a.output.mkdir(parents=True, exist_ok=True)
    report = {'format': 'personal0231-browser-1', 'sha': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
              'mode': 'OBSERVATION' if a.observe else 'ACCEPTANCE', 'repository_before': repository_status(),
              'environment': {'sqlite': sqlite3.sqlite_version, 'playwright': version('playwright')},
              'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.iterdir() if p.is_file()},
              'requested_widths': a.widths, 'requested_scenarios': a.scenarios, 'results': []}
    try:
        for width in a.widths:
            directory = a.new_root / str(width); directory.mkdir(mode=0o700)
            for name in a.scenarios:
                print(f'BEGIN {width} {name}', flush=True)
                r = await run_case(width, name, directory / name, a.output, a.chrome, a.observe)
                report['results'].append(r); print(f'END {width} {name} {r["status"]}', flush=True)
        report['status'] = 'PASS' if all(r['status'] == 'PASS' for r in report['results']) else 'FAIL'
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
