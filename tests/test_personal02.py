import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from tools.integration_fixture import create
from tools.personal02.runtime import PersonalRuntime, Rejected
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp

class Personal02Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        config=create(Path(self.tmp.name)/'state',context_fencing=True,lifecycle=True)
        self.env=patch.dict(os.environ,config|{'BLAGO_PERSONAL02':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'synthetic-invite'})
        self.env.start()
        self.web=WebApp(SQLiteBlagoStore(Path(config['XBLAGO_DATA_DIR'])/'blago.sqlite3'))
        self.token,_=self.web.register('fictional_a','synthetic-password-a','synthetic-invite')
        self.other,_=self.web.register('fictional_b','synthetic-password-b','synthetic-invite')
        self.app=PersonalRuntime(self.web)
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()
    def draft(self,text='Хочу починить велосипед',choice='plan',**kw):
        return self.app.prepare(self.token,text,choice,**kw)
    def test_no_content_before_consent_and_restart(self):
        marker='SYNTHETIC_PRIVATE_XY73'
        self.draft(marker)
        self.assertEqual(self.app.today(self.token)['cases'],[])
        self.app.prepare(self.token,'не запоминай '+marker,'plan')
        self.assertEqual(PersonalRuntime(self.web).today(self.token)['cases'],[])
        with self.web.store._connect() as db:
            self.assertNotIn(marker,'\n'.join(db.iterdump()))
        for p in Path(self.tmp.name).rglob('*'):
            if p.is_file():self.assertNotIn(marker.encode(),p.read_bytes())
    def test_confirm_restart_isolation_and_source(self):
        p=self.draft();a=self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(a,self.app.confirm(self.token,p['preview_id']))
        again=PersonalRuntime(self.web)
        self.assertEqual(again.today(self.token)['cases'][0],a)
        self.assertEqual(again.today(self.other)['cases'],[])
        with self.web.store._connect() as db:
            self.assertEqual(db.execute('SELECT text FROM dialogue_turns WHERE id=?',(a['source_turn_id'],)).fetchone()[0],a['source_text'])
        with self.assertRaises(Rejected):self.app.confirm(self.other,p['preview_id'])
    def test_two_tabs_and_no_double_result(self):
        a=self.app.confirm(self.token,self.draft()['preview_id'])
        args={'case_id':a['id'],'expected_version':1}
        one=self.draft('Исправленный результат','result',**args)
        two=self.draft('Другой результат','result',**args)
        def call(p):
            try:return self.app.confirm(self.token,p['preview_id'])['version']
            except Rejected:return '409'
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(call,[one,two]))
        self.assertEqual(sorted(map(str,results)),['2','409'])
        self.assertEqual(len(self.app.today(self.token)['cases']),1)
    def test_withdraw_removes_case_and_history(self):
        a=self.app.confirm(self.token,self.draft()['preview_id'])
        self.app.withdraw(self.token,a['id'],1)
        self.assertEqual(self.app.today(self.token)['cases'],[])
        self.assertEqual(self.web.store.recent_history(self.web.session(self.token)[0],100),())
    def test_example_and_unknowns(self):
        e=self.app.teaching_example()
        self.assertEqual(e['case']['expenses'],'420')
        self.assertEqual(e['case']['estimated_saving'],'2580')
        self.assertEqual(e['budget_remaining_rub'],'580')
        self.assertEqual(e['ai_attributable_saving'],'UNKNOWN')
        self.assertIn('UNKNOWN',self.draft()['reply'])
    def test_default_off(self):
        with patch.dict(os.environ,{'BLAGO_PERSONAL02':''}):
            with self.assertRaises(Rejected):PersonalRuntime(self.web)

    def test_old_backup_does_not_restore_withdrawn_content(self):
        from xblago.core.privacy_maintenance import restore
        a=self.app.confirm(self.token,self.draft('SYNTHETIC_WITHDRAW_MARKER')['preview_id'])
        backup=self.web.store.backup_database()
        self.app.withdraw(self.token,a['id'],1)
        uid=self.web.session(self.token)[0]
        recovered=restore(backup,Path(os.environ['XBLAGO_SECURITY_JOURNAL_DIR']))
        self.assertNotIn('personal02:'+a['id'],recovered.all_memory(uid))
        self.assertEqual(recovered.recent_history(uid,100),())

    def test_atomic_failure_rolls_back_content(self):
        p=self.draft('SYNTHETIC_CRASH_MARKER')
        with patch.object(self.web.store,'set_memory',side_effect=RuntimeError('controlled failure')):
            with self.assertRaises(RuntimeError):self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.app.today(self.token)['cases'],[])
        self.assertEqual(self.web.store.recent_history(self.web.session(self.token)[0],100),())
        self.assertEqual(self.app.confirm(self.token,p['preview_id'])['version'],1)

    def test_ephemeral_conversation_and_no_model_dependency(self):
        for text,part in [('Хочу починить велосипед','неисправно'),('Слетает цепь','инструменты'),('Инструментов нет','UNKNOWN')]:
            reply=self.app.prepare(self.token,text,'talk')
            self.assertIn(part,reply['reply'])
        self.assertEqual(self.app.today(self.token)['cases'],[])
        preview=self.draft('Хочу сохранить выбранный план')
        self.assertIn('Слетает цепь',preview['text'])
        self.app.confirm(self.token,preview['preview_id'])
        self.assertEqual(len(self.app.today(self.token)['cases']),1)

    def test_sourced_economics_replay_and_unknown_rate(self):
        a=self.app.confirm(self.token,self.draft()['preview_id'])
        data={'alternative':{'value':'3000','source':'fictional-quote'},'allocated_budget':{'value':'1000','source':'participant-allocation'},'expenses':[{'value':'400','source':'part'},{'value':'20','source':'model'}],'work_minutes':40}
        p=self.app.prepare(self.token,'Готово; результат оцениваю как полезный','result',a['id'],1,economics=data)
        self.assertEqual(p['economics']['expenses'],'420')
        self.assertEqual(p['economics']['estimated_saving'],'2580')
        self.assertEqual(p['economics']['budget_remaining'],'580')
        self.assertIsNone(p['economics']['saving_sats'])
        r=self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(r,self.app.confirm(self.token,p['preview_id']))

    def test_explicit_text_commands_use_same_consent_gateway(self):
        self.app.command(self.token,'Хочу починить велосипед')
        preview=self.app.command(self.token,'Составить план')
        self.assertFalse(preview['saved'])
        result=self.app.command(self.token,'Подтверждаю сохранение',preview_id=preview['preview_id'])
        self.assertTrue(result['saved'])
        self.assertEqual(len(self.app.today(self.token)['cases']),1)
        self.app.command(self.other,'не сохранять')
        self.assertEqual(self.app.today(self.other)['cases'],[])

    def test_metadata_identifiers_never_resemble_payment_or_phone_numbers(self):
        import re
        for _ in range(30):
            draft=self.draft()
            self.assertRegex(draft['preview_id'],r'^[a-z]{32}$')
        p=self.draft()
        self.assertEqual(self.app.confirm(self.token,p['preview_id'])['version'],1)

    def test_diary_is_not_semantic_or_legacy_memory_or_need(self):
        preview=self.draft('SYNTHETIC_DIARY_ONLY_ABC','diary')
        value=self.app.confirm(self.token,preview['preview_id'])
        uid=self.web.session(self.token)[0]
        self.assertEqual(self.web.store.all_memory(uid),{})
        with self.web.store._connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM blago_needs WHERE blago_user_id=?',(uid,)).fetchone()[0],0)
        self.assertEqual(PersonalRuntime(self.web).today(self.token)['cases'][0],value)
        self.assertEqual(self.app.confirm(self.token,preview['preview_id']),value)
        p=self.draft('Исправленная дневниковая запись','diary',case_id=value['id'],expected_version=1)
        updated=self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(updated['version'],2)
        self.assertEqual(self.web.store.all_memory(uid),{})
        self.app.withdraw(self.token,value['id'],2)
        self.assertEqual(self.app.today(self.token)['cases'],[])

    def test_diary_withdrawal_survives_old_backup(self):
        from xblago.core.privacy_maintenance import restore
        preview=self.draft('SYNTHETIC_OLD_DIARY_ABC','diary')
        value=self.app.confirm(self.token,preview['preview_id'])
        uid=self.web.session(self.token)[0]
        backup=self.web.store.backup_database()
        self.app.withdraw(self.token,value['id'],1)
        recovered=restore(backup,Path(os.environ['XBLAGO_SECURITY_JOURNAL_DIR']))
        self.assertEqual(recovered.recent_history(uid,100),())
        self.assertEqual(recovered.all_memory(uid),{})

    def test_missing_original_turn_is_unknown_not_invented_provenance(self):
        value=self.app.confirm(self.token,self.draft('Хочу починить велосипед')['preview_id'])
        uid=self.web.session(self.token)[0]
        self.web.store.clear_history(uid)
        case=self.app.today(self.token)['cases'][0]
        self.assertEqual(case['text'],value['text'])
        self.assertEqual(case['source_state'],'UNKNOWN')
        self.assertIsNone(case['source_turn_id'])
        self.assertIsNone(case['source_text'])
