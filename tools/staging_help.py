"""Opt-in staging chat affordance for canonical Help01, no parallel lifecycle."""
import os
import re
from pathlib import Path
from xblago.core.memory import is_sensitive_memory
from xblago.core.context_fencing import Generation,ContextConflict
from xblago.core.messages import ConversationTurn
from xblago.agents.personal_assistant import _safe_history_text

FLAG='BLAGO_STAGING_HELP'
REQUEST='Ищу человека, который покажет основы пайки'


def enabled():return os.getenv(FLAG)=='synthetic-only'


def state_root(parent=Path('/tmp')):
    help_root=Path(parent)/'blago-staging-help-state'
    if enabled():return help_root
    if help_root.exists():raise ValueError('Help sandbox exists: refusing silent switch to an older identity/memory lineage')
    return Path(parent)/'blago-staging-state'


def suggestion(text):
    if not isinstance(text,str) or len(text)>4000 or is_sensitive_memory('help',text):return None
    if re.search(r'[?«»"“”]|\b(?:не|если|возможно|наверное|он|она)\b',text,re.I):return None
    if re.fullmatch(r'\s*Ищу человека, который поможет починить велосипед[.!]?\s*',text,re.I):
        return {'text':'Ищу человека, который поможет починить велосипед.','message':'Можно оформить просьбу о помощи. Проверь текст, выбери аудиторию и отдельно подтверди отправку. Пока ничего не отправлено.'}
    if not re.match(r'^\s*(?:хочу научиться паять\b|ищу человека\b)',text,re.I):return None
    if re.search(r'\bищу человека\b',text,re.I) and re.search(r'\bпаять\b',text,re.I) and re.search(r'покажет основы|научит паять',text,re.I):
        return {'text':REQUEST,'message':'Можно оформить просьбу о помощи. Проверь текст, выбери аудиторию и отдельно подтверди отправку. Пока ничего не отправлено.'}
    return None


def propose(app,uid,text,token):
    draft=suggestion(text)
    if draft is None:return None
    def authorize(db):
        if app.identity.session_row(db,token)['blago_user_id']!=uid:raise ContextConflict()
    g=Generation(app.store,uid,authorize=authorize)
    try:
        reply='Предлагаю черновик: «'+draft['text']+'». Ничего не отправлено.'
        g.record((ConversationTurn('user',_safe_history_text(text)),ConversationTurn('assistant',reply)))
        g.commit()
        return {'reply':reply,'help_suggestion':draft}
    except BaseException:g.reject();raise


def page(html):
    """Adapt the existing Help panel; verify anchors instead of silently forking it."""
    old="$('help-draft').onclick=async()=>{try{await api('help/drafts','POST',{text:$('help-text').value,audience:$('help-audience').value.split(',').map(x=>x.trim()).filter(Boolean),key:crypto.randomUUID()});await loadHelp()}catch(e){note(e.message)}};"
    new="""let helpDraftKey=null,helpDraftBody=null,helpDraftBusy=false,helpCommitBusy=false,helpCityLine='',helpCityEpoch=0;
function helpOperationKey(){const bytes=new Uint8Array(16);globalThis.crypto.getRandomValues(bytes);return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')}
function invalidateHelpPreview(){helpPending=null;$('help-approval').hidden=true;$('help-preview').textContent=''}
$('help-text').addEventListener('input',()=>{invalidateHelpPreview();if(helpCityLine&&!$('help-text').value.endsWith(helpCityLine)){$('help-use-city').checked=false;helpCityLine=''}});
$('help-audience').addEventListener('input',invalidateHelpPreview);
$('help-use-city').onchange=async()=>{const epoch=++helpCityEpoch;invalidateHelpPreview();if(helpCityLine&&$('help-text').value.endsWith(helpCityLine))$('help-text').value=$('help-text').value.slice(0,-helpCityLine.length);helpCityLine='';if($('help-use-city').checked){try{const m=await api('memory');if(epoch!==helpCityEpoch||!$('help-use-city').checked)return;const city=m.facts.city;if(typeof city!=='string'||!city){$('help-use-city').checked=false;note('В памяти нет сохранённого города');return}helpCityLine='\\nГород: '+city+'.';invalidateHelpPreview();$('help-text').value+=helpCityLine}catch(e){if(epoch===helpCityEpoch){$('help-use-city').checked=false;note(e.message)}}}};
$('help-draft').onclick=async()=>{if(helpDraftBusy)return;helpDraftBusy=true;$('help-draft').disabled=true;try{const payload={text:$('help-text').value,audience:[...new Set($('help-audience').value.split(',').map(x=>x.trim()).filter(Boolean))].sort()};const body=JSON.stringify(payload);if(body!==helpDraftBody||!helpDraftKey){const key=helpOperationKey();[helpDraftBody,helpDraftKey]=[body,key]}await api('help/drafts','POST',{...payload,key:helpDraftKey});await loadHelp()}catch(e){note(e.message)}finally{helpDraftBusy=false;$('help-draft').disabled=false}};"""
    old_confirm="$('help-confirm').onclick=async()=>{if(!helpPending)return;try{await api('help/commit','POST',{challenge:helpPending.challenge,confirmation:'ПОДТВЕРЖДАЮ'});helpPending=null;$('help-approval').hidden=true;await loadHelp()}catch(e){note(e.message)}};"
    new_confirm="""$('help-confirm').onclick=async()=>{if(helpCommitBusy||!helpPending)return;helpCommitBusy=true;$('help-confirm').disabled=true;const pending=helpPending;try{const receipt=await api('help/commit','POST',{challenge:pending.challenge,confirmation:'ПОДТВЕРЖДАЮ'});$('notice').style.display='none';$('notice').textContent='';if(pending.action==='publish'&&receipt.state==='PUBLISHED')bubble('assistant','Просьба отправлена. Она доступна выбранным участникам в BLAGO; внешние уведомления не отправлялись.');helpPending=null;$('help-approval').hidden=true;await loadHelp()}catch(e){note('Не удалось подтвердить действие: '+e.message)}finally{helpCommitBusy=false;$('help-confirm').disabled=false}};"""
    for before,after in [(old,new),(old_confirm,new_confirm),("function showAuth(){helpPending=null;","function showAuth(){helpCityEpoch++;helpCityLine='';$('help-use-city').checked=false;helpPending=null;"),("$('help-panel').open=true;$('help-text').value=data.help_suggestion.text;","helpCityEpoch++;helpCityLine='';$('help-use-city').checked=false;invalidateHelpPreview();$('help-panel').open=true;$('help-text').value=data.help_suggestion.text;"),("<button id=\"help-draft\"",'<label><input id="help-use-city" type="checkbox" style="width:auto"> Добавить город из личной памяти (по моему выбору)</label><p class="small">Текст и аудитория будут показаны перед подтверждением. Ничего не публикуется автоматически.</p>\n<button id="help-draft"')]:
        if html.count(before)!=1:raise ValueError('Canonical Help UI changed; review staging adapter')
        html=html.replace(before,after,1)
    from tools.staging_help_edit import page as edit_page
    return edit_page(html)
