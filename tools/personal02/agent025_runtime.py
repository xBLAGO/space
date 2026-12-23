"""Opt-in personal dialogue, selected memory and existing Today, synthetic/local only."""
import copy
import json
import os
import secrets
from datetime import datetime,timezone

from tools.personal02.agent025_support import PersonalAssistantAgent,upsert_with_source
from xblago.core.context_fencing import BufferedMemory
from xblago.core.llm import LlmProviderError,OpenAICompatibleProvider
from xblago.core.messages import ConversationTurn
from xblago.core.memory import is_sensitive_memory,redact_sensitive_text
from xblago.core.memory_policy import memory_veto
from xblago.integrations.web import ApiError
from tools.personal02.runtime import PersonalRuntime,Rejected,PREFIX as CASE_PREFIX
from tools.personal02 import agent025_policy as policy
from tools.personal02.agent025_provider import LocalAgent025Provider,validate_plan,render_reply


def ident():return 'z'+''.join(secrets.choice('abcdefghijklmnopqrstuvwxyz') for _ in range(31))
def stamp():return datetime.now(timezone.utc).isoformat()

class PersonalAgentRuntime(PersonalRuntime):
    agent025=True
    def __init__(self,web,clock=None,calendar_clock=None,provider=None):
        if os.getenv('BLAGO_PERSONAL_AGENT025')!='synthetic-only':raise Rejected('Personal Agent 02.5 is OFF')
        super().__init__(web,clock,calendar_clock)
        self.provider=provider or LocalAgent025Provider()
        if isinstance(self.provider,OpenAICompatibleProvider) or getattr(self.provider,'transport',None)!='IN_PROCESS_SYNTHETIC':
            raise Rejected('Внешняя передача отключена; требуется отдельное разрешение и точный состав данных')
        self.agent=PersonalAssistantAgent(BufferedMemory({},()),self.provider)
        self.dialogues={};self.pools={};self.plan_grants={}

    def _compose_plan(self,text,previous):return text  # Never concatenate omitted conversation into a new plan.

    def _expire(self):
        super()._expire()
        for key,state in list(self.dialogues.items()):
            if self._now()>=state['touched']+900:self.dialogues.pop(key,None)
            else:state['history']=[t for t in state['history'] if self._now()<t[2]+900]
        for key,pool in list(self.pools.items()):
            if self._now()>=pool['expires']:self.pools.pop(key,None)

    def _rows(self,uid):return policy.records(self.store,uid,now=self._calendar_now())
    def _model_rows(self,rows):
        keys=('id','value','kind','subject','truth','availability','event_time','valid_until','source_state','source_quote','source_span','saved_at')
        return [{k:c.get(k) for k in keys} for c in rows]
    def _state(self,uid,token,editor_id):
        key=(uid,token,editor_id)
        if key not in self.dialogues:
            if len(self.dialogues)>=128:raise Rejected('Лимит временных разговоров')
            self.dialogues[key]={'history':[],'seq':0,'touched':self._now(),'last_refs':[],'overrides':set(),'requests':{},'fence':None}
        return self.dialogues[key]
    def _clear(self,uid):
        self.dialogues={k:v for k,v in self.dialogues.items() if k[0]!=uid}
        self.pools={k:v for k,v in self.pools.items() if v['uid']!=uid}

    def agent_state(self,token,editor_id):
        uid=self._identity(token)
        with self.lock,self.store._locked_transaction() as db:
            self._expire()
            if not isinstance(editor_id,str) or not 1<=len(editor_id)<=80:raise Rejected('Редактор обязателен')
            state=self.dialogues.get((uid,token,editor_id))
            reset=bool(state and state.get('fence') is not None and state['fence']!=self._version(db,uid))
            if reset:self._clear(uid)
            return {'context_reset':reset,'mode':self.provider.label,'memory':self._rows(uid),'context_version':list(self._version(db,uid)),
                    'editor_revision':self.editors.get((uid,token,editor_id),0),'external_delivery':False}

    def agent_talk(self,token,text,editor_id,editor_revision,request_id):
        uid=self._identity(token)
        if not isinstance(text,str) or not 1<=len(text.strip())<=4000:raise Rejected('Введите от 1 до 4000 символов')
        if not isinstance(request_id,str) or not 1<=len(request_id)<=80:raise Rejected('Нужен ключ повторного запроса')
        with self.lock,self.store._locked_transaction() as db:
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            if any((d['uid'],d['session'],d['editor_id'])==(uid,token,editor_id) for d in self.pending.values()):
                raise Rejected('409: завершите или отмените показанный предпросмотр')
            state=self._state(uid,token,editor_id);fence=self._version(db,uid)
            if state['fence'] is not None and state['fence']!=fence:
                self._clear(uid);state=self._state(uid,token,editor_id)
            state['fence']=fence
            old=state['requests'].get(request_id)
            if old:
                if old['text']!=text or old['fence']!=fence or old.get('seq')!=state['seq']:raise Rejected('409: ключ запроса относится к другому содержимому или контексту')
                if old.get('response'):return copy.deepcopy(old['response'])
                raise Rejected('409: ответ ещё готовится; сверьте состояние')
            if memory_veto(text):
                self._clear(uid);state=self._state(uid,token,editor_id)
            state['seq']+=1;seq=state['seq'];started=self._now();received_at=stamp();state['touched']=started
            safe=redact_sensitive_text(text);allowed=policy.eligible(text) and safe==text
            rows=self._rows(uid)
            units=policy.units(text) if allowed else []
            # A change verb and its target must occur in the same source unit.
            # Never grant a neighbouring candidate the authority to replace a row.
            available=policy.permitted(rows)
            by_unit={u['unit']:policy.change_targets(u['quote'],available) for u in units}
            changes=list({r['id']:r for matches in by_unit.values() for r in matches}.values())
            if not any(w in text.casefold() for w in ('удал','забудь','отоз')):
                for matches in by_unit.values():
                    if len(matches)==1:state['overrides'].add(matches[0]['id'])
            relevant=policy.retrieve(rows,text)
            if text.strip().casefold() in ('откуда ты это знаешь?','откуда ты знаешь?') and state['last_refs']:
                relevant=[r for r in relevant if r['id'] in state['last_refs']]
            relevant=[r for r in relevant if r['id'] not in state['overrides']]
            memory={'claims':self._model_rows(relevant),'source_units':units,'proposed_change':len(changes)==1}
            history=tuple(ConversationTurn(role=r,text=t) for r,t,_ in state['history'][-24:])
            state['requests'][request_id]={'text':text,'fence':fence,'seq':seq}
            while len(state['requests'])>32:state['requests'].pop(next(iter(state['requests'])))
        # No DB transaction/lock across generation. No agent history recorder or memory extraction.
        try:
            raw=self.agent.respond_ephemeral(safe,memory=memory,history=history,purpose='personal025_reply_plan',context_version=f'{fence[0]}:{fence[1]}')
            plan=validate_plan(raw,relevant)
            candidates=policy.normalize(plan['items'],text) if allowed else []
            reply,assertions=render_reply(plan,relevant,candidates,change=changes[0] if len(changes)==1 else None,user_text=safe)
        except (LlmProviderError,TimeoutError,Rejected,ValueError,TypeError):
            with self.lock:
                if self.dialogues.get((uid,token,editor_id)) is state and state['seq']==seq:state['requests'].pop(request_id,None)
            raise ApiError(503,'Не удалось подготовить проверяемый ответ. Ничего не сохранено; сообщение временное, можно повторить.')
        with self.lock,self.store._locked_transaction() as db:
            self._identity(token);self._expire()
            if self._version(db,uid)!=fence or self.dialogues.get((uid,token,editor_id)) is not state or state['seq']!=seq:
                raise Rejected('409: контекст изменился; поздний ответ не выдан')
            pool_id=None
            if candidates:
                if len(self.pools)>=128:raise Rejected('Лимит временных источников; начните новый разговор')
                pool_id=ident()
                for c in candidates:
                    matches=by_unit[c['unit']]
                    target=matches[0]['id'] if len(matches)==1 and matches[0]['kind']==c['kind'] else None
                    c.update(id=ident(),target=target)
                self.pools[pool_id]={'uid':uid,'session':token,'editor_id':editor_id,'text':text,'candidates':candidates,
                    'expires':started+900,'fence':fence,'message_at':received_at}
            state['history'] += [('user',safe,started),('assistant',reply,started)]
            state['history']=state['history'][-24:];state['last_refs']=[x['id'] for x in assertions]
            if memory_veto(text):reply+=' Не сохраняю эту реплику; она не станет источником в новом разговоре.'
            response={'reply':reply,'saved':False,'status':'TEMPORARY_ONLY','pool_id':pool_id,
                      'context_version':list(fence),'editor_revision':editor_revision,'assertions':assertions,
                      'change_targets':[{'id':c['id'],'value':c['value'],'version':c['version']} for c in changes],
                      'change_kind':'CORRECTION' if 'оговорил' in text.casefold() else 'CIRCUMSTANCE',
                      'provider':self.provider.label}
            state['requests'][request_id]['response']=copy.deepcopy(response)
            return response

    def agent_candidates(self,token,editor_id,editor_revision):
        uid=self._identity(token)
        with self.lock,self.store._locked_transaction() as db:
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            fence=self._version(db,uid)
            result=[]
            for pool_id,p in self.pools.items():
                if (p['uid'],p['session'],p['editor_id'])==(uid,token,editor_id) and p['fence']==fence and policy.eligible(p['text']):
                    result += [dict(c,pool_id=pool_id,message_at=p['message_at']) for c in p['candidates']]
            return {'items':result[-24:],'saved':False,'audience':'Только я','notice':'Выберите фрагменты и отдельно разрешите будущие ответы. Дневник не становится профилем.'}

    def _selected(self,uid,token,editor_id,choices):
        if not isinstance(choices,list) or not 1<=len(choices)<=12:raise Rejected('Выберите от 1 до 12 фрагментов')
        selected=[];seen=set()
        for choice in choices:
            if not isinstance(choice,dict) or set(choice)!={'pool_id','id','value','use','change_kind'}:raise Rejected('Неверный выбор фрагмента')
            pool=self.pools.get(choice['pool_id'])
            if not pool or (pool['uid'],pool['session'],pool['editor_id'])!=(uid,token,editor_id) or not policy.eligible(pool['text']):
                raise Rejected('409: временный источник недоступен или запрещён целиком')
            with self.store._locked_transaction() as db:
                if pool['fence']!=self._version(db,uid):raise Rejected('409: контекст источника изменился')
            candidate=next((c for c in pool['candidates'] if c['id']==choice['id']),None)
            if not candidate or choice['id'] in seen:raise Rejected('Нет точного источника или фрагмент повторён')
            seen.add(choice['id']);value=choice['value']
            if not policy.eligible(value) or len(value)>240 or choice['use'] not in policy.USES:raise Rejected('Недопустимый фрагмент или цель использования')
            if choice['change_kind'] not in ('NEW','CIRCUMSTANCE','CORRECTION'):raise Rejected('Выберите основание изменения')
            if bool(candidate['target']) != (choice['change_kind']!='NEW'):
                raise Rejected('409: назначение фрагмента изменилось. Обновите выбор')
            item=dict(candidate,value=value,use=choice['use'],pool_id=choice['pool_id'],message_at=pool['message_at'],
                origin='CONFIRMED_FRAGMENT' if value==candidate['quote'] else 'USER_EDITED_PREVIEW',change_kind=choice['change_kind'])
            if item['target'] and len(choices)!=1:raise Rejected('Поправка подтверждается отдельно от других фрагментов')
            item.update(policy.qualifiers(value));selected.append(item)
        return selected

    def agent_preview(self,token,editor_id,editor_revision,choices,edit_id=None):
        uid=self._identity(token)
        with self.lock,self.store._locked_transaction() as db:
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            items=self._selected(uid,token,editor_id,choices);work=None
            if edit_id:
                work=next((w for k,w in self.editing.items() if k==(uid,token,editor_id) and w['edit_id']==edit_id),None)
                if not work or work['draft'].get('domain')!='agent025':raise Rejected('409: редактируемый выбор недоступен')
                if work['draft']['fence']!=self._version(db,uid):raise Rejected('409: контекст выбора изменился')
                if work.get('published_id'):
                    p=self.pending.get(work['published_id'])
                    if p and p['items']==items:return self._view(work['published_id'],p)
                    raise Rejected('409: сначала отзовите прежний выбор')
            else:
                for p,d in self.pending.items():
                    if (d['uid'],d['session'],d['editor_id'])==(uid,token,editor_id):
                        if d.get('domain')=='agent025' and d['items']==items:return self._view(p,d)
                        raise Rejected('409: сначала отзовите прежний выбор')
            rows={r['id']:r for r in self._rows(uid)}
            for item in items:
                if item['target'] and item['target'] not in rows:raise Rejected('409: изменяемая запись недоступна')
            p=ident();draft={'uid':uid,'session':token,'editor_id':editor_id,'editor_revision':editor_revision,
                'domain':'agent025','choice':'memory','case_id':p,'expected_version':None,'fence':self._version(db,uid),
                'expires':min(self.pools[x['pool_id']]['expires'] for x in items),'items':copy.deepcopy(items),
                'expected_claim_versions':{x['target']:rows[x['target']]['version'] for x in items if x['target']},
                'replacements':{x['target']:{k:rows[x['target']][k] for k in ('value','version')}
                                for x in items if x['target'] and x['use']=='future_answers'},
                'text':'\n'.join(x['value'] for x in items),'reply':'','economics':None,'economics_inputs':None,'economics_action':'preserve'}
            if len(self.pending)>=128:raise Rejected('Лимит предпросмотров')
            self.pending[p]=draft
            if work:work['published_id']=p
            return self._view(p,draft)

    def _view(self,p,draft):
        if draft.get('domain')=='agent025_mutation':
            return {'preview_id':p,'domain':'agent025_mutation','action':draft['action'],'scope':copy.deepcopy(draft['scope']),
                    'editor_revision':draft['editor_revision'],'audience':'Только я','saved':False,'status':'NOT_SAVED'}
        if draft.get('domain')!='agent025':return super()._view(p,draft)
        items=copy.deepcopy(draft['items'])
        for item in items:
            if item['target'] in draft['replacements']:
                item['replaces']=copy.deepcopy(draft['replacements'][item['target']])
        return {'preview_id':p,'domain':'agent025','items':items,'editor_revision':draft['editor_revision'],
                'audience':'Только я','saved':False,'status':'NOT_SAVED','notice':'Сохраняются только показанные фрагменты; исходный рассказ целиком не записывается.'}

    def _fragment(self,uid,text,answer):
        """Existing canonical exchange writer; only the chosen fragment is passed."""
        with self.store._locked_transaction() as db:
            before=db.execute('SELECT COALESCE(MAX(id),0) FROM dialogue_turns').fetchone()[0]
            self.store.append_exchange(uid,(ConversationTurn('user',text),ConversationTurn('assistant',answer)),channel='web')
            return [r[0] for r in db.execute('SELECT id FROM dialogue_turns WHERE blago_user_id=? AND id>? ORDER BY id',(uid,before))]

    def _write_claim(self,uid,item,operation,old=None,topic_refs=()):
        claim_id=old['id'] if old else item['id'];key=policy.PREFIX+claim_id
        history=self._fragment(uid,item['value'],'Фрагмент подтверждён владельцем только для личных будущих ответов; независимая проверка не заявлена.')
        meta={'owner':uid,'id':claim_id,'kind':item['kind'],'subject':item['subject'],'truth':item['truth'],
              'event_time':item['event_time'],'message_at':item['message_at'],'saved_at':stamp(),
              'availability':item['availability'],'valid_until':item['valid_until'],'use':item['use'],
              'current':True,'version':old['version']+1 if old else 1,'operation':operation,
              'turn_id':history[0],'history_ids':(old['history_ids'] if old else [])+history,
              'origin':item['origin'],'change_kind':item['change_kind'],'topic':old['topic'] if old else item['pool_id'],
              'co_mentioned_refs':list(topic_refs)}
        upsert_with_source(self.store,uid,key,item['value'],'need' if item['kind']=='need' else 'skill' if item['kind']=='opportunity' and item['subject']=='self' else 'fact',
            policy.encode_source(meta),'candidate' if item['kind']=='need' else 'confirmed',1.0)
        return claim_id

    def _write_diary(self,uid,items,operation):
        text='\n'.join(x['value'] for x in items)
        ids=self._fragment(uid,text,'Личный дневник; не разрешён для будущих ответов.')
        value={'id':operation,'version':1,'kind':'diary','status':'open','operation':operation,'updated_at':stamp(),
               'provenance':'SELF_DECLARED','audience':'private','source_turn_id':ids[0],'history_ids':ids,
               'agent025_use':'diary_only'}
        with self.store._locked_transaction() as db:
            db.execute('UPDATE dialogue_turns SET text=? WHERE id=? AND blago_user_id=?',('PERSONAL02_DIARY '+json.dumps(value,ensure_ascii=False),ids[1],uid))
        return operation

    def confirm(self,token,preview_id):
        uid=self._identity(token)
        with self.lock:
            self._expire();draft=self.pending.get(preview_id)
            if not draft or draft.get('domain') not in ('agent025','agent025_mutation'):
                if draft:
                    result=super().confirm(token,preview_id);self._clear(uid);return result
                with self.store._locked_transaction():op=self._operation(uid,token,preview_id)
                if op['state']=='COMMITTED':
                    if op.get('domain')=='agent025':return op
                    result=super().confirm(token,preview_id);self._clear(uid);return result
                raise Rejected('409: предпросмотр не действует')
            if (draft['uid'],draft['session'])!=(uid,token):raise Rejected('409: чужая сессия')
            self._editor(uid,token,draft['editor_id'],draft['editor_revision'])
            with self.store._locked_transaction() as db:
                self._identity(token)
                if self._version(db,uid)!=draft['fence']:raise Rejected('409: контекст изменился; нужен новый предпросмотр')
                rows={x['id']:x for x in self._rows(uid)}
                for key,version in draft.get('expected_claim_versions',{}).items():
                    if key not in rows or rows[key]['version']!=version:raise Rejected('409: версия сведения изменилась')
                if draft['domain']=='agent025_mutation':
                    self._apply_mutation(uid,draft,rows,preview_id)
                else:
                    # Do not keep whole source messages, unused relations or model prose.
                    for item in draft['items']:
                        if not policy.eligible(item['value']):raise Rejected('Сохранение запрещено')
                    future=[x for x in draft['items'] if x['use']=='future_answers']
                    diary=[x for x in draft['items'] if x['use']=='diary_only']
                    for item in future:
                        self._write_claim(uid,item,preview_id,rows.get(item['target']),
                            [x['id'] for x in future if x['pool_id']==item['pool_id'] and x['id']!=item['id']])
                    if diary:self._write_diary(uid,diary,preview_id)
                db.execute('UPDATE context_versions SET revision=revision+1 WHERE blago_user_id=?',(uid,))
            self._finish(preview_id,'COMMITTED');self.receipts[preview_id]['domain']=draft['domain']
            self._clear(uid)
            for key,work in list(self.editing.items()):
                if key[0]==uid:self.editing.pop(key,None)
            for other,d in list(self.pending.items()):
                if d['uid']==uid:self._finish(other,'SUPERSEDED')
            with self.store._locked_transaction():return self._operation(uid,token,preview_id)

    def _operation(self,uid,token,preview_id):
        draft=self.pending.get(preview_id);receipt=self.receipts.get(preview_id)
        if (draft or receipt) and ((draft or receipt)['uid'],(draft or receipt)['session'])!=(uid,token):
            raise Rejected('409: предпросмотр недоступен')
        if draft and draft.get('domain') in ('agent025','agent025_mutation'):
            return {'state':'ACTIVE','preview_id':preview_id,'domain':draft['domain']}
        known=receipt and receipt.get('domain') in ('agent025','agent025_mutation')
        if known and receipt['state']!='COMMITTED':return {'state':receipt['state'],'preview_id':preview_id,'domain':receipt['domain']}
        # A completed case and its goal revision share an operation. The user
        # confirmed the case, so replay its original response type on restart too.
        cases=self._cases(uid).values()
        if not known and any(c['kind']=='result' and c['operation']==preview_id for c in cases):
            return super()._operation(uid,token,preview_id)
        history=policy.records(self.store,uid,history=True,now=self._calendar_now())
        committed=any(x.get('operation')==preview_id for x in history)
        diary=next((x for x in cases if x.get('agent025_use')=='diary_only' and x['operation']==preview_id),None)
        if known or committed or diary:
            return {'state':'COMMITTED' if not known or receipt['state']=='COMMITTED' else receipt['state'],
                    'preview_id':preview_id,'domain':'agent025','saved':True,
                    'memory':[x for x in self._rows(uid) if x.get('operation')==preview_id],
                    'diary_case_id':diary['id'] if diary else None,
                    'reply':'Операция подтверждена сервером. Показаны только сохранившиеся записи; удалённое не восстанавливается.'}
        return super()._operation(uid,token,preview_id)

    def agent_mutation(self,token,editor_id,editor_revision,record_id,version,action):
        if action not in ('WITHDRAW','DELETE','ACHIEVE'):raise Rejected('Неизвестный вид изменения')
        uid=self._identity(token)
        with self.lock,self.store._locked_transaction() as db:
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            row=next((x for x in self._rows(uid) if x['id']==record_id),None)
            if not row or row['version']!=version:raise Rejected('409: запись изменилась или недоступна')
            if any((d['uid'],d['session'],d['editor_id'])==(uid,token,editor_id) for d in self.pending.values()):raise Rejected('409: завершите прежний предпросмотр')
            cases=[c for c in self._cases(uid).values() if record_id in c.get('agent025_sources',[]) or
                (action=='DELETE' and len(row['value'])>=12 and row['value'] in (c['text']+' '+str(c.get('calendar') or '')))]
            if action=='ACHIEVE' and row['kind']!='need':raise Rejected('Достижение относится к выбранной цели')
            p=ident();draft={'uid':uid,'session':token,'editor_id':editor_id,'editor_revision':editor_revision,
                'domain':'agent025_mutation','choice':'memory','case_id':p,'expected_version':None,'fence':self._version(db,uid),
                'expires':self._now()+900,'text':'','reply':'','economics':None,'economics_inputs':None,'economics_action':'preserve',
                'expected_claim_versions':{record_id:version},'action':action,'record_id':record_id,
                'scope':{'record':{'id':record_id,'value':row['value'],'version':version},
                         'cases':[{'id':c['id'],'text':c['text'],'version':c['version']} for c in cases]}}
            self.pending[p]=draft
            return self._view(p,draft)

    def _apply_mutation(self,uid,draft,rows,operation):
        row=rows[draft['record_id']]
        if draft['action']=='DELETE':
            all_versions=policy.records(self.store,uid,history=True,now=self._calendar_now())
            ids={tid for v in all_versions if v['id']==row['id'] for tid in v['history_ids']}
            with self.store._locked_transaction() as db:
                for tid in ids:
                    db.execute('DELETE FROM lifecycle_history_pairs WHERE user_turn=? OR assistant_turn=?',(tid,tid))
                    db.execute('DELETE FROM dialogue_turns WHERE id=? AND blago_user_id=?',(tid,uid))
                # Only previewed dependency copies; independent records survive.
                for selected in draft['scope']['cases']:
                    current=self._cases(uid).get(selected['id'])
                    if not current or current['version']!=selected['version']:raise Rejected('409: связанное дело изменилось')
                    for tid in current['history_ids']:
                        db.execute('DELETE FROM lifecycle_history_pairs WHERE user_turn=? OR assistant_turn=?',(tid,tid))
                        db.execute('DELETE FROM dialogue_turns WHERE id=? AND blago_user_id=?',(tid,uid))
                    db.execute('DELETE FROM blago_needs WHERE id=? AND blago_user_id=?',(current['id'],uid))
                    self.store.delete_memory(uid,CASE_PREFIX+current['id'])
                self.store.delete_memory(uid,policy.PREFIX+row['id'])
        else:
            meta={k:v for k,v in row.items() if k not in ('value','status','record_id','source_state','source_quote','source_span','time_state')}
            meta.update(current=False,use='diary_only',version=row['version']+1,operation=operation,
                        change_kind=draft['action'],saved_at=stamp())
            upsert_with_source(self.store,uid,policy.PREFIX+row['id'],row['value'],'need' if row['kind']=='need' else 'fact',policy.encode_source(meta),'candidate',1.0)

    def agent_plan(self,token,editor_id,editor_revision,record_id=None,version=None,pool_id=None,candidate_id=None):
        """Plan consent is separate from future-answer consent; reuse one canonical case."""
        uid=self._identity(token)
        with self.lock,self.store._locked_transaction():
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            if record_id is not None:
                goal=next((x for x in policy.permitted(self._rows(uid)) if x['id']==record_id),None)
                if not goal or goal['version']!=version or goal['kind']!='need' or goal['subject']!='self' or goal['truth']!='SELF_DECLARED':
                    raise Rejected('409: выберите разрешённую явно заявленную цель')
                text=goal['value'];anchor=record_id
            else:
                pool=self.pools.get(pool_id)
                candidate=next((x for x in (pool or {}).get('candidates',[]) if x['id']==candidate_id),None)
                if not pool or (pool['uid'],pool['session'],pool['editor_id'])!=(uid,token,editor_id) or not candidate:
                    raise Rejected('409: временная цель недоступна')
                with self.store._locked_transaction() as db:
                    if pool['fence']!=self._version(db,uid):raise Rejected('409: контекст изменился')
                if candidate['kind']!='need' or candidate['subject']!='self' or candidate['truth']!='SELF_DECLARED':raise Rejected('Выберите собственную явно заявленную цель')
                text=candidate['quote'];anchor=candidate_id
            existing=next((c for c in self._cases(uid).values() if anchor in c.get('agent025_sources',[])),None)
            if existing:return {'existing_case':existing,'reply':'Это дело уже есть в «Сегодня»; второе не создаю.'}
            key=(uid,token,editor_id,anchor);old=self.plan_grants.get(key)
            if old in self.pending:return self._view(old,self.pending[old])
            if any((d['uid'],d['session'],d['editor_id'])==(uid,token,editor_id) for d in self.pending.values()):raise Rejected('409: завершите прежний предпросмотр')
            v=super().prepare(token,text,'plan',editor_id=editor_id,editor_revision=editor_revision)
            draft=self.pending[v['preview_id']]
            draft['agent025_sources']=[anchor]
            draft['agent025_source_versions']={anchor:version} if record_id else {}
            draft['agent025_use']='task_context'  # Does not grant semantic profile retrieval.
            self.plan_grants[key]=v['preview_id']
            return self._view(v['preview_id'],draft)

    def _decorate_case(self,draft,value):
        if draft.get('agent025_sources'):
            value['agent025_sources']=list(draft['agent025_sources'])
            value['agent025_source_versions']=dict(draft.get('agent025_source_versions',{}))
            value['agent025_use']=draft.get('agent025_use','task_context')
        if draft['choice']=='result':
            uid=draft['uid'];rows={r['id']:r for r in self._rows(uid)}
            for key in value.get('agent025_sources',[]):
                row=rows.get(key)
                if row and row['kind']=='need' and row['current'] and row['version']==value.get('agent025_source_versions',{}).get(key):
                    self._apply_mutation(uid,{'record_id':key,'action':'ACHIEVE'},rows,value['operation'])
        return value

    def agent_new_dialogue(self,token,editor_id,editor_revision):
        uid=self._identity(token)
        with self.lock:
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            r=self.advance_editor(token,editor_id,editor_revision)
            self.dialogues.pop((uid,token,editor_id),None)
            self.pools={k:v for k,v in self.pools.items() if (v['uid'],v['session'],v['editor_id'])!=(uid,token,editor_id)}
            return dict(r,reply='Начат новый временный разговор. Разрешённая долговременная память сохранена.')

    def agent_command(self,token,text,editor_id,editor_revision,request_id,preview_id=None):
        if not isinstance(text,str) or not 1<=len(text.strip())<=4000:raise Rejected('Введите от 1 до 4000 символов')
        lower=text.strip().casefold()
        # Whole-message veto retires an outstanding grant before any extraction.
        # It never erases an already committed record implicitly.
        if memory_veto(text) and lower not in ('не сохранять',):
            if preview_id:
                operation=self.cancel(token,preview_id)
                if operation['state']=='COMMITTED':
                    return {'operation':operation,'saved':True,'reply':'Запись уже состоялась. Для удаления выберите запись и подтвердите охват.'}
            result=self.agent_new_dialogue(token,editor_id,editor_revision)
            return dict(result,discarded=True,reply='Не сохраняю эту реплику. Прежний неподтверждённый выбор отменён; уже сохранённые сведения не удалялись.')
        if lower=='подтверждаю сохранение':
            if not preview_id:raise Rejected('409: нужен идентификатор показанного предпросмотра')
            return {'operation':self.confirm(token,preview_id),'saved':True}
        if lower in ('отменить','отмена','не сохранять'):
            if preview_id:
                state=self.cancel(token,preview_id)
                if state['state']=='COMMITTED':return {'operation':state,'saved':True}
            return self.agent_new_dialogue(token,editor_id,editor_revision)
        if lower in ('что запомнить','что запомнить?','покажи черновик'):
            return self.agent_candidates(token,editor_id,editor_revision)
        if lower.startswith(('запомни','оставить в дневнике')):
            choices=self.agent_candidates(token,editor_id,editor_revision)['items']
            if not choices:raise Rejected('Временный текст недоступен или запрещён для сохранения')
            if 'только' in lower:
                kinds=set()
                if 'цел' in lower or 'потребност' in lower:kinds.add('need')
                if 'истори' in lower or 'воспомин' in lower:kinds.add('history')
                if 'связ' in lower:kinds.add('relation')
                selected=[]
                for c in choices:
                    if c['kind'] in kinds or ('навык' in lower and c['kind']=='opportunity' and ('умею' in c['quote'].casefold() or 'навык' in c['quote'].casefold())):selected.append(c)
                choices=selected
            elif not any(w in lower for w in ('всё','все','дневнике')):
                return {'selection_required':True,**self.agent_candidates(token,editor_id,editor_revision)}
            return self.agent_preview(token,editor_id,editor_revision,[{'pool_id':c['pool_id'],'id':c['id'],'value':c['quote'],
                'use':'diary_only' if lower.startswith('оставить') else 'future_answers',
                'change_kind':'CIRCUMSTANCE' if c['target'] else 'NEW'} for c in choices])
        if lower in ('составить план','составь план'):
            uid=self._identity(token);goals=[r for r in policy.permitted(self._rows(uid)) if r['kind']=='need' and r['subject']=='self' and r['truth']=='SELF_DECLARED']
            if not goals:
                candidates=[c for c in self.agent_candidates(token,editor_id,editor_revision)['items'] if c['kind']=='need' and c['subject']=='self' and c['truth']=='SELF_DECLARED']
                if len(candidates)==1:
                    c=candidates[0];return self.agent_plan(token,editor_id,editor_revision,pool_id=c['pool_id'],candidate_id=c['id'])
            if len(goals)!=1:return {'reply':'Выбери одну цель, прежде чем составлять план.','selection_required':True}
            return self.agent_plan(token,editor_id,editor_revision,goals[0]['id'],goals[0]['version'])
        if lower.startswith(('удали','удалить','забудь','отозвать')):
            uid=self._identity(token);targets=policy.change_targets(text,self._rows(uid))
            if len(targets)!=1:return {'reply':'Какие именно сведения нужно изменить? Выбери запись; тёзки и независимые сведения не объединяются.','selection_required':True}
            return self.agent_mutation(token,editor_id,editor_revision,targets[0]['id'],targets[0]['version'],'WITHDRAW' if lower.startswith('отозвать') else 'DELETE')
        return self.agent_talk(token,text,editor_id,editor_revision,request_id)

    def agent_edit(self,token,editor_id,editor_revision,record_id,version,value,change_kind,use):
        """The owner selected a target explicitly; the model cannot choose it."""
        uid=self._identity(token)
        if not policy.eligible(value) or len(value)>240:raise Rejected('Нельзя сохранить части запрещённой или чувствительной реплики')
        if change_kind not in ('CORRECTION','CIRCUMSTANCE') or use not in policy.USES:raise Rejected('Укажите основание и цель использования')
        with self.lock,self.store._locked_transaction() as db:
            self._expire();self._editor(uid,token,editor_id,editor_revision)
            row=next((x for x in self._rows(uid) if x['id']==record_id),None)
            if not row or row['version']!=version:raise Rejected('409: запись изменилась')
            pool_id=ident();candidate={'id':ident(),'unit':0,'quote':value,'span':[0,len(value)],'kind':row['kind'],'target':record_id,**policy.qualifiers(value)}
            self.pools[pool_id]={'uid':uid,'session':token,'editor_id':editor_id,'text':value,'candidates':[candidate],
                'expires':self._now()+900,'fence':self._version(db,uid),'message_at':stamp()}
            return self.agent_preview(token,editor_id,editor_revision,[{'pool_id':pool_id,'id':candidate['id'],'value':value,'use':use,'change_kind':change_kind}])
