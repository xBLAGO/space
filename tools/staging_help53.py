"""Destination-only launcher for a NEW private synthetic Help53 Space.

Canonical Help/Identity/Memory and reviewed staging tools remain byte-identical
with runtime 65eb1eb. No provider credentials or existing state are imported.
"""
import json
import os
from pathlib import Path
from http.server import ThreadingHTTPServer
from tools import staging_web as base

SPACE='RomanMaloev/blago-staging-help53'
HOST='romanmaloev-blago-staging-help53.hf.space'
ORIGIN='https://'+HOST
RUNTIME='65eb1eb9a2dfd9f7f8ff1679d91ab430ea37df79'
ROOT=Path('/tmp/blago-help53-new-synthetic-state')


def settings():
    if os.getenv('SPACE_ID')!=SPACE or os.getenv('BLAGO_HELP53_APPROVED')!='synthetic-only':raise ValueError('Only exact new approved synthetic Space')
    if os.getenv('BLAGO_STAGING_ORIGIN')!=ORIGIN or os.getenv('BLAGO_STAGING_MODE')!='scripted':raise ValueError('Exact new origin and explicitly scripted provider required')
    if any(os.getenv(k)!='synthetic-only' for k in ('BLAGO_STAGING_APPROVED','BLAGO_STAGING_HELP','BLAGO_STAGING_BIOGRAPHY')):raise ValueError('Explicit synthetic staging/Help/biography approval required')
    invitation=os.getenv('BLAGO_STAGING_INVITE','')
    if len(invitation)<20:raise ValueError('New dedicated synthetic invitation required')
    return invitation


class Handler(base.Handler):
    def _cookie(self,value,clear=False):
        if self.server.origin!=ORIGIN:raise ValueError('New Space HTTPS origin required')
        return (f'blago_session={value}; Path=/; HttpOnly; Secure; SameSite=None; '
                f'Partitioned; {"Max-Age=0" if clear else "Max-Age=604800"}')


def main():
    invitation=settings()
    manifest_path=Path('/app/STAGING_BUILD.json')
    manifest=json.loads(manifest_path.read_text())
    if manifest.get('runtime_source_sha')!=RUNTIME or manifest.get('destination_space')!=SPACE:raise ValueError('Pinned runtime and destination manifest required')
    identity=base.build_identity(manifest_path)
    store,instance=base.state(ROOT,ORIGIN,invitation)
    provider=base.Scripted()
    base.web.build_chat_provider=lambda _cfg:provider
    base.web.load_llm_config=lambda:base.LlmConfig('local','staging',None,'',30)
    server=ThreadingHTTPServer(('0.0.0.0',7860),Handler)
    server.origin=ORIGIN;server.blago_web_app=base.web.WebApp(store)
    server.version=identity|{'runtime_source_sha':RUNTIME,'space':SPACE,'stage':'SYNTHETIC ONLY','provider':'scripted','model':None,
        'instance_id':instance,'empty_at_initialization':True,'storage':'SEPARATE EPHEMERAL SYNTHETIC STATE; NOT IMPORTED; LOST ON CONTAINER REPLACEMENT','production':'NO-GO'}
    print(json.dumps({'staging_ready':True,**server.version}),flush=True)
    try:server.serve_forever()
    finally:server.server_close()


if __name__=='__main__':main()
