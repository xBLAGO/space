"""Explicit isolated synthetic Help candidate. Never a production/HF launcher."""
import argparse
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit
from tools import staging_web as staging
from tools import staging_biography as bio
from tools import staging_help as bridge
from xblago.core.config import LlmConfig
from xblago.core.context_fencing import Generation
from xblago.core.messages import ConversationTurn,UserMessage
from xblago.agents.personal_assistant import _safe_history_text
from xblago.integrations.web import ApiError

FLAG='BLAGO_CLOSED_HELP_PILOT'
BANNER='LOCAL SANDBOX · SYNTHETIC DATA ONLY · NO EXTERNAL DELIVERY'


def require_enabled():
    if os.getenv(FLAG)!='synthetic-only':raise ValueError('Closed pilot is OFF; explicit synthetic-only activation required')
    if os.getenv('SPACE_ID'):raise ValueError('This launcher cannot change or run in an HF Space')


def identity():
    root=Path(__file__).resolve().parents[1]
    manifest=root/'PILOT_BUILD.json'
    if manifest.exists():
        value=json.loads(manifest.read_text())
        if value.get('format')!='blago-closed-help-build-1' or value.get('base_sha')!='293fec22b75d804a31b035b59559afee931bb797':raise ValueError('Unverified pilot manifest')
        for name,digest in value['files'].items():
            if Path(name).is_absolute() or '..' in Path(name).parts or hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('Pilot source mismatch')
        return {'source_sha':value['source_sha'],'runtime_files_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'worktree_dirty':False}
    sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()
    files={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ('src','tools') for p in sorted((root/folder).rglob('*')) if p.is_file() and p.suffix in ('.py','.html','.js','.css','.json')}
    return {'source_sha':sha,'runtime_files_sha256':hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest(),
            'worktree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True).strip())}


def invitation(app,token):
    require_enabled()
    # Reuse the existing shared-code registration model. This grants no Help
    # audience rights and is deliberately NOT presented as a one-use invitation.
    app.session(token)
    code=os.getenv('XBLAGO_WEB_INVITE_CODE','')
    if len(code)<20:raise ApiError(503,'Тестовое приглашение недоступно')
    return {'entry_path':'/app','invite':code,'scope':'shared synthetic registration only','delivery':'manual; no external delivery'}


class PilotApp(staging.web.WebApp):
    def chat(self,uid,text,token=None):
        require_enabled()
        g=Generation(self.store,uid,authorize=bio.authorize(self,uid,token))
        try:
            reply=g.agent(self.provider).respond(UserMessage(text)).text
            additions=[op for op in g.memory.operations if op[0] in ('set','save_semantic','replace_semantic')]
            if additions:
                # Unsupported extraction never silently becomes confirmed memory.
                # The UI consent route is the only additive write in this launcher.
                g.memory.operations=[op for op in g.memory.operations if op not in additions]
                reply='Из этого сообщения ничего не записано в долговременную память: запись ещё не подтверждена. Сформулируй отдельный факт о себе, чтобы выбрать его для сохранения.'
                g.record((ConversationTurn('user',_safe_history_text(text)),ConversationTurn('assistant',reply)))
            g.commit();return reply
        except BaseException:g.reject();raise


UI=r'''<section id="pilot-invitation" class="panel" aria-label="Пригласить тестового участника">
<h3>Пригласить тестового участника</h3><p>Передай ссылку и общий код регистрации вручную. Это только вымышленный стенд. Приглашение не открывает твою память или просьбы. Получатель создаёт собственный аккаунт и отдельно передаёт тебе свой код аудитории из раздела помощи.</p>
<button type="button" id="pilot-invite-open">Показать тестовое приглашение</button>
<div id="pilot-invite-result" hidden><p>Общий код стенда, не одноразовая ссылка:</p><output id="pilot-invite-code" style="overflow-wrap:anywhere"></output><p><a id="pilot-entry-url" href="/app">Открыть стенд</a></p><button id="pilot-invite-hide" type="button">Скрыть код</button></div><p id="pilot-invite-status" role="status"></p></section>
<script>
const pilotInviteClear=()=>{$('pilot-invite-code').textContent='';$('pilot-invite-result').hidden=true;$('pilot-invite-status').textContent=''};
$('pilot-invite-open').onclick=async()=>{if($('pilot-invite-open').disabled)return;$('pilot-invite-open').disabled=true;try{const d=await api('pilot/invitation','POST',{});$('pilot-invite-code').textContent=d.invite;$('pilot-entry-url').href=d.entry_path;$('pilot-invite-result').hidden=false;$('pilot-invite-status').textContent='Приглашение показано только тебе. Передача получателю — твоё отдельное действие.'}catch(e){pilotInviteClear();$('pilot-invite-status').textContent=e.message}finally{$('pilot-invite-open').disabled=false}};
$('pilot-invite-hide').onclick=pilotInviteClear;
const pilotOriginalShowAuth=showAuth;showAuth=function(){pilotInviteClear();return pilotOriginalShowAuth()};
</script>'''


class Handler(staging.Handler):
    def _api(self,method,path):
        require_enabled()
        if path=='/api/v1/pilot/invitation':
            try:
                self._check_origin()
                if method!='POST':raise ApiError(405,'POST required')
                token=self._token();app=self.server.blago_web_app;uid,csrf=app.session(token)
                if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),csrf):raise ApiError(403,'Invalid CSRF token')
                if self._body()!={}:raise ApiError(400,'No participant or role fields accepted')
                return self._json(invitation(app,token))
            except ApiError as exc:return self._json({'error':str(exc)},exc.status)
        return super()._api(method,path)

    def _api_impl(self,method,path):
        if method=='POST' and path=='/api/v1/chat/messages':
            self._check_origin();app=self.server.blago_web_app;token=self._token();uid,csrf=app.session(token)
            if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),csrf):raise ApiError(403,'Invalid CSRF token')
            data=self._body()
            if set(data)!={'text'} or not isinstance(data['text'],str) or not 1<=len(data['text'].strip())<=4000:raise ApiError(400,'Message must contain 1-4000 characters')
            text=data['text'].strip()
            payload=bridge.propose(app,uid,text,token)
            if payload is None:payload=bio.preview(app,uid,text,token,minimum_fields=1) or bio.source_reply(app,uid,text,token)
            if payload is None:payload={'reply':app.chat(uid,text,token)}
            return self._json(payload)
        return super()._api_impl(method,path)

    def do_GET(self):
        if urlsplit(self.path).path=='/pilot/acceptance':
            import html
            page=Path(__file__).with_name('closed_pilot_acceptance.html').read_text()
            page=page.replace('@@SOURCE@@',html.escape(self.server.version['source_sha'])).replace('@@PROVIDER@@','Qwen/Qwen3-14B — live test' if self.server.version['provider']=='hf' else 'SCRIPTED — не живая модель')
            body=page.encode();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        return super().do_GET()

    def render_page(self,page):
        markup,script=UI.split('<script>',1)
        page=page.replace(staging.BANNER,BANNER).replace('ephemeral instance','local instance')
        page=page.replace('</main>',markup+'</main>',1)
        page=page.replace('<form id=\"auth-form\">','<p><a href=\"/pilot/acceptance\">Маршрут проверки с двух телефонов</a></p><form id=\"auth-form\">',1)
        page=page.replace('</head>','<style>#auth,#shell{padding-top:96px}#pilot-invitation{margin:16px;max-width:900px}#pilot-invitation button{min-height:44px;padding:12px;border-radius:12px}#help-code,#help-preview{overflow-wrap:anywhere;white-space:pre-wrap}</style></head>')
        anchor='restore();\nif(\'serviceWorker\' in navigator'
        if page.count(anchor)!=1:raise ValueError('Canonical app closure changed')
        return page.replace(anchor,script.removesuffix('</script>')+'\n'+anchor,1)


