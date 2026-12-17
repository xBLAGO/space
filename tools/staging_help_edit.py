"""Synthetic staging publication-cancellation transition on canonical Help tables.
No schema/lifecycle duplication: DRAFT remains DRAFT with an audited new version.
"""
import hashlib
import re
import time
from xblago.core.security_journal import canonical
from xblago.domain.help_service import HelpService
from xblago.integrations.web import ApiError


def begin_edit(app,token,rid,version,key):
    if type(rid) is not str or len(rid)!=36 or type(version) is not int or version<1 or type(key) is not str or not re.fullmatch('[A-Za-z0-9_-]{16,80}',key):raise ApiError(400,'Неверный переход к редактированию')
    svc=HelpService(app);operation='edit:'+key
    digest=hashlib.sha256(canonical(['begin_edit',rid,version]).encode()).hexdigest()
    with svc.tx(token,True) as (db,uid,control):
        r=svc._row(db,uid,rid)
        if r['author_id']!=uid:raise ApiError(403,'Редактирование доступно автору')
        if db.execute('SELECT 1 FROM help_holds WHERE target_tag=?',(control.journal.tag('help-request',rid),)).fetchone():raise ApiError(409,'Обращение закрыто после восстановления')
        old=db.execute('SELECT * FROM help_operations WHERE actor_id=? AND operation_key=?',(uid,operation)).fetchone()
        if old:
            if old['request_id']!=rid or old['body_hash']!=digest:raise ApiError(409,'Ключ перехода уже использован')
            recorded=db.execute("SELECT 1 FROM help_events WHERE request_id=? AND version=? AND action='begin_edit'",(rid,version+1)).fetchone()
            pending=db.execute('SELECT 1 FROM help_challenges WHERE request_id=? AND receipt_json IS NULL AND expires_at>?',(rid,int(time.time()))).fetchone()
            granted=bool(recorded and r['state']=='DRAFT' and r['version']==version+1 and not pending)
            return {'id':rid,'state':r['state'],'version':r['version'],'editing_allowed':granted,'replayed':True}
        if r['state']!='DRAFT' or r['version']!=version:raise ApiError(409,'Состояние изменилось; возврат к редактированию не подтверждён')
        # Same BEGIN IMMEDIATE as publish. Whichever commits first wins; there
        # is never a grant before old challenges are durably invalidated.
        changed=db.execute("UPDATE help_requests SET version=version+1 WHERE id=? AND version=? AND state='DRAFT'",(rid,version))
        if changed.rowcount!=1:raise ApiError(409,'Версия изменилась')
        db.execute('DELETE FROM help_challenges WHERE request_id=?',(rid,))
        db.execute('INSERT INTO help_operations VALUES (?,?,?,?)',(uid,operation,digest,rid))
        svc.emit(db,control,rid,'begin_edit','owner')
        return {'id':rid,'state':'DRAFT','version':version+1,'editing_allowed':True,'replayed':False}


