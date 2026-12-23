"""Run predeclared additional synthetic dialogues through canonical local runtime."""
import argparse,json,os,secrets,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
from tools.integration_fixture import create
from tools.personal02.agent025_runtime import PersonalAgentRuntime
from tools.personal02.agent025_provider import LocalAgent025Provider
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp

def run():
    cases=json.loads(Path('docs/personal0251/PREDEFINED.json').read_text())['cases'];results=[]
    with tempfile.TemporaryDirectory(prefix='blago0251-new-dialogues-') as tmp:
        for case in cases:
            cfg=create(Path(tmp)/case['id'],context_fencing=True,lifecycle=True)
            with patch.dict(os.environ,cfg|{'BLAGO_PERSONAL02':'synthetic-only','BLAGO_PERSONAL_AGENT025':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'synthetic'}):
                web=WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3'));password=secrets.token_urlsafe(24);web.register('fictional_a',password,'synthetic');token,_=web.login('fictional_a',password)
                app=PersonalAgentRuntime(web);response=app.agent_talk(token,case['text'],'new',0,case['id']);items=app.agent_candidates(token,'new',0)['items']
                results.append(dict(case,reply=response['reply'],candidates=[{k:x[k] for k in ('quote','kind','subject','truth','availability','valid_until','target')} for x in items],durable_records=len(app.agent_state(token,'new')['memory'])))
    return {'head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'mode':'LOCAL_TEST_PROVIDER_NOT_LIVE_MODEL','cases':results,'note':'Observations, not independent human utility scores; expected text was frozen before changes.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.write_text(json.dumps(run(),ensure_ascii=False,indent=2)+'\n')
