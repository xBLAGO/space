"""Explicit private synthetic staging; no production launcher or Telegram I/O."""
import hashlib
import hmac
import html
from http.server import ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import threading
from urllib.parse import urlsplit
from unittest.mock import patch

from tools.integration_fixture import create
from xblago.core import agent_context_schema
from xblago.core.config import LlmConfig
from xblago.core.integration import preflight
from xblago.core.llm import ChatProvider, OpenAICompatibleProvider, LlmProviderError
from xblago.integrations import web

BASE='3596fc67da794b8f5e550bd2ef5de08e2c64538e'
SPACE='RomanMaloev/blago-staging'
HOST='romanmaloev-blago-staging.hf.space'
BANNER='PRIVATE STAGING · SYNTHETIC DATA ONLY · NO TELEGRAM'


def build_identity(path):
    path=Path(path);value=json.loads(path.read_text())
    if value.get('format')!='blago-private-staging-build-1' or not {'src/xblago/integrations/web.py','tools/staging_web.py'}<=set(value['files']):raise ValueError('Incomplete build identity')
    if value.get('base_sha')!=BASE or not re.fullmatch('[0-9a-f]{40}',value.get('source_sha','')):
        raise ValueError('Unverified staging source')
    for name,digest in value['files'].items():
        if '..' in Path(name).parts or Path(name).is_absolute():raise ValueError('Invalid source path')
        if name.startswith(('src/','tools/')) or name in ('requirements-integration.lock','pyproject.toml'):
            if hashlib.sha256((path.parent/name).read_bytes()).hexdigest()!=digest:raise ValueError('Runtime source mismatch')
    return {'source_sha':value['source_sha'],'agent_base_sha':BASE,
            'build_manifest_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def settings():
    if os.getenv('BLAGO_STAGING_APPROVED')!='synthetic-only':raise ValueError('Explicit synthetic staging approval required')
    mode=os.getenv('BLAGO_STAGING_MODE','hf');origin=os.getenv('BLAGO_STAGING_ORIGIN','https://'+HOST)
    parsed=urlsplit(origin)
    if parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:raise ValueError('Origin only')
    if mode=='hf':
        if os.getenv('SPACE_ID')!=SPACE or origin!='https://'+HOST:raise ValueError('Only the named staging Space is allowed')
        if not (os.getenv('BLAGO_TEST_HF_TOKEN') and os.getenv('BLAGO_TEST_HF_APPROVED')=='synthetic-only' and os.getenv('BLAGO_TEST_HF_MODEL')=='Qwen/Qwen3-14B'):
            raise ValueError('Dedicated Qwen test credential/model/approval required')
    elif mode=='scripted':
        if os.getenv('SPACE_ID') or parsed.scheme!='http' or parsed.hostname not in ('127.0.0.1','localhost'):raise ValueError('Scripted provider is localhost CI only')
    else:raise ValueError('Unknown staging mode')
    invite=os.getenv('BLAGO_STAGING_INVITE','')
    if len(invite)<20:raise ValueError('Dedicated test invitation required')
    return mode,origin,invite


def state(root,origin,invite):
    from tools import staging_help
    root=Path(root);marker=root/'staging.json'
    fresh=not root.exists()
    if fresh:
        cfg=create(root,help_enabled=staging_help.enabled(),context_fencing=True,lifecycle=True)
        with patch.dict(os.environ,cfg):agent_context_schema.migrate(root/'app/blago.sqlite3')
        cfg[agent_context_schema.FLAG]='true'
        saved={'format':'blago-empty-staging-1','config':dict(cfg),'instance_id':secrets.token_hex(12)}
        # The fixture contains metadata/control records but no participant.
    else:
        if marker.is_symlink() or marker.stat().st_mode&0o077:raise ValueError('Unknown/unsafe staging state; do not reinitialize')
        saved=json.loads(marker.read_text());cfg=saved['config']
        if (cfg.get('XBLAGO_HELP_ENABLED')=='true')!=staging_help.enabled():raise ValueError('Help activation differs from sandbox schema; do not migrate or reinitialize this state')
        if saved['format']!='blago-empty-staging-1':raise ValueError('Unknown staging lineage')
        for key,suffix in [('XBLAGO_DATA_DIR','app'),('XBLAGO_SECURITY_JOURNAL_DIR','journal'),('XBLAGO_JOURNAL_WITNESS_DIR','witness')]:
            if Path(cfg[key]).resolve()!=root.resolve()/suffix:raise ValueError('Unrelated control store')
    cfg.update(XBLAGO_WEB_INVITE_CODE=invite,XBLAGO_COOKIE_SECURE=str(origin.startswith('https:')).lower(),
               XBLAGO_PUBLIC_ORIGIN=origin,XBLAGO_WEBAUTHN_ORIGIN=origin,XBLAGO_WEBAUTHN_RP_ID=urlsplit(origin).hostname)
    os.environ.update(cfg)
    store=preflight(root/'app/blago.sqlite3')
    if fresh:
        with store._connect() as db:
            if any(db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('users','profiles','memory_facts','semantic_memory','dialogue_turns')):
                raise ValueError('New staging must contain no participant data')
        marker.write_text(json.dumps(saved));marker.chmod(0o600)
    return store,saved['instance_id']


class Scripted(ChatProvider):
    def generate(self,context):
        if context.purpose=='memory_extraction':return '{"facts": [], "candidates": []}'
        return 'SCRIPTED CI RESPONSE — это не ответ живой модели.'


class TestHF(OpenAICompatibleProvider):
    def __init__(self):
        super().__init__(LlmConfig('hf','Qwen/Qwen3-14B',os.environ['BLAGO_TEST_HF_TOKEN'],'https://router.huggingface.co/v1',30,768,'off'))
        self.lock=threading.Lock();self.requests=0
    def _request(self,*args,**kwargs):
        with self.lock:
            if self.requests>=100:raise LlmProviderError('Staging test request budget exhausted')
            self.requests+=1
        try:return super()._request(*args,**kwargs)
        except LlmProviderError as exc:
            print(json.dumps({'staging_provider_failure':{'status':exc.status,'category':exc.category}}),flush=True)
            raise


class Handler(web.BlagoWebHandler):
    def _api_impl(self,method,path):
        from tools import staging_biography as bio
        from tools import staging_help
        if staging_help.enabled() and method=='POST' and path=='/api/v1/help/begin-edit':
            self._check_origin()
            app=self.server.blago_web_app;token=self._token();uid,csrf=app.session(token)
            if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),csrf):raise web.ApiError(403,'Invalid CSRF token')
            data=self._body()
            if set(data)!={'rid','version','key'}:raise web.ApiError(400,'Неверные поля перехода')
            from tools.staging_help_edit import begin_edit
            return self._json(begin_edit(app,token,**data))
        if (bio.enabled() or staging_help.enabled()) and method=='POST' and path in ('/api/v1/chat/messages','/api/v1/biography/confirm'):
            if path=='/api/v1/biography/confirm' and not bio.enabled():raise web.ApiError(404,'Biography unavailable')
            self._check_origin()
            app=self.server.blago_web_app;token=self._token();uid,csrf=app.session(token)
            if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),csrf):raise web.ApiError(403,'Invalid CSRF token')
            data=self._body()
            if path.endswith('/confirm'):
                try:payload=bio.confirm(app,uid,data,token)
                except (web.ApiError,):raise
                except Exception as exc:
                    from xblago.core.context_fencing import ContextConflict
                    from xblago.core.security_journal import JournalUnavailable
                    if isinstance(exc,(ContextConflict,JournalUnavailable)):raise
                    return self._json({'error':'Не удалось подтвердить запись биографии. Проверь «Память» перед повтором.'},503)
                return self._json(payload)
            text=data.get('text')
            if not isinstance(text,str) or not 1<=len(text.strip())<=4000:raise web.ApiError(400,'Message must contain 1-4000 characters')
            text=text.strip()
            payload=staging_help.propose(app,uid,text,token) if staging_help.enabled() else None
            if payload is None and bio.enabled():payload=bio.preview(app,uid,text,token) or bio.source_reply(app,uid,text,token)
            if payload is None:payload={'reply':app.chat(uid,text,token=token)}
            return self._json(payload)
        return super()._api_impl(method,path)
    def _cookie(self,value,clear=False):
        # Only the named HTTPS HF staging launcher opts into iframe CHIPS.
        # No Domain attribute: host-only; deletion uses the same partition/path.
        if self.server.origin=='https://'+HOST and self.server.version.get('provider')=='hf':
            return (f'blago_session={value}; Path=/; HttpOnly; Secure; SameSite=None; '
                    f'Partitioned; {"Max-Age=0" if clear else "Max-Age=604800"}')
        return super()._cookie(value,clear)
    def log_message(self,*args):pass  # No participant text, cookies or tokens.
    def _check_origin(self):
        if self.headers.get('Origin')!=self.server.origin:raise web.ApiError(403,'Staging origin required')
        if self.headers.get('Sec-Fetch-Site','same-origin') not in ('same-origin','none'):raise web.ApiError(403,'Cross-site request blocked')
    def _api(self,method,path):
        from tools import staging_help
        allowed=(path in ('/api/v1/me','/api/v1/memory','/api/v1/chat/messages') or
                 path.startswith('/api/v1/memory/') or path.startswith('/api/v1/privacy/') or
                 path.startswith('/api/v1/auth/') and not any(s in path for s in ('telegram','link-code')) or
                 path=='/api/v1/biography/confirm' or staging_help.enabled() and path.startswith('/api/v1/help/'))
        if not allowed:return self._json({'error':'Outside staging chat scope'},404)
        return super()._api(method,path)
    def render_page(self,page):
        return page

    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ('/healthz','/staging/version'):
            return self._json(self.server.version)
        if path in ('/','/app','/app/'):
            page=(Path(web.__file__).parent/'static/index.html').read_text()
            page=page.replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>','')
            version=html.escape(self.server.version['source_sha'])
            label=BANNER+(' · SCRIPTED, NOT LIVE' if self.server.version['provider']=='scripted' else ' · Qwen/Qwen3-14B')
            banner=f'<div id="staging-version" role="note" style="position:fixed;top:0;left:0;right:0;z-index:99999;background:#fff0bd;color:#222;padding:5px;font:12px monospace;overflow-wrap:anywhere">{label}<br>source {version} · ephemeral instance {self.server.version["instance_id"]}</div>'
            page=page.replace('</head>','<style>#auth,#shell{padding-top:48px}[data-tab="needs"],[data-tab="resources"],[data-tab="analytics"],#get-link-code,#link-code{display:none!important}</style></head>').replace('<body>','<body>'+banner)
            from tools import staging_biography as bio
            from tools import staging_help
            if staging_help.enabled():page=staging_help.page(page)
            if bio.enabled():page=page.replace('</body>',bio.UI+'</body>')
            page=self.render_page(page)
            body=page.encode();self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        if path=='/app/sw.js':
            body=b'self.addEventListener("install",()=>self.skipWaiting());self.addEventListener("activate",e=>e.waitUntil(self.registration.unregister()));'
            self.send_response(200);self.send_header('Content-Type','text/javascript');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        if path.startswith(('/api/v1/','/app/')):return super().do_GET()
        return self._json({'error':'Not found'},404)
    def do_POST(self):
        if urlsplit(self.path).path.startswith('/api/v1/'):return super().do_POST()
        return self._json({'error':'Telegram delivery disabled'},404)