SCRIPT=r'''
let helpEditorDirty=false,helpEditMode='free',helpEditTarget=null,helpEditKey=null,helpEditFlight=null,helpWatchFlight=false,helpReadInterrupted=false;
const helpEditStatus=document.getElementById('help-edit-status'),helpEditBack=document.getElementById('help-edit-back');
function helpLockFields(locked){$('help-text').readOnly=locked;$('help-audience').readOnly=locked;$('help-use-city').disabled=locked;$('help-draft').disabled=locked&&helpEditMode!=='published'}
function helpStateMessage(r){return 'Фактическое состояние: '+r.state+' · версия '+r.version+'.'}
async function helpActualState(){if(!helpEditTarget)return null;return await api('help/requests/'+helpEditTarget.id)}
async function helpShowConflict(r){helpReadInterrupted=false;helpPending=null;$('help-approval').hidden=true;helpEditTarget=r;helpEditKey=null;helpEditMode=r.state==='DRAFT'?'uncertain':'published';helpLockFields(true);helpEditBack.hidden=r.state!=='DRAFT';helpEditBack.disabled=false;helpEditStatus.textContent=helpStateMessage(r)+(r.state==='DRAFT'?' Возврат к редактированию ещё не завершён. Повтори переход.':' Публикация/изменение уже зафиксированы. Локальные правки не отправлены.');await loadHelp()}
async function helpReturnToEdit(){
 if(helpEditFlight)return helpEditFlight;
 if(helpEditMode==='editing')return true;
 if(!helpEditTarget||helpEditTarget.state!=='DRAFT')return false;
 const target={id:helpEditTarget.id,version:helpEditTarget.version};
 try{if(!helpEditKey){const generated=helpOperationKey();helpEditKey=generated}}catch{helpEditStatus.textContent='Не удалось создать ключ для возврата к редактированию. Повтори действие.';return false}const key=helpEditKey;
 helpEditMode='waiting';helpLockFields(true);helpEditBack.hidden=false;helpEditBack.disabled=true;$('help-confirm').disabled=true;
 helpEditStatus.textContent='Возврат к редактированию ещё не завершён: ждём подтверждения сервера.';
 helpEditFlight=(async()=>{try{
  const receipt=await api('help/begin-edit','POST',{rid:target.id,version:target.version,key});
  const actual=await api('help/requests/'+target.id);
  if(!receipt.editing_allowed||receipt.state!=='DRAFT'||actual.state!=='DRAFT'||receipt.version!==actual.version||receipt.id!==actual.id){await helpShowConflict(actual);return false}
  helpEditTarget=actual;helpPending=null;$('help-approval').hidden=true;await loadHelp();
  helpEditMode='editing';helpReadInterrupted=false;helpEditKey=null;helpLockFields(false);helpEditBack.hidden=true;
  helpEditStatus.textContent='Возврат подтверждён сервером. Прежнее разрешение на публикацию недействительно. '+helpStateMessage(actual);return true;
 }catch(error){
  helpEditMode='uncertain';helpPending=null;$('help-approval').hidden=true;helpLockFields(true);helpEditBack.hidden=false;helpEditBack.disabled=false;
  helpEditStatus.textContent='Возврат к редактированию ещё не завершён: сервер не подтвердил переход. Поля заблокированы; можно повторить запрос.';
  if(error.status===409){try{await helpShowConflict(await api('help/requests/'+target.id))}catch{}}
  return false;
 }finally{helpEditFlight=null;helpEditBack.disabled=false;$('help-confirm').disabled=false}})();
 return helpEditFlight;
}
helpEditBack.onclick=helpReturnToEdit;
async function helpEnsureEditable(){if(helpEditMode==='preview'||helpEditMode==='waiting'||helpEditMode==='uncertain')return await helpReturnToEdit();if(helpEditMode==='published'){helpEditMode='free';helpEditTarget=null;helpEditKey=null;helpLockFields(false)}return true}
$('help-text').addEventListener('input',()=>{helpEditorDirty=true});$('help-audience').addEventListener('input',()=>{helpEditorDirty=true});$('help-use-city').addEventListener('change',()=>{helpEditorDirty=true});
async function helpAfterCommit(receipt,action){if(!helpEditTarget||helpEditTarget.id!==receipt.id)return;helpEditTarget=await api('help/requests/'+receipt.id);helpReadInterrupted=false;helpEditKey=null;helpEditorDirty=false;helpEditMode=helpEditTarget.state==='DRAFT'?'editing':'published';helpLockFields(helpEditMode==='published');helpEditBack.hidden=true;helpEditStatus.textContent=helpStateMessage(helpEditTarget)}
setInterval(async()=>{
 if(helpWatchFlight||helpEditFlight||helpCommitBusy||(helpEditMode==='uncertain'&&helpEditKey)||!helpEditTarget||!state.csrf)return;
 helpWatchFlight=true;const observed={id:helpEditTarget.id,version:helpEditTarget.version};
 const stillCurrent=()=>helpEditTarget&&helpEditTarget.id===observed.id&&helpEditTarget.version===observed.version&&!helpEditFlight&&!helpCommitBusy;
 try{
  const actual=await api('help/requests/'+observed.id);
  if(!stillCurrent())return;
  if(actual.version!==observed.version||actual.state!==helpEditTarget.state){await helpShowConflict(actual);return}
  if(helpReadInterrupted){
   helpReadInterrupted=false;
   // A successful read restores availability only. It grants no consent,
   // changes no version, and never overwrites the local draft fields.
   const editing=helpEditMode==='editing'&&actual.state==='DRAFT'&&actual.owner===true;
   helpLockFields(!editing);
   helpEditStatus.textContent='Связь восстановлена. '+helpStateMessage(actual)+(editing?' Редактирование продолжено; введённые правки сохранены на экране.':helpEditMode==='preview'?' Для изменения сначала подтверди возврат к редактированию.':helpEditMode==='uncertain'?' Возврат к редактированию ещё не завершён.':'');
  }
 }catch{
  if(stillCurrent()){helpReadInterrupted=true;helpLockFields(true);helpEditStatus.textContent='Актуальное состояние не подтверждено сервером; редактирование заблокировано.'}
 }finally{helpWatchFlight=false}
},500);
'''


