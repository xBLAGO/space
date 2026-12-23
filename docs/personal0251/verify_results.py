"""Verify the stored synthetic observations and expected A/B differences."""
import json
from pathlib import Path
if not __debug__:
    raise RuntimeError("Run without -O")
root=Path(__file__).parent/'evidence'
def read(filename):
    data=json.loads((root/filename).read_text())
    assert data['SQLite']=='3.54.1' and not data['live'] and not data['browser']
    cases=data['cases']
    assert len(cases)==18 and all('test_error' not in row for row in cases.values())
    for k,state,n in [('11a','ACTIVE',0),('11b','COMMITTED',1)]:
        row=cases[k]
        assert row['state']==state and row['saved_before_check']==n
        assert all(row[field] for field in ('no_response','exactly_one','same_id','no_second_write'))
    return cases
base=read('02.4.json')
old=read('02.5.json')
new=read('02.5-local-patch.json')
assert not base['04']['excluded_from_preview']
assert base['03']['replay_same_response']
for d in (old,new):
    assert d['01']['final_counts']==d['02']['final_counts']==[0,0,0]
    assert d['03']['open_after_step'] and d['03']['done'] and d['03']['active']==0
    assert d['03']['stale_edit']==409 and d['03']['goal_preserved'] and d['03']['same_case']
    assert d['04']['excluded_from_preview'] and d['04']['plan_committed']
    assert d['04']['plan']=='Хочу сшить сумку.' and len(d['04']['rows'])==2
    for key in ('01','04','07'):
        assert d[key]['markers']=={'sqlite':[],'journal':[]} and not d[key]['context_hits']
    assert d['05']['distinct']==2 and d['05']['dialogue'][1]['claims']
    assert len(d['06']['candidates'])==1 and not d['06']['rows']
    assert d['07']['initial_counts']==[0,0,0] and d['07']['confirmed_cases']==1
    assert d['08']['same_reply'] and all(not d['08'][f] for f in ('wrong_owner_a','wrong_owner_b','opportunity_cross_a','opportunity_cross_b'))
    assert [len(x['claims']) for x in d['08']['dialogue'] if x['text']=='С чего мне начать?']==[0,0]
    assert len(d['09']['candidates'])==1 and '18:01' in d['09b']['after']
    assert 'сканер' in d['09b']['dialogue'][-2]['reply'] and 'проверить аппарат' in d['09b']['dialogue'][-1]['reply']
    assert not d['10']['changes'] and d['10']['manual_edit'] and d['10b']['manual_edit']
    assert 'У меня есть дрель.' in d['10b']['dialogue'][3]['reply']
    t=d['12']
    assert t['manual_selection'] and t['restored'] and t['entered_with_name'] and t['late_status']==409
    assert not t['late_has_name'] and not t['replay_has_name'] and not t['restore_context']
    assert t['after_restore']=={'sqlite':[],'journal':[]} and [x['value'] for x in t['rows']]==['Я учусь рисовать.']
    assert d['K']['processes']==3 and d['K']['excluded'] and len(d['K']['rows'])==5
    assert 'У меня есть магнитофон' in d['K']['dialogue'][1]['reply']
    assert 'У меня есть магнитофон' not in d['K']['dialogue'][-1]['reply']
    assert 'Лёша' in d['K2']['dialogue'][-1]['reply'] and 'не согласие' in d['K2']['dialogue'][-1]['reply']
    assert d['D']['preview_values']==['Хочу научиться рисовать.'] and not d['D']['preview_has_old_value']
assert old['D']['goal_reuses_original_id'] and not old['D']['prior_current'] and len(old['D']['rows'])==1
assert not new['D']['goal_reuses_original_id'] and new['D']['prior_current'] and len(new['D']['rows'])==2
assert not old['03']['replay_same_response'] and not old['03']['replay_cold_same']
assert new['03']['replay_same_response'] and new['03']['replay_cold_same']
print('Stored observations agree with the report, including known failures. This is not a product acceptance test.')

