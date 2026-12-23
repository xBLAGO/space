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

    def _tripod(self):
        self.talk('У меня есть штатив.')
        self.app.confirm(self.token, self.preview(self.items())['preview_id'])
        return self.rows()[0]

    def test_select_unrelated_goal_in_message_with_change(self):
        original = self._tripod()
        self.talk('Штатив я отдал. Хочу научиться рисовать.')
        goal = next(c for c in self.items() if c['kind'] == 'need')
        preview = self.preview([goal])
        self.assertNotIn(original['value'], str(preview))
        self.app.confirm(self.token, preview['preview_id'])
        self.app = PersonalAgentRuntime(self.web)
        rows = {r['id']: r for r in self.rows()}
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[original['id']], original)
        self.assertEqual(rows[goal['id']]['value'], goal['quote'])
        self.assertEqual(rows[goal['id']]['version'], 1)

    def test_two_opportunities_do_not_share_a_change_target(self):
        original = self._tripod()
        self.talk('Я умею монтировать звук. Штатив я отдал.')
        skill, change = self.items()
        self.assertIsNone(skill['target'])
        self.assertEqual(change['target'], original['id'])
        self.app.confirm(self.token, self.preview([skill])['preview_id'])
        self.assertIn(original, self.rows())

    def test_unrelated_sentence_cannot_supply_a_change_target(self):
        self._tripod()
        response = self.talk('Я отдал книгу. Хочу проверить штатив.')
        self.assertEqual(response['change_targets'], [])
        self.assertTrue(all(c['target'] is None for c in self.items()))

    def test_change_preview_names_exact_record_and_version(self):
        original = self._tripod()
        self.talk('Штатив я отдал. Хочу попробовать акварель.')
        change = next(c for c in self.items() if 'отдал' in c['quote'])
        p = self.preview([change])
        self.assertEqual(p['items'][0].get('replaces'),
                         {'value': original['value'], 'version': original['version']})
        self.assertEqual(self.rows(), [original])
        self.app.confirm(self.token, p['preview_id'])
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]['id'], original['id'])
        self.assertEqual(self.rows()[0]['availability'], 'UNAVAILABLE')

    def test_replaying_linked_completion_returns_the_case(self):
        self.save_story()
        goal = next(r for r in self.rows() if r['kind'] == 'need')
        p = self.app.agent_plan(self.token, 'tab', 0, goal['id'], goal['version'])
        case = self.app.confirm(self.token, p['preview_id'])
        v = self.app.prepare(self.token, case['text'], 'result', case_id=case['id'],
                             expected_version=case['version'], editor_id='tab', editor_revision=0)
        done = self.app.confirm(self.token, v['preview_id'])
        self.assertEqual(done['status'], 'done')
        for restart in (False, True):
            if restart:
                self.app = PersonalAgentRuntime(self.web)
            with self.subTest(restart=restart):
                self.assertEqual(self.app.confirm(self.token, v['preview_id']), done)
                self.assertEqual(self.app.preview_status(self.token, v['preview_id'])['case'], done)
                self.assertEqual(self.app.today(self.token)['cases'], [done])
                self.assertFalse(next(r for r in self.rows() if r['id'] == goal['id'])['current'])

    def test_exact_moscow_resource_boundary_and_unknown_zone(self):
        from datetime import datetime
        self.app.calendar_clock=lambda:datetime.fromisoformat('2026-12-24T17:59:00+03:00')
        self.talk('Хочу оцифровать рисунки. У меня есть сканер только до 18:00 24 декабря 2026 года по Москве.')
        self.app.confirm(self.token,self.preview(self.items())['preview_id'])
        scanner=next(x for x in self.rows() if x['kind']=='opportunity')
        self.assertEqual(scanner['time_state'],'VALID')
        for at in ('2026-12-24T18:00:00+03:00','2026-12-24T18:01:00+03:00'):
            self.app.calendar_clock=lambda:datetime.fromisoformat(at)
            self.assertEqual(next(x for x in self.rows() if x['id']==scanner['id'])['time_state'],'EXPIRED')
            self.assertNotIn(scanner['id'],[x['id'] for x in self.talk('На что я могу опереться?')['assertions']])
        q=policy.qualifiers('У меня есть сканер до вечера.')
        self.assertIsNone(q['valid_until']);self.assertEqual(q['availability'],'UNKNOWN')

    def test_simple_learning_and_named_place_are_independent_candidates(self):
        self.talk('Я учусь рисовать. Моя мастерская называется Сосна-93.')
        items=self.items();self.assertEqual(len(items),2);self.assertTrue(all(x['subject']=='self' for x in items))
        self.app.confirm(self.token,self.preview(items[:1])['preview_id'])
        self.assertEqual([x['value'] for x in self.rows()],['Я учусь рисовать.'])

    def test_return_resource_after_history_window_retains_goal(self):
        self.talk('Хочу починить полку. У меня есть дрель.');self.app.confirm(self.token,self.preview(self.items())['preview_id'])
        original=self.rows();drill=next(x for x in original if x['kind']=='opportunity')
        for _ in range(14):self.talk('Поговорим о погоде?')
        r=self.talk('Дрель уже вернул. Как теперь быть?');self.assertEqual(r['change_targets'][0]['id'],drill['id'])
        self.assertNotIn(drill['id'],[x['id'] for x in self.talk('На что я могу опереться?')['assertions']])
        change=next(x for x in self.items() if 'вернул' in x['quote']);p=self.preview([change])
        self.assertEqual(p['items'][0]['replaces']['value'],drill['value']);self.app.confirm(self.token,p['preview_id'])
        self.app=PersonalAgentRuntime(self.web)
        self.assertTrue(next(x for x in self.rows() if x['kind']=='need')['current'])
        self.assertEqual(next(x for x in self.rows() if x['id']==drill['id'])['availability'],'UNAVAILABLE')

    def test_generic_next_step_uses_one_goal_and_clarifies_many(self):
        self.talk('Хочу подготовиться к смене работы. У меня есть черновик резюме. Могу выделить 15 минут вечером.')
        self.app.confirm(self.token,self.preview(self.items())['preview_id']);r=self.talk('С чего мне начать?')
        self.assertIn('резюме',r['reply']);self.assertIn('15 минут',r['reply'])
        self.talk('Хочу научиться плавать.');self.app.confirm(self.token,self.preview(self.items())['preview_id'])
        r=self.talk('С чего мне начать?');self.assertIn('несколько',r['reply'])

    def test_namesake_question_selects_action_source_not_other_person(self):
        self.talk('Ира из фотоклуба показала мне, как настраивать свет. Моя сестра Ира живёт далеко и переводит тексты.')
        self.app.confirm(self.token,self.preview(self.items())['preview_id'])
        r=self.talk('Какая Ира показала мне свет?')
        self.assertIn('фотоклуба',r['reply']);self.assertNotIn('сестра',r['reply']);self.assertIn('не согласие',r['reply'])

    def test_learning_question_is_topic_specific_and_does_not_save(self):
        r=self.talk('Что мне понадобится, чтобы научиться читать ноты с листа?')
        self.assertIn('читать ноты с листа',r['reply']);self.assertEqual(self.rows(),[]);self.assertEqual(self.items(),[])
