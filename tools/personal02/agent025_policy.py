"""Owner-verified source units and use-scoped projection over canonical semantic_memory.

No profile table, automatic legacy import or model-selected destructive target.
"""
import json
import re
from datetime import datetime, timezone
from xblago.core.memory import is_sensitive_memory, redact_sensitive_text
from xblago.core.memory_policy import memory_veto
from tools.personal02.runtime import Rejected

from tools.personal02.agent025_time import deadline, state as time_state

SCHEMA='personal025.1'
PREFIX='p025:'
KINDS={'history','need','relation','opportunity'}
USES={'diary_only','future_answers'}

def eligible(text):
    return isinstance(text,str) and 1<=len(text)<=4000 and not memory_veto(text) and not is_sensitive_memory('',text)

def units(text):
    """Never clip a negation, hypothetical or quoted speaker out of its clause."""
    if not eligible(text):return []
    result=[]
    for sentence in re.finditer(r'[^.!?\n]+[.!?]?',text):
        value=sentence[0]
        # Quotes and reported speech remain together, including the attribution.
        cuts=[0]
        if not re.search(r'[«»"“”]|\b(?:сказал\w*|говорит|рассказал\w*|сообщил\w*|пишет|если|возможно|наверное|кажется|якобы|бы)\b',value,re.I):
            cuts += [m.end() for m in re.finditer(r',\s*(?=я\s+|мне\s+|могу\s+|умею\s+)|\s+и\s+(?=могу\s+|я\s+умею)',value,re.I)]
        cuts.append(len(value))
        for a,b in zip(cuts,cuts[1:]):
            raw=value[a:b]
            if b<len(value):raw=re.sub(r'\s+и\s*$','',raw)
            trimmed=raw.strip(' ,\t\r\n')
            if not 3<=len(trimmed)<=240:continue
            start=sentence.start()+a+len(raw)-len(raw.lstrip(' ,\t\r\n'))
            end=start+len(trimmed)
            result.append({'unit':len(result),'quote':text[start:end],'span':[start,end]})
    return result

def qualifiers(quote):
    quoted=bool(re.search(r'[«»"“”]|\b(?:сказал\w*|говорит|рассказал\w*|сообщил\w*|пишет)\b',quote,re.I))
    uncertain=bool(re.search(r'\b(?:может быть|возможно|наверное|кажется|если|якобы|бы|не факт|неправда)\b',quote,re.I))
    mentioned=quoted or bool(re.search(r'\b(?:он|она|они|брат|сестра|коллега|друг|подруга|сосед|соседка)\b|^[А-ЯЁ][а-яё]+\s+из\s+',quote))
    event='в детстве' if re.search(r'\bв детстве\b',quote,re.I) else 'UNKNOWN'
    unavailable=bool(re.search(r'\b(?:отдал|отдала|передал|передала|вернул|вернула|возвратил|возвратила|потерял|потеряла|сломался|сломалась|недоступен|недоступна|не принадлежал|не мой|больше нет|не (?:умею|могу|владею|располагаю|имею)|нет)\b',quote,re.I))
    negated=bool(re.search(r'\bне\s+(?:умею|могу|хочу|нужно|планирую|имею|владею)|\bнет\b',quote,re.I))
    end,precision=deadline(quote)
    owner=bool(re.search(r'\b(?:я|меня|мне|мой|моя|умею|могу|хочу|изучаю|учусь|планирую|мечтаю)\b',quote,re.I))
    return {'subject':'mentioned' if mentioned else 'self' if owner else 'unknown',
            'truth':'QUOTE' if quoted else 'HYPOTHESIS' if uncertain else 'NEGATION' if negated else 'SELF_DECLARED',
            'event_time':event,'availability':'UNAVAILABLE' if unavailable else 'UNKNOWN' if precision=='UNKNOWN' and re.search(r'\bдо\b',quote,re.I) else 'DECLARED' if re.search(r'у меня есть|есть |умею|могу|пользоваться|готов',quote,re.I) else 'UNKNOWN',
            'valid_until':end}

def normalize(raw,source):
    if not eligible(source):raise Rejected('Исходная реплика запрещает сохранение целиком; отдельные части не извлекаются')
    if not isinstance(raw,list) or len(raw)>12:raise Rejected('Неверные кандидаты провайдера')
    allowed={u['unit']:u for u in units(source)};seen=set();out=[]
    for proposal in raw:
        if not isinstance(proposal,dict) or set(proposal)!={'unit','kind'}:raise Rejected('Провайдер вернул неподтверждённое поле')
        number,kind=proposal['unit'],proposal['kind']
        if type(number)is not int or number not in allowed or number in seen or kind not in KINDS:raise Rejected('Кандидат не имеет точного разрешённого источника')
        seen.add(number);u=allowed[number];q=qualifiers(u['quote'])
        # The provider cannot turn another person's statement into an owner skill.
        if q['subject']=='mentioned' and kind in ('opportunity','need'):kind='history'
        if kind=='need' and q['truth']=='NEGATION':kind='history'
        out.append(dict(u,kind=kind,**q))
    return out

