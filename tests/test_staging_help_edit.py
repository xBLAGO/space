"""Server cancellation boundary: canonical Help, synthetic isolated storage."""
import unittest
from unittest.mock import patch
from tests import test_agent_context as fixtures
from tools.staging_help_edit import begin_edit
from xblago.domain.help_service import HelpService
from xblago.integrations.web import ApiError

class EditConsentTests(unittest.TestCase):
    setUp=fixtures.AgentContextTests.setUp
    def setup_request(self):
        self.svc=HelpService(self.app)
        self.b=self.app.register('synthetic_edit_b','synthetic-password-only','synthetic-context-only')[0]
        self.c=self.app.register('synthetic_edit_c','synthetic-password-only','synthetic-context-only')[0]
        self.bc=self.svc.code(self.b)['code'];self.cc=self.svc.code(self.c)['code']
        self.rid=self.svc.draft(self.token,'Исходный текст. Город: Тула.',[self.bc],'synthetic-original-key')['id']
        self.old=self.svc.prepare(self.token,self.rid,1,'publish',{})['challenge']
    def conflict(self,fn):
        with self.assertRaises(ApiError) as error:fn()
        self.assertEqual(error.exception.status,409)
    def test_text_boundary(self):
        self.setup_request();self.exercise()
    def exercise(self):
        receipt=begin_edit(self.app,self.token,self.rid,1,'synthetic-edit-key-001')
        self.assertTrue(receipt['editing_allowed']);self.assertEqual(receipt['version'],2)
        self.conflict(lambda:self.svc.commit(self.token,self.old,'ПОДТВЕРЖДАЮ'))
        self.assertEqual(self.svc.get(self.token,self.rid)['state'],'DRAFT')
        for t in (self.b,self.c):
            self.assertEqual(self.svc.feed(t)['items'],[])
            with self.assertRaises(ApiError):self.svc.get(t,self.rid)
        p=self.svc.prepare(self.token,self.rid,2,'revise',{'text':'Новый точный текст','audience':[self.cc]})
        self.svc.commit(self.token,p['challenge'],'ПОДТВЕРЖДАЮ')
        p=self.svc.prepare(self.token,self.rid,3,'publish',{})
        committed=self.svc.commit(self.token,p['challenge'],'ПОДТВЕРЖДАЮ')
        self.assertEqual(self.svc.commit(self.token,p['challenge'],'ПОДТВЕРЖДАЮ'),committed)
        self.assertEqual(self.svc.get(self.c,self.rid)['text'],'Новый точный текст')
        self.assertEqual(self.svc.feed(self.b)['items'],[])
        self.assertEqual(len(self.svc.feed(self.c)['items']),1)
    def test_audience_only_boundary(self):
        self.setup_request();self.exercise()
    def test_idempotent_ack_and_late_retry_cannot_unlock_new_preview(self):
        self.setup_request();first=begin_edit(self.app,self.token,self.rid,1,'synthetic-edit-key-001')
        again=begin_edit(self.app,self.token,self.rid,1,'synthetic-edit-key-001')
        self.assertTrue(again['editing_allowed']);self.assertTrue(again['replayed']);self.assertEqual(again['version'],first['version'])
        self.svc.prepare(self.token,self.rid,2,'publish',{})
        self.assertFalse(begin_edit(self.app,self.token,self.rid,1,'synthetic-edit-key-001')['editing_allowed'])
        self.conflict(lambda:begin_edit(self.app,self.token,self.rid,2,'synthetic-edit-key-001'))
    def test_failed_atomic_transition_does_not_grant_edit(self):
        self.setup_request()
        with patch.object(HelpService,'emit',side_effect=OSError('synthetic disk failure')):
            with self.assertRaises(OSError):begin_edit(self.app,self.token,self.rid,1,'synthetic-edit-key-001')
        self.assertEqual(self.svc.get(self.token,self.rid)['version'],1)
        self.assertEqual(self.svc.commit(self.token,self.old,'ПОДТВЕРЖДАЮ')['state'],'PUBLISHED')
    def test_publish_first_prevents_edit_grant(self):
        self.setup_request();self.svc.commit(self.token,self.old,'ПОДТВЕРЖДАЮ')
        self.conflict(lambda:begin_edit(self.app,self.token,self.rid,1,'synthetic-edit-key-001'))
        self.assertEqual(self.svc.get(self.token,self.rid)['state'],'PUBLISHED')

    def test_concurrent_independent_stores_one_serialized_outcome(self):
        import concurrent.futures
        import threading
        from xblago.core.integration import preflight
        from xblago.integrations.web import WebApp
        self.setup_request();barrier=threading.Barrier(2)
        other=WebApp(preflight(self.path))
        def edit():
            barrier.wait()
            try:return ('edit',200,begin_edit(other,self.token,self.rid,1,'synthetic-edit-key-001'))
            except ApiError as e:return ('edit',e.status,None)
        def publish():
            barrier.wait()
            try:return ('publish',200,self.svc.commit(self.token,self.old,'ПОДТВЕРЖДАЮ'))
            except ApiError as e:return ('publish',e.status,None)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            fs=[pool.submit(edit),pool.submit(publish)];results=[f.result(timeout=30) for f in fs]
        self.assertEqual(sorted(r[1] for r in results),[200,409],results)
        item=self.svc.get(self.token,self.rid)
        self.assertEqual(item['version'],2)
        self.assertEqual([e['action'] for e in item['events']],['draft','begin_edit' if item['state']=='DRAFT' else 'publish'])
