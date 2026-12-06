"""Synthetic biography consent; canonical privacy/context fixtures, no provider I/O."""
import os
import unittest
from unittest.mock import patch
from tests import test_agent_context as fixtures
from tools import staging_biography as bio
from xblago.core.context_fencing import ContextConflict
from xblago.core.integration import preflight
from xblago.core.memory_policy import extract_personal_facts,supported_relation
from xblago.integrations.web import WebApp,ApiError

TEXT='Меня зовут Антон, мне 34 года, я живу в Туле. Изучаю астрономию и электронику. Могу научить паять. Хочу открыть мастерскую'


class BiographyParserTests(unittest.TestCase):
    def test_baseline_loss_and_explicit_categories(self):
        self.assertEqual(extract_personal_facts(TEXT),[])
        self.assertFalse(supported_relation('skill:teaching','skill','Могу научить паять'))
        fields={f['key']:f for f in bio.extract(TEXT)}
        self.assertEqual(len(fields),6)
        self.assertEqual(fields['city']['value'],'Туле')
        self.assertEqual(fields['interest:study']['category'],'interest')
        self.assertEqual(fields['skill:teaching']['category'],'skill')
        self.assertEqual(fields['goal:workshop']['category'],'goal')
        for f in fields.values():self.assertEqual(TEXT[slice(*f['span'])],f['quote'])
    def test_veto_third_party_guess_and_unsupported_fail_closed(self):
        for text in ('Не запоминай. '+TEXT,TEXT+' Не сохраняй это',TEXT+' Наверное.',TEXT.replace('Меня зовут','Его зовут'),TEXT+' Мой пароль synthetic123'):
            with self.subTest(text=text):self.assertEqual(bio.extract(text),[])
    def test_unknown_clauses_do_not_discard_grounded_fields(self):
        for wording in ('Могу поделиться этими знаниями с кем угодно','Иногда мастерю необычные штуки по выходным'):
            text=TEXT.replace('Могу научить паять',wording)
            with self.subTest(wording=wording):
                fields,unknown=bio.analyze(text)
                self.assertEqual({f['key'] for f in fields},{'name','age','city','interest:study','goal:workshop'})
                self.assertEqual([u['quote'] for u in unknown],[wording])
                for item in fields+unknown:self.assertEqual(text[slice(*item['span'])],item['quote'])
                self.assertEqual(bio.extract('Не запоминай. '+text),[])
    def test_partial_extraction_does_not_match_inside_unknown_clause(self):
        text=TEXT.replace('Могу научить паять','Представь: я живу в Москве')
        fields,unknown=bio.analyze(text)
        self.assertEqual([f['value'] for f in fields if f['key']=='city'],['Туле'])
        self.assertIn('Представь: я живу в Москве',[u['quote'] for u in unknown])

    def test_conflicting_known_clauses_become_questions_not_last_value_wins(self):
        fields,unknown=bio.analyze(TEXT+'. Я живу в Москве')
        self.assertNotIn('city',{f['key'] for f in fields})
        self.assertIn('name',{f['key'] for f in fields})
        self.assertTrue({'я живу в Туле','Я живу в Москве'}<={u['quote'] for u in unknown})

    def test_default_off(self):
        with patch.dict(os.environ,{},clear=True):self.assertFalse(bio.enabled())