def make_server(root,origin,invite,provider,bind='127.0.0.1',port=0):
    require_enabled()
    os.environ.update(BLAGO_STAGING_HELP='synthetic-only',BLAGO_STAGING_BIOGRAPHY='synthetic-only')
    store,instance=staging.state(root,origin,invite)
    server=ThreadingHTTPServer((bind,port),Handler);server.origin=origin
    app=PilotApp(store);app.provider=provider;server.blago_web_app=app
    server.version=identity()|{'instance_id':instance,'provider':'hf' if isinstance(provider,staging.TestHF) else 'scripted',
        'stage':'SYNTHETIC ONLY','storage':'LOCAL DIRECTORY; retain entire app/journal/witness; no automatic recovery',
        'real_participants':'NO-GO','deployment':'NOT DEPLOYED'}
    return server


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--port',type=int,default=8766);p.add_argument('--bind',default='127.0.0.1');p.add_argument('--origin');p.add_argument('--allow-lan',action='store_true');p.add_argument('--provider',choices=('scripted','hf'),default='scripted');a=p.parse_args()
    require_enabled()
    from xblago.core.sqlite_safety import require_safe_sqlite
    require_safe_sqlite()
    origin=a.origin or 'http://127.0.0.1:'+str(a.port);u=urlsplit(origin)
    ip=ipaddress.ip_address(u.hostname)
    if u.scheme!='http' or u.path or u.query or u.fragment or u.username or u.password or u.port!=a.port or not (ip.is_loopback or a.allow_lan and ip.is_private):raise ValueError('Exact loopback/private LAN synthetic origin required')
    if a.bind!='127.0.0.1' and not (a.allow_lan and a.bind=='0.0.0.0' and ip.is_private):raise ValueError('Explicit private LAN approval required')
    root=a.root.resolve();secret=root.parent/(root.name+'-operator.json')
    if not root.exists():
        if secret.exists():raise ValueError('Operator file already exists; choose a NEW root')
        secret.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump({'invite':secrets.token_urlsafe(32)},f)
    if secret.is_symlink() or secret.stat().st_mode&0o077:raise ValueError('Unsafe operator file')
    invite=json.loads(secret.read_text())['invite']
    if a.provider=='hf':
        if os.getenv('BLAGO_TEST_HF_APPROVED')!='synthetic-only' or os.getenv('BLAGO_TEST_HF_MODEL')!='Qwen/Qwen3-14B' or not os.getenv('BLAGO_TEST_HF_TOKEN'):raise ValueError('Dedicated synthetic test token, approval and Qwen/Qwen3-14B required')
        provider=staging.TestHF()
    else:provider=SyntheticProvider()
    server=make_server(root,origin,invite,provider,a.bind,a.port)
    print(json.dumps({'entry_url':origin+'/app','operator_file':str(secret),**server.version}),flush=True)
    try:server.serve_forever()
    finally:server.server_close()


class SyntheticProvider(staging.Scripted):
    def generate(self,context):
        if context.purpose=='memory_extraction':return '{"facts": [], "candidates": []}'
        if 'велосипед' in context.user_text.lower():return 'SCRIPTED, NOT LIVE. Поставь велосипед устойчиво и проверь состояние цепи. Не касайся движущихся деталей; при повреждении обратись к мастеру.'
        return 'SCRIPTED, NOT LIVE. '+('В памяти указан город: '+str(context.memory['city']) if context.memory.get('city') else 'В доступной памяти нет сведений о твоём городе.')


if __name__=='__main__':main()
