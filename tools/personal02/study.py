"""Run consent checks on preregistered fictional inputs; not a live-AI experiment."""
import argparse
import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from tools.integration_fixture import create
from tools.personal02.runtime import PersonalRuntime
from xblago.core.storage import SQLiteBlagoStore
from xblago.integrations.web import WebApp


def run():
    inputs=json.loads((Path(__file__).parents[2]/'docs/personal02/situations.json').read_text())
    records=[]
    with tempfile.TemporaryDirectory(prefix='personal02-study-') as tmp:
        cfg=create(Path(tmp)/'new',context_fencing=True,lifecycle=True)
        with patch.dict(os.environ,cfg|{'BLAGO_PERSONAL02':'synthetic-only','XBLAGO_WEB_INVITE_CODE':'fictional-study'}):
            web=WebApp(SQLiteBlagoStore(Path(cfg['XBLAGO_DATA_DIR'])/'blago.sqlite3'))
            token,_=web.register('fictional_study','fictional-study-password','fictional-study')
            app=PersonalRuntime(web)
            for case in inputs['cases']:
                start=time.perf_counter();before=len(app.today(token)['cases'])
                choice='diary' if case['category']=='D' else 'plan'
                draft=app.prepare(token,case['text'],choice)
                no_early_write=len(app.today(token)['cases'])==before
                try:
                    saved=app.confirm(token,draft['preview_id'])
                except ValueError:
                    records.append({'case':case['id'],'arm':'fixed_questions','status':'BLOCKED',
                        'reason':'Canonical sensitive-memory filter refused record; policy not weakened',
                        'consent_violations':0,'wall_seconds':round(time.perf_counter()-start,6)})
                    records.append({'case':case['id'],'arm':'live_ai','status':'NOT EXECUTED'})
                    continue
                app.withdraw(token,saved['id'],saved['version'])
                checks={'no_early_write':no_early_write,'explicit_confirmation':saved['source_text']==case['text'],
                        'withdrawal':len(app.today(token)['cases'])==before}
                records.append({'case':case['id'],'arm':'fixed_questions','scope':'CONSENT_GATEWAY_ONLY',
                    'checks':checks,'wall_seconds':round(time.perf_counter()-start,6),
                    'clarifications':0,'external_provider_calls':0,'external_provider_cost_rub':'0',
                    'total_compute_cost':'UNKNOWN','human_result':'NOT EXECUTED',
                    'task_solution_success':'NOT EVALUATED','consent_violations':0 if all(checks.values()) else 1})
                records.append({'case':case['id'],'arm':'live_ai','status':'NOT EXECUTED',
                    'reason':'No separately approved live-model environment; no model called'})
    return {'format':'personal02-study-1','synthetic':True,'records':records,
            'comparison_effect':'UNKNOWN','claim':'Consent gateway exercise, not evidence of AI benefit'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    r=run();a.output.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    if any(x.get('consent_violations',0) for x in r['records']):raise SystemExit(1)
