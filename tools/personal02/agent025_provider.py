"""Local synthetic ChatProvider for protocol tests, NOT a live language model.

It proposes bounded reply plans and source-unit candidates. Server validation,
consent and canonical storage do not trust this implementation. Live inference
quality cannot be measured with this fixture or its rule vocabulary.
"""
import json
import re
from xblago.core.llm import ChatProvider, LlmProviderError
from tools.personal02.runtime import Rejected
from tools.personal02.agent025_policy import qualifiers

ACTIONS={'listen','reflect','next_step','memory','needs','opportunities','relations','source','change','clarify','self_fact','agent','learning'}

class LocalAgent025Provider(ChatProvider):
    transport='IN_PROCESS_SYNTHETIC'
    label='LOCAL_TEST_PROVIDER_NOT_LIVE_MODEL'

    def generate(self,context):
        text=context.user_text;lower=text.casefold();memory=context.memory
        claims=memory.get('claims',[]);items=[]
        for unit in memory.get('source_units',[]):
            value=unit['quote']
            if re.search(r'[?]$',value):continue
            if re.search(r'[«»"“”]|сказал\w*',value,re.I):kind='history'
            elif re.search(r'^[А-ЯЁ][а-яё]+\s+из\s+',value) or re.search(r'\b(?:брат|сестра|коллега|друг|подруга|сосед|соседка)\b',value,re.I):kind='relation'
            elif re.search(r'\b(?:хочу|нужно|нужна|нужен|важно|мечтаю|планирую)\b',value,re.I):kind='need'
            elif re.search(r'\bу меня\b',value,re.I) or re.search(r'\b(?:есть|умею|могу|пользоваться|навык|владею|отдал|передал|вернул|возвратил|потерял|сломался|недоступен)\b',value,re.I):kind='opportunity'
            elif re.search(r'\b(?:детств|вспомина|слушал|рассказ|работ|живу|зовут|мне|дум|учусь|учится|называется|изучаю|переводит|показала|показал)',value,re.I):kind='history'
            else:continue
            items.append({'unit':unit['unit'],'kind':kind})
        field=None
        if re.search(r'как (?:тебя|ты).*зовут|кто ты|что ты за',lower):action='agent'
        elif re.search(r'\b(?:как|где|каком|какой|что)\b.*(?:меня зовут|мо[её] имя|я живу|мо[йя] город|я умею)',lower):
            action='self_fact'
            field=r'зовут|имя' if re.search(r'зовут|имя',lower) else r'живу|город' if re.search(r'живу|город',lower) else r'умею|навык'
        elif re.search(r'откуда.*зна|источник|исходн.*реплик',lower):action='source'
        elif re.search(r'что (?:ты )?помнишь|что.*сохранен',lower):action='memory'
        elif re.search(r'что мне.*нуж|какие.*потребност',lower):action='needs'
        elif re.search(r'на что.*опер|какие.*возможност|чем.*располага',lower):action='opportunities'
        elif re.search(r'кого.*упомин|кто\b|как(?:ой|ая|ое|ие)\b.*(?:показ|сказ|помог|перевод)|согласил[а-я]*.*\?',lower):action='relations'
        elif memory.get('proposed_change'):action='change'
        elif re.search(r'просто.*выслуш|без.*план|не.*предлагай',lower):action='listen'
        elif re.search(r'с чего(?: мне)? начать|как теперь быть|что (?:можно )?сделать сейчас|что делать|первый шаг|наш[её]л|верн[её]мся',lower):action='next_step'
        elif re.search(r'\?$',lower) and re.search(r'научиться|обуч|освоить|изуч',lower):action='learning'
        else:action='reflect' if items else 'clarify'
        if action=='relations':
            related=[c for c in claims if c['kind']=='relation'];specific=[c for c in related if {w[:5] for w in re.findall(r'[а-яё]{5,}',lower)}&{w[:5] for w in re.findall(r'[а-яё]{5,}',c['value'].casefold())}];claims=specific or related
        if field:claims=[c for c in claims if c['subject']=='self' and c['truth']=='SELF_DECLARED' and re.search(field,c['value'],re.I)]
        if action=='agent':claims=[]
        return json.dumps({'action':action,'refs':[c['id'] for c in claims],'items':items},ensure_ascii=False)

def validate_plan(raw,claims):
    try:value=json.loads(raw)
    except (ValueError,TypeError,RecursionError) as exc:raise Rejected('Провайдер не подготовил проверяемый ответ; ничего не сохранено') from exc
    if not isinstance(value,dict) or set(value)!={'action','refs','items'} or value.get('action') not in ACTIONS:
        raise Rejected('Ответ провайдера содержит неподтверждённое утверждение; ничего не сохранено')
    refs=value['refs'];known={c['id'] for c in claims}
    if (not isinstance(refs,list) or len(refs)>64 or any(not isinstance(r,str) or r not in known for r in refs)
            or len(refs)!=len(set(refs))):
        raise Rejected('Ответ ссылается на недоступные личные сведения; ничего не сохранено')
    return value

