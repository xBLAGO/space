"""Isolated Chrome HTTPS iframe/CHIPS test, local routed transport, no HF/LLM.

Uses the real staging handler, canonical WebApp and temporary SQLite. HTTPS URLs
are fulfilled from loopback only; this is NOT an actual HF/current-profile test.
No request bodies, cookie values, credentials or response payloads are exported.
"""
import argparse
import json
import os
from pathlib import Path
import tempfile
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from tools.staging_web import Handler,HOST,Scripted,state,web

ORIGIN='https://'+HOST
TOP='https://huggingface.co'


def run(chrome,output):
    from playwright.sync_api import sync_playwright,expect
    records=[]
    with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ),sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=chrome,headless=True,args=['--test-third-party-cookie-phaseout'])
        for fixed in (False,True):
            store,instance=state(Path(tmp)/str(fixed),ORIGIN,'synthetic-cookie-lab-invite-123456789')
            class LabHandler(Handler):
                def _cookie(self,value,clear=False):
                    if fixed:return super()._cookie(value,clear)
                    return web.BlagoWebHandler._cookie(self,value,clear)
            server=ThreadingHTTPServer(('127.0.0.1',0),LabHandler)
            server.origin=ORIGIN;server.blago_web_app=web.WebApp(store)
            server.version={'provider':'hf','source_sha':'local-cookie-lab','instance_id':instance}
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            context=browser.new_context(service_workers='block')
            def route(r):
                u=urlsplit(r.request.url)
                if u.netloc=='huggingface.co':
                    return r.fulfill(status=200,content_type='text/html',body='<iframe src="'+ORIGIN+'/app" style="width:100%;height:900px"></iframe>')
                if u.netloc!=HOST:return r.abort()
                headers={k:v for k,v in r.request.all_headers().items() if k.lower() not in ('host','content-length','accept-encoding','connection')}
                req=Request('http://127.0.0.1:'+str(server.server_port)+u.path+('?' +u.query if u.query else ''),data=r.request.post_data_buffer,headers=headers,method=r.request.method)
                try:response=urlopen(req,timeout=30)
                except HTTPError as exc:response=exc
                with response:
                    body=response.read();status=response.status;h=dict(response.headers)
                if u.path in ('/api/v1/auth/register','/api/v1/auth/login','/api/v1/auth/logout','/api/v1/me'):
                    records.append({'mode':'partitioned' if fixed else 'legacy-lax','method':r.request.method,'path':u.path,'status':status,'content_type':response.headers.get('Content-Type'),'redirect':300<=status<400})
                r.fulfill(status=status,headers=h,body=body)
            context.route('**/*',route)
            try:
                with patch.object(web,'build_chat_provider',return_value=Scripted()):
                    page=context.new_page();page.goto(TOP+'/spaces/synthetic/cookie-lab')
                    frame=page.frame_locator('iframe');frame.locator('#auth-toggle').click()
                    frame.locator('#username').fill('synthetic_cookie_user')
                    frame.locator('#password').fill('synthetic-cookie-password')
                    frame.locator('#invite').fill('synthetic-cookie-lab-invite-123456789')
                    with page.expect_response(lambda r:r.url.endswith('/api/v1/auth/register')) as registered:
                        frame.locator('#auth-submit').click()
                    assert registered.value.status==200
                    app=page.frames[1]
                    result=app.evaluate("async()=>{const r=await fetch('/api/v1/me');return {status:r.status,type:r.headers.get('Content-Type')}}")
                    assert result['status']==(200 if fixed else 401),result
                    if fixed:
                        expect(frame.locator('#shell')).to_be_visible()
                        assert 'blago_session' not in app.evaluate('document.cookie')
                        page.reload();expect(frame.locator('#shell')).to_be_visible()
                        app=page.frames[1]
                        assert app.evaluate("async()=>(await fetch('/api/v1/me')).status")==200
                        # Cross-origin mutation and missing CSRF remain rejected.
                        assert app.evaluate("async()=>(await fetch('/api/v1/auth/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})).status")==403
                        # Use the normal logout control; no direct session manipulation.
                        frame.locator('#tools-toggle').click()
                        frame.locator('.nav-btn[data-tab=profile]').click()
                        frame.locator('#logout').click()
                        expect(frame.locator('#auth')).to_be_visible()
                        assert app.evaluate("async()=>(await fetch('/api/v1/me')).status")==401
                        assert not any(c['name']=='blago_session' for c in context.cookies())
                        # Re-login existing synthetic account using normal UI.
                        frame.locator('#username').fill('synthetic_cookie_user');frame.locator('#password').fill('synthetic-cookie-password')
                        frame.locator('#auth-toggle').click()
                        frame.locator('#auth-submit').click();expect(frame.locator('#shell')).to_be_visible()
                        assert app.evaluate("async()=>(await fetch('/api/v1/me')).status")==200
                        page.screenshot(path=str(output/'iframe-cookie.png'))
            finally:
                context.close();server.shutdown();server.server_close();worker.join()
        version=browser.version;browser.close()
    result={'format':'blago-staging-cookie-lab-1','result':'PASS','transport':'HTTPS browser origins routed exclusively to temporary loopback HTTP; NOT actual HF','browser':version,'legacy_register_200_me_401':'PASS','partitioned_register_reload_logout_login':'PASS','current_user_chrome':'NOT EXECUTED','live_qwen':'NOT EXECUTED','requests':records}
    (output/'cookie-result.json').write_text(json.dumps(result,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chrome',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir();run(a.chrome,a.output)


if __name__=='__main__':main()