class BiographyStateTests(unittest.TestCase):
    setUp=fixtures.AgentContextTests.setUp
    def draft(self):return bio.preview(self.app,self.uid,TEXT,self.token)
    def command(self,p,selected=('city','skill:teaching')):
        return {'draft':p['biography_draft'],'mac':p['draft_mac'],'choices':[{'key':f['key'],'save':f['key'] in selected,'value':f['value']} for f in p['biography_draft']['fields']]}
    def test_preview_has_no_memory_then_selection_and_original_source(self):
        p=self.draft();self.assertEqual(self.app.store.all_memory(self.uid),{})
        result=bio.confirm(self.app,self.uid,self.command(p),self.token)
        self.assertEqual(self.app.store.all_memory(self.uid),{'city':'Туле','skill:teaching':'научить паять'})
        self.assertEqual(len(result['saved']),2)
        text=bio.source_reply(self.app,self.uid,'Откуда ты знаешь, где я живу?',self.token)['reply']
        self.assertIn('«я живу в Туле»',text);self.assertNotIn('34',text)
        self.assertEqual(len(self.provider.contexts),0)
    def test_other_participant_cannot_confirm_or_read(self):
        p=self.draft();other=self.app.register('synthetic_biography_other','synthetic-password-only','synthetic-context-only')[0]
        uid=self.app.session(other)[0]
        with self.assertRaises(ApiError):bio.confirm(self.app,uid,self.command(p),other)
        self.assertEqual(self.app.store.all_memory(uid),{})
    def test_replay_and_concurrent_drafts_fail_closed(self):
        p=self.draft();data=self.command(p);bio.confirm(self.app,self.uid,data,self.token)
        with self.assertRaises(ContextConflict):bio.confirm(self.app,self.uid,data,self.token)
        p=self.draft();self.app.delete_memory(self.uid,'city')
        with self.assertRaises(ContextConflict):bio.confirm(self.app,self.uid,self.command(p),self.token)
        self.assertNotIn('city',self.app.store.all_memory(self.uid))
    def test_skip_all_and_veto_leave_no_memory(self):
        p=self.draft();bio.confirm(self.app,self.uid,self.command(p,()),self.token)
        self.assertEqual(self.app.store.all_memory(self.uid),{})
        self.assertEqual(bio.preview(self.app,self.uid,'Не запоминай. '+TEXT,self.token)['biography_status'],'NOT_SAVED')
    def test_unsupported_biography_explains_extraction_failure(self):
        result=bio.preview(self.app,self.uid,TEXT+' Наверное.',self.token)
        self.assertIn('Не удалось однозначно разобрать',result['reply'])
        self.assertEqual(self.app.store.all_memory(self.uid),{})
        self.assertEqual(len(self.provider.contexts),0)

    def test_rejected_sensitive_biography_keeps_history_redaction(self):
        result=bio.preview(self.app,self.uid,TEXT+' Мой пароль synthetic-test-secret-123',self.token)
        self.assertEqual(result['biography_status'],'NOT_SAVED')
        self.assertNotIn('synthetic-test-secret-123',str(self.app.history(self.uid)))
        self.assertEqual(self.app.store.all_memory(self.uid),{})

    def test_partial_biographies_city_only_restart_and_owner_isolation(self):
        for index,wording in enumerate(('Могу поделиться этими знаниями с кем угодно','Иногда мастерю необычные штуки по выходным')):
            with self.subTest(wording=wording):
                token=self.app.register('synthetic_partial_'+str(index),'synthetic-password-only','synthetic-context-only')[0]
                uid=self.app.session(token)[0]
                text=TEXT.replace('Могу научить паять',wording)
                p=bio.preview(self.app,uid,text,token)
                self.assertIn('Требует уточнения',p['reply'])
                self.assertIn('«я живу в Туле»',p['reply'])
                self.assertEqual(self.app.store.all_memory(uid),{})
                bio.confirm(self.app,uid,self.command(p,('city',)),token)
                self.assertEqual(self.app.store.all_memory(uid),{'city':'Туле'})
                self.app.logout(token)
                app=WebApp(preflight(self.path));token=app.login('synthetic_partial_'+str(index),'synthetic-password-only')[0]
                self.assertEqual(app.store.all_memory(uid),{'city':'Туле'})
                self.assertIn('«я живу в Туле»',bio.source_reply(app,uid,'Откуда ты знаешь, где я живу?',token)['reply'])
                self.assertEqual(app.store.all_memory(self.uid),{})
                blocked=bio.preview(app,uid,'Не запоминай. '+text,token)
                self.assertEqual(blocked['biography_status'],'NOT_SAVED')
                self.assertEqual(app.store.all_memory(uid),{'city':'Туле'})

    def test_failure_after_first_write_rolls_back_all(self):
        p=self.draft();original=self.app.store.memory_for_user(self.uid).__class__.save_semantic;calls=[]
        def fail(memory,record):
            calls.append(record.key)
            if len(calls)==2:raise OSError('synthetic write failure')
            return original(memory,record)
        with patch.object(self.app.store.memory_for_user(self.uid).__class__,'save_semantic',fail):
            with self.assertRaises(OSError):bio.confirm(self.app,self.uid,self.command(p),self.token)
        self.assertEqual(self.app.store.all_memory(self.uid),{})
    def test_restart_login_source_clear_and_edit(self):
        p=self.draft();data=self.command(p)
        for c in data['choices']:
            if c['key']=='city':c['value']='Калуге'
        bio.confirm(self.app,self.uid,data,self.token)
        self.app.logout(self.token);self.app=WebApp(preflight(self.path))
        self.token=self.app.login('synthetic_context_owner','synthetic-password-only')[0]
        self.assertEqual(self.app.store.all_memory(self.uid)['city'],'Калуге')
        answer=bio.source_reply(self.app,self.uid,'Откуда ты знаешь, где я живу?',self.token)
        self.assertIn('Я живу в Калуге',answer['reply'])
        self.assertIn('подтверждение формы',answer['reply'])
        self.app.store.clear_history(self.uid)
        self.assertIn('Исходная реплика сейчас недоступна',bio.source_reply(self.app,self.uid,'Откуда ты знаешь, где я живу?',self.token)['reply'])
        self.assertEqual(self.app.store.all_memory(self.uid)['city'],'Калуге')
