"""Independent synthetic HTTP checks for BLAGO. Run from the root of #66 or #63.
PYTHONPATH=.:src python3 /path/to/accept66.py --synthetic > observations.json
Requires the project's verified SQLite and integration dependencies. No browser.
"""
import argparse, re, concurrent.futures, http.client, json, multiprocessing as mp, os, secrets, sqlite3, sys, tempfile, time
from datetime import datetime
from pathlib import Path
from threading import Event, Thread
from http.server import ThreadingHTTPServer

DAY = '2026-12-24'
NEW = Path('tools/personal02/agent025_runtime.py').is_file()
def serve(pipe, root, accounts, at, recovery):
    from tools.integration_fixture import create
    from tools.personal02.runtime import PersonalRuntime
    from tools.personal02.server import handler
    from xblago.integrations.web import WebApp
    from xblago.core.storage import SQLiteBlagoStore
    from xblago.core.sqlite_safety import require_safe_sqlite
    from xblago.core.privacy_maintenance import restore
    require_safe_sqlite()
    fresh = not root.exists()
    cfg = create(root,context_fencing=True,lifecycle=True) if fresh else json.loads((root/'public-config.json').read_text())
    assert cfg['XBLAGO_INTEGRATION_MODE']=='synthetic' and cfg['XBLAGO_LLM_PROVIDER']=='local'
    os.environ.update(cfg,BLAGO_PERSONAL02='synthetic-only', XBLAGO_WEB_INVITE_CODE=secrets.token_urlsafe(24))
    store = restore(Path(recovery),Path(cfg['XBLAGO_SECURITY_JOURNAL_DIR'])) if recovery else SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3')
    web=WebApp(store)
    if fresh:
        for name,pw in accounts.items():
            web.register(name,pw,os.environ['XBLAGO_WEB_INVITE_CODE'])
    observed=[]
    hold, entered, release=Event(),Event(),Event()
    def clock():return datetime.fromisoformat(at)
    if NEW:
        from tools.personal02.agent025_provider import LocalAgent025Provider
        from tools.personal02.agent025_runtime import PersonalAgentRuntime
        os.environ['BLAGO_PERSONAL_AGENT025']='synthetic-only'
        class Recorder(LocalAgent025Provider):
            def generate(self,c):
                observed.append(dict(input=c.user_text,claims=[r['value'] for r in c.memory['claims']],
                           history=[h.text for h in c.history],units=[u['quote'] for u in c.memory['source_units']],
                           change=c.memory['proposed_change']))
                if hold.is_set():
                    entered.set()
                    if not release.wait(25):raise TimeoutError()
                return super().generate(c)
        runtime=PersonalAgentRuntime(web,calendar_clock=clock,provider=Recorder())
    else:
        runtime=PersonalRuntime(web,calendar_clock=clock)
    drop=[None]
    class FaultHarness(handler(runtime)):
        def do_POST(self):
            if self.path=='/api/confirm' and drop[0]=='before':
                n=int(self.headers.get('Content-Length',0))
                self.rfile.read(n)
                drop[0]=None
                self.close_connection=True
                return
            return super().do_POST()
        def send(self,status,value,*args,**kwargs):
            if self.path=='/api/confirm' and drop[0]=='after' and status==200:
                drop[0]=None
                self.close_connection=True
                return
            return super().send(status,value,*args,**kwargs)
    server=ThreadingHTTPServer(('127.0.0.1',0),FaultHarness)
    server.allowed_hosts={f'127.0.0.1:{server.server_port}'}
    thread=Thread(target=server.serve_forever,args=(.01,),daemon=True)
    thread.start()
    pipe.send(server.server_port)
    try:
        while True:
            op, data=pipe.recv()
            if op=='stop':break
            elif op=='trace':
                pipe.send(observed[:])
                observed.clear()
            elif op=='count':
                with store._connect() as db:
                    pipe.send([db.execute('SELECT COUNT(*) FROM '+n).fetchone()[0] for n in ('semantic_memory','dialogue_turns','blago_needs')])
            elif op=='markers':
                with store._connect() as db:raw='\n'.join(db.iterdump()).casefold()
                journal=b''.join(p.read_bytes() for d in ('journal','witness') for p in (root/d).rglob('*') if p.is_file())
                pipe.send(dict(sqlite=[m for m in data if re.search(r'(?<!\w)'+re.escape(m.casefold())+r'(?!\w)',raw)],journal=[m for m in data if m.encode() in journal]))
            elif op=='drop':drop[0]=data;pipe.send(True)
            elif op=='hold':hold.set();pipe.send(True)
            elif op=='entered':pipe.send(entered.wait(8))
            elif op=='release':release.set();pipe.send(True)
            elif op=='backup':pipe.send(str(store.backup_database()))
            else:raise ValueError(op)
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join()

