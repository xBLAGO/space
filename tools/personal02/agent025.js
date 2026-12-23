/* Explicitly loaded only by --agent025. No storage, telemetry or external requests. */
export function mount(bridge) {
  const $=s=>document.querySelector(s),api=bridge.api;
  const el=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n;};
  const id=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
  const labels={history:'История',need:'Потребность / цель',relation:'Частное упоминание',opportunity:'Возможность для себя'};
  const truth={SELF_DECLARED:'Со слов рассказчика',QUOTE:'Цитата, не факт о владельце',HYPOTHESIS:'Предположение',NEGATION:'Отрицание'};
  const subject={self:'о себе',mentioned:'о другом человеке, только частная запись',unknown:'герой не уточнён'};
  let generation=0,read=0,busy=false,preview=null,items=[],choices=[],editId=null,stateVersion=null,request=null;
  const baseSend=$('#sendCommand').onclick;
  const chat=el('div');chat.id='agentMessages';chat.setAttribute('aria-live','polite');
  const mode=el('p','Локальный тестовый помощник · вымышленные данные. Живая модель не подключена.');mode.id='agentMode';
  $('#conversation').insertBefore(chat,$('#message').previousElementSibling);
  $('#conversation').insertBefore(mode,chat);
  const tools=el('div');tools.id='agentTools';$('#conversation').append(tools);
  const draft=el('section');draft.id='agentMemoryDraft';draft.hidden=true;$('#conversation').append(draft);
  const panel=el('details');panel.id='agentMemory';panel.append(el('summary','Память · только я'));
  const records=el('div');records.id='agentRecords';panel.append(records);$('#conversation').append(panel);
  const button=(container,text,fn,testid)=>{const b=el('button',text);if(testid)b.dataset.testid=testid;b.onclick=fn;container.append(b);return b;};
  const remember=button(tools,'Что запомнить',()=>candidates(),'memory-candidates');
  const fresh=button(tools,'Новый разговор',()=>newDialogue(),'new-dialogue');
  const refresh=button(tools,'Обновить память',()=>refreshState(false),'memory-refresh');
  const notice=el('p','Разговор временный. Дневник, будущие ответы и создание дела требуют разных решений.');tools.append(notice);
  $('#sendCommand').textContent='Отправить';
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  function controls() {
    const locked=!!preview || editId!==null || busy;
    $('#cases').inert=locked;
    $('#message').readOnly=locked || bridge.basePhase()!=='idle';
    $('#command').parentElement.hidden=!(preview || bridge.basePreview());
    remember.disabled=busy||!!preview||bridge.basePhase()!=='idle';fresh.disabled=busy;refresh.disabled=false;
    $('#sendCommand').disabled=busy;
    draft.querySelectorAll('button').forEach(b=>b.disabled=busy);
    document.querySelectorAll('[data-choice]').forEach(b=>b.disabled=busy||!!preview||bridge.basePhase()!=='idle');
  }
  function message(role,text) {const box=el('article');box.dataset.role=role;box.append(el('strong',role==='user'?'Ты':'Помощник'),el('p',text));chat.append(box);}
  function clearPrivateDraft() {preview=null;items=[];choices=[];editId=null;request=null;draft.replaceChildren();draft.hidden=true;chat.replaceChildren();$('#message').value='';$('#command').value='';controls();}
  async function refreshState(quiet=true) {
    const seq=generation,number=++read;
    try {
      const s=await api('agent/state',{editor_id:bridge.editor().editor_id});
      if(seq!==generation||number!==read)return null;
      if(s.context_reset){chat.replaceChildren();request=null;}
      stateVersion=s.context_version;renderRecords(s.memory);
      if(!quiet)bridge.say('Показана фактическая долговременная память. Текущий предпросмотр этим чтением не подтверждается.');
      return s;
    } catch(e){if(seq===generation&&number===read&&!quiet)bridge.say('Память не обновлена. Повторите «Обновить память».');return null;}
  }
  function renderRecords(rows) {
    records.replaceChildren();
    if(!rows.length){records.append(el('p','Пока нет сохранённых сведений для будущих ответов. Дневник доступен в «Сегодня».'));return;}
    for(const r of rows){
      const row=el('article');row.dataset.recordId=r.id;row.dataset.version=r.version;
      row.append(el('strong',labels[r.kind]),el('p',r.value));
      row.append(el('small',(r.current&&r.use==='future_answers'?'Разрешено для будущих ответов':'Не используется в будущих ответах')+' · '+(truth[r.truth]||'Достоверность неизвестна')+' · '+(r.time_state==='EXPIRED'?'Срок истёк':r.availability==='UNAVAILABLE'?'Больше недоступно':'Со слов владельца')));
      const source=el('p');source.hidden=true;source.dataset.testid='memory-source';
      source.textContent=r.source_state==='AVAILABLE'?'Точный фрагмент: «'+r.source_quote+'» · реплика №'+r.turn_id+' · '+r.message_at:'В памяти сохранилось «'+r.value+'». Исходная реплика недоступна (UNKNOWN).';
      button(row,'Источник',()=>{source.hidden=!source.hidden;},'source');row.append(source);
      if(r.kind==='need'&&r.current&&r.use==='future_answers')button(row,'Составить план',()=>plan(r),'plan');
      button(row,'Исправить',()=>editRecord(r),'edit-record');
      button(row,'Отозвать использование',()=>mutation(r,'WITHDRAW'),'withdraw');
      button(row,'Удалить сведения и копии',()=>mutation(r,'DELETE'),'erase');
      records.append(row);
    }
  }
  function renderPreview(v) {
    preview=v;items=v.items||[];chat.replaceChildren();$('#message').value='';draft.hidden=false;draft.replaceChildren();
    draft.append(el('h2','Что запомнить · только я'));
    if(v.domain==='agent025_mutation') {
      draft.append(el('p',v.action==='DELETE'?'Удалить выбранное сведение, все его версии и указанные копии.':'Прекратить использование выбранного сведения в будущих ответах.'));
      draft.append(el('p',v.scope.record.value));
      for(const c of v.scope.cases)draft.append(el('p','Связанное дело: '+c.text));
      draft.append(el('p','Независимые сведения сохраняются. Новые действия или расходы не создаются.'));
    } else for(const item of items) {
      const row=el('article');row.dataset.candidateId=item.id;
      row.append(el('strong',labels[item.kind]));
      if(item.replaces) {
        row.append(el('p','Будет заменена запись «'+item.replaces.value+'» (версия '+item.replaces.version+').'));
        row.append(el('p','Новая формулировка — «'+item.value+'».'));
      } else row.append(el('p',item.value));
      row.append(el('small',item.origin==='USER_EDITED_PREVIEW'?'Источник — ваша исправленная формулировка в этом предпросмотре.':'Точный выбранный фрагмент исходной реплики.'));
      row.append(el('p',item.use==='future_answers'?'Разрешить использовать в будущих личных ответах':'Оставить только в дневнике; не использовать в будущих ответах'));
      row.append(el('small',(truth[item.truth]||'Достоверность неизвестна')+' · '+(subject[item.subject]||'герой не уточнён')+' · время события: '+(item.event_time==='UNKNOWN'?'неизвестно':item.event_time)));draft.append(row);
    }
    draft.append(el('p','Пока не сохранено. Исходный рассказ целиком не записывается. Публикаций, приглашений и обязательств нет.'));
    const save=button(draft,v.domain==='agent025_mutation'?'Подтвердить изменение':'Сохранить выбранное',()=>confirm(),'memory-confirm');
    if(v.domain!=='agent025_mutation')button(draft,'Изменить выбор',()=>beginEdit(),'memory-edit');
    button(draft,'Отменить',()=>cancel(),'memory-cancel');button(draft,'Проверить, сохранилось ли',()=>check(),'memory-check');
    save.disabled=busy;controls();bridge.say('Пока не сохранено. Просмотрите фрагменты и цель использования.');draft.scrollIntoView({block:'start'});
  }
  function chooseRows(rows,selected=null) {
    items=rows;preview=null;draft.hidden=false;draft.replaceChildren();draft.append(el('h2','Что запомнить'));
    draft.append(el('p','Выбери фрагменты. Для будущих ответов нужно отдельное разрешение. Всё остаётся только у тебя.'));
    for(const item of rows){
      const row=el('article');row.dataset.candidateId=item.id;
      const include=el('input');include.type='checkbox';include.dataset.field='include';include.style.width='auto';
      const existing=selected?.find(x=>x.id===item.id);include.checked=!!existing;
      const line=el('label');line.append(include,document.createTextNode(' '+labels[item.kind]));row.append(line);
      const value=el('textarea');value.rows=2;value.value=existing?.value||item.quote;value.dataset.field='value';row.append(value);
      row.append(el('small','Исходный выбранный фрагмент: «'+item.quote+'»'));
      const future=el('input');future.type='checkbox';future.style.width='auto';future.dataset.field='future';future.checked=existing?.use==='future_answers';
      const purpose=el('label');purpose.append(future,document.createTextNode(' Использовать в будущих ответах (иначе только дневник)'));row.append(purpose);
      row.append(el('small',(truth[item.truth]||'Достоверность неизвестна')+' · '+(subject[item.subject]||'герой не уточнён')+' · не подтверждает наличие вещи или согласие третьего лица'));
      if(item.kind==='need'&&item.subject==='self'&&item.truth==='SELF_DECLARED'&&editId===null)button(row,'Составить личный план из этого фрагмента',()=>plan({pool_id:item.pool_id,candidate_id:item.id}),'plan-fragment');
      draft.append(row);
    }
    button(draft,'Посмотреть перед сохранением',()=>prepareChoices(),'memory-preview');
    button(draft,'Отменить',()=>cancel(),'memory-cancel');controls();draft.scrollIntoView({block:'start'});
  }
  async function candidates(selected=null) {
    if(busy||preview||bridge.basePreview())return;
    busy=true;controls();const seq=++generation;
    try{const r=await api('agent/candidates',bridge.editor());if(seq!==generation)return;if(!r.items.length){bridge.say('Временный текст недоступен, запрещён для сохранения или не дал проверяемых фрагментов.');return;}chooseRows(r.items,selected);}
    catch(e){if(seq===generation)bridge.say(e.message);}finally{if(seq===generation){busy=false;controls();}}
  }
  async function prepareChoices() {
    if(busy||preview)return;
    choices=[];
    for(const row of draft.querySelectorAll('article[data-candidate-id]')) {
      if(!row.querySelector('[data-field="include"]').checked)continue;
      const item=items.find(c=>c.id===row.dataset.candidateId);
      choices.push({pool_id:item.pool_id,id:item.id,value:row.querySelector('[data-field="value"]').value,
        use:row.querySelector('[data-field="future"]').checked?'future_answers':'diary_only',change_kind:item.target?'CIRCUMSTANCE':'NEW'});
    }
    if(!choices.length){bridge.say('Выберите хотя бы один фрагмент или отмените.');return;}
    busy=true;controls();const seq=++generation;
    try{const v=await api('agent/preview',{...bridge.editor(),choices,...(editId?{edit_id:editId}:{})});if(seq===generation){editId=null;renderPreview(v);}}
    catch(e){if(seq===generation)bridge.say('Предпросмотр не подтверждён: '+e.message);}
    finally{if(seq===generation){busy=false;controls();}}
  }
  async function beginEdit() {
    if(!preview||busy)return;
    busy=true;controls();const current=preview,seq=++generation;
    try{
      const w=await api('begin-edit',{preview_id:current.preview_id});if(seq!==generation)return;
      if(w.state==='COMMITTED'){await saved(w);return;}
      bridge.setRevision(w.editor_revision);editId=w.edit_id;preview=null;
      const r=await api('agent/candidates',bridge.editor());if(seq!==generation)return;chooseRows(r.items,current.items);
      bridge.say('Прежнее подтверждение отозвано сервером. Измените выбор и просмотрите новую версию.');
    }catch(e){if(seq===generation)bridge.say('Возврат к правке не подтверждён. Прежнее разрешение не используется; проверьте состояние или повторите отмену.');}
    finally{if(seq===generation){busy=false;controls();}}
  }
  async function saved(result) {
    generation++;busy=false;clearPrivateDraft();records.querySelectorAll('button').forEach(b=>b.disabled=true);
    bridge.say('Операция подтверждена сервером. Обновляю сохранённые сведения.');
    const seq=generation;const s=await refreshState();
    if(seq!==generation)return;
    bridge.say(s?'Сохранено по подтверждению сервера. Показаны фактически доступные сведения.':'Сохранение состоялось. Память не обновлена; нажмите «Обновить память».');
    await bridge.refresh().catch(()=>{});
  }
  async function confirm() {
    if(!preview||busy)return;
    const current=preview,seq=++generation;busy=true;controls();
    try{const r=await api('confirm',{preview_id:current.preview_id});if(seq===generation)await saved(r);}
    catch(e){if(seq===generation)bridge.say(e.status?'Запись не подтверждена: '+e.message:'Ответ сохранения потерян. Оно могло состояться; нажмите «Проверить, сохранилось ли».');}
    finally{busy=false;controls();}
  }
  async function check() {
    if(!preview||busy)return;
    const current=preview,seq=++generation;busy=true;controls();bridge.say('Проверяю, сохранилось ли.');
    try{const r=await api('preview-status',{preview_id:current.preview_id});if(seq!==generation||preview!==current)return;
      if(r.state==='COMMITTED')await saved(r);
      else if(r.state==='ACTIVE')bridge.say('Не сохранено. Этот точный предпросмотр ещё действует; можно подтвердить или отменить.');
      else{preview=null;editId=null;draft.replaceChildren();draft.hidden=true;bridge.say('Предпросмотр больше не действует. Сначала подготовьте новый.');}
    }catch(e){if(seq===generation)bridge.say('Состояние записи пока неизвестно. Старое подтверждение не подменяется новым. Повторите проверку.');}
    finally{if(seq===generation){busy=false;controls();}}
  }
  async function cancel() {
    if(busy)return;
    const seq=++generation,current=preview;busy=true;controls();
    try {
      if(current){const r=await api('cancel',{preview_id:current.preview_id});if(seq!==generation)return;if(r.state==='COMMITTED'){await saved(r);return;}if(!['CANCELED','SUPERSEDED','EXPIRED'].includes(r.state))throw Error('Отмена не подтверждена');}
      const e=bridge.editor();const r=await api('editor-advance',e);if(seq!==generation)return;
      if(r.editor_revision!==e.editor_revision+1)throw Error('Отзыв версии не подтверждён');bridge.setRevision(r.editor_revision);
      preview=null;editId=null;items=[];choices=[];draft.replaceChildren();draft.hidden=true;
      bridge.say('Отмена подтверждена сервером. Новых записей нет.');
    }catch(e){if(seq===generation)bridge.say('Отмена не подтверждена. Состояние неизвестно; повторите отмену или проверку.');}
    finally{if(seq===generation){busy=false;controls();}}
  }
  async function newDialogue() {
    if(busy||bridge.basePreview())return;
    if(preview){await cancel();if(preview)return;}
    busy=true;controls();const seq=++generation;
    try{const r=await api('agent/new-dialogue',bridge.editor());if(seq!==generation)return;bridge.setRevision(r.editor_revision);clearPrivateDraft();bridge.say(r.reply);}
    catch(e){if(seq===generation)bridge.say('Новый разговор не подтверждён: '+e.message);}
    finally{if(seq===generation){busy=false;controls();}}
  }
  async function plan(record) {
    if(busy||preview||bridge.basePreview())return;
    const seq=++generation;busy=true;controls();
    try{const v=await api('agent/plan',{...bridge.editor(),...(record.pool_id?{pool_id:record.pool_id,candidate_id:record.candidate_id}:{record_id:record.id,version:record.version})});if(seq!==generation)return;
      if(v.existing_case){await bridge.refresh();bridge.say(v.reply);}else{draft.replaceChildren();draft.hidden=true;chat.replaceChildren();$('#message').value='';bridge.render(v);}
    }catch(e){if(seq===generation)bridge.say(e.message);}finally{if(seq===generation){busy=false;controls();}}
  }
  async function mutation(record,action) {
    if(busy||preview||bridge.basePreview())return;
    busy=true;controls();const seq=++generation;
    try{const v=await api('agent/mutation',{...bridge.editor(),record_id:record.id,version:record.version,action});if(seq===generation)renderPreview(v);}
    catch(e){if(seq===generation)bridge.say(e.message);}finally{if(seq===generation){busy=false;controls();}}
  }
  async function editRecord(record) {
    if(busy||preview||bridge.basePreview())return;
    const value=prompt('Новая формулировка. Ничего не сохранится без предпросмотра.',record.value);if(!value)return;
    const reason=prompt('Основание: «исправление» ошибки или «изменение» обстоятельств?','изменение');if(reason===null)return;
    busy=true;controls();const seq=++generation;
    try{const v=await api('agent/edit',{...bridge.editor(),record_id:record.id,version:record.version,value,
      change_kind:reason.trim().toLowerCase()==='исправление'?'CORRECTION':'CIRCUMSTANCE',use:record.use});if(seq===generation)renderPreview(v);}
    catch(e){if(seq===generation)bridge.say(e.message);}finally{if(seq===generation){busy=false;controls();}}
  }
  $('#sendCommand').onclick=async()=>{
    const text=($('#command').value||$('#message').value).trim();if(!text||busy)return;
    if(bridge.basePreview()){await baseSend();return;}
    if(preview&&text.toLowerCase()!=='подтверждаю сохранение'&&!/^(отмена|отменить|не сохранять)$|не (?:запоминай|сохраняй|надо запоминать)/i.test(text)){bridge.say('Сначала подтвердите, исправьте или отмените показанный выбор.');return;}
    const seq=++generation;busy=true;controls();request=request?.text===text?request:{id:id(),text};
    if(!preview)message('user',text);
    try {
      const r=await api('agent/command',{...bridge.editor(),text,request_id:request.id,...(preview?{preview_id:preview.preview_id}:{})});
      if(seq!==generation)return;
      if(r.operation){await saved(r.operation);return;}
      if(r.discarded){bridge.setRevision(r.editor_revision);clearPrivateDraft();bridge.say(r.reply);return;}
      if(r.domain==='agent025'||r.domain==='agent025_mutation'){renderPreview(r);request=null;return;}
      if(r.preview_id){bridge.render(r);request=null;return;}
      if(r.existing_case){await bridge.refresh();bridge.say(r.reply);request=null;return;}
      if(r.items){chooseRows(r.items);request=null;return;}
      if(r.context_version){
        const s=await refreshState();if(seq!==generation)return;
        if(!s||!same(s.context_version,r.context_version)){chat.replaceChildren();bridge.say('Контекст изменился. Поздний ответ не показан; повторите вопрос.');return;}
      }
      if(r.editor_revision!==undefined)bridge.setRevision(r.editor_revision);
      if(r.reply)message('assistant',r.reply);
      $('#message').value='';$('#command').value='';request=null;
      bridge.say(r.status==='TEMPORARY_ONLY'?'Учту в этом разговоре. В долговременной памяти эта реплика не сохранена.':r.reply||'Не сохранено.');
    }catch(e){if(seq===generation)bridge.say(e.status===409?e.message:'Ответ не получен или непроверяем. Ничего нового не подтверждено; можно повторить.');}
    finally{if(seq===generation){busy=false;controls();}}
  };
  document.querySelectorAll('[data-choice]').forEach(b=>b.onclick=async()=>{
    if(busy)return;
    if(b.dataset.choice==='talk')return $('#sendCommand').onclick();
    if(b.dataset.choice==='discard')return newDialogue();
    $('#command').value=b.dataset.choice==='plan'?'Составить план':'Оставить в дневнике';return $('#sendCommand').onclick();
  });
  new MutationObserver(()=>controls()).observe($('#preview'),{attributes:true,attributeFilter:['hidden']});
  document.addEventListener('personal02:committed',()=>{generation++;clearPrivateDraft();void refreshState();});
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')void refreshState();});
  controls();void refreshState();
}
