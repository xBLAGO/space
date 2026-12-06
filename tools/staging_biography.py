"""Opt-in synthetic staging biography consent using existing history/memory/G09.

No new registry, migration, external publication or model extraction. Drafts are
session-bound MACs over a durable source turn and existing revision/epoch.
"""
import hashlib
import hmac
import json
import os
import re
from xblago.core.memory import SemanticMemoryRecord,is_sensitive_memory
from xblago.core.memory_policy import memory_veto
from xblago.core.context_fencing import Generation,ContextConflict
from xblago.core.messages import ConversationTurn
from xblago.integrations.web import ApiError
from xblago.agents.personal_assistant import _safe_history_text

FLAG='BLAGO_STAGING_BIOGRAPHY'
LABELS={'name':'Имя','age':'Возраст','city':'Город','interest:study':'Интерес','skill:teaching':'Умение','goal:workshop':'Цель'}
PATTERNS=(
 ('name','fact',r'Меня зовут\s+([^,.;!?]+)'),
 ('age','fact',r'мне\s+(\d{1,3})\s+(?:год|года|лет)\b'),
 ('city','fact',r'я живу в\s+([^,.;!?]+)'),
 ('interest:study','interest',r'(?:Я\s+)?Изучаю\s+([^.;!?]+)'),
 ('skill:teaching','skill',r'(?:Я\s+)?Могу\s+(научить\s+[^.;!?]+)'),
 ('goal:workshop','goal',r'(?:Я\s+)?Хочу\s+([^.;!?]+)'),
)


def enabled():return os.getenv(FLAG)=='synthetic-only'


def extract(text):
    if not isinstance(text,str) or not 1<=len(text)<=4000 or memory_veto(text) or is_sensitive_memory('',text):return []
    # Strict supported self-biography grammar; no quoted/third-party/uncertain claims.
    if re.search(r'[?«»"“”]|\b(?:не|если|возможно|наверное|кажется|он|она|знакомый|подруга|сказал)\b',text,re.I):return []
    fields=[];spans=[]
    for key,category,pattern in PATTERNS:
        hits=list(re.finditer(r'(?<!\w)'+pattern,text,re.I))
        if len(hits)>1:return []
        if not hits:continue
        m=hits[0];value=m[1].strip()
        if not value or len(value)>160:return []
        if key=='age' and not 1<=int(value)<=120:return []
        fields.append({'key':key,'category':category,'label':LABELS[key],'value':value,'quote':m[0].strip(),'span':[m.start(),m.end()]})
        spans.append((m.start(),m.end()))
    # Reject leftovers rather than misinterpret unsupported material as biography.
    rest=text
    for start,end in sorted(spans,reverse=True):rest=rest[:start]+rest[end:]
    if rest.strip(' ,.;!\n\t'):return []
    return fields