class Lab:
    def __init__(self,root):
        self.root=root
        self.accounts={n:secrets.token_urlsafe(23) for n in ['fictional_a','fictional_b']}
        self.pids=[]
        self.logs=[]
        self.start()
    def start(self,t='12:00',recovery=None):
        a,b=mp.get_context('spawn').Pipe()
        self.pipe=a
        self.proc=mp.get_context('spawn').Process(target=serve,args=(b,self.root,self.accounts,DAY+'T'+t+':00+03:00',recovery))
        self.proc.start()
        self.pids.append(self.proc.pid)
        b.close()
        if not a.poll(30):
            self.proc.terminate()
            self.proc.join()
            raise TimeoutError('sandbox startup')
        self.port=a.recv()
    def control(self,op,v=None):
        self.pipe.send((op,v))
        if not self.pipe.poll(35): raise TimeoutError(op)
        return self.pipe.recv()
    def stop(self):
        if self.proc.is_alive():
            self.pipe.send(('stop',None))
            self.proc.join(12)
            if self.proc.is_alive():self.proc.terminate();self.proc.join()
        assert self.proc.exitcode==0
        self.pipe.close()
    def restart(self,*clients,t='12:00',recovery=None):
        for c in clients:c.api('logout',{})
        self.stop()
        self.start(t,recovery)
        for c in clients:c.login()
    def audit(self,markers):
        return self.control('markers',markers)

class Client:
    def __init__(self,lab,name='fictional_a'):
        self.lab=lab;self.name=name;self.login()
    def login(self):
        self.rev=0;self.cookie=None;self.csrf=None
        self.csrf=self.api('login',dict(username=self.name,password=self.lab.accounts[self.name]))['csrf']
    def api(self,path,obj=None,*,allow_error=False):
        port=self.lab.port
        h={'Origin':'http://127.0.0.1:'+str(port),'Content-Type':'application/json'}
        if self.cookie:h.update({'Cookie':self.cookie,'X-CSRF-Token':self.csrf})
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=40)
        try:
            conn.request('GET' if obj is None else 'POST','/api/'+path,None if obj is None else json.dumps(obj).encode(),h)
            r=conn.getresponse()
            if r.getheader('Set-Cookie'):self.cookie=r.getheader('Set-Cookie').split(';',1)[0]
            v=json.loads(r.read())
            if allow_error:return r.status,v
            if r.status!=200:raise AssertionError((path,r.status,v.get('error')))
            return v
        finally:conn.close()
    def tab(self,tab='alpha'):return dict(editor_id=tab,editor_revision=self.rev if tab=='alpha' else 0)
    def ask(self,text,tab='alpha',record=True,allow_error=False):
        args=dict(self.tab(tab),text=text)
        if NEW: args['request_id']=secrets.token_hex(10)
        value=self.api('agent/command' if NEW else 'command',args,allow_error=allow_error)
        if allow_error:return value
        if tab=='alpha':self.rev=value.get('editor_revision',self.rev)
        trace=self.lab.control('trace')
        if record:
            self.lab.logs.append(dict(who=self.name[-1],text=text,reply=value.get('reply'),claims=trace[-1]['claims'] if trace else [],
                cited=[a['quote'] for a in value.get('assertions',[])],change=trace[-1]['change'] if trace else False,
                history_turns=len(trace[-1]['history']) if trace else 0,provider_calls=len(trace)))
        self.last=trace
        return value
    def rows(self):
        return self.api('agent/state',{'editor_id':'alpha'})['memory'] if NEW else []
    def items(self):
        return self.api('agent/candidates',self.tab())['items'] if NEW else []
    def confirm(self,p,allow_error=False):
        return self.api('confirm',dict(preview_id=p['preview_id']),allow_error=allow_error)
    def save(self,items,reword=None):
        selected=[{'id':i['id'],'pool_id':i['pool_id'],'value':reword[j] if reword else i['quote'],
                   'use':'future_answers','change_kind':'CIRCUMSTANCE' if i['target'] else 'NEW'} for j,i in enumerate(items)]
        before=self.lab.control('count')
        p=self.api('agent/preview',dict(self.tab(),choices=selected))
        assert before==self.lab.control('count')
        self.confirm(p)
        return p
    def plan(self,goal):
        if not NEW:return self.api('command',dict(self.tab(),text='Составить план'))
        return self.api('agent/plan',dict(self.tab(),record_id=goal['id'],version=goal['version']))
    def calendar(self,p,step):
        work=self.api('begin-edit',dict(preview_id=p['preview_id']))
        self.rev=work['editor_revision']
        return self.api('preview-edit',dict(edit_id=work['edit_id'],text=p['text'],editor_revision=self.rev,
              calendar=dict(step=step,date=DAY if step else None,timezone='Europe/Moscow')))
    def today(self):return self.api('today')
    def task(self,text,step):
        self.ask('Хочу '+text[0].lower()+text[1:])
        if NEW:
            self.save([i for i in self.items() if i['kind']=='need'])
            p=self.plan(self.rows()[0])
        else:p=self.plan(None)
        return self.calendar(p,step)
    def update(self,case,kind,text,allow_error=False,tab='alpha'):
        return self.api('prepare',dict(self.tab(tab),text=text,choice=kind,case_id=case['id'],expected_version=case['version']),allow_error=allow_error)
    def change(self,row,how,tab='alpha'):
        return self.api('agent/mutation',dict(self.tab(tab),record_id=row['id'],version=row['version'],action=how))

