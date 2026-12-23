"""Frozen synthetic corpus observation. Counts are fixture behavior, not live NLU quality."""
import argparse,json,subprocess
from pathlib import Path
from types import SimpleNamespace
from tools.personal02.agent025_provider import LocalAgent025Provider,validate_plan
from tools.personal02.agent025_policy import units,normalize

def evaluate():
    root=Path('docs/personal025');out=[];provider=LocalAgent025Provider()
    for filename in ('corpus.json','holdout.json'):
        data=json.loads((root/filename).read_text())
        for case in data['cases']:
            text=case['text'];raw=provider.generate(SimpleNamespace(user_text=text,memory={'claims':[],'source_units':units(text)}))
            value=validate_plan(raw,[]);items=normalize(value['items'],text) if units(text) else []
            predicted=sorted({x['kind'] for x in items});expected=case.get('facets')
            out.append({'id':case['id'],'set':filename,'action':value['action'],'facets':predicted,'expected_facets':expected,
                        'facet_match':set(predicted)==set(expected) if expected is not None else None,
                        'candidates':len(items),'durable_writes':0})
    return {'schema':'personal025-corpus-observation-1','head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            'mode':'LOCAL_TEST_PROVIDER_NOT_LIVE_MODEL','blind_independent_review':False,'observations':out,
            'note':'Facet match is descriptive only: operational scenarios are not labelled as extraction examples. Holdout has no gold facet labels; no accuracy claim. No provider tuning after this observation.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.write_text(json.dumps(evaluate(),ensure_ascii=False,indent=2)+'\n')
