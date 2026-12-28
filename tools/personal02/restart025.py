"""Cold restart of an isolated synthetic CLI server; no real data or provider."""
import argparse
import http.cookiejar
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from tools.personal02.provenance import repository_status


def run(root):
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    command=[sys.executable,'-m','tools.personal02.server','--root',str(root),'--synthetic','--agent025','--port',str(port)]
    process=None;passwords=None;pids=[]
    def start(init):
        nonlocal process
        process=subprocess.Popen(command+(['--init'] if init else []),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        pids.append(process.pid)
        for _ in range(300):
            if process.poll() is not None:raise RuntimeError('Synthetic server stopped during startup')
            try:
                with urllib.request.urlopen(url+'/',timeout=.5) as r:
                    if r.status==200:return
            except (OSError,urllib.error.URLError):time.sleep(.1)
        raise RuntimeError('Synthetic server startup timed out')
    def stop():
        if process and process.poll() is None:
            process.send_signal(signal.SIGINT)
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.terminate();process.wait(timeout=10)
    opener=None;csrf=None
    def api(path,body=None):
        headers={'Origin':url,'Content-Type':'application/json'}
        if csrf:headers['X-CSRF-Token']=csrf
        request=urllib.request.Request(url+'/api/'+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        with opener.open(request,timeout=10) as r:return json.load(r)
    def login():
        nonlocal opener,csrf
        opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        csrf=api('login',{'username':'fictional_a','password':passwords['fictional_a']})['csrf']
    try:
        start(True);passwords=json.loads((root/'operator-private.json').read_text());login()
        story='Хочу сохранить семейные записи для детей. У меня есть магнитофон. Я умею монтировать звук.'
        editor={'editor_id':'restart-editor','editor_revision':0}
        api('agent/talk',dict(editor,text=story,request_id='story'))
        candidates=api('agent/candidates',editor)['items']
        choices=[{'pool_id':c['pool_id'],'id':c['id'],'value':c['quote'],'use':'future_answers','change_kind':'NEW'} for c in candidates]
        preview=api('agent/preview',dict(editor,choices=choices));api('confirm',{'preview_id':preview['preview_id']})
        before=api('agent/state',{'editor_id':'restart-editor'})['memory'];assert len(before)==3
        stop();start(False);login()
        after=api('agent/state',{'editor_id':'restart-editor'})['memory'];assert after==before
        answer=api('agent/talk',dict(editor,text='Нашёл записи. С чего начать?',request_id='resume'))
        assert 'магнитофон' in answer['reply'] and 'монтировать' in answer['reply']
        assert len(api('confirm',{'preview_id':preview['preview_id']})['memory'])==3
        assert api('today')['cases']==[]
        return {'schema':'personal025-cold-restart-1','head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                'status':'PASS','distinct_processes':pids[0]!=pids[1],'same_database':True,
                'records':len(after),'same_selected_memory':after==before,'reply':answer['reply'],
                'replay_no_duplicate':True,'no_implicit_plan':True,'live_model':'NOT EXECUTED'}
    finally:stop()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--synthetic',action='store_true',required=True);p.add_argument('--new-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.write_text(json.dumps(run(a.new_root),ensure_ascii=False,indent=2)+'\n')