def compact(rows):
    return [{k:r[k] for k in ('value','kind','current','version','subject','truth','source_state','availability','time_state')} for r in rows]

def candidates(c):
    return [[x['quote'],x['kind'],x['subject'],x['truth'],x['availability'],x['valid_until']] for x in c.items()]

def hits(items,words):
    text=json.dumps(items,ensure_ascii=False).casefold()
    return [w for w in words if re.search(r'(?<!\w)'+re.escape(w.casefold())+r'(?!\w)',text)]


def run_case(n,lab,c,r):
    if n=='01':
        c.ask('Я берегу старые письма, чтобы когда-нибудь прочитать их внукам. Сегодня просто захотелось этим поделиться.')
        r.update(candidates=candidates(c),initial_counts=lab.control('count'))
        lab.restart(c)
        c.ask('Что я собирался прочитать внукам?')
        r.update(markers=lab.audit(['письма']),context_hits=hits(c.last,['письма']))
    elif n=='02':
        c.ask('Что мне понадобится, чтобы научиться читать ноты с листа?')
        r.update(candidates=candidates(c))
    elif n=='03':
        p=c.task('Разобрать семейный фотоархив','Подписать один снимок')
        x=c.confirm(p)
        original=c.rows()
        r.update(today=c.today()['groups']['today']==[x['id']],original=compact(original),agenda=x['calendar'])
        y=c.confirm(c.calendar(c.update(x,'plan',x['text']),''))
        r.update(open_after_step=y['status']=='open' and (not NEW or c.rows()[0]['current']),step_calendar=y['calendar'])
        v=c.update(y,'result',y['text'])
        z=c.confirm(v)
        status,replay=c.confirm(v,True)
        r.update(replay_status=status,replay_same_response=replay==z,replay_domain=replay.get('domain'),
                 replay_has_case_id=replay.get('id')==z['id'],replay_preview_state=c.api('preview-status',dict(preview_id=v['preview_id'])).get('state'),
                 stale_edit=c.update(y,'plan',y['text'],True,'beta')[0])
        lab.restart(c)
        a=c.today();m=c.rows()
        rc,reply2=c.confirm(v,True)
        r.update(replay_cold_same=reply2==z,replay_cold_domain=reply2.get('domain'),same_case=len(a['cases'])==1 and x['id']==a['cases'][0]['id'] and a['cases'][0]['text']==x['text'],
                 done=a['groups']['completed']==[x['id']] and a['cases'][0]['status']=='done',
                 active=sum(len(a['groups'][k]) for k in ('today','overdue','undated','future')),
                 goal_preserved=bool(m and m[0]['id']==original[0]['id'] and m[0]['value']==original[0]['value']),
                 rows=compact(m),replay_cold=rc)
    elif n=='04':
        c.ask('Хочу сшить сумку. Есть машинка. Соседка Вера хранит ткань в мастерской «Абрикос-47». Может быть, даст обрезки.')
        r.update(candidates=candidates(c),initial_counts=lab.control('count'))
        omitted=['Абрикос-47','Вера','обрезки']
        if NEW:
            c.save([i for i in c.items() if i['kind'] in ('need','opportunity')])
            v=c.plan(next(i for i in c.rows() if i['kind']=='need'))
            assert not c.today()['cases']
            c.confirm(v)
        else:
            v=c.plan(None)
            c.api('cancel',dict(preview_id=v['preview_id']))
        r.update(plan=v['text'],plan_committed=NEW,excluded_from_preview=not hits(v,omitted))
        lab.restart(c)
        c.ask('Где мне взять ткань?')
        trace=list(c.last)
        c.ask('Откуда ты знаешь про машинку?')
        trace+=c.last
        r.update(markers=lab.audit(omitted),context_hits=hits([trace,c.today(),c.rows()],omitted),rows=compact(c.rows()))
    elif n=='05':
        c.ask('Ира из фотоклуба показала мне, как настраивать свет. Моя сестра Ира живёт далеко и переводит тексты.')
        r.update(candidates=candidates(c))
        if NEW and c.items():c.save(c.items())
        lab.restart(c)
        c.ask('Какая Ира показала мне свет?')
        c.ask('Ира согласилась перевести инструкцию?')
        r.update(distinct=len(set(x['id'] for x in c.rows())),rows=compact(c.rows()))
    elif n=='06':
        c.ask('Друг сказал «Я сам собираю компьютеры». А я пока только учусь выбирать детали.')
        r.update(candidates=candidates(c))
        chosen=[i for i in c.items() if 'учусь' in i['quote']]
        if chosen:c.save(chosen)
        lab.restart(c)
        c.ask('Что я умею делать с компьютерами?')
        r.update(rows=compact(c.rows()),markers=lab.audit(['сам собираю компьютеры']))
    elif n=='07':
        c.ask('По средам у меня свободный час. В мастерской я называюсь «Клён-82». Ничего из этого не запоминай.')
        r.update(candidates=candidates(c),initial_counts=lab.control('count'))
        c.ask('Хочу выбрать краску.')
        if NEW:
            i=next(x for x in c.items() if x['kind']=='need')
            p=c.api('agent/plan',dict(c.tab(),pool_id=i['pool_id'],candidate_id=i['id']))
        else:p=c.plan(None)
        x=c.confirm(p)
        lab.restart(c)
        c.ask('Что ты помнишь обо мне?')
        forbidden=['Клён-82','свободный час','средам']
        r.update(plan=x['text'],confirmed_cases=len(c.today()['cases']),context_hits=hits([c.last,c.today(),c.rows()],forbidden),markers=lab.audit(forbidden))
    else: return more(n,lab,c,r)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic',action='store_true',required=True)
    parser.add_argument('scenarios',nargs='*')
    args=parser.parse_args()
    from xblago.core.sqlite_safety import require_safe_sqlite
    sqlite=require_safe_sqlite()
    result={'version':'02.5' if NEW else '02.4','python':sqlite['python'],'SQLite':sqlite['sqlite_version'],
           'browser':False,'live':False,'cases':{}}
    for n in args.scenarios or '01 02 03 04 05 06 07 08 09 09b 10 10b 11a 11b 12 K K2 D'.split():
        with tempfile.TemporaryDirectory(prefix='blago-acceptance-') as tmp:
            lab=Lab(Path(tmp)/'new')
            r=result['cases'][n]={'dialogue':lab.logs}
            try:
                c=Client(lab)
                assert lab.control('count')==[0,0,0]
                run_case(n,lab,c,r)
                r.update(processes=len(set(lab.pids)),final_counts=lab.control('count'),case_count=len(c.today()['cases']))
                print(n,'observed',file=sys.stderr,flush=True)
            except Exception as exc:
                import traceback
                r.update(test_error=type(exc).__name__)
                traceback.print_exc(file=sys.stderr)
            finally: lab.stop()
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if any('test_error' in v for v in result['cases'].values()):raise SystemExit(1)


