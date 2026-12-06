"""Browser smoke of Docker scripted mode; no live/model-quality claim."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--origin',required=True);p.add_argument('--source',required=True);p.add_argument('--invite',required=True);p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();assert urlsplit(a.origin).hostname in ('127.0.0.1','localhost')
    from playwright.sync_api import sync_playwright,expect
    a.output.mkdir()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        context=browser.new_context()
        context.route('**/*',lambda r:r.continue_() if urlsplit(r.request.url).hostname in ('127.0.0.1','localhost') else r.abort())
        page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(a.origin+'/app');expect(page.locator('#staging-version')).to_contain_text(a.source)
        page.locator('#auth-toggle').click();page.locator('#username').fill('synthetic_browser_staging')
        page.locator('#password').fill('synthetic-browser-password');page.locator('#invite').fill(a.invite);page.locator('#auth-submit').click()
        expect(page.locator('#shell')).to_be_visible()
        page.locator('#chat-input').fill('Почему образуется радуга?')
        with page.expect_response(lambda r:r.url.endswith('/api/v1/chat/messages') and r.request.method=='POST') as response:
            page.locator('#send-btn').click()
        assert response.value.status==200
        expect(page.locator('#chat-stream')).to_contain_text('SCRIPTED CI RESPONSE')
        expect(page.locator('#staging-version')).to_be_visible()
        expect(page.locator('#staging-version')).to_be_in_viewport(ratio=1)
        page.screenshot(path=str(a.output/'scripted-browser.png'),full_page=True)
        assert not errors,errors
        (a.output/'result.json').write_text(json.dumps({'browser_smoke':'PASS','provider':'SCRIPTED NOT LIVE','source_sha':a.source,'live_qwen':'NOT EXECUTED'},indent=2))
        browser.close()


if __name__=='__main__':main()
