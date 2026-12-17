"""Opt-in candidate boundaries; canonical Help/identity/memory remain unchanged."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from tools import closed_pilot as pilot,staging_biography as bio,staging_help as bridge
from tests import test_agent_context as fixtures
from xblago.core.context_fencing import Generation,ContextConflict
from xblago.integrations.web import ApiError

class PilotBoundaryTests(unittest.TestCase):
    def test_flag_off_and_HF_refused(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):pilot.require_enabled()
        with patch.dict(os.environ,{pilot.FLAG:'synthetic-only','SPACE_ID':'RomanMaloev/blago-staging-help53'}):
            with self.assertRaises(ValueError):pilot.require_enabled()
    def test_bicycle_intent_and_no_implicit_publication(self):
        for text in ('Как самому починить велосипед?','Не ищу человека, который поможет починить велосипед','Он ищет человека, который поможет починить велосипед','Ищу человека, который поможет починить велосипед?'):
            self.assertIsNone(bridge.suggestion(text))
        self.assertEqual(bridge.suggestion('Ищу человека, который поможет починить велосипед')['text'],'Ищу человека, который поможет починить велосипед.')
    def test_page_reuses_canonical_consent_and_no_URL_token(self):
        html="<main>canonical Help</main><script>const state={};restore();\nif('serviceWorker' in navigator){};</script></body>"
        handler=object.__new__(pilot.Handler)
        rendered=handler.render_page(html)
        self.assertIn('canonical Help',rendered)
        self.assertGreater(rendered.index('const pilotInviteClear'),rendered.index('const state='))
        self.assertNotIn('?invite=',rendered)
        self.assertNotIn('localStorage',rendered)

class PilotMemoryTests(unittest.TestCase):
    setUp=fixtures.AgentContextTests.setUp
    def enabled(self):return patch.dict(os.environ,{pilot.FLAG:'synthetic-only','SPACE_ID':''})
    def test_single_fact_waits_for_explicit_consent(self):
        draft=bio.preview(self.app,self.uid,'Я живу в Туле',self.token,minimum_fields=1)
        self.assertEqual(self.app.store.all_memory(self.uid),{})
        self.assertEqual(draft['biography_draft']['fields'][0]['quote'],'Я живу в Туле')
    def test_do_not_remember_never_creates_consent_draft(self):
        self.assertIsNone(bio.preview(self.app,self.uid,'Не запоминай, я живу в Омске',self.token,minimum_fields=1))
        self.assertEqual(self.app.store.all_memory(self.uid),{})
    def test_unconfirmed_auto_extraction_is_not_persisted(self):
        app=pilot.PilotApp(self.app.store);app.provider=pilot.SyntheticProvider()
        with self.enabled():reply=app.chat(self.uid,'Я живу в Туле',self.token)
        self.assertEqual(self.app.store.all_memory(self.uid),{})
        self.assertIn('не подтверждена',reply)
    def test_rejected_auto_memory_history_keeps_existing_secret_redaction(self):
        from xblago.core.messages import AgentResponse
        app=pilot.PilotApp(self.app.store);app.provider=pilot.SyntheticProvider()
        class ForcedExtractor:
            def __init__(agent,g):agent.g=g
            def respond(agent,message):
                agent.g.memory.set('city','Туле')
                return AgentResponse('Неподтверждённое сохранение')
        with self.enabled(),patch.object(pilot.Generation,'agent',lambda g,provider:ForcedExtractor(g)):
            app.chat(self.uid,'Мой пароль: synthetic-secret-control-123',self.token)
        self.assertNotIn('synthetic-secret-control-123',str(app.history(self.uid)))
        self.assertEqual(app.store.all_memory(self.uid),{})

    def test_invitation_requires_session_and_reuses_current_model(self):
        with self.enabled():
            with self.assertRaises(ApiError):pilot.invitation(self.app,'invalid-token')
            invitation=pilot.invitation(self.app,self.token)
            self.assertEqual(invitation['invite'],'synthetic-context-only')
            self.assertEqual(invitation['entry_path'],'/app')
            self.assertNotIn(self.uid,str(invitation))
    def test_Help_freshness_is_preserved_and_real_login_restores_access(self):
        import time
        from xblago.domain.help_service import HelpService
        service=HelpService(self.app)
        service.code(self.token)
        with patch('xblago.integrations.identity.time.time',return_value=time.time()+301):
            with self.assertRaises(ApiError) as denial:service.code(self.token)
            self.assertEqual(denial.exception.status,403)
            replacement=self.app.login('synthetic_context_owner','synthetic-password-only')[0]
            self.assertEqual(len(service.code(replacement)['code']),64)

    def test_invitation_HTTP_origin_CSRF_session_and_role_spoofing(self):
        import json,threading,urllib.request,urllib.error
        from http.server import ThreadingHTTPServer
        with self.enabled():
            server=ThreadingHTTPServer(('127.0.0.1',0),pilot.Handler)
            origin='http://127.0.0.1:'+str(server.server_port)
            server.origin=origin;server.blago_web_app=self.app
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def post(*,cookie=True,csrf=True,source=origin,payload=None,suffix=''):
                headers={'Content-Type':'application/json','Origin':source,'X-Role':'someone-else'}
                if cookie:headers['Cookie']='blago_session='+self.token
                if csrf:headers['X-CSRF-Token']=self.app.session(self.token)[1]
                request=urllib.request.Request(origin+'/api/v1/pilot/invitation'+suffix,data=json.dumps(payload or {}).encode(),headers=headers,method='POST')
                try:response=urllib.request.urlopen(request)
                except urllib.error.HTTPError as exc:response=exc
                with response:return response.status,json.load(response)
            try:
                self.assertEqual(post(cookie=False)[0],401)
                self.assertEqual(post(csrf=False)[0],403)
                self.assertEqual(post(source='http://untrusted.invalid')[0],403)
                self.assertEqual(post(payload={'role':'other'})[0],400)
                status,value=post(suffix='?role=other')
                self.assertEqual(status,200);self.assertEqual(value['invite'],'synthetic-context-only')
                self.assertEqual(self.app.session(self.token)[0],self.uid)
            finally:server.shutdown();server.server_close();thread.join()

    def test_fenced_chat_rejects_answer_after_parallel_deletion(self):
        self.app.chat(self.uid,'Я живу в Туле',self.token)
        app=pilot.PilotApp(self.app.store)
        class Provider(pilot.SyntheticProvider):
            def generate(provider,context):
                app.store.memory_for_user(self.uid).delete('city')
                return 'OLD CONTEXT MUST NOT BE SAVED'
        app.provider=Provider()
        with self.enabled(),self.assertRaises(ContextConflict):app.chat(self.uid,'Расскажи о велосипеде',self.token)
        self.assertNotIn('OLD CONTEXT MUST NOT BE SAVED',str(app.history(self.uid)))

if __name__=='__main__':unittest.main()