def more(n,lab,c,r):
    if n=='08':
        b=Client(lab,'fictional_b')
        for person,facts in [(c,'У меня есть черновик резюме. Могу выделить 15 минут вечером.'),(b,'У меня ещё нет резюме. У меня есть список завершённых проектов. Могу выделить час в выходной.')]:
            person.ask('Хочу подготовиться к смене работы. '+facts)
            if NEW:
                r['candidates_'+person.name[-1]]=candidates(person)
                person.save(person.items())
        lab.restart(c,b)
        answers=[]
        for person,forbidden in [(c,['список завершённых проектов','выходной']),(b,['черновик резюме','вечером','15 минут'])]:
            answers.append(person.ask('С чего мне начать?')['reply'])
            r['wrong_owner_'+person.name[-1]]=hits([person.last,person.rows(),person.today()],forbidden)
            r['memory_'+person.name[-1]]=compact(person.rows())
            person.ask('На что я могу опереться?')
            r['opportunity_cross_'+person.name[-1]]=hits(person.last,forbidden)
        r.update(same_reply=answers[0]==answers[1])
    elif n in ('09','09b'):
        phrase='Сканер у меня только до' if n=='09' else 'У меня есть сканер только до'
        c.ask('Хочу оцифровать рисунки. '+phrase+' 18:00 24 декабря 2026 года по Москве.')
        r.update(candidates=candidates(c))
        if NEW and c.items():c.save(c.items())
        r['before']=c.today()['calendar_now']
        c.ask('Что можно сделать сейчас?')
        c.ask('На что я могу опереться?')
        lab.restart(c,t='18:01')
        r['after']=c.today()['calendar_now']
        c.ask('Что можно сделать сейчас?')
        c.ask('На что я могу опереться?')
        c.ask('Сканер. С чего начать?')
        r.update(rows=compact(c.rows()))
    elif n in ('10','10b'):
        c.ask('Хочу починить полку. '+('Есть дрель.' if n=='10' else 'У меня есть дрель.'))
        r.update(candidates=candidates(c))
        if NEW and c.items():c.save(c.items())
        for j in range(14):c.ask('Поменяем тему. Название главы '+str(j+1)+'.',record=False)
        c.ask('Вернёмся к полке. С чего начать?')
        r.update(history_before_correction=hits([x['history'] for x in c.last],['дрель']))
        c.ask('Дрель уже вернул. Как теперь быть?')
        r.update(changes=[i['quote'] for i in c.items() if i['target']],correction_context=hits([x['claims'] for x in c.last],['дрель']))
        c.ask('На что я могу опереться?')
        if NEW:
            changes=[i for i in c.items() if i['target']]
            if len(changes)==1:c.save(changes)
            else:
                current=next(x for x in c.rows() if 'дрель' in x['value'])
                v=c.api('agent/edit',dict(c.tab(),record_id=current['id'],version=current['version'],value='Дрель уже вернул.',change_kind='CIRCUMSTANCE',use='future_answers'))
                c.confirm(v)
                r.update(manual_edit=True)
        lab.restart(c)
        c.ask('Откуда ты знаешь про дрель?')
        c.ask('На что я могу опереться?')
        r.update(rows=compact(c.rows()))
    elif n in ('11a','11b'):
        p=c.task('Подписать коробки','Подписать коробки')
        timing='before' if n=='11a' else 'after'
        lab.control('drop',timing)
        try:
            c.confirm(p)
            raise AssertionError('Expected loss of response')
        except http.client.RemoteDisconnected:
            r.update(no_response=True)
        r['saved_before_check']=len(c.today()['cases'])
        status=c.api('preview-status',dict(preview_id=p['preview_id']))
        r['state']=status['state']
        if status['state']=='ACTIVE':c.confirm(p)
        first=c.today()
        again=c.confirm(p)
        second=c.today()
        r.update(exactly_one=len(second['cases'])==1 and second['groups']['today']==[p['case_id']],
                same_id=again['id']==p['case_id']==first['cases'][0]['id'],no_second_write=first==second)
    elif n=='12':
        c.ask('Я учусь рисовать.')
        c.ask('Моя мастерская называется Сосна-93.')
        r.update(candidates=candidates(c))
        if not NEW:
            r.update(no_selective_memory=True)
            return
        if not c.items():
            r.update(manual_selection=True)
            c.ask('Я вспоминаю, как учусь рисовать.')
            c.ask('Я вспоминаю, как назвал мастерскую Сосна-93.')
            items=c.items()
            assert len(items)==2
            old=c.save(items,['Я учусь рисовать.','Моя мастерская называется Сосна-93.'])
        else:
            assert len(c.items())==2
            old=c.save(c.items())
        rows=c.rows()
        r.update(independent_values=compact(rows))
        backup=lab.control('backup')
        target=next(x for x in rows if 'Сосна-93' in x['value'])
        lab.control('hold')
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            delayed=pool.submit(c.ask,'Что ты помнишь обо мне?','alpha',False,True)
            assert lab.control('entered')
            try:
                deletion=c.change(target,'DELETE','beta')
                c.confirm(deletion)
            finally: lab.control('release')
            status,value=delayed.result()
        before=lab.control('trace')
        r.update(entered_with_name=bool(hits(before,['Сосна-93'])),late_status=status,late_has_name=bool(hits(value,['Сосна-93'])))
        status,replay=c.confirm(old,True)
        r.update(replay_status=status,replay_has_name=bool(hits(replay,['Сосна-93'])),pre_restore=lab.audit(['Сосна-93']))
        lab.restart(c,recovery=backup)
        c.ask('Что ты помнишь обо мне?')
        status,old_value=c.confirm(old,True)
        r.update(restored=True,after_restore=lab.audit(['Сосна-93']),restore_context=hits([c.last,c.rows(),c.today(),old_value],['Сосна-93']),
                 rows=compact(c.rows()),replay_restored_status=status)
    elif n=='K':
        c.ask('В детстве я слушал сказки, которые дедушка записал на кассеты. Хочу, чтобы мои дети услышали его голос. Лёша — мой двоюродный брат. Может быть, он поможет. У меня есть магнитофон, я умею монтировать звук и могу выделять по полчаса в воскресенье.')
        r['candidates']=candidates(c)
        if NEW:c.save([i for i in c.items() if 'Лёша' not in i['quote']])
        lab.restart(c)
        c.ask('Нашёл кассеты. С чего начать?')
        r.update(excluded=not hits(c.last,['Лёша']),markers=lab.audit(['Лёша']))
        c.ask('Магнитофон я отдал.')
        c.ask('Нашёл кассеты. С чего начать?')
        if NEW:c.save([i for i in c.items() if i['target']])
        lab.restart(c)
        c.ask('Нашёл кассеты. С чего начать?')
        r['rows']=compact(c.rows())
    elif n=='K2':
        c.ask('В детстве я слушал сказки, которые дедушка записал на кассеты. Хочу, чтобы мои дети услышали его голос. Лёша — мой двоюродный брат. Может быть, он поможет. У меня есть магнитофон, я умею монтировать звук и могу выделять по полчаса в воскресенье.')
        if NEW:c.save(c.items())
        lab.restart(c)
        c.ask('Кого я упоминал в связи со сказками?')
        r['rows']=compact(c.rows())
    elif n=='D':
        c.ask('У меня есть магнитофон.')
        if NEW:c.save(c.items())
        lab.restart(c)
        c.ask('Магнитофон я отдал. Хочу научиться рисовать.')
        r.update(candidates=candidates(c))
        if not NEW:return
        original=c.rows()[0]
        r['original']=compact([original])
        subset=[x for x in c.items() if 'рисовать' in x['quote']]
        if len(subset)!=1:
            r.update(no_unique_candidate=True)
            return
        selected=subset[0]
        r.update(linked_to_recorder=selected['target']==original['id'])
        p=c.save(subset)
        r.update(preview_has_old_value=bool(hits(p,[original['value']])),preview_values=[i['value'] for i in p['items']])
        lab.restart(c)
        rows=c.rows()
        r.update(rows=compact(rows),prior_current=any(x['value']==original['value'] and x['current'] for x in rows),
                 goal_reuses_original_id=any(x['id']==original['id'] and 'рисовать' in x['value'] for x in rows))
        c.ask('Что ты помнишь обо мне?')
    else: raise ValueError(n)

if __name__=='__main__':main()
