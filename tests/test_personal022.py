"""Draft snapshots and edit-order properties on canonical SQLite and IdentityRuntime."""
import copy
import itertools
import unittest
from tests import test_personal02 as fixture
from tests.test_personal021 import costs
from tools.personal02.runtime import PersonalRuntime,Rejected

class Personal022Tests(unittest.TestCase):
 setUp=fixture.Personal02Tests.setUp
 tearDown=fixture.Personal02Tests.tearDown
 def seed(self,confirmed=True):
  p=self.app.prepare(self.token,'Ремонт велосипеда','plan',editor_id='tab',editor_revision=0)
  c=self.app.confirm(self.token,p['preview_id'])
  p=self.app.prepare(self.token,'Результат ремонта','result',c['id'],1,economics=costs(),editor_id='tab',editor_revision=0)
  return self.app.confirm(self.token,p['preview_id'])if confirmed else p
 def text(self,p,text):
  r=self.app.begin_edit(self.token,p['preview_id'])
  with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
  return self.app.preview_edit(self.token,r['edit_id'],text,r['editor_revision'])
 def test_A_repriced_unconfirmed_economics_survives_text_edit(self):
  c=self.seed();p=self.app.prepare(self.token,'Ремонт','result',c['id'],2,economics=costs('500'),editor_id='tab',editor_revision=0)
  original=copy.deepcopy(p['economics']);p=self.text(p,'Новое описание')
  self.assertEqual(p['economics'],original)
  c=self.app.confirm(self.token,p['preview_id'])
  self.assertEqual((c['economics']['expenses'],c['economics']['estimated_saving'],c['economics']['budget_remaining']),('520','2480','480'))
 def test_B_first_unconfirmed_calculation_survives_text_edit(self):
  p=self.seed(False);original=copy.deepcopy(p['economics']);p=self.text(p,'Первое описание')
  self.assertEqual(p['economics'],original)
  self.assertEqual(self.app.confirm(self.token,p['preview_id'])['economics'],original)
 def test_C_remove_intent_survives_text_edit(self):
  c=self.seed();p=self.app.prepare(self.token,'Удалить','result',c['id'],2,economics_action='remove',editor_id='tab',editor_revision=0)
  p=self.text(p,'Новое описание без расчёта');self.assertEqual(p['economics_action'],'remove');self.assertIsNone(p['economics'])
  self.assertIsNone(self.app.confirm(self.token,p['preview_id'])['economics'])
 def test_exact_plan_replacement_does_not_recompose_conversation(self):
  self.app.command(self.token,'Ремонт велосипеда',editor_id='tab');self.app.command(self.token,'Инструмент у соседа',editor_id='tab')
  p=self.app.command(self.token,'Составить план',editor_id='tab')
  for text in ('Проверить велосипед','Перепроверить','Проверить велосипед'):
   p=self.text(p,text);self.assertEqual(p['text'],text)
  self.assertEqual(self.app.confirm(self.token,p['preview_id'])['text'],'Проверить велосипед')
 def test_unknown_amount_known_source_matrix(self):
  c=self.seed()
  for field in ('alternative','allocated_budget','part','model'):
   data=costs()
   if field in ('alternative','allocated_budget'):data[field]['value']=None
   else:data['expenses'][0 if field=='part'else 1]['value']=None
   p=self.app.prepare(self.token,'Неизвестная сумма','result',c['id'],2,economics=data)
   e=p['economics']
   if field=='allocated_budget':self.assertEqual((e['expenses'],e['estimated_saving'],e['budget_remaining']),('420','2580','UNKNOWN'))
   if field=='alternative':self.assertEqual((e['expenses'],e['estimated_saving'],e['budget_remaining']),('420',None,'580'))
   if field in ('part','model'):self.assertIsNone(e['expenses']);self.assertEqual(e['budget_remaining'],'UNKNOWN')
 def test_missing_source_is_not_fabricated_for_known_amount(self):
  c=self.seed()
  for field in ('alternative','allocated_budget','part','model'):
   data=costs()
   if field in ('alternative','allocated_budget'):data[field]['source']=''
   else:data['expenses'][0 if field=='part'else 1]['source']=''
   with self.assertRaises(ValueError):self.app.prepare(self.token,'Без источника','result',c['id'],2,economics=data)
 def test_edit_snapshot_auth_cancel_expiry_and_no_storage_before_confirm(self):
  p=self.seed(False);r=self.app.begin_edit(self.token,p['preview_id'])
  uid=self.web.session(self.token)[0]
  self.assertEqual(self.app.today(self.token)['cases'][0]['version'],1)
  with self.assertRaises(Rejected):self.app.preview_edit(self.other,r['edit_id'],'Чужая правка',r['editor_revision'])
  self.app.advance_editor(self.token,'tab',r['editor_revision'])
  with self.assertRaises(Rejected):self.app.preview_edit(self.token,r['edit_id'],'Отменённая правка',r['editor_revision'])
  p=self.app.prepare(self.token,'Снова','result',p['case_id'],1,economics=costs(),editor_id='tab',editor_revision=r['editor_revision']+1)
  r=self.app.begin_edit(self.token,p['preview_id']);deadline=self.app.editing[(uid,self.token,'tab')]['draft']['expires']
  from unittest.mock import patch
  with patch('tools.personal02.runtime.time.monotonic',return_value=deadline):
   with self.assertRaises(Rejected):self.app.preview_edit(self.token,r['edit_id'],'Просрочено',r['editor_revision'])
  self.assertEqual(self.app.today(self.token)['cases'][0]['version'],1)
 def test_lost_edit_preview_response_is_idempotent(self):
  p=self.seed(False);r=self.app.begin_edit(self.token,p['preview_id'])
  one=self.app.preview_edit(self.token,r['edit_id'],'После потери ответа',r['editor_revision'])
  two=self.app.preview_edit(self.token,r['edit_id'],'После потери ответа',r['editor_revision'])
  self.assertEqual(one,two)
  with self.assertRaises(Rejected):self.app.preview_edit(self.token,r['edit_id'],'Другая правка тем же токеном',r['editor_revision'])
 def test_order_independence_for_all_pairs_of_independent_changes(self):
  c=self.seed();reference=None;seen=[]
  actions=('text','amount','source','time')
  sequences=[pair+tuple(x for x in actions if x not in pair)for pair in itertools.permutations(actions,2)]
  for sequence in sequences:
   self.app=PersonalRuntime(self.web);revision=0;data=costs();text='Результат ремонта'
   p=self.app.prepare(self.token,text,'result',c['id'],2,editor_id='tab',editor_revision=revision)
   for action in sequence:
    old=p['preview_id']
    if action=='text':text='Окончательное описание';p=self.text(p,text);revision=p['editor_revision']
    else:
     self.app.advance_editor(self.token,'tab',revision);revision+=1
     if action=='amount':data['expenses'][0]['value']='500'
     if action=='source':data['expenses'][0]['source']='corrected-source'
     if action=='time':data['work_minutes']=50
     p=self.app.prepare(self.token,text,'result',c['id'],2,economics=data,editor_id='tab',editor_revision=revision)
    with self.assertRaises(Rejected):self.app.confirm(self.token,old)
   e=copy.deepcopy(p['economics']);e.pop('effective_at');e.pop('assessed_at')
   normalized={'text':p['text'],'economics':e,'inputs':p['economics_inputs'],'action':p['economics_action']}
   if reference is None:reference=normalized
   self.assertEqual(reference,normalized,msg=str(sequence));seen.append(sequence)
  self.assertEqual(len(seen),12)
  actual=self.app.confirm(self.token,p['preview_id'])
  self.assertEqual(actual['economics']['expenses'],'520');self.assertEqual(actual['economics']['work_minutes'],50)
 def test_completeness_remove_recalculate_cancel_and_two_tabs(self):
  c=self.seed();data=costs('500');data['expenses_complete']=False
  p=self.app.prepare(self.token,'Частичные расходы','result',c['id'],2,economics=data,editor_id='tab',editor_revision=0)
  p=self.text(p,'Изменённый текст');self.assertIsNone(p['economics']['expenses'])
  self.app.cancel(self.token,p['preview_id'])
  p=self.app.prepare(self.token,'Удалить','result',c['id'],2,economics_action='remove',editor_id='tab',editor_revision=p['editor_revision'])
  p=self.text(p,'Удалить и исправить');self.assertIsNone(p['economics'])
  self.app.advance_editor(self.token,'tab',p['editor_revision']);revision=p['editor_revision']+1;data['expenses_complete']=True
  p=self.app.prepare(self.token,'Окончательный текст','result',c['id'],2,economics=data,editor_id='tab',editor_revision=revision)
  p=self.text(p,'Окончательный текст')
  other=self.app.prepare(self.token,'Другая вкладка','result',c['id'],2,editor_id='tab-b',editor_revision=0)
  result=self.app.confirm(self.token,p['preview_id'])
  with self.assertRaises(Rejected):self.app.confirm(self.token,other['preview_id'])
  self.assertEqual((result['economics']['expenses'],result['economics']['budget_remaining']),('520','480'))
 def test_do_not_save_is_honored_in_edit_path(self):
  p=self.seed(False);r=self.app.begin_edit(self.token,p['preview_id'])
  v=self.app.preview_edit(self.token,r['edit_id'],'не запоминай эту поправку',r['editor_revision'])
  self.assertFalse(v['saved'])
  with self.assertRaises(Rejected):self.app.confirm(self.token,p['preview_id'])
  self.assertEqual(self.app.today(self.token)['cases'][0]['version'],1)
 def test_lost_begin_edit_response_then_cancel_cannot_revive_snapshot(self):
  p=self.seed(False);r=self.app.begin_edit(self.token,p['preview_id'])
  # The client did not receive r and still has editor_revision=0.
  self.app.cancel(self.token,p['preview_id']);self.app.advance_editor(self.token,'tab',0)
  with self.assertRaises(Rejected):self.app.preview_edit(self.token,r['edit_id'],'Запоздалая поправка',r['editor_revision'])
  self.assertEqual(self.app.today(self.token)['cases'][0]['version'],1)
 def test_random_metadata_prefix_cannot_be_mistaken_for_secret_label(self):
  from unittest.mock import patch
  stream=itertools.cycle('cvc'+'a'*29)
  with patch('tools.personal02.runtime.secrets.choice',side_effect=lambda alphabet:next(stream)):
   p=self.app.prepare(self.token,'Безопасный вымышленный текст','plan',editor_id='tab',editor_revision=0)
  self.app.confirm(self.token,p['preview_id'])
  self.assertRegex(p['preview_id'],r'^z[a-z]{31}$')
