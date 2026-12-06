"""Staging bridge only: canonical Help01 and no external delivery."""
import os
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch
from tests import test_agent_context as fixtures
from tools import staging_help as bridge
from xblago.domain.help_service import HelpService
from xblago.integrations.web import ApiError

TEXT='Хочу научиться паять, ищу человека, который покажет основы'


class HelpIntentTests(unittest.TestCase):
    def test_mode_change_cannot_silently_restore_old_identity_memory(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{bridge.FLAG:''}):
            self.assertEqual(bridge.state_root(Path(tmp)).name,'blago-staging-state')
            (Path(tmp)/'blago-staging-help-state').mkdir()
            with self.assertRaises(ValueError):bridge.state_root(Path(tmp))
            os.environ[bridge.FLAG]='synthetic-only'
            self.assertEqual(bridge.state_root(Path(tmp)).name,'blago-staging-help-state')
    def test_request_vs_advice(self):
        for text in (TEXT,'Ищу человека, который научит паять'):
            self.assertEqual(bridge.suggestion(text)['text'],'Ищу человека, который покажет основы пайки')
            self.assertNotIn('Город',bridge.suggestion(text)['text'])
        for text in ('Как научиться паять?','Хочу научиться паять','Не ищу человека, который научит паять','Он ищет человека, который научит паять'):
            self.assertIsNone(bridge.suggestion(text))
    def test_flag_off_and_existing_ui_contract(self):
        with patch.dict(os.environ,{},clear=True):self.assertFalse(bridge.enabled())
        html=(Path(__file__).parents[1]/'src/xblago/integrations/static/index.html').read_text()
        revised=bridge.page(html)
        self.assertIn('help-use-city',revised)
        self.assertIn("receipt.state==='PUBLISHED'",revised)
        self.assertIn('helpDraftKey',revised)
        with self.assertRaises(ValueError):bridge.page('<html/>')


class HelpBridgeStateTests(unittest.TestCase):
    setUp=fixtures.AgentContextTests.setUp
    def test_proposal_has_no_help_side_effect_and_no_city(self):
        self.app.chat(self.uid,'Я живу в Туле',self.token)
        p=bridge.propose(self.app,self.uid,TEXT,self.token)
        self.assertEqual(p['help_suggestion']['text'],bridge.REQUEST)
        self.assertNotIn('Туле',str(p))
        self.assertEqual(HelpService(self.app).feed(self.token)['items'],[])
        self.assertEqual(self.app.store.all_memory(self.uid)['city'],'Туле')
    def test_existing_domain_private_draft_duplicate_publish_and_full_cycle(self):
        helper=self.app.register('synthetic_help_b','synthetic-password-only','synthetic-context-only')[0]
        outside=self.app.register('synthetic_help_c','synthetic-password-only','synthetic-context-only')[0]
        svc=HelpService(self.app);code=svc.code(helper)['code']
        rid=svc.draft(self.token,bridge.REQUEST,[code],'synthetic-staging-help-key')['id']
        self.assertEqual(svc.draft(self.token,bridge.REQUEST,[code],'synthetic-staging-help-key')['id'],rid)
        self.assertEqual(len(svc.feed(self.token)['items']),1)
        for token in (helper,outside):
            self.assertEqual(svc.feed(token)['items'],[])
            with self.assertRaises(ApiError):svc.get(token,rid)
        item=svc.get(self.token,rid);p=svc.prepare(self.token,rid,item['version'],'publish',{})
        receipt=svc.commit(self.token,p['challenge'],'ПОДТВЕРЖДАЮ')
        self.assertEqual(svc.commit(self.token,p['challenge'],'ПОДТВЕРЖДАЮ'),receipt)
        self.assertEqual(len(svc.feed(helper)['items']),1);self.assertEqual(svc.feed(outside)['items'],[])
        def action(token,name,args=None):
            item=svc.get(token,rid);p=svc.prepare(token,rid,item['version'],name,args or {})
            return svc.commit(token,p['challenge'],'ПОДТВЕРЖДАЮ')
        action(helper,'offer',{'note':'Покажу основы пайки добровольно.'})
        offer=svc.get(self.token,rid)['offers'][0]['id'];action(self.token,'accept',{'offer_id':offer})
        self.assertEqual(action(self.token,'confirm')['state'],'AWAITING_CONFIRMATION')
        self.assertEqual(action(helper,'confirm')['state'],'COMPLETED')
        self.assertEqual(svc.feed(self.token)['completed_owned'],1)
        self.assertEqual([e['action'] for e in svc.get(self.token,rid)['events']],['draft','publish','offer','accept','confirm','confirm'])
        with self.assertRaises(ApiError):svc.get(outside,rid)
