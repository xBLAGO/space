/* One authenticated editor per page. No browser storage, analytics or external calls. */
const $ = s => document.querySelector(s);
const editorId = Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, '0')).join('');
let csrf = '', editorRevision = 0, generation = 0, inspection = 0, refreshRequest = 0;
let preview = null, editor = null, phase = 'idle', busy = false;
const inputs = ['alternative','alternativeSource','budget','budgetSource','part','partSource','modelCost','modelSource','minutes'];
function say(text) { $('#status').textContent = text; }
async function api(path, data) {
  const r = await fetch('/api/' + path, {method: data ? 'POST' : 'GET',
    headers: data ? {'Content-Type':'application/json','X-CSRF-Token':csrf} : {},
    body: data ? JSON.stringify(data) : undefined});
  const v = await r.json();
  if (!r.ok) { const e = Error(v.error || 'Запрос не подтверждён'); e.status = r.status; throw e; }
  return v;
}
function controls() {
  $('#message').readOnly = phase !== 'idle';
  document.querySelectorAll('[data-choice]').forEach(b => b.disabled = phase !== 'idle');
  $('#confirm').disabled = phase !== 'preview' || !preview || busy;
  $('#costInputs').disabled = phase !== 'editing';
  $('#calculate').disabled = phase !== 'editing';
  $('#editEconomics').disabled = phase !== 'preview';
  $('#editPreviewText').disabled = !['preview','editing'].includes(phase);
  $('#removeEconomics').disabled = phase !== 'preview';
  $('#sendCommand').disabled = busy || ['canceling','calculating','uncertain','editing'].includes(phase);
  $('#checkState').hidden = phase !== 'uncertain';
}
function resetForm() { inputs.forEach(k => $('#' + k).value = ''); $('#allExpenses').checked = false; }
function loadForm(data) {
  resetForm();
  if (!data) return;
  const put = (value, source, line) => { if (line) {
    $('#' + value).value = line.value ?? '';
    // Internal UNKNOWN markers describe absence, never an author's source.
    const ref = line.source ?? '';
    $('#' + source).value = unknownSource(ref) ? '' : ref;
  } };
  put('alternative','alternativeSource',data.alternative); put('budget','budgetSource',data.allocated_budget);
  const lines = data.expenses || [];
  put('part','partSource',lines[0]); put('modelCost','modelSource',lines[1]);
  $('#minutes').value = data.work_minutes ?? '';
  $('#allExpenses').checked = data.expenses_complete === true;
}
function unknownSource(ref) { return !ref.trim() || /^UNKNOWN(?::|$)/i.test(ref.trim()); }
function formData() {
  const line = (value, source, unknown) => {
    if ($('#' + value).value && unknownSource($('#' + source).value)) throw Error('Укажите источник каждой известной суммы');
    return {value: $('#' + value).value || null, source: $('#' + source).value || unknown};
  };
  const optional = (value, source) => ($('#' + value).value || $('#' + source).value) ? line(value, source, 'UNKNOWN:source') : null;
  return {alternative:optional('alternative','alternativeSource'), allocated_budget:optional('budget','budgetSource'),
    expenses:[line('part','partSource','UNKNOWN:part'),line('modelCost','modelSource','UNKNOWN:model')],
    expenses_complete:$('#allExpenses').checked, work_minutes:$('#minutes').value ? Number($('#minutes').value) : null};
}
function clearEditor() {
  generation++; preview = null; editor = null; phase = 'idle'; busy = false;
  resetForm(); $('#preview').hidden = true; $('#choices').replaceChildren(); $('#resultEstimate').textContent = '';
  controls();
}
function economicsTable(e) {
  const table = document.createElement('table'); table.dataset.testid = 'economics';
  const fields = {expenses:'Расходы, ₽',estimated_saving:'Расчётная экономия, ₽',budget_remaining:'Остаток бюджета, ₽',
    work_minutes:'Личное время, минут',saving_sats:'Исторические сатоши',valuation_issue:'Статус котировки',ai_attributable_saving:'Предполагаемый вклад ИИ'};
  for (const [key,label] of Object.entries(fields)) {
    const row = table.insertRow(); row.insertCell().textContent = label;
    const cell = row.insertCell(); cell.dataset.field = key; cell.textContent = e[key] == null ? 'UNKNOWN' : String(e[key]);
  }
  return table;
}
async function refresh() {
  const seq=generation, request=++refreshRequest;
  const v = await api('today');
  if(seq!==generation || request!==refreshRequest)return false;
  $('#cases').replaceChildren();
  for (const c of v.cases) {
    const a = document.createElement('article'); a.dataset.caseId = c.id; a.dataset.version = c.version;
    const h = document.createElement('h2'); h.textContent = c.kind === 'diary' ? 'Личный дневник' : c.status === 'done' ? 'Результат выполненного дела' : 'Незавершённое · план'; a.append(h);
    if (c.economics) { a.append(economicsTable(c.economics)); const sources = document.createElement('pre'); sources.dataset.testid='sources'; sources.textContent=JSON.stringify(c.economics,null,2); a.append(sources); }
    for (const text of [c.text, c.source_state === 'UNKNOWN' ? 'Исходная реплика недоступна (UNKNOWN).' : 'Источник: реплика №' + c.source_turn_id + ' — «' + c.source_text + '»', 'Версия ' + c.version + ' · ' + c.provenance]) {
      const p = document.createElement('p'); p.textContent = text; if(text===c.text)p.dataset.field='description'; a.append(p);
    }
    function button(label, fn) { const b=document.createElement('button'); b.textContent=label; b.onclick=fn; a.append(b); }
    if (c.status !== 'done' && c.kind !== 'diary') button('Подтвердить результат', () => openCase(c,'result'));
    button('Исправить', () => openCase(c,c.kind));
    button('Отозвать и удалить', async () => {
      try { if (phase !== 'idle' && !await retire()) return;
        await api('withdraw',{case_id:c.id,version:c.version}); clearEditor(); await refresh(); say('Согласие отозвано; запись удалена');
      } catch(e) { say(e.message); await refresh().catch(()=>{}); }
    });
    $('#cases').append(a);
  }
  return true;
}
function render(v) {
  busy = false;
  preview = v;
  editor = {choice:v.choice, text:v.text, case:v.expected_version == null ? null : {id:v.case_id,version:v.expected_version}};
  loadForm(v.economics_inputs); $('#previewText').textContent=v.text;
  $('#guide').textContent=v.reply + ' ' + v.notice;
  $('#resultFields').hidden=v.choice !== 'result'; $('#removeEconomics').hidden=!v.economics;
  $('#resultEstimate').textContent=v.economics ? JSON.stringify(v.economics,null,2) : 'Расчёт отсутствует. Неизвестные затраты не считаются нулём.';
  $('#preview').hidden=false; phase='preview'; controls(); say('Пока не сохранено');
}
async function advance(seq, revision) {
  const r=await api('editor-advance',{editor_id:editorId,editor_revision:revision});
  if(seq!==generation || revision!==editorRevision)return false;
  if(!Number.isInteger(r.editor_revision) || r.editor_revision!==revision+1)throw Error('Отзыв версии редактора не подтверждён');
  editorRevision=r.editor_revision;return true;
}
async function committed(result, already=true) {
  // The write receipt is authoritative even when the subsequent read fails.
  clearEditor();
  // Reconciliation of an earlier commit must not erase a newly typed, unsent message.
  if(!already) { $('#message').value='';$('#command').value=''; }
  const seq=generation, receipt=already?'Подтверждение уже состоялось.':'Сохранено.';
  say(receipt+' Обновляется список «Сегодня».');
  try {
    const applied=await refresh();
    if(seq===generation && applied)say(receipt+' Показано фактическое состояние'+(result.case?': версия '+result.case.version:'')+'.');
  } catch(e) {
    if(seq===generation)say(receipt+' Список «Сегодня» не обновлён. Нажмите «Обновить Сегодня».');
  }
}
async function retire(keep=false) {
  if (phase==='canceling') return false;
  const seq=++generation, id=preview?preview.preview_id:null, revision=editorRevision;
  phase='canceling'; busy=false; controls();
  try {
    if (id) {
      const result=await api('cancel',{preview_id:id});
      if(seq!==generation)return false;
      if (result.state==='COMMITTED') { await committed(result); return false; }
      if (!['CANCELED','SUPERSEDED','EXPIRED'].includes(result.state)) throw Error('Состояние не подтверждено');
    }
    // Also fences a prepare request whose response may still be in flight.
    if(!await advance(seq,revision))return false;
    preview=null;
    if (keep) { phase='editing'; controls();return true; }
    clearEditor();const finished=generation;
    say('Отмена подтверждена. Новых записей нет.');
    try { await refresh(); }
    catch(e) { if(finished===generation)say('Отмена подтверждена. Список «Сегодня» не обновлён.'); }
    // A caller waiting to open another case may not replace newer user work.
    return finished===generation;
  } catch(e) {
    if(seq!==generation)return false;
    phase='uncertain'; controls(); say('Состояние отмены неизвестно. Подтверждение заблокировано. Повторите отмену или сверьте состояние.'); return false;
  }
}
async function prepare(choice, text=$('#message').value, c=null, economics=null, action='preserve') {
  if (!editor) editor={choice,text,case:c};
  const seq=++generation; phase='calculating'; $('#preview').hidden=false; controls(); say('Подготавливается новый предпросмотр. Подтверждение заблокировано.');
  const data={text,choice,editor_id:editorId,editor_revision:editorRevision,economics_action:action};
  if (economics !== null) data.economics=economics;
  if (c) Object.assign(data,{case_id:c.id,expected_version:c.version});
  try {
    const v=await api('prepare',data);
    if (seq!==generation) return;
    if (v.preview_id) render(v);
    else { clearEditor(); if(choice!=='talk')$('#message').value=''; say(v.reply); }
  } catch(e) {
    if (seq!==generation) return;
    if (e.status) { phase='editing'; controls(); say(e.message + ' Запись не подтверждена.'); await refresh().catch(()=>{}); }
    else { phase='uncertain'; controls(); say('Ответ на предпросмотр не получен. Подтверждение заблокировано; отмените или сверьте состояние.'); }
  }
}
async function openCase(c, choice) {
  if (phase !== 'idle' && !await retire()) return;
  resetForm(); const text=prompt(choice==='result' && c.kind!=='result' ? 'Что действительно получилось? Оцените результат своими словами.' : 'Новая версия записи', c.text);
  if (text) { editor={case:c,choice,text}; await prepare(choice,text,c); }
}
$('#cancel').onclick=() => retire();
$('#checkState').onclick=async()=>{
  if(phase!=='uncertain')return;
  const request=++inspection, seq=generation, revision=editorRevision, id=preview?preview.preview_id:null, initialPhase=phase;
  const current=()=>request===inspection && seq===generation && revision===editorRevision && initialPhase===phase && id===(preview?preview.preview_id:null);
  try {
    if (!id) {
      const r=await api('recover-preview',{editor_id:editorId,editor_revision:revision});
      if(!current())return;
      if(r.previews.length) { showPreviews(r.previews); say(r.reply); }
      else if(await retire())say('Действующий предпросмотр не найден. Отзыв прежнего запроса подтверждён; подготовьте новый.');
      return;
    }
    const r=await api('preview-status',{preview_id:id});
    if(!current())return;
    if(r.state==='COMMITTED') await committed(r);
    else if(r.state==='ACTIVE') {
      const recovered=await api('recover-preview',{editor_id:editorId,editor_revision:revision});
      if(!current())return;
      const exact=recovered.previews.find(v=>v.preview_id===id);
      if(!exact)throw Error('Предпросмотр не восстановлен');
      render(exact);say('Сверен точный предпросмотр. Просмотрите его и подтвердите заново либо отмените.');
    }
    else await retire();
  } catch(e) { if(!current())return;say('Не удалось подтвердить состояние. Обновите Сегодня; старое разрешение не используется.'); await refresh().catch(()=>{}); }
};
$('#editEconomics').onclick=async()=>{
  if(await retire(true)) { $('#resultEstimate').textContent='Расчёт изменяется. Нужен новый предпросмотр.'; say('Прежнее подтверждение недействительно. Укажите данные и пересчитайте.'); }
};
$('#editPreviewText').onclick=async()=>{
  const context=editor;
  if(!context)return;
  if(phase==='editing') {
    // Raw, not-yet-calculated inputs belong to this editor and remain untouched.
    const text=prompt('Новая версия записи',context.text);
    if(text) { editor.text=text; $('#previewText').textContent=text; say('Текст изменён. Нужен новый предпросмотр расчёта.'); }
    return;
  }
  if(phase!=='preview'||!preview)return;
  const old=preview.preview_id,seq=++generation;busy=false;
  phase='canceling';controls();
  try {
    const work=await api('begin-edit',{preview_id:old});
    if(seq!==generation)return;
    if(work.state==='COMMITTED') { await committed(work); return; }
    editorRevision=work.editor_revision;preview=null;phase='editing';controls();
    const chosen=prompt('Новая версия записи',context.text);
    // Dismissing the text dialog keeps the entire unconfirmed snapshot, with a new grant.
    const text=chosen===null||chosen===''?context.text:chosen;
    phase='calculating';controls();
    const v=await api('preview-edit',{edit_id:work.edit_id,text,editor_revision:editorRevision});
    if(seq!==generation)return;
    if(v.preview_id)render(v);else{clearEditor();say(v.reply);}
  } catch(e) {
    if(seq!==generation)return;
    phase='uncertain';controls();say('Новый предпросмотр не подтверждён. Прежнее разрешение не используется. Повторите отмену или сверьте состояние.');
    await refresh().catch(()=>{});
  }
};
$('#removeEconomics').onclick=async()=>{
  const context=editor;
  if (context && await retire(true)) await prepare('result',context.text,context.case,null,'remove');
};
$('#calculate').onclick=async()=>{
  if(phase!=='editing'||!editor)return;
  try { const data=formData(); await prepare('result',editor.text,editor.case,data,'replace'); } catch(e) { say(e.message); }
};
$('#confirm').onclick=async()=>{
  if(phase!=='preview'||!preview||busy)return;
  const id=preview.preview_id,seq=++generation; busy=true; controls();
  try {
    const value=await api('confirm',{preview_id:id}); if(seq!==generation)return;
    await committed({case:value},false);
  } catch(e) {
    if(seq!==generation)return;
    busy=false;
    if(e.status) { phase='uncertain'; controls(); say(e.message); await refresh().catch(()=>{}); }
    else { phase='uncertain'; controls(); say('Ответ подтверждения потерян. Сохранение могло состояться. Сверьте состояние или повторите отмену.'); }
  }
};
$('#sendCommand').onclick=async()=>{
  if(busy)return;
  const text=$('#command').value || $('#message').value;
  if(phase!=='idle' && text.trim().toLowerCase()!=='подтверждаю сохранение') { say('Сначала завершите предпросмотр или отмените его.'); return; }
  if(['uncertain','canceling','calculating','editing'].includes(phase))return;
  // Capture the displayed operation now. A delayed phrase can never select its successor.
  const confirmation=text.trim().toLowerCase()==='подтверждаю сохранение';
  const id=confirmation && phase==='preview' && preview ? preview.preview_id : null;
  if(confirmation&&!id) { say('Нет показанного предпросмотра. Сначала подготовьте и просмотрите точный текст.'); return; }
  const seq=++generation; busy=true; controls();
  try {
    const v=await api('command',{text,editor_id:editorId,editor_revision:editorRevision,...(id?{preview_id:id}:{})}); if(seq!==generation)return;
    if(v.selection_required) {
      showPreviews(v.previews);
      say(v.reply);
    } else if(v.preview_id) render(v);
    else if(v.saved) { await committed(v,false);return; }
    else { clearEditor(); say(v.reply); }
    $('#command').value=''; busy=false; controls();
  } catch(e) {
    if(seq!==generation)return;busy=false;
    if(!e.status||preview) {
      phase='uncertain';$('#preview').hidden=false;
      if(!preview) { $('#previewText').textContent='Предпросмотр ещё не получен.';$('#guide').textContent='Сохранение заблокировано до восстановления и просмотра точного текста либо отмены.'; }
      say('Ответ команды не подтверждён. Восстановите точный предпросмотр или сверьте сохранение, либо отмените запрос.');
    } else { phase='idle';say(e.message); }
    controls();await refresh().catch(()=>{});
  }
};
function showPreviews(options) {
  $('#choices').replaceChildren();
  if(options.length===1) { render(options[0]); return; }
  $('#preview').hidden=false;preview=null;phase='editing';busy=false;
  for(const option of options) { const b=document.createElement('button');b.textContent=option.text;b.onclick=()=>{$('#choices').replaceChildren();render(option);};$('#choices').append(b); }
  controls();
}
document.querySelectorAll('[data-choice]').forEach(b=>b.onclick=()=>prepare(b.dataset.choice));
$('#login').onclick=async()=>{
  try { const v=await api('login',{username:$('#username').value,password:$('#password').value}); csrf=v.csrf;
    clearEditor(); $('#password').value=''; $('#message').value=''; $('#command').value=''; $('#auth').hidden=true; $('#workspace').hidden=false; await refresh();
  } catch(e) { say(e.message); }
};
$('#logout').onclick=async()=>{ try { await api('logout',{}); clearEditor(); location.reload(); } catch(e) { say('Выход не подтверждён. Повторите.'); } };
$('#refresh').onclick=async()=>{
  const seq=generation;
  try {
    const applied=await refresh();
    if(seq===generation && applied)say('Список «Сегодня» обновлён. Показаны сохранённые записи.'+(preview?' Состояние предпросмотра этим чтением не подтверждается.':''));
  } catch(e) { if(seq===generation)say('Список «Сегодня» не обновлён. Повторите обновление.'); }
};
$('#example').onclick=async()=>{
  try { const v=await api('example'); $('#economy').replaceChildren(economicsTable({...v.case,budget_remaining:v.budget_remaining_rub,ai_attributable_saving:v.ai_attributable_saving})); say(v.warning); } catch(e) { say(e.message); }
};
(async()=>{ try { csrf=(await api('me')).csrf; $('#auth').hidden=true; $('#workspace').hidden=false; await refresh(); } catch{} controls(); })();
