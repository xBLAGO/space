"""Selected source/use provenance on canonical IdentityRuntime/PrivacyControl/SQLite."""
import copy,json,os,unittest
from unittest.mock import patch
from tests import test_personal02 as fixture
from tools.personal02.agent025_runtime import PersonalAgentRuntime
from tools.personal02.agent025_provider import LocalAgent025Provider
from tools.personal02 import agent025_policy as policy
from tools.personal02.runtime import Rejected

STORY='В детстве я слушал сказки, которые дедушка записал на кассеты. Хочу, чтобы мои дети услышали его голос. Лёша — мой двоюродный брат. Может быть, он поможет. У меня есть магнитофон, я умею монтировать звук и могу выделять по полчаса в воскресенье.'

class Personal025Tests(unittest.TestCase):
    def setUp(self):
        fixture.Personal02Tests.setUp(self)
        self.flag=patch.dict(os.environ,{'BLAGO_PERSONAL_AGENT025':'synthetic-only'});self.flag.start()
        self.app=PersonalAgentRuntime(self.web)
        self.seq=0
    def tearDown(self):self.flag.stop();fixture.Personal02Tests.tearDown(self)
    def talk(self,text,token=None,tab='tab'):
        self.seq+=1
        return self.app.agent_talk(token or self.token,text,tab,self.app.editors.get((self.web.session(token or self.token)[0],token or self.token,tab),0),str(self.seq))
    def items(self):return self.app.agent_candidates(self.token,'tab',0)['items']
    def preview(self,items,use='future_answers'):
        return self.app.agent_preview(self.token,'tab',0,[{'pool_id':c['pool_id'],'id':c['id'],'value':c['quote'],'use':use,'change_kind':'CIRCUMSTANCE' if c['target'] else 'NEW'} for c in items])
    def rows(self,token=None):return self.app.agent_state(token or self.token,'tab')['memory']
    def save_story(self,relation=False):
        self.talk(STORY);items=self.items()
        selected=[c for c in items if (c['kind']!='relation' and c['subject']=='self' and c['truth']=='SELF_DECLARED') or relation and c['kind']=='relation']
        p=self.preview(selected);result=self.app.confirm(self.token,p['preview_id'])
        return p,result

    def test_story_is_temporary_until_selected_confirm_and_no_excluded_copy(self):
        reply=self.talk(STORY)
        self.assertIn('важно',reply['reply']);self.assertEqual(self.rows(),[])
        with self.web.store._connect() as db:self.assertNotIn('Лёша','\n'.join(db.iterdump()))
        selected=[c for c in self.items() if c['kind']!='relation' and c['subject']=='self' and c['truth']=='SELF_DECLARED']
        self.assertEqual(len(selected),5)
        p=self.preview(selected);self.assertEqual(self.rows(),[])
        saved=self.app.confirm(self.token,p['preview_id']);self.assertTrue(saved['saved']);self.assertEqual(len(self.rows()),5)
        with self.web.store._connect() as db:
            data='\n'.join(db.iterdump());self.assertNotIn('Лёша',data);self.assertNotIn(STORY,data)
        self.assertEqual(self.app.dialogues,{})

    def test_new_runtime_new_session_recalls_only_approved_and_exact_source(self):
        self.save_story();self.app=PersonalAgentRuntime(self.web)
        answer=self.talk('Нашёл кассеты. С чего начать?')
        self.assertIn('магнитофон',answer['reply']);self.assertNotIn('Лёша',answer['reply'])
        self.assertTrue(answer['assertions']);self.assertIn('исправность пока неизвестна',answer['reply'])
        sources=self.talk('Откуда ты знаешь про магнитофон?')
        self.assertIn('Источник',sources['reply']);self.assertIn('У меня есть магнитофон',sources['reply'])
        self.assertNotEqual(self.rows(),[])
        self.assertEqual(self.talk('Нашёл кассеты. С чего начать?',self.other)['assertions'],[])

    def test_circumstance_applies_ephemerally_then_explicitly_updates_one(self):
        self.save_story();before=copy.deepcopy(self.rows())
        self.talk('Магнитофон я отдал.')
        self.assertEqual(self.rows(),before)
        pending=self.items();self.assertEqual(len(pending),1);self.assertIsNotNone(pending[0]['target'])
        p=self.preview(pending);self.app.confirm(self.token,p['preview_id'])
        rows=self.rows();self.assertEqual(len(rows),5)
        changed=next(c for c in rows if 'отдал' in c['value']);self.assertEqual(changed['availability'],'UNAVAILABLE')
        answer=self.talk('Нашёл кассеты. С чего начать?')
        self.assertNotIn('проверь аппарат',answer['reply']);self.assertNotIn('Ты сообщал «У меня есть магнитофон',answer['reply'])
        self.assertEqual(len([c for c in rows if c['kind']=='need']),1)

    def test_whole_message_veto_sensitive_and_foreign_session(self):
        for text in ('Не запоминай. '+STORY,'Я умею монтировать. Пароль=TESTONLY_NOT_REAL.'):
            self.talk(text);self.assertEqual(self.items(),[]);self.assertEqual(self.rows(),[])
        self.talk(STORY);p=self.preview(self.items()[:1])
        with self.assertRaises(Rejected):self.app.confirm(self.other,p['preview_id'])
        self.assertEqual(self.rows(),[])

    def test_quote_and_relation_never_become_owner_resource(self):
        self.talk('Саша сказал: «Я умею монтировать звук».')
        candidates=self.items();self.assertEqual(len(candidates),1);self.assertEqual(candidates[0]['truth'],'QUOTE')
        self.assertEqual(candidates[0]['subject'],'mentioned')
        self.app.confirm(self.token,self.preview(candidates)['preview_id'])
        answer=self.talk('На что я могу опереться?');self.assertEqual(answer['assertions'],[])

    def test_diary_only_does_not_authorize_model_memory(self):
        self.talk('В детстве я слушал сказки дедушки.')
        self.app.confirm(self.token,self.preview(self.items(),'diary_only')['preview_id'])
        self.assertEqual(self.rows(),[])
        self.assertEqual(len(self.app.today(self.token)['cases']),1)
        self.assertEqual(self.talk('Что ты помнишь обо мне?')['assertions'],[])

    def test_plan_separate_consent_single_case_no_raw_story(self):
        self.save_story();goal=next(r for r in self.rows() if r['kind']=='need')
        p=self.app.agent_plan(self.token,'tab',0,goal['id'],goal['version'])
        self.assertNotIn('Лёша',p['text']);self.assertEqual(self.app.today(self.token)['cases'],[])
        self.assertEqual(p,self.app.agent_plan(self.token,'tab',0,goal['id'],goal['version']))
        case=self.app.confirm(self.token,p['preview_id']);self.assertEqual(case['kind'],'plan')
        self.assertEqual(self.app.confirm(self.token,p['preview_id']),case)
        again=self.app.agent_plan(self.token,'tab',0,goal['id'],goal['version']);self.assertEqual(again['existing_case']['id'],case['id'])
        self.assertEqual(len(self.app.today(self.token)['cases']),1)

    def test_delete_removes_selected_source_versions_preserves_independent(self):
        self.save_story();device=next(r for r in self.rows() if 'магнитофон' in r['value'])
        p=self.app.agent_mutation(self.token,'tab',0,device['id'],device['version'],'DELETE')
        self.assertEqual(len(self.rows()),5);self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(len(self.rows()),4)
        with self.web.store._connect() as db:self.assertNotIn(device['value'],'\n'.join(db.iterdump()))
        self.assertEqual(self.talk('Нашёл кассеты. С чего начать?')['reply'].count('исправность пока неизвестна'),0)

    def test_source_unknown_does_not_erase_value(self):
        self.save_story();device=next(r for r in self.rows() if 'магнитофон' in r['value'])
        self.web.store.clear_history(self.web.session(self.token)[0])
        rows=self.rows();self.assertEqual(next(r for r in rows if r['id']==device['id'])['source_state'],'UNKNOWN')
        self.assertEqual(len(rows),5)

    def test_expiry_checked_before_source_reuse(self):
        self.app.clock=lambda:0;self.talk(STORY)
        self.app.clock=lambda:900;self.assertEqual(self.items(),[])
        with self.assertRaises(Rejected):self.preview([])

    def test_confirmation_replay_restart_no_duplicate(self):
        p,result=self.save_story();count=len(self.rows())
        self.assertEqual(len(self.app.confirm(self.token,p['preview_id'])['memory']),count)
        self.app=PersonalAgentRuntime(self.web)
        self.assertEqual(len(self.app.confirm(self.token,p['preview_id'])['memory']),count)
        self.assertEqual(len(self.rows()),count)

    def test_context_change_invalidates_old_selection(self):
        self.talk(STORY);p=self.preview(self.items()[:1])
        uid=self.web.session(self.token)[0]
        with self.web.store._locked_transaction() as db:db.execute('UPDATE context_versions SET revision=revision+1 WHERE blago_user_id=?',(uid,))
        with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.app.agent_candidates(self.token,'tab',0)['items'],[])

    def test_provider_is_untrusted_and_external_provider_rejected(self):
        class Bad(LocalAgent025Provider):
            def generate(self,c):return json.dumps({'action':'memory','refs':['invented-personal-fact'],'items':[]})
        self.app=PersonalAgentRuntime(self.web,provider=Bad())
        from xblago.integrations.web import ApiError
        with self.assertRaises(ApiError):self.talk('Я умею монтировать звук.')
        self.assertEqual(self.rows(),[])
        class External(LocalAgent025Provider):transport='REMOTE'
        with self.assertRaises(Rejected):PersonalAgentRuntime(self.web,provider=External())

    def test_goal_achievement_updates_use_even_when_value_and_candidate_status_unchanged(self):
        self.save_story();goal=next(c for c in self.rows() if c['kind']=='need')
        p=self.app.agent_mutation(self.token,'tab',0,goal['id'],goal['version'],'ACHIEVE')
        self.app.confirm(self.token,p['preview_id'])
        updated=next(c for c in self.rows() if c['id']==goal['id'])
        self.assertFalse(updated['current']);self.assertEqual(updated['version'],2)
        self.assertEqual(self.talk('Что мне сейчас нужно?')['assertions'],[])

    def test_source_only_revision_is_opt_in_and_exact_replay_is_idempotent(self):
        uid=self.web.session(self.token)[0];store=self.web.store
        a=store.upsert_semantic_memory(uid,'synthetic_source','value','fact','source-one','confirmed',1.0)
        b=store.upsert_semantic_memory(uid,'synthetic_source','value','fact','source-two','confirmed',1.0)
        self.assertEqual(a.record_id,b.record_id)  # Legacy callers unchanged.
        from tools.personal02.agent025_support import upsert_with_source
        c=upsert_with_source(store,uid,'synthetic_source','value','fact','source-two','confirmed',1.0)
        d=upsert_with_source(store,uid,'synthetic_source','value','fact','source-two','confirmed',1.0)
        self.assertNotEqual(a.record_id,c.record_id);self.assertEqual(c.record_id,d.record_id)

    def test_veto_retires_pending_grant_without_erasing_confirmed(self):
        self.save_story();before=copy.deepcopy(self.rows());self.talk('Я умею рисовать.')
        p=self.preview(self.items())
        r=self.app.agent_command(self.token,'Не запоминай, я передумал','tab',0,'veto',p['preview_id'])
        self.assertTrue(r['discarded'])
        with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.rows(),before)
        self.assertEqual(self.app.agent_candidates(self.token,'tab',1)['items'],[])

    def test_plan_from_temporary_goal_requires_no_profile_consent(self):
        self.talk(STORY);goal=next(c for c in self.items() if c['kind']=='need')
        p=self.app.agent_plan(self.token,'tab',0,pool_id=goal['pool_id'],candidate_id=goal['id'])
        self.assertEqual(self.rows(),[]);self.assertNotIn('Лёша',p['text'])
        case=self.app.confirm(self.token,p['preview_id']);self.assertEqual(case['text'],goal['quote'])
        self.assertEqual(self.rows(),[]);self.assertEqual(len(self.app.today(self.token)['cases']),1)

    def test_refusal_and_expiry_do_not_become_owner_resources(self):
        for text in ('Я не умею монтировать звук.','Если бы я умел монтировать звук, я бы сделал запись.','Саша сказал: «Я умею монтировать звук».'):
            self.talk(text)
            for c in self.items():
                self.assertFalse(c['kind']=='opportunity' and c['subject']=='self' and c['truth']=='SELF_DECLARED' and c['availability']=='DECLARED')
        from datetime import datetime,timezone
        self.app.calendar_clock=lambda:datetime(2026,12,23,tzinfo=timezone.utc)
        self.talk('Могу пользоваться сканером до 2026-12-20.')
        p=self.preview([c for c in self.items() if 'сканер' in c['quote']]);self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.talk('На что я могу опереться?')['assertions'],[])

    def test_namesakes_remain_distinct_private_mentions(self):
        self.talk('Лёша — мой двоюродный брат. Другой Лёша — коллега по прежней работе.')
        p=self.preview(self.items());self.app.confirm(self.token,p['preview_id'])
        rows=self.rows();self.assertEqual(len(rows),2);self.assertNotEqual(rows[0]['id'],rows[1]['id'])
        r=self.talk('Кого я упоминал?');self.assertEqual(len(r['assertions']),2);self.assertIn('не согласие',r['reply'])

    def test_late_provider_after_withdrawal_is_not_delivered(self):
        from threading import Event,Thread
        self.save_story();row=self.rows()[0];started=Event();resume=Event();out=[]
        class Slow(LocalAgent025Provider):
            def generate(self,c):started.set();resume.wait(10);return super().generate(c)
        self.app.provider=Slow();self.app.agent.chat_provider=self.app.provider
        def run():
            try:out.append(self.talk('Что ты помнишь обо мне?'))
            except Exception as e:out.append(e)
        t=Thread(target=run);t.start();self.assertTrue(started.wait(10))
        try:
            p=self.app.agent_mutation(self.token,'other-tab',0,row['id'],row['version'],'WITHDRAW');self.app.confirm(self.token,p['preview_id'])
        finally:resume.set();t.join(15)
        self.assertFalse(t.is_alive());self.assertIsInstance(out[0],Rejected)

    def test_provider_failure_retry_malformed_and_hallucinated_are_not_saved(self):
        from xblago.integrations.web import ApiError
        for bad in ('not json',json.dumps({'action':'memory','refs':[],'items':[],'reply':'Invented personal fact'}),json.dumps({'action':'memory','refs':[],'items':[{'unit':999,'kind':'need'}]})):
            class Bad(LocalAgent025Provider):
                def generate(self,c):return bad
            self.app.provider=Bad();self.app.agent.chat_provider=self.app.provider
            with self.assertRaises(ApiError):self.app.agent_talk(self.token,'Я умею рисовать.','tab',0,'same-retry')
            self.assertEqual(self.rows(),[])
        self.app.provider=LocalAgent025Provider();self.app.agent.chat_provider=self.app.provider
        r=self.app.agent_talk(self.token,'Я умею рисовать.','tab',0,'same-retry');self.assertFalse(r['saved'])

    def test_two_tabs_stale_grant_and_both_cancel_confirm_orders(self):
        self.talk(STORY);p=self.preview(self.items()[:1]);self.app.cancel(self.token,p['preview_id'])
        with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.rows(),[])
        p=self.preview(self.items()[:1]);self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.app.cancel(self.token,p['preview_id'])['state'],'COMMITTED')
        self.assertEqual(len(self.rows()),1)
        self.talk('Я умею рисовать.');old=self.preview(self.items()[:1])
        self.talk('Я умею писать. ',tab='other-tab')
        choices=self.app.agent_candidates(self.token,'other-tab',0)['items'];c=choices[-1]
        other=self.app.agent_preview(self.token,'other-tab',0,[{'pool_id':c['pool_id'],'id':c['id'],'value':c['quote'],'use':'future_answers','change_kind':'NEW'}]);self.app.confirm(self.token,other['preview_id'])
        with self.assertRaises(Rejected):self.app.confirm(self.token,old['preview_id'])

    def test_backup_restore_cannot_resurrect_deleted_claim_or_derived_case(self):
        from pathlib import Path
        from xblago.core.privacy_maintenance import restore
        self.save_story();goal=next(c for c in self.rows() if c['kind']=='need')
        p=self.app.agent_plan(self.token,'tab',0,goal['id'],goal['version']);case=self.app.confirm(self.token,p['preview_id'])
        backup=self.web.store.backup_database();uid=self.web.session(self.token)[0]
        p=self.app.agent_mutation(self.token,'tab',0,goal['id'],1,'DELETE');self.app.confirm(self.token,p['preview_id'])
        recovered=restore(backup,Path(os.environ['XBLAGO_SECURITY_JOURNAL_DIR']))
        self.assertNotIn(goal['id'],[x['id'] for x in policy.records(recovered,uid)])
        self.assertEqual(len(policy.records(recovered,uid)),4)
        with recovered._connect() as db:
            self.assertIsNone(db.execute('SELECT id FROM blago_needs WHERE id=?',(case['id'],)).fetchone())
            raw='\n'.join(db.iterdump());self.assertNotIn(goal['value'],raw)
        self.assertTrue(any(x['kind']=='opportunity' for x in policy.records(recovered,uid)))

    def test_commit_failure_rolls_back_every_fragment_and_can_retry(self):
        self.talk(STORY);p=self.preview(self.items()[:2]);original=self.web.store.upsert_semantic_memory;calls=0
        def crash(*a,**kw):
            nonlocal calls
            calls+=1
            if calls==2:raise RuntimeError('synthetic crash')
            return original(*a,**kw)
        with patch.object(self.web.store,'upsert_semantic_memory',side_effect=crash):
            with self.assertRaises(RuntimeError):self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.rows(),[]);self.assertEqual(self.web.store.recent_history(self.web.session(self.token)[0],100),())
        self.app.confirm(self.token,p['preview_id']);self.assertEqual(len(self.rows()),2)