def page(html):
    old="async function helpPrepare(item,action,args={}){const preview=await api('help/prepare','POST',{rid:item.id,version:item.version,action,args});helpPending=preview;$('help-preview').textContent=JSON.stringify({действие:preview.action,текст:preview.request.text,версия:preview.request.version,аудитория:preview.request.audience,предложение:preview.selection||preview.args},null,2);$('help-approval').hidden=false;$('help-approval').scrollIntoView()}"
    new="""async function helpPrepare(item,action,args={}){if(action==='revise'&&helpEditMode==='preview'){await helpReturnToEdit();return}if(helpEditFlight||helpEditMode==='waiting'||helpEditMode==='uncertain'){note('Сначала дождись подтверждённого возврата к редактированию');return}if(action==='publish'&&helpEditorDirty){note('Примени правки через «Изменить текст и аудиторию» и подтверди их перед новым превью');return}const actual=await api('help/requests/'+item.id);if(helpEditTarget?.id===actual.id)helpEditTarget=actual;const preview=await api('help/prepare','POST',{rid:item.id,version:actual.version,action,args});helpPending=preview;if(action==='publish'){helpCityEpoch++;if(!helpCityLine)$('help-use-city').checked=false;helpEditTarget=preview.request;helpEditKey=null;helpEditMode='preview';helpLockFields(true);helpEditBack.hidden=false;helpEditStatus.textContent='Для изменения текста или адресата сначала вернись к редактированию с подтверждением сервера.'}else if(action==='revise')helpLockFields(true);$('help-preview').textContent=JSON.stringify({действие:preview.action,текст:preview.request.text,версия:preview.request.version,аудитория:preview.request.audience,предложение:preview.selection||preview.args},null,2);$('help-approval').hidden=false;$('help-approval').scrollIntoView()}"""
    replacements=[
        ('let helpPending=null;','let helpPending=null;'+SCRIPT),
        (old,new),
        ('<div id="help-approval" hidden>','<p id="help-edit-status" role="status"></p><button id="help-edit-back" type="button" class="secondary" hidden>Вернуться к редактированию</button><div id="help-approval" hidden>'),
        ("$('help-cancel').onclick=()=>{helpPending=null;$('help-approval').hidden=true};","$('help-cancel').onclick=async()=>{if(helpPending?.action==='publish'||helpEditMode==='uncertain'){await helpReturnToEdit();return}helpPending=null;$('help-approval').hidden=true;if(helpEditMode==='editing')helpLockFields(false)};"),
        ("suggest.onclick=()=>{helpCityEpoch++;","suggest.onclick=async()=>{if(!await helpEnsureEditable())return;helpEditTarget=null;helpEditMode='free';helpEditorDirty=true;helpCityEpoch++;"),
        ("await api('help/drafts','POST',{...payload,key:helpDraftKey});await loadHelp()","const saved=await api('help/drafts','POST',{...payload,key:helpDraftKey});helpEditTarget=await api('help/requests/'+saved.id);helpEditorDirty=false;helpEditMode=helpEditTarget.state==='DRAFT'?'editing':'published';helpLockFields(helpEditMode==='published');await loadHelp()"),
        ("if(helpDraftBusy)return;helpDraftBusy=true;","if(helpDraftBusy||helpEditFlight)return;if(helpEditTarget){if(helpEditMode==='editing'&&helpEditorDirty){note('Примени изменения существующей просьбы через «Изменить текст и аудиторию»');return}await loadHelp();return}helpDraftBusy=true;"),
        ("helpPending=null;$('help-approval').hidden=true;await loadHelp()}catch(e){note('Не удалось подтвердить действие: '+e.message)}", "helpPending=null;$('help-approval').hidden=true;await helpAfterCommit(receipt,pending.action);await loadHelp()}catch(e){note('Не удалось подтвердить действие: '+e.message);if(e.status===409&&helpEditTarget){try{await helpShowConflict(await helpActualState())}catch{}}}"),
        ("function showAuth(){helpCityEpoch++;", "function showAuth(){helpReadInterrupted=false;helpEditTarget=null;helpEditKey=null;helpEditMode='free';helpEditorDirty=false;helpEditBack.hidden=true;helpEditStatus.textContent='';helpLockFields(false);helpCityEpoch++;")
    ]
    for before,after in replacements:
        if html.count(before)!=1:raise ValueError('Help edit UI contract changed; review adapter')
        html=html.replace(before,after,1)
    return html
