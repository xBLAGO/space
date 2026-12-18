"""Consent gateway over canonical memory, private needs and dialogue pairs.
No new tables, identity, Help state machine, financial ledger or UEL stream.
"""
import json
import os
import secrets
import time
from dataclasses import asdict
from datetime import datetime, timezone
from threading import RLock

from xblago.core.messages import ConversationTurn
from xblago.core.memory import is_sensitive_memory
from tools.personal_economy_lab import repair_example
from tools.personal_economy import SourcedAmount, estimate_case

PREFIX = 'personal02:'

class Rejected(ValueError):
    pass

class PersonalRuntime:
    def __init__(self, web):
        if os.getenv('BLAGO_PERSONAL02') != 'synthetic-only':
            raise Rejected('Personal MVP is OFF; synthetic-only is required')
        self.web, self.store = web, web.store
        self.pending = {}
        self.conversations = {}
        self.conversation_times = {}
        self.lock = RLock()

    def _identity(self, token):
        return self.web.session(token)[0]

    def _version(self, db, uid):
        row = db.execute('SELECT revision,epoch FROM context_versions WHERE blago_user_id=?', (uid,)).fetchone()
        return tuple(row) if row else None

    def _cases(self, uid):
        cases={k[len(PREFIX):]:v for k,v in self.store.all_memory(uid).items() if k.startswith(PREFIX)}
        with self.store._connect() as db:
            for value in cases.values():
                source=db.execute('SELECT text FROM dialogue_turns WHERE id=? AND blago_user_id=?',(value.get('source_turn_id'),uid)).fetchone()
                if not source or source[0]!=value.get('source_text'):
                    value.update(source_state='UNKNOWN',source_turn_id=None,source_text=None)
            rows=db.execute("SELECT u.id,u.text,a.text AS receipt FROM lifecycle_history_pairs p JOIN dialogue_turns u ON u.id=p.user_turn JOIN dialogue_turns a ON a.id=p.assistant_turn WHERE u.blago_user_id=? AND a.blago_user_id=? AND a.text LIKE 'PERSONAL02_DIARY %' ORDER BY u.id",(uid,uid)).fetchall()
        for row in rows:
            try:
                value=json.loads(row['receipt'][len('PERSONAL02_DIARY '):])
                if value['kind']!='diary' or value['source_turn_id']!=row['id']:raise ValueError()
                if value['id'] in cases and cases[value['id']]['kind']!='diary':raise ValueError()
                value.update(text=row['text'],source_text=row['text'])
                if value['version']>cases.get(value['id'],{}).get('version',0):cases[value['id']]=value
            except (ValueError,TypeError,KeyError) as exc:
                raise Rejected('UNKNOWN_RECOVERY: исходная запись дневника недоступна') from exc
        return cases

    def today(self, token):
        with self.store._locked_transaction():
            uid = self._identity(token)
            return {'mode': 'SYNTHETIC · LOCAL · NO EXTERNAL PROVIDER',
                    'cases': list(self._cases(uid).values()),
                    'provider': 'LOCAL_RULES_NOT_LIVE_LLM'}

    def prepare(self, token, text, choice, case_id=None, expected_version=None, economics=None):
        uid = self._identity(token)
        with self.lock:
            expired=[k for k,t in self.conversation_times.items() if time.monotonic()-t>900]
            for k in expired:
                self.conversation_times.pop(k,None);self.conversations.pop(k,None)
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
            raise Rejected('Введите от 1 до 4000 символов')
        if choice == 'discard' or 'не запоминай' in text.casefold():
            self.conversations.pop((uid,token),None)
            with self.lock:
                self.pending = {k:v for k,v in self.pending.items() if v['uid'] != uid}
            return {'saved': False, 'reply': 'Не сохраняю. Сообщение не передаётся внешней модели.'}
        if choice == 'talk':
            with self.lock:
                k=(uid,token)
                if k not in self.conversations and len(self.conversations)>=128:raise Rejected('Лимит временных разговоров')
                self.conversation_times[k]=time.monotonic()
                conversation=self.conversations.setdefault(k,[])
                if sum(map(len,conversation))+len(text)>4000:
                    raise Rejected('Лимит временного разговора; сохраните выбранное или отмените')
                conversation.append(text)
                replies=[
                    'Что именно неисправно у велосипеда? Лимит бюджета учитываю как ваше ограничение, не как выделенные деньги.',
                    'Какие инструменты у вас уже есть? Есть ли опыт ремонта? Можно ответить «не знаю».',
                    'Варианты: осмотреть цепь самостоятельно при наличии опыта и инструментов либо попросить помощь. Наличие деталей, цена и время: UNKNOWN. Перед работой проверьте безопасность; непроверенный велосипед пока не используйте.',
                    'Ближайший выполнимый шаг — уточнить состояние цепи и необходимые инструменты. Выберите «Составить план», чтобы просмотреть и отдельно подтвердить личную запись.'
                ]
                return {'saved':False,'reply':replies[min(len(conversation)-1,3)]}
        if choice == 'plan' and not case_id:
            with self.lock:
                previous=self.conversations.get((uid,token),[])
                if previous:text='\n'.join(previous+([text] if not previous or text!=previous[-1] else []))
        if choice not in ('diary', 'plan', 'result'):
            raise Rejected('Выберите способ обработки')
        with self.store._locked_transaction() as db:
            fence = self._version(db, uid)
            current = self._cases(uid).get(str(case_id)) if case_id else None
            if case_id and (not current or current['version'] != expected_version):
                raise Rejected('409: версия изменилась; обновите Сегодня')
        if current and ((choice=='diary') != (current['kind']=='diary')):
            raise Rejected('Переход между дневником и памятью требует отдельного согласия')
        if choice == 'result' and not current:
            raise Rejected('Результат требует существующего плана')
        estimate = None
        if economics is not None:
            if choice != 'result' or not isinstance(economics, dict):
                raise Rejected('Расчёт доступен только для подтверждаемого результата')
            def amount(name):
                item = economics.get(name)
                if item is None:return None
                if not isinstance(item,dict) or set(item) != {'value','source'}:
                    raise Rejected('Каждая сумма требует значение и источник')
                return SourcedAmount(item['source'],item['value'],'RUB')
            expenses = economics.get('expenses')
            if expenses is not None:
                if not isinstance(expenses,list) or len(expenses)>30:raise Rejected('Некорректные расходы')
                expenses=tuple(SourcedAmount(e['source'],e['value'],'RUB') for e in expenses)
            at=int(time.time())
            estimate=json.loads(json.dumps(asdict(estimate_case(currency='RUB',
                alternative=amount('alternative'),income_lines=None,expense_lines=expenses,
                dedicated_budget_before=amount('allocated_budget'),work_minutes=economics.get('work_minutes'),
                effective_at=at,now=at,rate_engine=None)),default=str))
            estimate['ai_attributable_saving']='UNKNOWN'
            estimate['budget_remaining']='UNKNOWN'
            if estimate['expenses'] is not None and economics.get('allocated_budget'):
                from decimal import Decimal
                estimate['budget_remaining']=str(Decimal(economics['allocated_budget']['value'])-Decimal(estimate['expenses']))
        # IDs contain letters only: numeric runs in hex IDs can resemble phone/card numbers
        # to the unchanged canonical sensitive-memory filter. This is metadata, not content.
        ident = ''.join(secrets.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(32))
        advice = ('Что именно неисправно? Какие инструменты у вас уже есть и что вы умеете? '
                  'После уточнения можно сравнить самостоятельный ремонт и помощь другого человека. '
                  'Цена деталей, наличие инструментов и срок работ: UNKNOWN. '
                  'Ближайший шаг: описать неисправность. Упомянутый лимит не означает выделенные средства.')
        if choice == 'diary':
            advice = 'Личная дневниковая запись; не создаёт публикацию, обязательство или ресурс.'
        draft = dict(uid=uid, session=token, text=text, choice=choice, fence=fence,
                     case_id=case_id or ident, expected_version=expected_version,
                     expires=time.monotonic()+900, reply=advice, economics=estimate)
        with self.lock:
            self.pending = {k:v for k,v in self.pending.items() if v['expires'] > time.monotonic()}
            if len(self.pending) >= 128:
                raise Rejected('Слишком много черновиков; отмените лишние')
            self.pending[ident] = draft
        return {'preview_id': ident, 'text': text, 'reply': advice,
                'economics': estimate, 'audience': 'Только я', 'provider': 'Не передаётся', 'saved': False,
                'notice': 'До подтверждения — только оперативная память. После перезапуска черновик исчезнет.'}

    def command(self, token, text):
        """Explicit text commands and buttons converge on the same domain methods."""
        uid=self._identity(token)
        command=text.strip().casefold()
        if command=='подтверждаю сохранение':
            with self.lock:
                drafts=[k for k,v in self.pending.items() if v['uid']==uid and v['session']==token and v['expires']>time.monotonic()]
            if len(drafts)!=1:raise Rejected('Уточните один действующий предпросмотр')
            return {'saved':True,'case':self.confirm(token,drafts[0]),'reply':'Сохранено по явной команде'}
        choices={'не сохранять':'discard','оставить в дневнике':'diary','составить план':'plan'}
        if command in choices:
            with self.lock:previous=list(self.conversations.get((uid,token),[]))
            if not previous and command!='не сохранять':raise Rejected('Сначала сообщите, что хотите сохранить')
            source='\n'.join(previous) or 'Не сохранять'
            # prepare(plan) already assembles the current conversation.
            if command=='составить план' and previous:source=previous[-1]
            return self.prepare(token,source,choices[command])
        return self.prepare(token,text,'talk')

    def confirm(self, token, preview_id):
        uid = self._identity(token)
        with self.lock:
            draft = self.pending.get(preview_id)
            if not draft or draft['uid'] != uid or draft['session'] != token or draft['expires'] < time.monotonic():
                raise Rejected('409: предпросмотр недоступен')
            key = PREFIX + draft['case_id']
            with self.store._locked_transaction() as db:
                current = self._cases(uid).get(draft['case_id'])
                # A committed operation may be retried; never duplicate costs/history.
                if current and current.get('operation') == preview_id:
                    return current
                if self._version(db,uid) != draft['fence']:
                    raise Rejected('409: контекст изменился; нужен новый предпросмотр')
                if current and current['version'] != draft['expected_version']:
                    raise Rejected('409: версия изменилась')
                value = dict(current or {})
                value.update(id=draft['case_id'], version=(current or {}).get('version',0)+1,
                             text=draft['text'], kind=draft['choice'], operation=preview_id,
                             updated_at=datetime.now(timezone.utc).isoformat(),
                             status='done' if draft['choice']=='result' else 'open',
                             provenance='SELF_DECLARED', audience='private')
                if draft['choice']=='result':value['economics']=draft['economics']
                if draft['choice']=='diary' and is_sensitive_memory('diary',draft['text']):
                    raise Rejected('Не сохранено: действующая политика отклонила содержимое')
                before = db.execute('SELECT COALESCE(MAX(id),0) FROM dialogue_turns').fetchone()[0]
                self.store.append_exchange(uid, (ConversationTurn(role='user',text=draft['text']),
                    ConversationTurn(role='assistant',text='Подтверждено участником: '+draft['reply'])), channel='web')
                ids = [r[0] for r in db.execute('SELECT id FROM dialogue_turns WHERE blago_user_id=? AND id>? ORDER BY id',(uid,before))]
                value['source_turn_id'] = ids[0]
                value['source_text'] = draft['text']
                value['history_ids'] = (current or {}).get('history_ids',[]) + ids
                if draft['choice'] != 'diary':
                    db.execute("INSERT INTO blago_needs VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET description=excluded.description,status=excluded.status",
                        (value['id'],uid,'Личное дело',draft['text'],'private',value['status'],value['updated_at']))
                if draft['choice']=='diary':
                    receipt={k:v for k,v in value.items() if k not in ('text','source_text')}
                    db.execute('UPDATE dialogue_turns SET text=? WHERE id=? AND blago_user_id=?',
                        ('PERSONAL02_DIARY '+json.dumps(receipt,ensure_ascii=False),ids[1],uid))
                else:
                    try:self.store.set_memory(uid,key,value)
                    except ValueError as exc:raise Rejected('Не сохранено: действующая политика памяти отклонила запись') from exc
                db.execute('UPDATE context_versions SET revision=revision+1 WHERE blago_user_id=?',(uid,))
                self.conversations.pop((uid,token),None)
                return value

    def withdraw(self, token, case_id, version):
        uid = self._identity(token)
        with self.store._locked_transaction() as db:
            key = PREFIX + case_id
            value = self._cases(uid).get(case_id)
            if not value or value['version'] != version:
                raise Rejected('409: версия изменилась')
            for turn_id in value['history_ids']:
                db.execute('DELETE FROM lifecycle_history_pairs WHERE user_turn=? OR assistant_turn=?',(turn_id,turn_id))
                db.execute('DELETE FROM dialogue_turns WHERE id=? AND blago_user_id=?',(turn_id,uid))
            db.execute('DELETE FROM blago_needs WHERE id=? AND blago_user_id=?',(case_id,uid))
            self.store.delete_memory(uid,key)
        with self.lock:
            self.pending = {k:v for k,v in self.pending.items() if v['uid'] != uid}
            self.conversations = {k:v for k,v in self.conversations.items() if k[0] != uid}
        return {'withdrawn': True}

    @staticmethod
    def teaching_example():
        result = asdict(repair_example('1000'))
        return json.loads(json.dumps({'synthetic_example': True, 'case': result,
            'budget_remaining_rub': '580', 'ai_attributable_saving': 'UNKNOWN',
            'warning': 'Учебные цены и курс. Не доказательство экономии или вклада ИИ.'},default=str))