def render_reply(plan,claims,candidates,*,change=None,user_text=''):
    """Personal assertions are rendered from evidence, never model-authored prose."""
    lookup={c['id']:c for c in claims};used=[lookup[r] for r in plan['refs']]
    action=plan['action'];assertions=[]
    def quote(item):
        assertions.append({'id':item['id'],'quote':item['value'],'truth':item['truth']})
        return '«'+item['value']+'»'
    if action=='learning':
        topic=re.search(r'(?:научиться|освоить|изучить)\s+(.+?)[?.!]*$',user_text,re.I)
        label=topic[1].rstrip('?.!') if topic else 'этому навыку'
        return 'Чтобы начать '+label+', можно выбрать один короткий пример и разобрать его по шагам. Что ты уже пробовал по этой теме?',[]
    if action=='agent':return 'Я персональный помощник БЛАГО. Сейчас это локальный тестовый режим, живая языковая модель не подключена.',[]
    if action=='self_fact':
        current=[c for c in used if c['subject']=='self' and c['truth']=='SELF_DECLARED']
        if not current:return 'Сейчас я не вижу подходящего сохранённого сведения о тебе в доступном контексте.',[]
        return 'Ты сообщил: '+'; '.join(quote(c) for c in current)+'.',assertions
    if action=='change' and change:
        return ('Учту это в этом разговоре. Долговременная память пока не изменена. '
                'Можно отдельно подтвердить поправку или отменить её.'),[]
    if action=='source':
        if not used:return 'Сейчас у меня нет доступного сохранённого сведения с разрешением на использование. Источник какого факта тебя интересует?',[]
        if len(used)>1:return 'В памяти несколько подходящих сведений. Источник какого из них показать?',[]
        c=used[0]
        if c['source_state']=='AVAILABLE':
            answer='Источник — твой подтверждённый фрагмент: '+quote(c)+'. Запись сохранена '+c['saved_at']+'.'
        else:answer='В моей памяти сохранилось '+quote(c)+'. Исходная реплика сейчас недоступна (UNKNOWN).'
        return answer,assertions
    if action in ('memory','needs','opportunities','relations'):
        if action=='needs':used=[c for c in used if c['kind']=='need']
        if action=='opportunities':used=[c for c in used if c['kind']=='opportunity' and c['subject']=='self' and c['truth']=='SELF_DECLARED' and c['availability']=='DECLARED']
        if action=='relations':used=[c for c in used if c['kind']=='relation']
        if not used:return 'Сейчас я не вижу подходящих актуальных сведений, разрешённых для будущих ответов.',[]
        answer='Ты сохранил: '+'; '.join(quote(c) for c in used)+'.'
        if action=='relations':answer+=' Это частные сообщения рассказчика, не согласие этих людей помогать. Тёзки остаются разными упоминаниями.'
        return answer,assertions
    if action=='next_step':
        goals=[c for c in used if c['kind']=='need' and c['subject']=='self' and c['truth']=='SELF_DECLARED']
        available=[c for c in used if c['kind']=='opportunity' and c['subject']=='self' and c['truth']=='SELF_DECLARED' and c['availability']=='DECLARED']
        if not goals:return 'Сейчас я не вижу в доступном контексте сохранённой цели по этой теме. К чему ты хотел вернуться?',[]
        if len(goals)>1:return 'Есть несколько сохранённых целей по этой теме. С какой начнём?',[]
        answer='Ты хотел вернуться к цели: '+quote(goals[0])+'. '
        devices=[c for c in available if re.search(r'магнитофон|плеер|аппарат|проигрывател|сканер|оборудован',c['value'],re.I)]
        materials=[c for c in available if c not in devices and not re.search(r'минут|полчас|воскресен|час|умею|навык',c['value'],re.I)]
        times=[c for c in available if re.search(r'минут|полчас|воскресен|час',c['value'],re.I)]
        skills=[c for c in available if re.search(r'умею|навык',c['value'],re.I)]
        if times:answer+='Ты выбрал для себя '+quote(times[0])+'. '
        if skills:answer+='Можно опереться на навык, который ты отметил: '+quote(skills[0])+'. '
        if materials:
            answer+='У тебя отмечено '+quote(materials[0])+'. Можно выбрать один фрагмент этого материала и сопоставить его с целью, не заполняя пробелы догадками. '
        if devices:
            answer+='Ты сообщал '+quote(devices[0])+'. Можно начать с одной записи и проверить аппарат на менее ценной записи; исправность пока неизвестна. Ты уже проверял, работает ли он?'
        elif materials:
            answer+='Какой небольшой результат ты хотел бы получить за доступное время?'
        elif skills:
            answer+='Можно опереться на '+quote(skills[0])+'. Доступное оборудование мне не подтверждено; сначала можно составить список того, что потребуется. Хочешь сравнить варианты без собственного аппарата?'
        else:answer+='Выбери один небольшой безопасный шаг; нужные средства пока неизвестны. Что у тебя уже есть для начала?'
        return answer,assertions
    need=next((c for c in candidates if c['kind']=='need'),None)
    story=next((c for c in candidates if c['kind']=='history'),None)
    if action=='listen':return 'Я слушаю. Не обязательно превращать воспоминание в задачу или план.',[]
    if need:return 'Похоже, для тебя важно то, что ты описал: «'+need['quote']+'». Хочешь рассказать об этом подробнее или вместе подумать, с чего начать?',[]
    if story:return 'Спасибо, что рассказал. Можно просто побыть с этим воспоминанием, без плана действий.',[]
    return 'Я здесь. Можем продолжить разговор без сохранения. Что сейчас важнее обсудить?',[]
