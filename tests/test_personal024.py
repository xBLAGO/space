"""Calendar snapshots reuse private cases. Product time never changes security time."""
import copy
import os
from pathlib import Path
from datetime import datetime
import unittest
from unittest.mock import patch
from tests import test_personal02 as fixture
from tests.test_personal021 import costs
from tools.personal02.runtime import PersonalRuntime, Rejected

class Personal024Tests(unittest.TestCase):
    setUp=fixture.Personal02Tests.setUp
    tearDown=fixture.Personal02Tests.tearDown
    def set_time(self,at):
        self.at=datetime.fromisoformat(at)
        self.app.calendar_clock=lambda:self.at
    def plan(self,**kw):
        return self.app.prepare(self.token,'Выяснить причину роста расхода','plan',**kw)
    def save(self,p):return self.app.confirm(self.token,p['preview_id'])
    def cal(self,date='2026-12-23',zone='Europe/Moscow',step='Сравнить расход за два одинаковых периода'):
        return {'step':step,'date':date,'timezone':zone}
    def test_calendar_midnight_not_elapsed_day_and_read_only(self):
        self.set_time('2026-12-22T20:59:00+00:00')
        c=self.save(self.plan(calendar=self.cal()))
        self.assertEqual(self.app.today(self.token)['groups']['future'],[c['id']])
        self.set_time('2026-12-22T21:01:00+00:00')
        self.assertEqual(self.app.today(self.token)['groups']['today'],[c['id']])
        self.assertEqual(self.app.today(self.token)['cases'][0],c)
        self.assertEqual(self.app.today(self.other)['cases'],[])
    def test_calendar_boundaries_leap_dst_and_zones(self):
        for at,zone,expected in [('2026-12-31T23:59:00+00:00','UTC','2027-01-01'),('2028-02-28T23:59:00+00:00','UTC','2028-02-29'),('2028-02-29T23:59:00+00:00','UTC','2028-03-01'),('2026-03-28T23:30:00+00:00','Europe/Berlin','2026-03-30'),('2026-12-22T21:01:00+00:00','America/New_York','2026-12-23')]:
            with self.subTest(at=at,zone=zone):
                self.set_time(at)
                self.assertEqual(self.app.calendar_date(self.token,zone)['tomorrow'],expected)
    def test_overdue_future_undated_diary_and_completed_are_distinct(self):
        self.set_time('2026-12-25T10:00:00+00:00')
        a=self.save(self.plan(calendar=self.cal()))
        b=self.save(self.plan())
        d=self.save(self.app.prepare(self.token,'Дневник','diary'))
        g=self.app.today(self.token)['groups']
        self.assertEqual(g['overdue'],[a['id']]);self.assertEqual(g['undated'],[b['id']]);self.assertEqual(g['diary'],[d['id']])
        p=self.app.prepare(self.token,'Причину выяснил','result',case_id=a['id'],expected_version=1)
        self.save(p);g=self.app.today(self.token)['groups']
        self.assertEqual(g['overdue'],[]);self.assertEqual(g['completed'],[a['id']])
    def test_schedule_edit_snapshot_cas_cancel_and_receipt(self):
        self.set_time('2026-12-22T20:58:00+00:00')
        p=self.plan(calendar=self.cal(),editor_id='t',editor_revision=0)
        work=self.app.begin_edit(self.token,p['preview_id'])
        q=self.app.preview_edit(self.token,work['edit_id'],p['text'],work['editor_revision'],calendar=self.cal('2026-12-24'))
        with self.assertRaises(Rejected):self.save(p)
        c=self.save(q);self.assertEqual(c['calendar']['date'],'2026-12-24')
        self.assertEqual(self.save(q),c)
        self.assertEqual(len(self.app.today(self.token)['cases']),1)
    def test_text_and_date_change_preserve_economics_exactly(self):
        c=self.save(self.plan())
        p=self.app.prepare(self.token,'Результат','result',case_id=c['id'],expected_version=1,economics=costs())
        c=self.save(p);before=copy.deepcopy(c['economics'])
        p=self.app.prepare(self.token,'Исправлено','result',case_id=c['id'],expected_version=2,calendar=self.cal())
        c=self.save(p);self.assertEqual(c['economics'],before)
    def test_step_complete_keeps_goal_open_without_choosing_date(self):
        c=self.save(self.plan(calendar=self.cal()))
        c=self.save(self.plan(case_id=c['id'],expected_version=1,calendar=self.cal(None,step='')))
        self.assertEqual(c['status'],'open');self.assertEqual(c['calendar']['date'],None)
        self.assertIn(c['id'],self.app.today(self.token)['groups']['undated'])
        self.assertIsNone(c.get('economics'))
    def test_invalid_calendar_and_diary_do_not_write(self):
        for cal in [self.cal('2026-02-29'),self.cal(zone='Unknown/X'),self.cal(date='2026-12-23',step=''),dict(self.cal(),extra='x')]:
            with self.subTest(cal=cal),self.assertRaises(Rejected):self.plan(calendar=cal)
        with self.assertRaises(Rejected):self.app.prepare(self.token,'Дневник','diary',calendar=self.cal())
        self.assertEqual(self.app.today(self.token)['cases'],[])
    def test_calendar_does_not_extend_expiry_or_revive_deleted(self):
        self.app.clock=lambda:100
        self.set_time('2026-12-22T20:58:00+00:00');p=self.plan(calendar=self.cal())
        self.set_time('2026-12-22T21:01:00+00:00');self.app.clock=lambda:1000
        with self.assertRaises(Rejected):self.save(p)
        c=self.save(self.plan(calendar=self.cal()))
        self.app.withdraw(self.token,c['id'],c['version'])
        self.assertEqual(PersonalRuntime(self.web).today(self.token)['cases'],[])
    def test_general_advice_not_bicycle(self):
        p=self.app.prepare(self.token,'За электричество заплатил больше обычного','talk')
        self.assertNotIn('велосипед',p['reply'])
    def test_two_same_day_records_and_no_implicit_mutation(self):
        self.set_time('2026-12-22T21:01:00+00:00')
        a=self.save(self.plan(calendar=self.cal()));b=self.save(self.plan(calendar=self.cal()))
        expected=sorted([a,b],key=lambda c:c['id'])
        self.assertEqual(self.app.today(self.token)['groups']['today'],[c['id'] for c in expected])
        for order in ([a,b],[b,a]):
            with patch.object(self.app,'_cases',return_value={c['id']:c for c in order}):
                result=self.app.today(self.token)
                self.assertEqual(result['cases'],expected)
                self.assertEqual(result['groups']['today'],[c['id'] for c in expected])

    def test_calendar_withdrawal_survives_old_backup_all_projections(self):
        from xblago.core.privacy_maintenance import restore
        c=self.save(self.plan(calendar=self.cal()))
        backup=self.web.store.backup_database();uid=self.web.session(self.token)[0]
        self.app.withdraw(self.token,c['id'],1)
        recovered=restore(backup,Path(os.environ['XBLAGO_SECURITY_JOURNAL_DIR']))
        self.assertNotIn('personal02:'+c['id'],recovered.all_memory(uid))
        self.assertEqual(recovered.recent_history(uid,100),())
        with recovered._connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM blago_needs WHERE id=?',(c['id'],)).fetchone()[0],0)

    def test_calendar_text_edit_preserves_unconfirmed_economics_and_removal(self):
        c=self.save(self.plan())
        for action in ('replace','remove'):
            p=self.app.prepare(self.token,'Результат','result',case_id=c['id'],expected_version=c['version'],
                economics=costs() if action=='replace' else None,economics_action=action,editor_id=action,editor_revision=0)
            w=self.app.begin_edit(self.token,p['preview_id'])
            q=self.app.preview_edit(self.token,w['edit_id'],'Новая версия',w['editor_revision'],calendar=self.cal())
            self.assertEqual(q['economics'],p['economics']);self.assertEqual(q['economics_action'],action)
            c=self.save(q)
            self.assertEqual(c['calendar'],self.cal())

    def test_calendar_two_tabs_and_cancellation_remain_cas(self):
        c=self.save(self.plan(calendar=self.cal()))
        a=self.plan(case_id=c['id'],expected_version=1,calendar=self.cal('2026-12-24'),editor_id='a',editor_revision=0)
        b=self.plan(case_id=c['id'],expected_version=1,calendar=self.cal('2026-12-25'),editor_id='b',editor_revision=0)
        self.app.cancel(self.token,a['preview_id'])
        with self.assertRaises(Rejected):self.save(a)
        self.assertEqual(self.save(b)['calendar']['date'],'2026-12-25')
        with self.assertRaises(Rejected):self.save(a)

    def test_diary_edit_cannot_add_calendar_and_no_save_clears_step(self):
        p=self.app.prepare(self.token,'Дневник','diary',editor_id='d',editor_revision=0)
        w=self.app.begin_edit(self.token,p['preview_id'])
        with self.assertRaises(Rejected):self.app.preview_edit(self.token,w['edit_id'],'Дневник',w['editor_revision'],calendar=self.cal())
        marker='SYNTHETIC_CALENDAR_NO_SAVE_MARKER'
        p=self.plan(calendar=self.cal(step=marker))
        self.app.prepare(self.token,'не запоминай','discard')
        with self.assertRaises(Rejected):self.save(p)
        self.assertEqual(self.app.today(self.token)['cases'],[])
