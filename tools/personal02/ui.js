/* One authenticated editor per page. No browser storage, analytics or external calls. */
const $ = s => document.querySelector(s);
const editorId = Array.from(crypto.getRandomValues(new Uint8Array(16)), x => x.toString(16).padStart(2, '0')).join('');
let csrf = '', editorRevision = 0, generation = 0, inspection = 0, refreshRequest = 0, calendarRead = 0;
let preview = null, editor = null, phase = 'idle', busy = false, calendarWork = null;
const inputs = ['alternative','alternativeSource','budget','budgetSource','part','partSource','modelCost','modelSource','minutes'];
function say(text) { $('#status').textContent = text; }
async function enableAgent(v) {
  if(!v.agent025 || window.personalAgent025Mounted)return;
  const module=await import('/agent025.js');
  module.mount({api,say,render,clearEditor,refresh,
    editor:()=>({editor_id:editorId,editor_revision:editorRevision}),
    setRevision:v=>{if(!Number.isInteger(v)||v<editorRevision)throw Error('Версия редактора не подтверждена');editorRevision=v;},
    basePreview:()=>preview,basePhase:()=>phase});
  window.personalAgent025Mounted=true;
}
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
  $('#editCalendar').disabled = phase !== 'preview';
  $('#calendarInputs').disabled = !calendarWork || phase !== 'editing';
  $('#calculate').disabled ||= !!calendarWork;
  $('#editPreviewText').disabled ||= !!calendarWork;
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
  generation++; calendarWork=null; $('#calendarInputs').hidden=true; preview = null; editor = null; phase = 'idle'; busy = false;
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
  const current=()=>seq===generation && request===refreshRequest;
  let v;
  try { v=await api('today'); }
  catch(error) { if(!current())return false; throw error; }
  if(!current())return false;
  $('#cases').replaceChildren();
  const groups=v.groups || {undated:v.cases.map(c=>c.id)};
  $('#todayEmpty').textContent=(groups.today?.length || groups.overdue?.length) ? '' : 'На сегодня назначенных шагов нет. Можно выбрать дело ниже или описать новое.';
  const titles={today:'На сегодня',overdue:'Осталось с прежней даты',undated:'Без назначенной даты',future:'Предстоящие',completed:'Результаты',diary:'Дневник'};
  for(const [group,ids] of Object.entries(groups)) {
    if(!ids.length)continue;
    const title=document.createElement('h3');title.textContent=titles[group];$('#cases').append(title);
    for (const id of ids) {
      const c=v.cases.find(x=>x.id===id);
      if(!c)continue;
      const a = document.createElement('article'); a.dataset.caseId = c.id; a.dataset.version = c.version;a.dataset.group=group;
      const h = document.createElement('h3'); h.textContent = c.kind === 'diary' ? 'Личный дневник' : c.status === 'done' ? 'Результат выполненного дела' : 'Личное дело'; a.append(h);
      const description=document.createElement('p');description.dataset.field='description';description.textContent=c.text;a.append(description);
      const step=document.createElement('p');step.dataset.field='next-step';step.textContent=c.calendar?.step || (c.kind==='diary'?'Дневник не создаёт задачу.':'Следующий шаг не выбран.');a.append(step);
      const day=document.createElement('p');day.dataset.field='step-date';day.textContent=c.calendar?.date ? c.calendar.date+' · '+c.calendar.timezone : 'Без назначенной даты';a.append(day);
      function button(label, fn, accessible=label) { const b=document.createElement('button'); b.textContent=label;b.setAttribute('aria-label',accessible);b.onclick=fn; a.append(b); }
      if(c.status !== 'done' && c.kind !== 'diary') {
        button('Зафиксировать результат', () => openCase(c,'result'),'Подтвердить результат');
        button('Перенести',()=>openCalendar(c));
        button('Шаг выполнен, цель ещё открыта',()=>openCalendar(c,true));
      }
      button('Изменить', () => openCase(c,c.kind),'Исправить');
      const details=document.createElement('details'),summary=document.createElement('summary');summary.textContent='Источник и подробности';details.append(summary);
      if (c.economics) { details.append(economicsTable(c.economics)); const sources=document.createElement('pre'); sources.dataset.testid='sources';sources.textContent=JSON.stringify(c.economics,null,2);details.append(sources); }
      const source=document.createElement('p');source.textContent=c.source_state==='UNKNOWN'?'Исходная реплика недоступна (UNKNOWN).':'Источник: реплика №'+c.source_turn_id+' — «'+c.source_text+'»';details.append(source);
      if(c.calendar){const origin=document.createElement('p');origin.textContent='Шаг, дата и зона отдельно подтверждены вами в предпросмотре этой версии.';details.append(origin);}
      const version=document.createElement('p');version.textContent='Версия '+c.version+' · '+c.provenance;details.append(version);a.append(details);
      button('Отозвать и удалить', async () => {
        try { if (phase !== 'idle' && !await retire()) return;
          await api('withdraw',{case_id:c.id,version:c.version}); clearEditor(); await refresh(); say('Согласие отозвано; запись удалена');
        } catch(e) { say(e.message); await refresh().catch(()=>{}); }
      });
      $('#cases').append(a);
    }
  }
  return true;
}
function render(v) {
  busy = false;calendarWork=null;$('#calendarInputs').hidden=true;
  preview = v;
  editor = {choice:v.choice, text:v.text, calendar:v.calendar, case:v.expected_version == null ? null : {id:v.case_id,version:v.expected_version}};
  loadForm(v.economics_inputs); $('#previewText').textContent=v.text;
  $('#guide').textContent=v.reply + ' ' + v.notice;
  $('#calendarSummary').textContent= v.calendar ? 'Следующий шаг: '+(v.calendar.step || 'не выбран')+'\nДата: '+(v.calendar.date || 'не назначена')+'\nЧасовой пояс: '+v.calendar.timezone+'\nИсточник шага и даты: ваш выбор в этом предпросмотре. Только я.' : 'Следующий шаг и дата не назначены. Только я.';
  $('#editCalendar').hidden=v.choice==='diary';
  $('#resultFields').hidden=v.choice !== 'result'; $('#removeEconomics').hidden=!v.economics;
  $('#resultEstimate').textContent=v.economics ? JSON.stringify(v.economics,null,2) : 'Расчёт отсутствует. Неизвестные затраты не считаются нулём.';
  $('#preview').hidden=false; phase='preview'; controls(); say('Пока не сохранено'); $('#preview').scrollIntoView({block:'start'});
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
  // A known write retires the rendered versions too. They cannot authorize a
  // new edit until a current read replaces the cards (manual retry on failure).
  $('#cases').querySelectorAll('button').forEach(b=>b.disabled=true);
  // Reconciliation of an earlier commit must not erase a newly typed, unsent message.
  if(!already) { $('#message').value='';$('#command').value=''; }
  const seq=generation, receipt=already?'Подтверждение уже состоялось.':'Сохранено.';
  say(receipt+' Обновляется список «Сегодня».');
  document.dispatchEvent(new CustomEvent('personal02:committed'));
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
  if(editor?.calendar !== undefined)data.calendar=editor.calendar;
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
async function editCalendar() {
  if(phase!=='preview'||!preview)return;
  const old=preview,seq=++generation;
  phase='canceling';controls();
  try {
    const work=await api('begin-edit',{preview_id:old.preview_id});
    if(seq!==generation)return;
    if(work.state==='COMMITTED'){await committed(work);return;}
    editorRevision=work.editor_revision;preview=null;calendarWork=work;phase='editing';
    const c=old.calendar || {};
    $('#nextStep').value=c.step || '';
    $('#stepDate').value=c.date || '';
    $('#stepZone').value=c.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
    $('#calendarInputs').hidden=false;controls();
    say('Прежнее подтверждение отозвано. Выберите шаг, дату и часовой пояс; затем просмотрите новый текст.');
    $('#calendarInputs').scrollIntoView({block:'center'});$('#nextStep').focus();
  }catch(e){if(seq!==generation)return;phase='uncertain';controls();say('Отзыв прежнего предпросмотра не подтверждён. Сверьте состояние или повторите отмену.');}
}
async function openCalendar(c,finishStep=false) {
  if(phase!=='idle'&&!await retire())return;
  editor={case:c,choice:c.kind,text:c.text};await prepare(c.kind,c.text,c);
  if(phase==='preview')await editCalendar();
  if(finishStep && calendarWork){$('#nextStep').value='';$('#stepDate').value='';say('Шаг выполнен, но цель останется открытой. Выберите новый шаг сами либо оставьте без даты и подтвердите предпросмотр.');}
}
$('#editCalendar').onclick=editCalendar;
for(const field of ['stepDate','stepZone'])$('#'+field).addEventListener('input',()=>{calendarRead++;});
$('#tomorrow').onclick=async()=>{
  if(!calendarWork||phase!=='editing')return;
  const request=++calendarRead,seq=generation,work=calendarWork,zone=$('#stepZone').value;
  const current=()=>request===calendarRead && seq===generation && work===calendarWork && zone===$('#stepZone').value;
  try{const r=await api('calendar-date',{timezone:zone});if(current())$('#stepDate').value=r.tomorrow;}
  catch(e){if(current())say(e.message);}
};
$('#previewCalendar').onclick=async()=>{
  if(!calendarWork||phase!=='editing')return;
  const work=calendarWork,seq=++generation;
  const calendar={step:$('#nextStep').value,date:$('#stepDate').value||null,timezone:$('#stepZone').value};
  phase='calculating';controls();
  try{const v=await api('preview-edit',{edit_id:work.edit_id,text:editor.text,editor_revision:editorRevision,calendar});if(seq===generation)render(v);}
  catch(e){if(seq!==generation)return;phase=e.status?'editing':'uncertain';controls();say(e.status?e.message:'Новый предпросмотр не подтверждён. Сверьте состояние или отмените.');}
};
$('#startTalk').onclick=()=>{$('#conversation').scrollIntoView({block:'start'});$('#message').focus();};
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
    clearEditor(); $('#password').value=''; $('#message').value=''; $('#command').value=''; $('#auth').hidden=true; $('#workspace').hidden=false; await enableAgent(v); await refresh();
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
(async()=>{ try { const me=await api('me');csrf=me.csrf; $('#auth').hidden=true; $('#workspace').hidden=false; await enableAgent(me); await refresh(); } catch(e){if(!$('#workspace').hidden)say('Список «Сегодня» не обновлён. Повторите обновление.');} controls(); })();

// Re-read selection when returning to the tab, without any durable write.
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible' && !$('#workspace').hidden)$('#refresh').click();});
