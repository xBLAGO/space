"""Consent gateway over canonical memory, private needs and dialogue pairs.
No new tables, identity, Help state machine, financial ledger or UEL stream.
"""
import copy
import json
import os
import secrets
import time
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from threading import RLock

from xblago.core.messages import ConversationTurn
from xblago.core.memory import is_sensitive_memory
from tools.personal_economy_lab import repair_example
from tools.personal_economy import SourcedAmount, estimate_case

PREFIX = 'personal02:'

class Rejected(ValueError):
    pass

class PersonalRuntime:
    def __init__(self, web, clock=None, calendar_clock=None):
        if os.getenv('BLAGO_PERSONAL02') != 'synthetic-only':
            raise Rejected('Personal MVP is OFF; synthetic-only is required')
        self.web, self.store = web, web.store
        self.pending = {}
        self.editing = {}
        self.receipts = {}
        self.editors = {}
        self.calendar_clock = calendar_clock
        self.clock = clock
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
            # The projection order must not depend on SQLite's query plan or dict insertion.
            cases=sorted(self._cases(uid).values(),key=lambda c:c['id'])
            now=self._calendar_now()
            groups={k:[] for k in ('today','overdue','future','undated','completed','diary')}
            for c in cases:
                cal=c.get('calendar')
                if cal is not None:
                    if c.get('calendar_format')!='personal024-calendar-1':raise Rejected('UNKNOWN_RECOVERY: формат календаря неизвестен')
                    self._calendar(cal)
                if c['kind']=='diary':group='diary'
                elif c['status']=='done':group='completed'
                elif not cal or not cal.get('date'):group='undated'
                else:
                    local=now.astimezone(ZoneInfo(cal['timezone'])).date().isoformat()
                    group='today' if cal['date']==local else 'overdue' if cal['date']<local else 'future'
                groups[group].append(c['id'])
            by_id={c['id']:c for c in cases}
            for ids in groups.values():ids.sort(key=lambda ident:((by_id[ident].get('calendar') or {}).get('date') or '',ident))
            return {'mode': 'SYNTHETIC · LOCAL · NO EXTERNAL PROVIDER',
                    'groups':groups,'calendar_now':now.isoformat(),'cases': cases,
                    'provider': 'LOCAL_RULES_NOT_LIVE_LLM'}

    def _calendar_now(self):
        # Product time is never used for Identity, expiry, consent or recovery guards.
        now=self.calendar_clock() if self.calendar_clock else datetime.now(timezone.utc)
        if not isinstance(now,datetime) or now.tzinfo is None:raise Rejected('Календарные часы недоступны')
        return now

    @staticmethod
    def _zone(name):
        if not isinstance(name,str) or not name or len(name)>80:raise Rejected('Укажите часовой пояс IANA')
        try:return ZoneInfo(name)
        except (ValueError,ZoneInfoNotFoundError) as exc:raise Rejected('Неизвестный часовой пояс IANA') from exc

    def calendar_date(self, token, timezone):
        self._identity(token)
        local=self._calendar_now().astimezone(self._zone(timezone)).date()
        return {'today':local.isoformat(),'tomorrow':(local+timedelta(days=1)).isoformat(),'timezone':timezone}

    def _calendar(self, value):
        if not isinstance(value,dict) or set(value)!={'step','date','timezone'}:raise Rejected('Нужны шаг, дата и часовой пояс')
        self._zone(value['timezone'])
        if not isinstance(value['step'],str) or len(value['step'])>1000:raise Rejected('Шаг: до 1000 символов')
        if 'не запоминай' in value['step'].casefold():raise Rejected('Не сохраняю запрещённый шаг; отмените предпросмотр')
        day=value['date']
        if day is not None:
            if not isinstance(day,str):raise Rejected('Дата должна быть YYYY-MM-DD либо неизвестна')
            try:
                if date.fromisoformat(day).isoformat()!=day:raise ValueError()
            except ValueError as exc:raise Rejected('Некорректная календарная дата') from exc
            if not value['step'].strip():raise Rejected('Для назначенной даты укажите следующий шаг')
        return copy.deepcopy(value)

    def _now(self):
        return self.clock() if self.clock else time.monotonic()

    def _finish(self, ident, state):
        draft=self.pending.pop(ident)
        for key,work in list(self.editing.items()):
            if work.get('published_id')==ident:self.editing.pop(key,None)
        self.receipts[ident]={k:draft[k] for k in ('uid','session','case_id','editor_id','editor_revision')}
        self.receipts[ident]['state']=state
        while len(self.receipts)>512:self.receipts.pop(next(iter(self.receipts)))

    def _expire(self):
        now=self._now()
        for k,t in list(self.conversation_times.items()):
            if now>=t+900:
                self.conversation_times.pop(k,None);self.conversations.pop(k,None)
        for ident,draft in list(self.pending.items()):
            if now>=draft['expires']:self._finish(ident,'EXPIRED')
        for key,work in list(self.editing.items()):
            if now>=work['draft']['expires']:self.editing.pop(key,None)

    def _editor(self, uid, token, editor_id, revision):
        if editor_id is None:return None
        if not isinstance(editor_id,str) or not 1<=len(editor_id)<=80:raise Rejected('Некорректный редактор')
        key=(uid,token,editor_id)
        if key not in self.editors:
            if len(self.editors)>=512:raise Rejected('Лимит редакторов')
            self.editors[key]=0
        if isinstance(revision,bool) or not isinstance(revision,int) or revision!=self.editors[key]:
            raise Rejected('409: устаревшая версия редактора')
        return key

    def _operation(self, uid, token, ident):
        draft=self.pending.get(ident)
        receipt=self.receipts.get(ident)
        item=draft or receipt
        if item and (item['uid']!=uid or item['session']!=token):raise Rejected('409: предпросмотр недоступен')
        if draft:return {'state':'ACTIVE','preview_id':ident}
        if receipt:
            result={'state':receipt['state'],'preview_id':ident}
            if receipt['state']=='COMMITTED':
                current=self._cases(uid).get(receipt['case_id'])
                if current:result['case']=current
                else:result['state']='UNAVAILABLE'
            return result
        # A committed operation can be checked after process restart without replaying it.
        for current in self._cases(uid).values():
            if current.get('operation')==ident:return {'state':'COMMITTED','preview_id':ident,'case':current}
        raise Rejected('409: предпросмотр недоступен; сверьте Сегодня')

    def preview_status(self, token, preview_id):
        uid=self._identity(token)
        with self.lock:
            self._expire()
            with self.store._locked_transaction():return self._operation(uid,token,preview_id)

    def recover_preview(self, token, editor_id, editor_revision):
        """Read-only recovery for this tab, never authority to confirm a hidden draft.

        The client must display a returned snapshot and capture its exact ID for a
        subsequent explicit confirmation. No selection of a successor can write.
        """
        uid=self._identity(token)
        with self.lock:
            self._expire()
            key=self._editor(uid,token,editor_id,editor_revision)
            if key is None:raise Rejected('Редактор обязателен')
            previews=[]
            with self.store._locked_transaction() as db:
                fence=self._version(db,uid)
                for ident,draft in list(self.pending.items()):
                    if (draft['uid'],draft['session'],draft['editor_id'])!=key:continue
                    if draft['editor_revision']!=editor_revision or draft['fence']!=fence:
                        self._finish(ident,'SUPERSEDED')
                    else:previews.append(self._view(ident,draft))
            return {'previews':previews,
                    'saved':False,'reply':'Просмотрите восстановленный текст; сохранение требует нового явного подтверждения.'}

    def cancel(self, token, preview_id):
        uid=self._identity(token)
        with self.lock:
            self._expire()
            with self.store._locked_transaction():
                result=self._operation(uid,token,preview_id)
                if result['state']=='ACTIVE':
                    self._finish(preview_id,'CANCELED')
                    return {'state':'CANCELED','preview_id':preview_id}
                if result['state']=='SUPERSEDED':
                    # A lost begin-edit reply leaves no new grant, but its private
                    # snapshot must also be retired by cancellation of the source.
                    for key,work in list(self.editing.items()):
                        if key[:2]==(uid,token) and work['source_preview_id']==preview_id and not work.get('published_id'):
                            self.editing.pop(key,None)
                return result

    def advance_editor(self, token, editor_id, editor_revision):
        uid=self._identity(token)
        with self.lock:
            self._expire()
            existing=self.editors.get((uid,token,editor_id),0)
            if isinstance(editor_revision,int) and not isinstance(editor_revision,bool) and 0<=editor_revision<existing:
                return {'editor_revision':editor_revision+1,'invalidated':[],'replayed':True}
            key=self._editor(uid,token,editor_id,editor_revision)
            if key is None:raise Rejected('Редактор обязателен')
            affected=[]
            for ident,draft in list(self.pending.items()):
                if (draft['uid'],draft['session'],draft['editor_id'])==key:
                    self._finish(ident,'SUPERSEDED');affected.append(ident)
            self.editing.pop(key,None)
            self.editors[key]+=1
            return {'editor_revision':self.editors[key],'invalidated':affected}

    def begin_edit(self, token, preview_id):
        """Retire the grant but retain its complete private working snapshot, with the same TTL."""
        uid=self._identity(token)
        with self.lock:
            self._expire()
            for key,work in self.editing.items():
                if key[:2]==(uid,token) and work['source_preview_id']==preview_id and not work.get('published_id'):
                    return {'state':'EDITING','edit_id':work['edit_id'],'editor_revision':self.editors[key]}
            draft=self.pending.get(preview_id)
            if not draft:
                with self.store._locked_transaction():result=self._operation(uid,token,preview_id)
                if result['state']=='COMMITTED':return result
                raise Rejected('409: предпросмотр недоступен')
            if draft['uid']!=uid or draft['session']!=token:raise Rejected('409: предпросмотр недоступен')
            if draft['editor_id'] is None:raise Rejected('Для правки черновика нужен редактор')
            key=self._editor(uid,token,draft['editor_id'],draft['editor_revision'])
            snapshot=copy.deepcopy(draft)
            revision=self.advance_editor(token,draft['editor_id'],draft['editor_revision'])['editor_revision']
            snapshot['editor_revision']=revision
            ident='z'+''.join(secrets.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(31))
            self.editing[key]={'edit_id':ident,'draft':snapshot,'source_preview_id':preview_id}
            return {'state':'EDITING','edit_id':ident,'editor_revision':revision}

    def preview_edit(self, token, edit_id, text, editor_revision, calendar=None):
        """Exact text replacement of an existing working snapshot, never initial composition."""
        uid=self._identity(token)
        with self.lock:
            self._expire()
            matches=[(k,w) for k,w in self.editing.items() if k[:2]==(uid,token) and w['edit_id']==edit_id]
            if len(matches)!=1:raise Rejected('409: редактируемый черновик недоступен')
            key,work=matches[0];draft=work['draft']
            self._editor(uid,token,key[2],editor_revision)
            if not isinstance(text,str) or not 1<=len(text.strip())<=4000:raise Rejected('Введите от 1 до 4000 символов')
            if 'не запоминай' in text.casefold():
                return self.prepare(token,text,'discard',editor_id=key[2],editor_revision=editor_revision)
            revised_calendar=self._calendar(calendar) if calendar is not None else copy.deepcopy(draft.get('calendar'))
            if draft['choice']=='diary' and revised_calendar is not None:raise Rejected('Дневник не создаёт календарный шаг')
            if work.get('published_id'):
                ident=work['published_id']
                if work['submitted_text']==text and self.pending.get(ident,{}).get('calendar')==revised_calendar and ident in self.pending:return self._view(ident,self.pending[ident])
                raise Rejected('409: нужен новый переход к редактированию')
            with self.store._locked_transaction() as db:
                if self._version(db,uid)!=draft['fence']:raise Rejected('409: контекст изменился; обновите Сегодня')
                current=self._cases(uid).get(draft['case_id'])
                if draft['expected_version'] is not None and (not current or current['version']!=draft['expected_version']):
                    raise Rejected('409: версия дела изменилась')
            ident='z'+''.join(secrets.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(31))
            revised=copy.deepcopy(draft);revised['text']=text;revised['calendar']=revised_calendar
            self.pending[ident]=revised
            work.update(published_id=ident,submitted_text=text)
            return self._view(ident,revised)

    def _compose_plan(self, text, previous):
        return '\n'.join(previous+([text] if text!=previous[-1] else [])) if previous else text

    def _decorate_case(self, draft, value):
        """Domain-specific fields, under the same canonical confirmation transaction."""
        return value

    @staticmethod
    def _inputs(current):
        if not current or not current.get('economics'):return None
        if current.get('economics_inputs') is not None:return copy.deepcopy(current['economics_inputs'])
        # Read only the original sourced snapshot from the previous format; no guessed costs.
        e=current['economics']
        def line(v):return None if v is None else {'source':v['ref'],'value':v['amount']}
        return {'alternative':line(e['alternative']),'allocated_budget':line(e['dedicated_budget_before']),
                'expenses':None if e['expense_lines'] is None else [line(v) for v in e['expense_lines']],
                'expenses_complete':e['expense_lines'] is not None,'work_minutes':e['work_minutes']}

    def prepare(self, token, text, choice, case_id=None, expected_version=None, economics=None,
                economics_action='preserve', editor_id=None, editor_revision=None, calendar=None):
        with self.lock:
            return self._prepare(token,text,choice,case_id,expected_version,economics,economics_action,editor_id,editor_revision,calendar)

    def _prepare(self, token, text, choice, case_id, expected_version, economics, economics_action, editor_id, editor_revision, calendar):
        uid = self._identity(token)
        self._expire()
        self._editor(uid,token,editor_id,editor_revision)
        conversation_key=(uid,token,editor_id)
        if choice == 'discard' or (isinstance(text,str) and 'не запоминай' in text.casefold()):
            # A refusal to retain data also clears other temporary tabs of this session.
            for key in list(self.conversations):
                if key[:2]==(uid,token):
                    self.conversations.pop(key,None);self.conversation_times.pop(key,None)
            for key in list(self.editing):
                if key[:2]==(uid,token):self.editing.pop(key,None)
            for ident,draft in list(self.pending.items()):
                if draft['uid']==uid and draft['session']==token:self._finish(ident,'CANCELED')
            return {'saved':False,'reply':'Не сохраняю. Сообщение не передаётся внешней модели.'}
        if not isinstance(text,str) or not 1<=len(text.strip())<=4000:
            raise Rejected('Введите от 1 до 4000 символов')
        if choice == 'talk':
            with self.lock:
                k=conversation_key
                if k not in self.conversations and len(self.conversations)>=128:raise Rejected('Лимит временных разговоров')
                self.conversation_times[k]=self._now()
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
                bicycle=any('велосипед' in line.casefold() for line in conversation)
                general=['Что именно изменилось? С чем можно сравнить наблюдение? Пока причина и возможная экономия неизвестны.',
                         'Какие данные и средства проверки уже доступны? Укажите источник; неизвестное оставим неизвестным.',
                         'Можно сравнить одинаковые периоды и проверить условия. Наблюдение само по себе не доказывает причину или экономию.',
                         'Выберите один выполнимый следующий шаг и дату. План сохраняется только после вашего подтверждения.']
                return {'saved':False,'reply':(replies if bicycle else general)[min(len(conversation)-1,3)]}
        if choice == 'plan' and not case_id:
            with self.lock:
                previous=self.conversations.get(conversation_key,[])
                if previous:text=self._compose_plan(text,previous)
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
        schedule=self._calendar(calendar) if calendar is not None else copy.deepcopy((current or {}).get('calendar'))
        if choice=='diary' and schedule is not None:raise Rejected('Дневник не создаёт календарный шаг')
        if economics_action not in ('preserve','replace','remove'):raise Rejected('Неизвестное действие расчёта')
        if economics is not None and economics_action=='remove':raise Rejected('Удаление и замена расчёта несовместимы')
        if economics is not None:economics_action='replace'
        if economics_action!='preserve' and choice!='result':raise Rejected('Расчёт доступен только для результата')
        estimate=copy.deepcopy((current or {}).get('economics'))
        inputs=self._inputs(current)
        if economics_action=='remove':estimate=None;inputs=None
        if economics_action=='replace':
            if not isinstance(economics,dict):raise Rejected('Нужны исходные данные расчёта')
            inputs=copy.deepcopy(economics)
            def sourced(item):
                if item is None:return None
                if not isinstance(item,dict) or set(item)!={'value','source'}:raise Rejected('Каждая сумма требует значение и источник')
                source=item['source']
                if item['value'] is not None and (not isinstance(source,str) or not source.strip() or
                        source.strip().upper()=='UNKNOWN' or source.strip().upper().startswith('UNKNOWN:')):
                    raise Rejected('Укажите источник каждой известной суммы; UNKNOWN — не подтверждение источника')
                return SourcedAmount(item['source'],item['value'],'RUB')
            def amount(name):return sourced(inputs.get(name))
            expenses=inputs.get('expenses')
            complete=inputs.get('expenses_complete',expenses is not None)
            if not isinstance(complete,bool):raise Rejected('Полнота расходов должна быть явно указана')
            if expenses is not None:
                if not isinstance(expenses,list) or len(expenses)>30:raise Rejected('Некорректные расходы')
                if any(e is None for e in expenses):raise Rejected('Каждый расход требует значение и источник')
                expenses=tuple(sourced(e) for e in expenses)
                if not complete:expenses+=(SourcedAmount('UNKNOWN:unreported',None,'RUB'),)
            inputs['expenses_complete']=complete
            at=int(time.time())
            estimate=json.loads(json.dumps(asdict(estimate_case(currency='RUB',
                alternative=amount('alternative'),income_lines=None,expense_lines=expenses,
                dedicated_budget_before=amount('allocated_budget'),work_minutes=inputs.get('work_minutes'),
                effective_at=at,now=at,rate_engine=None)),default=str))
            estimate['ai_attributable_saving']='UNKNOWN';estimate['budget_remaining']='UNKNOWN'
            budget=amount('allocated_budget')
            budget_value=budget.value('RUB') if budget is not None else None
            if estimate['expenses'] is not None and budget_value is not None:
                from decimal import Decimal
                estimate['budget_remaining']=str(budget_value-Decimal(estimate['expenses']))
        # IDs are non-secret references; a safe prefix also prevents random label prefixes.
        # Numeric runs in hex IDs can resemble phone/card numbers
        # to the unchanged canonical sensitive-memory filter. This is metadata, not content.
        ident = 'z'+''.join(secrets.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(31))
        advice = ('Что именно неисправно? Какие инструменты у вас уже есть и что вы умеете? '
                  'После уточнения можно сравнить самостоятельный ремонт и помощь другого человека. '
                  'Цена деталей, наличие инструментов и срок работ: UNKNOWN. '
                  'Ближайший шаг: описать неисправность. Упомянутый лимит не означает выделенные средства.')
        if 'велосипед' not in text.casefold():
            advice='Уточните наблюдение и источник данных. Причина, расходы и экономия пока неизвестны. Выберите следующий шаг сами; выполнение шага не означает завершение всей цели.'
        if choice == 'diary':
            advice = 'Личная дневниковая запись; не создаёт публикацию, обязательство или ресурс.'
        draft = dict(uid=uid, session=token, text=text, choice=choice, fence=fence,
                     case_id=case_id or ident, expected_version=expected_version,
                     expires=self._now()+900, reply=advice, economics=estimate, economics_inputs=inputs,
                     economics_action=economics_action,editor_id=editor_id,editor_revision=editor_revision,calendar=schedule)
        if choice=='plan' and not case_id and conversation_key in self.conversation_times:
            draft['expires']=min(draft['expires'],self.conversation_times[conversation_key]+900)
        # Replacement within one editor retires the previous authorization, never another tab's.
        for old,other in list(self.pending.items()):
            if case_id and (other['uid'],other['session'],other['editor_id'],other['case_id'])==(uid,token,editor_id,case_id):
                self._finish(old,'SUPERSEDED')
        if len(self.pending)>=128:raise Rejected('Слишком много черновиков; отмените лишние')
        self.pending[ident]=draft
        return self._view(ident,draft)

    @staticmethod
    def _view(ident,draft):
        return {'preview_id':ident,'text':draft['text'],'reply':draft['reply'],
                'economics':copy.deepcopy(draft['economics']),'economics_inputs':copy.deepcopy(draft['economics_inputs']),
                'economics_action':draft['economics_action'],'choice':draft['choice'],'calendar':copy.deepcopy(draft.get('calendar')),
                'case_id':draft['case_id'],'expected_version':draft['expected_version'],'editor_revision':draft['editor_revision'],
                'audience':'Только я','provider':'Не передаётся','saved':False,
                'notice':'Расчёт сохраняется без изменения.' if draft['economics_action']=='preserve' and draft['economics'] else
                         'Расчёт будет удалён только после подтверждения.' if draft['economics_action']=='remove' else
                         'До подтверждения текст обрабатывается в оперативной памяти вкладки и локального сервера, без долговременной записи; срок 15 минут.'}

    def command(self, token, text, editor_id=None, preview_id=None, editor_revision=None):
        uid=self._identity(token)
        with self.lock:
            self._expire()
            if not isinstance(text,str):raise Rejected('Введите текст команды')
            command=text.strip().casefold()
            if command=='подтверждаю сохранение':
                if not isinstance(preview_id,str) or not preview_id:
                    drafts=[k for k,v in self.pending.items() if v['uid']==uid and v['session']==token and v['editor_id']==editor_id]
                    if len(drafts)>1:
                        return {'saved':False,'selection_required':True,'previews':[self._view(k,self.pending[k]) for k in drafts],
                                'reply':'Выберите один текст и просмотрите его перед подтверждением'}
                    raise Rejected('Нет идентификатора показанного предпросмотра; восстановите его или сверьте Сегодня')
                item=self.pending.get(preview_id) or self.receipts.get(preview_id)
                if item and item['editor_id']!=editor_id:raise Rejected('409: предпросмотр другого редактора')
                return {'saved':True,'case':self.confirm(token,preview_id),'reply':'Сохранено по явной команде'}
            choices={'не сохранять':'discard','оставить в дневнике':'diary','составить план':'plan'}
            key=(uid,token,editor_id)
            revision=editor_revision if editor_revision is not None else self.editors.get(key,0) if editor_id is not None else None
            if command in choices:
                previous=list(self.conversations.get(key,[]))
                if not previous and command!='не сохранять':raise Rejected('Временный текст недоступен; напишите заново')
                source='\n'.join(previous) or 'Не сохранять'
                if command=='составить план' and previous:source=previous[-1]
                result=self.prepare(token,source,choices[command],editor_id=editor_id,editor_revision=revision)
                if previous and result.get('preview_id'):
                    self.pending[result['preview_id']]['expires']=min(self.pending[result['preview_id']]['expires'],self.conversation_times[key]+900)
                return result
            return self.prepare(token,text,'talk',editor_id=editor_id,editor_revision=revision)

    def confirm(self, token, preview_id):
        uid = self._identity(token)
        with self.lock:
            self._expire()
            draft=self.pending.get(preview_id)
            if not draft:
                with self.store._locked_transaction():result=self._operation(uid,token,preview_id)
                if result['state']=='COMMITTED':return result['case']
                raise Rejected('409: предпросмотр недоступен')
            if draft['uid']!=uid or draft['session']!=token:raise Rejected('409: предпросмотр недоступен')
            self._editor(uid,token,draft['editor_id'],draft['editor_revision'])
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
                if draft['choice']!='diary':
                    value['calendar']=copy.deepcopy(draft.get('calendar'))
                    if value['calendar'] is not None:value['calendar_format']='personal024-calendar-1'
                value=self._decorate_case(draft,value)
                if draft['choice']=='result':
                    value['economics']=copy.deepcopy(draft['economics'])
                    value['economics_inputs']=copy.deepcopy(draft['economics_inputs'])
                if draft['choice']=='diary' and is_sensitive_memory('diary',draft['text']):
                    raise Rejected('Не сохранено: действующая политика отклонила содержимое')
                before = db.execute('SELECT COALESCE(MAX(id),0) FROM dialogue_turns').fetchone()[0]
                self.store.append_exchange(uid, (ConversationTurn(role='user',text=draft['text']),
                    ConversationTurn(role='assistant',text='Подтверждено участником: '+draft['reply'])), channel='web')
                ids = [r[0] for r in db.execute('SELECT id FROM dialogue_turns WHERE blago_user_id=? AND id>? ORDER BY id',(uid,before))]
                value['source_turn_id'] = ids[0]
                value['source_text'] = draft['text']
                if value.get('calendar') is not None:
                    value['calendar_source']={'kind':'EXPLICIT_PREVIEW_CONFIRMATION','turn_id':ids[0],'snapshot':copy.deepcopy(value['calendar'])}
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
                conversation_key=(uid,token,draft['editor_id'])
                self.conversations.pop(conversation_key,None);self.conversation_times.pop(conversation_key,None)
            self._finish(preview_id,'COMMITTED')
            for ident,other in list(self.pending.items()):
                if other['uid']==uid:self._finish(ident,'SUPERSEDED')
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
            for ident,draft in list(self.pending.items()):
                if draft['uid']==uid:self._finish(ident,'CANCELED')
            self.conversations = {k:v for k,v in self.conversations.items() if k[0] != uid}
            self.editing = {k:v for k,v in self.editing.items() if k[0] != uid}
        return {'withdrawn': True}

    @staticmethod
    def teaching_example():
        result = asdict(repair_example('1000'))
        return json.loads(json.dumps({'synthetic_example': True, 'case': result,
            'budget_remaining_rub': '580', 'ai_attributable_saving': 'UNKNOWN',
            'warning': 'Учебные цены и курс. Не доказательство экономии или вклада ИИ.'},default=str))
