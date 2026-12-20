"""Exact consent target, recovery, source validation and tab-local ephemeral context.

Canonical IdentityRuntime, PrivacyControl and real SQLite; no in-memory storage doubles.
"""
import copy
import unittest
from unittest.mock import patch

from tests import test_personal02 as fixture
from tests import test_personal021 as prior
from tests.test_personal021 import costs
from tools.personal02.runtime import PersonalRuntime, Rejected


class Personal023Tests(unittest.TestCase):
    setUp = fixture.Personal02Tests.setUp
    tearDown = fixture.Personal02Tests.tearDown
    snapshot = prior.Personal021Tests.snapshot

    def draft(self, text='Первый текст', choice='plan', tab='tab', revision=0, **kw):
        return self.app.prepare(self.token, text, choice, editor_id=tab, editor_revision=revision, **kw)

    def command(self, p, token=None):
        return self.app.command(token or self.token, 'Подтверждаю сохранение', editor_id='tab', preview_id=p['preview_id'])

    def test_unbound_command_cannot_write_even_one_active_preview(self):
        self.draft()
        before = self.snapshot()
        with self.assertRaises(Rejected): self.app.command(self.token, 'Подтверждаю сохранение', editor_id='tab')
        self.assertEqual(self.snapshot(), before)

    def test_canceled_target_does_not_confirm_successor(self):
        first = self.draft()
        self.app.cancel(self.token, first['preview_id'])
        second = self.draft('Вторая запись', 'diary')
        before = self.snapshot()
        with self.assertRaises(Rejected): self.command(first)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.command(second)['case']['text'], second['text'])

    def test_edited_target_requires_new_explicit_confirmation(self):
        first = self.draft()
        edit = self.app.begin_edit(self.token, first['preview_id'])
        second = self.app.preview_edit(self.token, edit['edit_id'], 'Исправлено', edit['editor_revision'])
        before = self.snapshot()
        with self.assertRaises(Rejected): self.command(first)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.command(second)['case']['text'], 'Исправлено')

    def test_recover_lost_create_then_explicit_confirm_and_replay(self):
        self.app.command(self.token, 'Велосипед', editor_id='tab')
        p = self.app.command(self.token, 'Составить план', editor_id='tab')
        before = self.snapshot()
        with self.assertRaises(Rejected): self.app.command(self.token, 'Подтверждаю сохранение', editor_id='tab')
        r = self.app.recover_preview(self.token, editor_id='tab', editor_revision=0)
        self.assertEqual(r['previews'], [p])
        self.assertEqual(before, self.snapshot())
        saved = self.command(r['previews'][0])['case']
        after = self.snapshot()
        self.assertEqual(self.command(p)['case'], saved)
        self.assertEqual(self.snapshot(), after)
        self.assertEqual(len(self.app.today(self.token)['cases']), 1)

    def test_no_recovery_across_editor_owner_or_session(self):
        self.draft()
        self.assertEqual(self.app.recover_preview(self.token, editor_id='other-tab', editor_revision=0)['previews'], [])
        self.assertEqual(self.app.recover_preview(self.other, editor_id='tab', editor_revision=0)['previews'], [])
        new_token = self.web.new_session(self.web.session(self.token)[0])[0]
        self.assertEqual(self.app.recover_preview(new_token, editor_id='tab', editor_revision=0)['previews'], [])

    def test_recovery_checks_context_fence_before_disclosing_private_text(self):
        p = self.draft('Частный текст до изменения контекста')
        uid = self.web.session(self.token)[0]
        with self.web.store._locked_transaction() as db:
            db.execute('UPDATE context_versions SET revision=revision+1 WHERE blago_user_id=?', (uid,))
        self.assertEqual(self.app.recover_preview(self.token, editor_id='tab', editor_revision=0)['previews'], [])
        with self.assertRaises(Rejected): self.command(p)

    def test_delayed_prepare_command_is_fenced_after_cancel_even_without_a_reply(self):
        self.app.command(self.token, 'Временная реплика', editor_id='tab', editor_revision=0)
        self.app.advance_editor(self.token, 'tab', 0)
        with self.assertRaises(Rejected):
            self.app.command(self.token, 'Составить план', editor_id='tab', editor_revision=0)
        self.assertEqual(self.app.today(self.token)['cases'], [])

    def test_exact_command_session_editor_and_expiry_guards(self):
        with patch('tools.personal02.runtime.time.monotonic', return_value=100): p = self.draft()
        before = self.snapshot()
        with self.assertRaises(Rejected): self.command(p, self.other)
        with self.assertRaises(Rejected): self.app.command(self.token, 'Подтверждаю сохранение', editor_id='other', preview_id=p['preview_id'])
        with patch('tools.personal02.runtime.time.monotonic', return_value=1000):
            with self.assertRaises(Rejected): self.command(p)
        self.assertEqual(before, self.snapshot())

    def test_commit_before_cancel_and_restart_retry_never_duplicates(self):
        p = self.draft()
        saved = self.command(p)['case']
        self.assertEqual(self.app.cancel(self.token, p['preview_id'])['case'], saved)
        self.app = PersonalRuntime(self.web)
        before = self.snapshot()
        self.assertEqual(self.command(p)['case'], saved)
        self.assertEqual(before, self.snapshot())

    def test_committed_command_replay_does_not_confirm_next_draft(self):
        first = self.draft()
        saved = self.command(first)['case']
        second = self.draft('Следующая запись', 'diary')
        before = self.snapshot()
        self.assertEqual(self.command(first)['case'], saved)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.app.preview_status(self.token, second['preview_id'])['state'], 'ACTIVE')
        self.assertEqual(self.command(second)['case']['text'], 'Следующая запись')

    def test_command_cancel_both_delivery_orders(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        for winner in ('cancel', 'command'):
            p = self.draft('Проверка порядка доставки')
            before = self.snapshot()
            ready = Event()
            def first():
                with self.app.lock:
                    result = self.app.cancel(self.token, p['preview_id']) if winner == 'cancel' else self.command(p)
                    ready.set()
                    return result
            def second():
                self.assertTrue(ready.wait(10))
                try: return self.command(p) if winner == 'cancel' else self.app.cancel(self.token, p['preview_id'])
                except Rejected: return '409'
            with ThreadPoolExecutor(2) as pool:
                a, b = pool.submit(first), pool.submit(second)
                actual, late = a.result(), b.result()
            if winner == 'cancel':
                self.assertEqual(late, '409')
                self.assertEqual(before, self.snapshot())
            else:
                self.assertEqual(late['state'], 'COMMITTED')
                self.assertEqual(late['case'], actual['case'])

    def test_expense_recalculation_and_removal_cannot_retarget_old_command(self):
        c = self.app.confirm(self.token, self.draft()['preview_id'])
        for action in ('replace', 'remove'):
            first = self.draft('Результат', 'result', case_id=c['id'], expected_version=c['version'], economics=costs())
            self.app.advance_editor(self.token, 'tab', 0)
            second = self.draft('Новый результат', 'result', revision=1, case_id=c['id'], expected_version=c['version'],
                                economics=costs('500') if action == 'replace' else None, economics_action=action)
            before = self.snapshot()
            with self.assertRaises(Rejected): self.command(first)
            self.assertEqual(before, self.snapshot())
            saved = self.command(second)['case']
            self.assertEqual(saved['version'], c['version'] + 1)
            if action == 'replace':
                self.assertEqual({k: saved['economics'][k] for k in ('expenses', 'estimated_saving', 'budget_remaining', 'work_minutes')},
                                 {'expenses': '520', 'estimated_saving': '2480', 'budget_remaining': '480', 'work_minutes': 40})
            else: self.assertIsNone(saved['economics'])
            c = saved
            self.app = PersonalRuntime(self.web)

    def test_placeholder_sources_rejected_for_all_known_amounts(self):
        c = self.app.confirm(self.token, self.draft()['preview_id'])
        for field in ('alternative', 'allocated_budget', 0, 1):
            for source in ('UNKNOWN:part', 'UNKNOWN:model', ' unknown:source ', 'UNKNOWN', ''):
                data = costs()
                item = data[field] if isinstance(field, str) else data['expenses'][field]
                item['source'] = source
                before = self.snapshot()
                with self.assertRaises(ValueError):
                    self.draft('Без источника', 'result', case_id=c['id'], expected_version=1, economics=data)
                self.assertEqual(before, self.snapshot())

    def test_unknown_amount_known_or_unknown_source_remains_unknown(self):
        c = self.app.confirm(self.token, self.draft()['preview_id'])
        for field in ('alternative', 'allocated_budget', 0, 1):
            data = costs()
            item = data[field] if isinstance(field, str) else data['expenses'][field]
            item['value'] = None
            for source in ('fictional-known-source', 'UNKNOWN:source'):
                item['source'] = source
                p = self.draft('Неизвестная сумма', 'result', case_id=c['id'], expected_version=1, economics=copy.deepcopy(data))
                if field == 'allocated_budget': self.assertEqual(p['economics']['budget_remaining'], 'UNKNOWN')
                elif field == 'alternative': self.assertIsNone(p['economics']['estimated_saving'])
                else: self.assertIsNone(p['economics']['expenses'])

    def test_two_tabs_never_implicitly_compose_each_others_conversation(self):
        self.app.command(self.token, 'Велосипед', editor_id='one')
        self.app.command(self.token, 'Вернуть книгу', editor_id='two')
        one = self.app.command(self.token, 'Составить план', editor_id='one')
        two = self.app.command(self.token, 'Составить план', editor_id='two')
        self.assertEqual(one['text'], 'Велосипед')
        self.assertEqual(two['text'], 'Вернуть книгу')
        self.app.command(self.token, 'не запоминай', editor_id='one')
        for tab in ('one', 'two'):
            with self.assertRaises(Rejected): self.app.command(self.token, 'Составить план', editor_id=tab)
        self.assertEqual(self.app.today(self.token)['cases'], [])
