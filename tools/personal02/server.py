"""Local synthetic application. No import-time initialization or network calls."""
import argparse
import hmac
import ipaddress
import json
import os
import secrets
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from tools.integration_fixture import create
from tools.personal02.runtime import PersonalRuntime, Rejected
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp, ApiError


def handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass  # Never log messages, cookies or credentials.
        def send(self,status,value,cookie=None,html=False,content_type=None):
            body=value.encode() if html else json.dumps(value,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type',content_type or ('text/html; charset=utf-8' if html else 'application/json; charset=utf-8'))
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            if cookie:self.send_header('Set-Cookie',cookie)
            self.end_headers();self.wfile.write(body)
        def token(self):
            c=SimpleCookie();c.load(self.headers.get('Cookie',''))
            return c['blago_session'].value if 'blago_session' in c else None
        def do_GET(self):
            try:
                if self.path=='/':return self.send(200,Path(__file__).with_name('index.html').read_text(),html=True)
                if self.path=='/ui.js':return self.send(200,Path(__file__).with_name('ui.js').read_text(),html=True,content_type='text/javascript; charset=utf-8')
                if self.path=='/agent025.js' and getattr(app,'agent025',False):
                    return self.send(200,Path(__file__).with_name('agent025.js').read_text(),html=True,content_type='text/javascript; charset=utf-8')
                if self.path=='/api/today':return self.send(200,app.today(self.token()))
                if self.path=='/api/me':
                    _,csrf=app.web.session(self.token());return self.send(200,{'csrf':csrf,**({'agent025':True} if getattr(app,'agent025',False) else {})})
                if self.path=='/api/example':
                    app.web.session(self.token());return self.send(200,app.teaching_example())
                self.send(404,{'error':'Not found'})
            except ApiError as e:self.send(e.status,{'error':str(e)})
            except Rejected as e:self.send(503,{'error':str(e)})
        def do_POST(self):
            try:
                host=self.headers.get('Host','')
                if host not in self.server.allowed_hosts or self.headers.get('Origin')!='http://'+host:
                    raise ApiError(403,'Origin rejected')
                if self.headers.get_content_type()!='application/json':raise ApiError(415,'JSON required')
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=16000:raise ApiError(413,'Request too large')
                data=json.loads(self.rfile.read(n))
                if not isinstance(data,dict):raise ApiError(400,'Object required')
                if self.path=='/api/login':
                    token,csrf=app.web.login(data.get('username',''),data.get('password',''))
                    return self.send(200,{'csrf':csrf,**({'agent025':True} if getattr(app,'agent025',False) else {})},'blago_session='+token+'; HttpOnly; SameSite=Strict; Path=/')
                token=self.token();_,csrf=app.web.session(token)
                if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),csrf):raise ApiError(403,'CSRF rejected')
                if self.path.startswith('/api/agent/'):
                    if not getattr(app,'agent025',False):raise ApiError(404,'Not found')
                    methods={'talk':app.agent_talk,'command':app.agent_command,'state':app.agent_state,
                             'candidates':app.agent_candidates,'preview':app.agent_preview,'mutation':app.agent_mutation,
                             'plan':app.agent_plan,'new-dialogue':app.agent_new_dialogue,'edit':app.agent_edit}
                    method=methods.get(self.path[len('/api/agent/'):])
                    if method is None:raise ApiError(404,'Not found')
                    result=method(token,**data)
                elif self.path=='/api/calendar-date':result=app.calendar_date(token,**data)
                elif self.path=='/api/command':result=app.command(token,**data)
                elif self.path=='/api/prepare':result=app.prepare(token,**data)
                elif self.path=='/api/begin-edit':result=app.begin_edit(token,**data)
                elif self.path=='/api/preview-edit':result=app.preview_edit(token,**data)
                elif self.path=='/api/cancel':result=app.cancel(token,**data)
                elif self.path=='/api/preview-status':result=app.preview_status(token,**data)
                elif self.path=='/api/recover-preview':result=app.recover_preview(token,**data)
                elif self.path=='/api/editor-advance':result=app.advance_editor(token,**data)
                elif self.path=='/api/confirm':result=app.confirm(token,**data)
                elif self.path=='/api/withdraw':result=app.withdraw(token,**data)
                elif self.path=='/api/logout':
                    app.prepare(token,'Отменить временный разговор','discard');app.web.logout(token);return self.send(200,{},'blago_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/')
                else:raise ApiError(404,'Not found')
                self.send(200,result)
            except Rejected as e:self.send(409,{'error':str(e)})
            except ApiError as e:self.send(e.status,{'error':str(e)})
            except (ValueError,TypeError,KeyError):self.send(400,{'error':'Некорректный запрос'})
            except Exception:self.send(503,{'error':'Запись не подтверждена. Обновите Сегодня перед повтором.'})
    return Handler


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--synthetic',action='store_true',required=True)
    p.add_argument('--agent025',action='store_true',help='Opt-in local test ChatProvider and selective private memory')
    p.add_argument('--calendar-at',help='Synthetic product clock only: timezone-aware ISO timestamp; security clocks are unchanged')
    p.add_argument('--init',action='store_true');p.add_argument('--bind',default='127.0.0.1');p.add_argument('--port',type=int,default=8767)
    args=p.parse_args()
    addr=ipaddress.ip_address(args.bind)
    if not (addr.is_loopback or addr.is_private) or addr.is_unspecified: p.error('Explicit private LAN or loopback address required')
    if args.agent025 and not addr.is_loopback:p.error('Personal Agent 02.5 is loopback-only')
    if args.init:config=create(args.root,context_fencing=True,lifecycle=True)
    else:config=json.loads((args.root/'public-config.json').read_text())
    if config.get('XBLAGO_INTEGRATION_MODE')!='synthetic' or config.get('XBLAGO_LLM_PROVIDER')!='local':p.error('Synthetic local configuration required')
    os.environ.update(config|{'BLAGO_PERSONAL02':'synthetic-only'})
    web=WebApp(SQLiteBlagoStore(Path(config['XBLAGO_DATA_DIR'])/'blago.sqlite3'))
    if args.init:
        accounts={}
        os.environ['XBLAGO_WEB_INVITE_CODE']=secrets.token_urlsafe(32)
        for name in ('fictional_a','fictional_b'):
            password=secrets.token_urlsafe(18);web.register(name,password,os.environ['XBLAGO_WEB_INVITE_CODE'])
            accounts[name]=password
        path=args.root/'operator-private.json'
        path.write_text(json.dumps(accounts,indent=2));path.chmod(0o600)
        print('Synthetic login credentials: '+str(path),flush=True)
    from datetime import datetime
    calendar_clock=None
    if args.calendar_at:
        at=datetime.fromisoformat(args.calendar_at)
        if at.tzinfo is None:p.error('--calendar-at requires an offset')
        calendar_clock=lambda:at
    runtime=PersonalRuntime(web,calendar_clock=calendar_clock)
    if args.agent025:
        os.environ['BLAGO_PERSONAL_AGENT025']='synthetic-only'
        from tools.personal02.agent025_runtime import PersonalAgentRuntime
        runtime=PersonalAgentRuntime(web,calendar_clock=calendar_clock)
    server=ThreadingHTTPServer((args.bind,args.port),handler(runtime))
    server.allowed_hosts={f'{args.bind}:{args.port}'}
    print(f'http://{args.bind}:{args.port}/ · SYNTHETIC ONLY',flush=True)
    server.serve_forever()

if __name__=='__main__':main()