def encode_source(meta):return json.dumps(dict(meta,schema=SCHEMA),sort_keys=True,ensure_ascii=False,separators=(',',':'))

def decode_source(record,uid):
    if not record.key.startswith(PREFIX):return None
    try:m=json.loads(record.source)
    except (ValueError,TypeError) as exc:raise Rejected('UNKNOWN_RECOVERY: источник памяти повреждён') from exc
    if (not isinstance(m,dict) or m.get('schema')!=SCHEMA or m.get('owner')!=uid or
        not isinstance(m.get('id'),str) or PREFIX+m.get('id','')!=record.key or m.get('kind') not in KINDS or m.get('use') not in USES or
        m.get('subject') not in ('self','mentioned','unknown') or m.get('truth') not in ('SELF_DECLARED','QUOTE','HYPOTHESIS','NEGATION') or type(m.get('current')) is not bool or type(m.get('version')) is not int or m['version']<1 or type(m.get('history_ids')) is not list):
        raise Rejected('UNKNOWN_RECOVERY: права или версия памяти недоступны')
    return m

def records(store,uid,*,history=False,now=None):
    """Do not import arbitrary legacy records or derive authority from a model key."""
    chosen={}
    all_records=store.all_semantic_memory(uid,include_inactive=True)
    for record in all_records:
        m=decode_source(record,uid)
        if m is None:continue
        item=dict(m,value=record.value,status=record.status,record_id=record.record_id)
        if history:chosen[record.record_id]=item;continue
        old=chosen.get(m['id'])
        if old is None or m['version']>old['version']:chosen[m['id']]=item
        elif m['version']==old['version'] and record.record_id!=old['record_id']:
            raise Rejected('UNKNOWN_RECOVERY: конфликт версий памяти')
    output=[]
    with store._connect() as db:
        for item in chosen.values():
            row=db.execute("SELECT text FROM dialogue_turns WHERE id=? AND blago_user_id=? AND role='user'",(item.get('turn_id'),uid)).fetchone()
            item['source_state']='AVAILABLE' if row and row[0]==item['value'] else 'UNKNOWN'
            item['source_quote']=item['value'] if item['source_state']=='AVAILABLE' else None
            item['source_span']=[0,len(item['value'])] if item['source_state']=='AVAILABLE' else None
            item['time_state']=time_state(item.get('valid_until'),now or datetime.now(timezone.utc))
            output.append(item)
    return sorted(output,key=lambda x:(x['id'],x['version']))

def permitted(items):
    return [x for x in items if x.get('current') is True and x['use']=='future_answers' and x['time_state']!='EXPIRED']

def words(text):
    return {re.sub(r'(?:ами|ями|ого|ему|ом|ем|ой|ей|ах|ях|а|я|у|ю|е|ы|и|ь)$','',x) for x in re.findall(r'[а-яёa-z0-9]{4,}',text.casefold())}

def retrieve(items,query):
    allowed=permitted(items)
    if re.search(r'откуда.*зна|источник|исходн.*реплик',query,re.I):
        specific=[x for x in allowed if words(query)&words(x['value'])]
        return (specific or allowed)[:64]
    if re.search(r'что (?:ты )?помнишь|что мне.*нуж|на что.*опер|кого.*упомин',query,re.I):return allowed[:64]
    if re.search(r'с чего(?: мне)? начать|первый шаг|как теперь быть',query,re.I):
        goals=[x for x in allowed if x['kind']=='need' and x['subject']=='self' and x['truth']=='SELF_DECLARED']
        if len(goals)==1:
            topic=goals[0]['topic'];return [x for x in allowed if x['topic']==topic][:64]
        if len(goals)>1:return goals[:64]
    q=words(query);matched=[x for x in allowed if q & words(x['value'])]
    topics={x['topic'] for x in matched}
    return [x for x in allowed if x['topic'] in topics][:64]

def change_targets(text,items):
    """A model never gets to name a destructive target on its own."""
    if memory_veto(text) or is_sensitive_memory('',text):return []
    if not re.search(r'оговорил|отдал|отдала|передал|передала|исправ|удал|забудь|отоз|вернул|возвратил|потерял|сломал|недоступ|больше.*нет|не принадлежал',text,re.I):return []
    q=words(text)-{'исправ','запис','памят','сведени','данны','удал','информаци'}
    return [x for x in items if q & (words(x['value'])-{'мен','есть','хочу','может','уме','могу'})]