def main():
    mode,origin,invite=settings()
    identity=build_identity(os.getenv('BLAGO_STAGING_BUILD','/app/STAGING_BUILD.json'))
    from tools import staging_help
    store,instance=state(staging_help.state_root(),origin,invite)
    # Process-local binding in this explicit entrypoint only, as in PR41 live
    # acceptance. The canonical generation/auth/CAS path remains WebApp.chat.
    provider=TestHF() if mode=='hf' else Scripted()
    web.build_chat_provider=lambda _cfg:provider
    web.load_llm_config=lambda:provider.config if mode=='hf' else LlmConfig('local','staging',None,'',30)
    server=ThreadingHTTPServer(('0.0.0.0',7860),Handler)
    server.origin=origin;server.blago_web_app=web.WebApp(store)
    server.version=identity|{'stage':'SYNTHETIC ONLY','provider':mode,'model':'Qwen/Qwen3-14B' if mode=='hf' else None,
        'instance_id':instance,'empty_at_initialization':True,'storage':'EPHEMERAL; NEW EMPTY DATABASE ON CONTAINER REPLACEMENT','production':'NO-GO'}
    print(json.dumps({'staging_ready':True,**server.version}),flush=True)
    try:server.serve_forever()
    finally:server.server_close()


if __name__=='__main__':main()
