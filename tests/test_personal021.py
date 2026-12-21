"""Consent/economics regression on real SQLite, privacy journal and Identity sessions."""
import copy
import os
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import unittest
from tests import test_personal02 as fixture
from tools.personal02.runtime import PersonalRuntime, Rejected


def costs(part='400'):
    return {'alternative':{'value':'3000','source':'fictional-quote'},
            'allocated_budget':{'value':'1000','source':'fictional-allocation'},
            'expenses':[{'value':part,'source':'fictional-part'},{'value':'20','source':'fictional-model'}],
            'work_minutes':40,'expenses_complete':True}

class Personal021Tests(unittest.TestCase):
    setUp=fixture.Personal02Tests.setUp
    tearDown=fixture.Personal02Tests.tearDown
    draft=fixture.Personal02Tests.draft
    def save(self,text='Ремонт велосипеда',choice='plan'):
        return self.app.confirm(self.token,self.draft(text,choice)['preview_id'])
    def result(self):
        c=self.save()
        p=self.app.prepare(self.token,'Результат ремонта','result',c['id'],c['version'],economics=costs())
        return self.app.confirm(self.token,p['preview_id'])
    def snapshot(self):
        uid=self.web.session(self.token)[0]
        with self.web.store._connect() as db:
            return {t:[tuple(r) for r in db.execute('SELECT * FROM '+t+' WHERE blago_user_id=?',(uid,))] for t in ('memory_facts','semantic_memory','dialogue_turns','blago_needs')}
    def test_cancel_exact_preview_without_message_for_diary_plan_and_result(self):
        for kind in ('diary','plan','result'):
            with self.subTest(kind=kind):
                c=self.save(choice=kind) if kind!='result' else self.result()
                self.token=self.web.new_session(self.web.session(self.token)[0])[0]
                p=self.app.prepare(self.token,'Не сохранять эту правку',kind,c['id'],c['version'])
                before=self.snapshot()
                self.assertEqual(self.app.cancel(self.token,p['preview_id'])['state'],'CANCELED')
                self.assertEqual(self.app.cancel(self.token,p['preview_id'])['state'],'CANCELED')
                with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
                with self.assertRaises(Rejected):self.app.command(self.token,'Подтверждаю сохранение')
                self.assertEqual(before,self.snapshot())
    def test_two_diary_commands_and_lost_confirmation_response(self):
        for text in ('Дневник один','Дневник два'):
            self.app.command(self.token,text)
            p=self.app.command(self.token,'Оставить в дневнике')
            saved=self.app.command(self.token,'Подтверждаю сохранение',preview_id=p['preview_id'])['case']
            self.assertEqual(self.app.confirm(self.token,p['preview_id']),saved)
        self.assertEqual(len(self.app.today(self.token)['cases']),2)
        with self.assertRaises(Rejected):self.app.command(self.token,'Подтверждаю сохранение')
        self.assertEqual(len(self.app.today(self.token)['cases']),2)
    def test_expiry_checked_before_read_and_inclusive_at_900(self):
        for delta in (899,900,901):
            for command in ('Оставить в дневнике','Составить план'):
                self.app=PersonalRuntime(self.web)
                with patch('tools.personal02.runtime.time.monotonic',return_value=100):
                    self.app.command(self.token,'Временный текст без сохранения')
                with patch('tools.personal02.runtime.time.monotonic',return_value=100+delta):
                    if delta<900:self.assertIn('preview_id',self.app.command(self.token,command))
                    else:
                        with self.assertRaises(Rejected):self.app.command(self.token,command)
        self.assertEqual(self.app.today(self.token)['cases'],[])
    def test_preview_expiry_inclusive_and_no_write(self):
        for delta in (899,900,901):
            with patch('tools.personal02.runtime.time.monotonic',return_value=100):p=self.draft()
            before=self.snapshot()
            with patch('tools.personal02.runtime.time.monotonic',return_value=100+delta):
                if delta<900:self.app.confirm(self.token,p['preview_id'])
                else:
                    with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
                    self.assertEqual(before,self.snapshot())
    def test_text_only_preserves_whole_economics_and_date(self):
        c=self.result();original=copy.deepcopy(c['economics'])
        p=self.app.prepare(self.token,'Исправлено только описание','result',c['id'],c['version'])
        self.assertEqual(p['economics'],original)
        saved=self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(saved['economics'],original)
        self.assertEqual(PersonalRuntime(self.web).today(self.token)['cases'][0]['economics'],original)
    def test_replacing_costs_invalidates_old_confirmation_and_editor_revision(self):
        c=self.save()
        old=self.app.prepare(self.token,'Готово','result',c['id'],1,economics=costs(),editor_id='tab-a',editor_revision=0)
        self.app.advance_editor(self.token,'tab-a',0)
        with self.assertRaises(Rejected):self.app.confirm(self.token,old['preview_id'])
        with self.assertRaises(Rejected):self.app.command(self.token,'Подтверждаю сохранение',editor_id='tab-a')
        with self.assertRaises(Rejected):self.app.prepare(self.token,'Готово','result',c['id'],1,economics=costs(),editor_id='tab-a',editor_revision=0)
        new=self.app.prepare(self.token,'Готово','result',c['id'],1,economics=costs('500'),editor_id='tab-a',editor_revision=1)
        r=self.app.confirm(self.token,new['preview_id'])['economics']
        self.assertEqual((r['expenses'],r['estimated_saving'],r['budget_remaining'],r['work_minutes']),('520','2480','480',40))
        self.assertEqual(r['alternative']['amount'],'3000')
        self.assertEqual(r['dedicated_budget_before']['amount'],'1000')
        self.assertEqual([x['amount']for x in r['expense_lines']],['500','20'])
    def test_new_case_has_no_inherited_inputs_and_unknown_is_not_zero(self):
        a=self.result();b=self.save('Отнести книгу в библиотеку')
        p=self.app.prepare(self.token,'Книга возвращена','result',b['id'],1)
        self.assertIsNone(p['economics'])
        self.assertIsNone(p['economics_inputs'])
        inp=costs();inp['expenses'][0]['value']=None
        p=self.app.prepare(self.token,'Результат с неизвестной ценой','result',b['id'],1,economics=inp)
        self.assertIsNone(p['economics']['expenses'])
        self.assertIsNone(p['economics']['estimated_saving'])
        self.assertEqual(p['economics']['budget_remaining'],'UNKNOWN')

    def test_cancel_confirm_both_orders_and_lost_response(self):
        for kind in ('diary','plan','result'):
            for first in ('cancel','confirm'):
                with self.subTest(kind=kind,first=first):
                    c=self.save(choice=kind) if kind!='result' else self.result()
                    p=self.app.prepare(self.token,'Поправка для проверки гонки',kind,c['id'],c['version'])
                    before=self.snapshot();ready=Event()
                    def win():
                        with self.app.lock:
                            r=self.app.cancel(self.token,p['preview_id']) if first=='cancel' else self.app.confirm(self.token,p['preview_id'])
                            ready.set();return r
                    def lose():
                        ready.wait(5)
                        try:return self.app.confirm(self.token,p['preview_id']) if first=='cancel' else self.app.cancel(self.token,p['preview_id'])
                        except Rejected:return '409'
                    with ThreadPoolExecutor(2) as pool:
                        a=pool.submit(win);b=pool.submit(lose);winner,loser=a.result(),b.result()
                    if first=='cancel':
                        self.assertEqual(loser,'409');self.assertEqual(self.snapshot(),before)
                        self.assertEqual(self.app.cancel(self.token,p['preview_id'])['state'],'CANCELED')
                    else:
                        self.assertEqual(loser['state'],'COMMITTED')
                        self.assertEqual(loser['case'],winner)
                        self.assertEqual(self.app.confirm(self.token,p['preview_id']),winner)

    def test_ambiguous_choice_does_not_save_until_explicit_selection(self):
        one=self.draft('Первый текст','diary');two=self.draft('Второй текст','diary')
        before=self.snapshot();r=self.app.command(self.token,'Подтверждаю сохранение')
        self.assertTrue(r['selection_required'])
        self.assertEqual({x['text']for x in r['previews']},{'Первый текст','Второй текст'})
        self.assertEqual(before,self.snapshot())
        self.app.confirm(self.token,two['preview_id'])
        with self.assertRaises(Rejected):self.app.confirm(self.token,one['preview_id'])

    def test_expired_conversation_cannot_extend_lifetime_through_preview(self):
        with patch('tools.personal02.runtime.time.monotonic',return_value=100):self.app.command(self.token,'Временная реплика')
        with patch('tools.personal02.runtime.time.monotonic',return_value=999):p=self.app.command(self.token,'Оставить в дневнике')
        with patch('tools.personal02.runtime.time.monotonic',return_value=1000):
            with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
        self.assertEqual(self.app.today(self.token)['cases'],[])

    def test_remove_economics_is_separate_explicit_action(self):
        c=self.result()
        p=self.app.prepare(self.token,'Только текст','result',c['id'],c['version'],economics=None)
        self.assertEqual(p['economics'],c['economics'])
        p=self.app.prepare(self.token,'Удалить расчёт по моему решению','result',c['id'],c['version'],economics_action='remove')
        self.assertIsNone(p['economics'])
        self.assertEqual(self.app.today(self.token)['cases'][0]['economics'],c['economics'])
        self.assertIsNone(self.app.confirm(self.token,p['preview_id'])['economics'])

    def test_inputs_changes_each_need_new_authorization_and_unknowns(self):
        c=self.save()
        for field in ('amount','source','minutes','complete','text'):
            p=self.app.prepare(self.token,'Результат','result',c['id'],1,economics=costs(),editor_id=field,editor_revision=0)
            self.app.advance_editor(self.token,field,0)
            self.assertEqual(self.app.advance_editor(self.token,field,0)['editor_revision'],1)
            with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
            data=costs();text='Результат'
            if field=='amount':data['expenses'][0]['value']='500'
            if field=='source':data['expenses'][0]['source']='corrected-source'
            if field=='minutes':data['work_minutes']=50
            if field=='complete':data['expenses_complete']=False
            if field=='text':text='Исправленный результат'
            new=self.app.prepare(self.token,text,'result',c['id'],1,economics=data,editor_id=field,editor_revision=1)
            self.assertEqual(new['economics_inputs'],data)
            self.assertEqual(new['text'],text)
        unknown=costs();unknown['expenses_complete']=False
        p=self.app.prepare(self.token,'Неполные расходы','result',c['id'],1,economics=unknown)
        self.assertIsNone(p['economics']['expenses'])
        self.assertEqual(p['economics']['budget_remaining'],'UNKNOWN')

    def test_deleted_case_absent_in_all_three_stores_after_old_restore(self):
        from xblago.core.privacy_maintenance import restore
        c=self.result();uid=self.web.session(self.token)[0]
        backup=self.web.store.backup_database();self.app.withdraw(self.token,c['id'],c['version'])
        recovered=restore(backup,Path(os.environ['XBLAGO_SECURITY_JOURNAL_DIR']))
        self.assertEqual(recovered.all_memory(uid),{})
        self.assertEqual(recovered.recent_history(uid,100),())
        with recovered._connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM blago_needs WHERE blago_user_id=?',(uid,)).fetchone()[0],0)

    def test_retired_receipts_contain_no_private_text_or_inputs(self):
        p=self.draft('PRIVATE_SYNTHETIC_ABC','diary');self.app.cancel(self.token,p['preview_id'])
        self.assertNotIn(p['preview_id'],self.app.pending)
        self.assertFalse('PRIVATE_SYNTHETIC_ABC' in str(self.app.receipts),'Receipt retained private payload')