def mac(token,draft):
    return hmac.new(token.encode(),json.dumps(draft,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode(),hashlib.sha256).hexdigest()


def authorize(app,uid,token):
    def check(db):
        if app.identity.session_row(db,token)['blago_user_id']!=uid:raise ContextConflict()
    return check


def preview(app,uid,text,token):
    fields=extract(text)
    if len(fields)<3:
        if not isinstance(text,str) or len(re.findall(r'меня зовут|мне\s+\d|я живу|изучаю|могу научить|хочу',text,re.I))<3:return None
        fields=[]
    generation=Generation(app.store,uid,authorize=authorize(app,uid,token))
    if fields:
        reply='Черновик биографии — ещё не сохранён:\n'+'\n'.join(f'{f["label"]}: {f["value"]}' for f in fields)
        reply+='\nВыбери факты для памяти, исправь значения или пропусти их. Умение не публикуется как предложение помощи. Пропущенное останется только в истории этой беседы.'
    else:
        reply=('Из этого сообщения ничего не записано в долговременную память: ты попросил не запоминать.' if memory_veto(text)
               else 'Не удалось однозначно разобрать биографию. Факты из этого сообщения не сохранены. Уточни их отдельными прямыми фразами о себе.')
    try:
        with app.store._locked_transaction() as db:
            generation.record((ConversationTurn('user',_safe_history_text(text)),ConversationTurn('assistant',reply)))
            generation.commit()
            if not fields:return {'reply':reply,'biography_status':'NOT_SAVED'}
            row=db.execute("SELECT id FROM dialogue_turns WHERE blago_user_id=? AND role='user' AND text=? ORDER BY id DESC LIMIT 1",(uid,text)).fetchone()
            version=tuple(db.execute('SELECT revision,epoch FROM context_versions WHERE blago_user_id=?',(uid,)).fetchone())
            draft={'turn_id':row['id'],'version':list(version),'fields':fields}
            signature=mac(token,draft)
        return {'reply':reply,'biography_draft':draft,'draft_mac':signature}
    except BaseException:
        generation.reject();raise


def confirm(app,uid,data,token):
    if not isinstance(data,dict) or set(data)!={'draft','mac','choices'}:raise ApiError(400,'Неверный формат подтверждения биографии')
    draft,signature,choices=data['draft'],data['mac'],data['choices']
    if not isinstance(draft,dict) or not isinstance(signature,str) or not hmac.compare_digest(mac(token,draft),signature):raise ApiError(403,'Черновик недоступен в этой сессии')
    if not isinstance(choices,list) or len(choices)>8:raise ApiError(400,'Неверный выбор фактов')
    generation=Generation(app.store,uid,authorize=authorize(app,uid,token))
    try:
        with app.store._locked_transaction() as db:
            if list(generation.version)!=draft.get('version'):raise ContextConflict()
            row=db.execute("SELECT text FROM dialogue_turns WHERE id=? AND blago_user_id=? AND role='user'",(draft.get('turn_id'),uid)).fetchone()
            if not row or extract(row['text'])!=draft.get('fields'):raise ContextConflict()
            fields={f['key']:f for f in draft['fields']}
            if len(choices)!=len(fields) or {c.get('key') for c in choices if isinstance(c,dict)}!=set(fields):raise ApiError(400,'Подтверди или пропусти каждый факт')
            selected=[];phrases=[]
            for choice in choices:
                if set(choice)!={'key','save','value'} or type(choice['save']) is not bool:raise ApiError(400,'Неверный выбор факта')
                field=fields[choice['key']];value=choice['value']
                if not isinstance(value,str) or not 1<=len(value)<=160 or is_sensitive_memory(choice['key'],value) or memory_veto(value):raise ApiError(400,'Недопустимое значение факта')
                if not choice['save']:continue
                if re.search(r'[\n\r;!?«»"<>]|\b(?:не|если|возможно|наверное|кажется)\b',value,re.I):raise ApiError(400,'Нужно однозначное значение факта')
                if field['key']=='age' and (not value.isdecimal() or not 1<=int(value)<=120):raise ApiError(400,'Проверь возраст')
                source='biography_form_consent'
                if value==field['value']:source=f'biography_consent|context_turn:{draft["turn_id"]}'
                record=SemanticMemoryRecord('',field['key'],value,field['category'],source,'confirmed',1.0,'','')
                old=generation.memory.all()
                if field['key'] in old:generation.memory.replace_semantic(record,(field['key'],),old)
                else:generation.memory.save_semantic(record)
                selected.append({'key':field['key'],'value':value,'category':field['category']})
                phrases.append({'name':'Меня зовут ','age':'Мне ','city':'Я живу в ','interest:study':'Я изучаю ','skill:teaching':'Я могу ','goal:workshop':'Я хочу '}[field['key']]+value+(' лет' if field['key']=='age' else ''))
            reply=('Сохранено в личной памяти:\n'+'\n'.join(f'{LABELS[f["key"]]}: {f["value"]}' for f in selected)) if selected else 'Ничего не сохранено в долговременную память.'
            reply+='\nПредложения помощи и публикации не создавались.'
            generation.record((ConversationTurn('user','. '.join(phrases) if selected else 'Пропускаю все факты черновика биографии.'),ConversationTurn('assistant',reply)))
            generation.commit()
            actual=app.store.all_memory(uid)
            if any(actual.get(f['key'])!=f['value'] for f in selected):raise RuntimeError('Biography verification failed')
        return {'reply':reply,'saved':selected,'biography_complete':True}
    except BaseException:
        generation.reject();raise


def source_reply(app,uid,text,token):
    if not re.search(r'откуда.*знаешь.*(?:где я живу|город)',text,re.I):return None
    generation=Generation(app.store,uid,authorize=authorize(app,uid,token))
    try:
        origin=(generation.participant.origins if generation.participant else {}).get('city')
        with app.store._locked_transaction() as db:
            row=db.execute("SELECT text FROM dialogue_turns WHERE id=? AND blago_user_id=? AND role='user'",(origin['turn_id'],uid)).fetchone() if origin else None
            field=next((f for f in extract(row['text']) if f['key']=='city' and f['value']==generation.memory.all().get('city')),None) if row else None
            value=generation.memory.all().get('city')
            if field:
                kind='твоё подтверждение формы' if origin.get('source')=='biography_form_consent' else 'твоя реплика'
                reply=f'В памяти сохранён город: {field["value"]}. Источник — {kind} №{origin["turn_id"]}; точная исходная фраза: «{field["quote"]}».'
            elif isinstance(value,str) and not is_sensitive_memory('city',value):
                reply=f'В памяти сохранился город: {value}. Исходная реплика сейчас недоступна; происхождение записи неизвестно.'
            else:
                reply='Сейчас в доступной памяти нет сведений о твоём городе.'
            generation.record((ConversationTurn('user',_safe_history_text(text)),ConversationTurn('assistant',reply)));generation.commit()
        return {'reply':reply}
    except BaseException:
        generation.reject();raise


UI=r'''<script>
(()=>{
const oldFetch=window.fetch.bind(window);let pending=null;
window.fetch=async(...args)=>{const response=await oldFetch(...args);try{const u=new URL(args[0] instanceof Request?args[0].url:args[0],location.href);if(u.origin===location.origin&&u.pathname==='/api/v1/chat/messages'&&response.ok){const d=await response.clone().json();if(d.biography_draft){pending=d;document.getElementById('biography-consent')?.remove()}}}catch{}return response};
const stream=document.getElementById('chat-stream');
new MutationObserver(()=>{if(!pending||document.getElementById('biography-consent'))return;const p=pending;pending=null;
 const box=document.createElement('section');box.id='biography-consent';box.setAttribute('aria-label','Выбор фактов биографии');box.className='panel';
 const title=document.createElement('h3');title.textContent='Что сохранить в личной памяти?';box.append(title);
 const controls=[];for(const f of p.biography_draft.fields){const row=document.createElement('label');row.textContent=f.label+' ';row.style.cssText='display:grid;grid-template-columns:80px 20px minmax(0,1fr);align-items:center;gap:8px;margin:6px 0';const save=document.createElement('input');save.type='checkbox';save.style.cssText='width:auto;margin:0';save.checked=false;save.dataset.bioKey=f.key;save.setAttribute('aria-label','Сохранить: '+f.label);const value=document.createElement('input');value.value=f.value;value.maxLength=160;value.setAttribute('aria-label','Значение: '+f.label);row.append(save,value);box.append(row);controls.push({f,save,value})}
 const hint=document.createElement('p');hint.textContent='Ничего не публикуется. Отметь только выбранные факты. Остальное не попадёт в долговременную память; исходная реплика останется в истории.';box.append(hint);
 const button=document.createElement('button');button.textContent='Подтвердить выбранные факты';button.type='button';button.dataset.testid='biography-confirm';box.append(button);
 button.onclick=async()=>{button.disabled=true;const feedback=document.createElement('p');feedback.setAttribute('role','status');box.append(feedback);
 try{const me=await oldFetch('/api/v1/me',{credentials:'same-origin'});if(!me.ok)throw Error('Сессия недоступна');const m=await me.json();const r=await oldFetch('/api/v1/biography/confirm',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':m.csrf},body:JSON.stringify({draft:p.biography_draft,mac:p.draft_mac,choices:controls.map(({f,save,value})=>({key:f.key,save:save.checked,value:value.value}))})});const d=await r.json();if(!r.ok)throw Error(d.error||'Запись не удалась');const bubble=document.createElement('div');bubble.className='bubble';bubble.textContent=d.reply;stream.append(bubble);box.remove()}
 catch(e){feedback.textContent='Не удалось подтвердить сохранение. '+e.message+' При потере ответа проверь «Память»: запись могла завершиться до разрыва связи.';button.disabled=false}};
 stream.append(box);
}).observe(stream,{childList:true,subtree:true});
})();
</script>'''
