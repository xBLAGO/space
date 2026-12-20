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
    command=[sys.executable,'-m','tools.personal02.server','--root',str(root),'--synthetic','--port',str(port)]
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
        p=api('prepare',{'text':'Ремонт велосипеда','choice':'plan'});c=api('confirm',{'preview_id':p['preview_id']})
        e={'alternative':{'value':'3000','source':'fictional-quote'},'allocated_budget':{'value':'1000','source':'fictional-budget'},
           'expenses':[{'value':'400','source':'fictional-part'},{'value':'20','source':'fictional-model'}],'work_minutes':40,'expenses_complete':True}
        p=api('prepare',{'text':'Ремонт выполнен','choice':'result','case_id':c['id'],'expected_version':1,'economics':e});c=api('confirm',{'preview_id':p['preview_id']});before=c['economics']
        p=api('prepare',{'text':'Исправлен только текст','choice':'result','case_id':c['id'],'expected_version':2});c=api('confirm',{'preview_id':p['preview_id']})
        assert c['economics']==before
        p=api('prepare',{'text':'Неподтверждённая новая цена','choice':'result','case_id':c['id'],'expected_version':c['version'],
                         'economics':dict(e,expenses=[{'value':'500','source':'fictional-part'},{'value':'20','source':'fictional-model'}]),
                         'editor_id':'restart-editor','editor_revision':0})
        work=api('begin-edit',{'preview_id':p['preview_id']})
        p=api('preview-edit',{'edit_id':work['edit_id'],'editor_revision':work['editor_revision'],'text':'Новая цена и описание'})
        c=api('command',{'text':'Подтверждаю сохранение','preview_id':p['preview_id'],'editor_id':'restart-editor'})['case'];before=c['economics']
        assert (before['expenses'],before['estimated_saving'],before['budget_remaining'])==('520','2480','480')
        stop();start(False);login()
        saved=api('today')['cases'];assert len(saved)==1 and saved[0]==c
        assert api('confirm',{'preview_id':p['preview_id']})==c
        assert api('command',{'text':'Подтверждаю сохранение','preview_id':p['preview_id'],'editor_id':'restart-editor'})['case']==c
        assert len(api('today')['cases'])==1
        return {'format':'personal021-cold-restart-1','sha':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                'repository_status':repository_status(), 'working_tree_dirty':bool(subprocess.check_output(['git','status','--porcelain'],text=True).strip()),
                'status':'PASS','distinct_processes':pids[0]!=pids[1],'same_database':True,
                'record_version':c['version'],'economics_unchanged':True,'economics':before,'duplicate_replay_created_record':False,
                'exact_text_command_replay_after_restart':'PASS',
                'live_model':'NOT EXECUTED','physical_device':'NOT EXECUTED'}
    finally:stop()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--synthetic',action='store_true',required=True);p.add_argument('--new-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.write_text(json.dumps(run(a.new_root),ensure_ascii=False,indent=2)+'\n')
