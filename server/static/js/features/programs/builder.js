import {requestApi} from '../../api/client.js';

const root=document.querySelector('[data-builder]');
const get=selector=>root.querySelector(selector);
const outline=get('[data-outline]'), panel=get('[data-panel]'), actions=get('[data-actions]');
const status=get('[data-status]');
const lang=()=>document.documentElement.lang==='en'?'en':'uk';
const tr=(uk,en)=>lang()==='en'?en:uk;
const translation=new WeakMap();
const url=id=>'/api/program-versions/'+encodeURIComponent(id);
const program=id=>'/api/programs/'+encodeURIComponent(id);
const title=x=>x.translations[lang()].title;
let session, draft, form, busy=false, dirty=false, reviewKey=null, refreshExercises=null;

function add(parent,tag,text,css){
  const node=document.createElement(tag);
  if(css)node.className=css;
  if(Array.isArray(text)){
    translation.set(node,text);
    node.textContent=tr(...text);
  }else if(text!=null)node.textContent=text;
  parent.append(node);
  return node;
}
function button(parent,key,label,action,css){
  const node=add(parent,'button',label,css);
  node.type='button';
  node.setAttribute('data-'+key,'');
  node.onclick=()=>{if(!busy)action();};
  return node;
}
function link(parent,label,href){
  const a=add(parent,'a',label);
  a.href=href;
  return a;
}
function notice(text,error=false){
  status.replaceChildren();
  if(text)add(status,'span',text);
  status.classList.toggle('is-error',error);
  if(error)status.focus();
}
function closePanel(){
  panel.hidden=true;
  panel.replaceChildren();
  form=null;
  refreshExercises=null;
  dirty=false;
  root.classList.remove('editing');
  actions.inert=outline.inert=false;
}
function stop(message,code){
  closePanel();
  draft=null;
  outline.replaceChildren();
  actions.replaceChildren();
  get('h1').textContent=tr('Конструктор','Programme builder');
  notice(message,true);
  if(code===402)link(status,['Тарифи','Plans'],'/subscription?lang='+lang());
  else link(status,['Програми','Programmes'],'/programs?lang='+lang());
}
function failure(error,reload=false){
  if(error.status===401){location.replace('/login?lang='+lang());return;}
  if(error.status===402||error.status===403){
    const message=error.status===402?
      ['Доступ до конструктора закрито. Перевірте підписку.','Builder access is unavailable. Check your subscription.']:
      ['Немає дозволу на зміну. Перевірте свій обліковий запис.','Editing denied. Check your account.'];
    if(!form||!dirty){stop(message,error.status);return;}
    // Keep typed values in this tab only. Do not retain paid catalogue data or allow another write.
    draft=null;
    refreshExercises=null;
    actions.replaceChildren();
    outline.replaceChildren();
    get('h1').textContent=tr('Конструктор','Programme builder');
    get('[name=exercise]')?.replaceChildren();
    for(const node of panel.querySelectorAll('button,select'))node.disabled=true;
    for(const node of panel.querySelectorAll('input,textarea'))node.readOnly=true;
    form.onsubmit=event=>event.preventDefault();
    notice(message,true);
    const destination=error.status===402?'/subscription':'/dashboard';
    const a=link(status,['Перевірити доступ ↗','Check access ↗'],destination+'?lang='+lang());
    a.target='_blank';a.rel='noopener';
    return;
  }
  if(error.status===404 && reload){
    stop(['Чернетка вже недоступна.','This draft is no longer available.']);
    return;
  }
  if(reload){
    notice(['Не вдалося завантажити дані.','Could not load the data.'],true);
    button(status,'retry',['Повторити','Retry'],start);
    return;
  }
  if(error.status===409){
    notice(['Програму вже змінено. Введені дані збережено в цій вкладці.','The programme changed. Your input is still in this tab.'],true);
    const latest=link(status,['Відкрити актуальну версію ↗','Open latest version ↗'],location.href);
    latest.target='_blank';latest.rel='noopener';
  } else if(error.status===422||error.status===404){
    notice(['Перевірте поля, доступність вправ і цілі підходів.','Check your entries, exercise availability and set targets.'],true);
  } else {
    notice(['Немає підтвердження збереження. Перед повтором перевірте свої програми.','Save not confirmed. Check your programmes before retrying.'],true);
  }
}
function lock(value){
  busy=value;
  root.setAttribute('aria-busy',String(value));
  if(form)form.inert=value;
  actions.inert=outline.inert=value||!panel.hidden;
}
async function loadTree(id){
  const result=await requestApi(url(id)+'/tree');
  if(result.publication_state!=='draft'||result.id!==root.dataset.builder||result.mine===false){
    stop(['Цю версію вже не можна редагувати.','This version is no longer editable.']);
    return;
  }
  draft=result;
  draw();
}
async function start(){
  if(busy)return;
  lock(true);
  notice(['Завантажуємо…','Loading…']);
  try{
    session=await requestApi('/api/session');
    if(!session.authenticated){location.replace('/login?lang='+lang());return;}
    const id=root.dataset.builder;
    if(id){
      const info=await requestApi(program(id));
      notice();
      await loadTree(info.version_id);
    }else{
      await requestApi('/api/me/programs?limit=1');
      notice();
      draw();
      editTitle();
    }
  }catch(error){failure(error,true);}
  finally{lock(false);}
}
async function save(path,data,method='POST',key=null,focusId=null){
  if(busy)return;
  lock(true);
  const old=draft;
  const body=old?{...data,expected_revision:old.revision}:data;
  notice(['Зберігаємо…','Saving…']);
  let accepted=false;
  try{
    const result=await requestApi(path,{method,body,csrfToken:session.csrf_token,headers:key?{'Idempotency-Key':key}:{}});
    accepted=true;
    closePanel();
    reviewKey=null;
    if(!old){
      root.dataset.builder=result.id;
      const path='/programs/'+encodeURIComponent(result.id)+'/edit';
      history.replaceState(null,'',path+'?lang='+lang());
      for(const a of document.querySelectorAll('.locale-nav a'))a.href=path+'?lang='+a.lang;
    }
    if(key){
      actions.replaceChildren();
      outline.replaceChildren();
      draft=null;
      notice(['Опубліковано. Ця версія захищена від змін.','Published. This version is locked.']);
      link(status,['До програм','Back to programmes'],'/programs?lang='+lang());
      status.focus();
      return;
    }
    actions.replaceChildren();outline.replaceChildren();
    await loadTree(old?.version_id??result.version_id);
    if(!draft)return;
    notice(['Збережено','Saved']);
    const item=[...outline.querySelectorAll('[data-workout]')].find(el=>el.dataset.workout===focusId);
    (item||get('h1')).focus();
  }catch(error){failure(error,accepted);}
  finally{lock(false);}
}

function draw(){
  actions.replaceChildren();outline.replaceChildren();
  if(!draft){
    get('h1').textContent=tr('Нова програма','New programme');
    const card=add(outline,'div',null,'build-guide');
    add(card,'h2',['Як скласти програму','How to build a programme']);
    const steps=add(card,'ol');
    for(const text of [
      ['Дайте програмі назву.','Name your programme.'],
      ['Розподіліть заняття за тижнями.','Plan sessions by week.'],
      ['Додайте вправи та цілі підходів.','Add exercises and set targets.'],
      ['Перевірте програму перед публікацією.','Review the programme before publishing.']
    ])add(steps,'li',text);
    return;
  }
  get('h1').textContent=draft.title;
  button(actions,'rename',['Змінити назву','Rename'],editTitle);
  button(actions,'review',['Перевірити','Review'],review,'primary');
  const scope=draft.visibility==='catalog'?tr('Каталог','Catalogue'):tr('Лише для мене','Private');
  add(outline,'p',scope+' · '+tr('Чернетка','Draft')+' '+draft.version_number,'version');
  const weeks=new Map();
  for(const w of draft.workouts){
    if(!weeks.has(w.week_number))weeks.set(w.week_number,[]);
    weeks.get(w.week_number).push(w);
  }
  if(!weeks.size)add(outline,'p',['Додайте перше заняття. Потім розділіть його на блоки вправ.','Add your first session, then organise it into exercise blocks.'],'build-empty');
  for(const [number,week] of weeks){
    add(outline,'h2',tr('Тиждень ','Week ')+number);
    week.forEach((w,index)=>workoutCard(w,index,week));
  }
  button(outline,'new-workout',['+ Додати заняття','+ Add session'],editWorkout,'build-add');
}
function workoutCard(w,index,week){
  const node=add(outline,'article',null,'panel build-workout');
  node.dataset.workout=w.id;node.tabIndex=-1;
  const heading=add(node,'div',null,'build-row');
  const info=add(heading,'div');
  add(info,'h3',w.titles[lang()]);
  add(info,'p',w.planned_minutes+tr(' хв',' min')+(w.standalone_allowed?tr(' · Можна окремо',' · Standalone') : ''),'small');
  if(week.length>1){
    const arrows=add(heading,'div',null,'build-actions');
    for(const [key,delta,symbol,name] of [['up',-1,'↑',tr('Вище','Move up')],['down',1,'↓',tr('Нижче','Move down')]]){
      const btn=button(arrows,key,symbol,()=>{
        const ids=week.map(s=>s.id);
        ids.splice(index,1);ids.splice(index+delta,0,w.id);
        save(url(draft.version_id)+'/workout-order',{ids},'PUT',null,w.id);
      });
      btn.setAttribute('aria-label',name+' · '+w.titles[lang()]);
      btn.disabled=!week[index+delta];
    }
  }
  for(const block of w.blocks){
    const part=add(node,'section',null,'build-block');
    const bar=add(part,'div',null,'build-row');
    add(bar,'h4',block.title[lang()]);
    button(bar,'edit-block',['Змінити блок','Edit block'],()=>editBlock(w,block),'build-link');
    for(const x of block.exercises){
      const row=add(part,'div',null,'build-row exercise-row');
      const text=add(row,'div');
      add(text,'strong',title(x));
      button(text,'edit-exercise',['Сторони й підказки','Sides and cues'],()=>editExercise(w,block,x),'build-link');
      const count=new Set(x.targets.map(t=>t.set_number)).size;
      button(row,'targets',count?tr('Підходи · ','Sets · ')+count:tr('+ Підходи','+ Sets'),()=>editTargets(w,x));
    }
    button(part,'new-exercise',['+ Вправа','+ Exercise'],()=>editExercise(w,block),'build-link');
  }
  button(node,'new-block',['+ Додати блок','+ Add block'],()=>editBlock(w),'build-link');
}

function openPanel(heading,submit,onSave){
  const opener=document.activeElement;
  notice();
  dirty=false;
  root.classList.add('editing');
  panel.replaceChildren();
  panel.hidden=false;
  actions.inert=outline.inert=true;
  const h=add(panel,'h2',heading);
  h.id='panel-title';h.tabIndex=-1;
  form=add(panel,'form');
  form.oninput=()=>{dirty=true;};
  form.onsubmit=event=>{event.preventDefault();if(!busy)onSave();};
  const fields=add(form,'div',null,'build-fields');
  const footer=add(form,'div',null,'build-actions');
  const submitter=add(footer,'button',submit,'primary');
  submitter.type='submit';submitter.dataset.save='';
  if(draft){
    const leave=()=>{
      closePanel();notice();
      if(opener?.isConnected)opener.focus();
      else get('h1').focus();
    };
    button(footer,'close',['Назад','Back'],()=>{
      if(!dirty){leave();return;}
      if(panel.querySelector('[data-keep]'))return;
      const ask=add(form,'div',null,'build-actions');
      add(ask,'p',['Скасувати незбережені зміни?','Discard unsaved changes?']);
      button(ask,'keep',['Продовжити редагування','Keep editing'],()=>{
        ask.remove();get('[data-close]').focus();
      }).focus();
      button(ask,'discard',['Відкинути','Discard'],leave);
    });
  }
  requestAnimationFrame(()=>{
    if(!panel.hidden){
      panel.scrollIntoView({block:'nearest'});
      h.focus({preventScroll:true});
    }
  });
  return {fields,submitter};
}
function field(parent,name,label,value='',type='text',required=true){
  const row=add(parent,'label',null,'build-field');
  add(row,'span',label);
  const el=add(row,type==='select'||type==='textarea'?type:'input',null,'form-field__control');
  if(el.tagName==='INPUT')el.type=type;
  el.name=name;el.required=required;el.value=value;
  if(type==='text'){el.maxLength=240;el.pattern='.*\\S.*';}
  if(type==='number'){el.min='1';el.max='32767';el.inputMode='numeric';}
  if(type==='textarea')el.maxLength=2000;
  return el;
}
function option(parent,value,label){
  const opt=add(parent,'option',label);
  opt.value=value;
  return opt;
}
function select(parent,name,label,choices,value){
  const control=field(parent,name,label,'','select');
  for(const [code,...text] of choices)option(control,code,text);
  if(value!=null)control.value=value;
  return control;
}
const submitLabel=['Зберегти','Save'];
function editTitle(){
  const {fields}=openPanel(draft?['Назва програми','Programme name']:['Створити чернетку','Create a draft'],
    draft?submitLabel:['Створити програму','Create programme'],()=>{
      const data={title:name.value.trim()};
      if(draft)return save(program(draft.id),data,'PATCH');
      save('/api/programs',{...data,visibility:visibility?.value||'private',kind:kind?.value||'regular'});
    });
  const name=field(fields,'title',['Назва програми','Programme name'],draft?.title);
  let visibility,kind;
  if(!draft&&session.user.role==='coach'){
    visibility=select(fields,'visibility',['Хто побачить після публікації','Visibility after publishing'],[
      ['private','Лише я','Only me'],['catalog','Увесь каталог студії','Studio catalogue']
    ]);
    kind=select(fields,'kind',['Тип програми','Programme type'],[
      ['regular','Тренування','Training'],['assessment','Оцінювання','Assessment']
    ]);
  }else if(!draft)add(fields,'p',['Програма буде доступна лише вам. Ви зможете продовжити роботу в розділі «Мої програми».','Only you can see your programme. Continue editing under My programmes.'],'muted');
}
function titles(fields,initial){
  const uk=field(fields,'uk',['Назва українською','Ukrainian title'],initial?.uk);
  const en=field(fields,'en',['Назва англійською','English title'],initial?.en);
  return ()=>({uk:uk.value.trim(),en:en.value.trim()});
}
function editWorkout(){
  const {fields}=openPanel(['Нове заняття','New session'],submitLabel,()=>save(url(draft.version_id)+'/workouts',{
    titles:read(),week_number:+week.value,planned_minutes:+minutes.value,standalone_allowed:standalone.checked
  }));
  const read=titles(fields);
  const pair=add(fields,'div',null,'build-pair');
  const week=field(pair,'week',['Тиждень','Week'],draft.workouts.at(-1)?.week_number||1,'number');
  const minutes=field(pair,'minutes',['Тривалість, хв','Minutes'],'','number');
  const label=add(fields,'label',null,'build-check');
  const standalone=add(label,'input');standalone.type='checkbox';
  add(label,'span',['Можна виконувати окремо','Allow as a standalone session']);
}
function editBlock(workout,block=null){
  const {fields}=openPanel(block?['Редагувати блок','Edit block']:['Новий блок','New block'],submitLabel,()=>{
    const path=block?'/api/workout-blocks/'+block.id:'/api/program-workouts/'+workout.id+'/blocks';
    save(path,{title:read(),block_kind:kind.value},block?'PATCH':'POST',null,workout.id);
  });
  const kind=select(fields,'kind',['Тип блоку','Block type'],[
    ['warmup','Розминка','Warm-up'],['main','Основна частина','Main practice'],
    ['cooldown','Завершення','Cool-down'],['custom','Інший','Other']
  ],block?.block_kind||'main');
  const read=titles(fields,block?.title);
}

function exercisePicker(fields,submitter){
  const controls=add(fields,'div',null,'build-search');
  const query=field(controls,'query',['Пошук за назвою','Search by name'],'','search',false);
  query.maxLength=120;
  button(controls,'search',['Знайти','Find'],()=>load());
  query.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();load();}};
  const picker=select(fields,'exercise',['Вправа','Exercise'],[]);
  const more=button(fields,'more',['Ще вправи','More exercises'],()=>load(next));
  const info=add(fields,'p',null,'small');info.setAttribute('role','status');
  let next,sequence=0;
  async function load(cursor=null,selected=null){
    const current=++sequence;
    const params=new URLSearchParams({locale:lang(),limit:'50',query:query.value.trim()});
    if(cursor)params.set('cursor',cursor);
    submitter.disabled=picker.disabled=more.hidden=true;
    info.textContent=tr('Завантажуємо…','Loading…');
    if(!cursor){
      picker.replaceChildren();
      option(picker,'',['Виберіть вправу','Choose an exercise']);
    }
    try{
      const data=await requestApi('/api/catalog/exercises?'+params);
      if(!fields.isConnected||sequence!==current||!refreshExercises)return;
      for(const x of data.items)option(picker,x.version_id,x.title).dataset.id=x.id;
      if(selected&&[...picker.options].some(o=>o.value===selected))picker.value=selected;
      next=data.next;more.hidden=!next;
      picker.disabled=submitter.disabled=picker.options.length===1;
      info.textContent=picker.disabled?tr('Немає опублікованих вправ за цим запитом.','No published exercises match this search.'):'';
    }catch(error){
      if(!fields.isConnected||sequence!==current||!refreshExercises)return;
      if([401,402,403].includes(error.status))failure(error);
      else info.textContent=tr('Не вдалося завантажити вправи. Повторіть пошук.','Could not load exercises. Try searching again.');
    }
  }
  query.addEventListener('input',()=>{
    sequence++;next=null;
    picker.replaceChildren();
    picker.disabled=more.hidden=submitter.disabled=true;
    info.textContent=tr('Натисніть «Знайти».','Select Find.');
  });
  refreshExercises=()=>load(null,picker.value);
  load();
  return picker;
}
function editExercise(w,block,x=null){
  const {fields,submitter}=openPanel(x?title(x):['Додати вправу','Add exercise'],submitLabel,()=>{
    const uk=noteUk.value.trim(),en=noteEn.value.trim();
    if(Boolean(uk)!==Boolean(en)){
      notice(['Напишіть підказку обома мовами або залиште обидва поля порожніми.','Enter cues in both languages or leave both blank.'],true);
      return;
    }
    const data={side_mode:mode.value,notes_snapshot:uk?{uk,en}:null};
    if(x)return save('/api/program-exercises/'+x.id,data,'PATCH',null,w.id);
    if(!picker.value||picker.disabled)return;
    data.exercise_version_id=picker.value;
    data.exercise_id=picker.selectedOptions[0].dataset.id;
    save('/api/workout-blocks/'+block.id+'/exercises',data,'POST',null,w.id);
  });
  const picker=x?null:exercisePicker(fields,submitter);
  const mode=select(fields,'sides',['Сторони','Sides'],[
    ['none','Без поділу','No split'],['bilateral','Обидві разом','Both together'],['per_side','Окремо для кожної','Each side separately']
  ],x?.side_mode);
  if(x?.targets.length){
    mode.disabled=true;
    add(fields,'p',['Щоб змінити сторони, спочатку приберіть задані підходи.','Clear existing sets before changing sides.'],'small');
  }
  const noteUk=field(fields,'note_uk',['Підказка українською · за бажанням','Ukrainian cue · optional'],x?.notes_snapshot?.uk,'textarea',false);
  const noteEn=field(fields,'note_en',['Підказка англійською · за бажанням','English cue · optional'],x?.notes_snapshot?.en,'textarea',false);
}

const sideNames={left:['Ліва','Left'],right:['Права','Right'],both:['Обидві','Both']};
function editTargets(workout,x){
  const duration=x.tracking_kind==='duration',weighted=x.tracking_kind==='reps_load';
  const unit=duration?['Секунди','Seconds']:['Повторення','Repetitions'];
  const {fields}=openPanel(title(x),submitLabel,()=>{
    const targets=[];
    for(const row of sets.children){
      const value=name=>row.querySelector('[name="'+name+'"]').value.trim().replace(',','.');
      const t={set_number:+row.dataset.number,side:row.dataset.side,rest_ms:Math.round(Number(value('rest'))*1000)};
      const lo=Number(value('min')),hi=Number(value('max'));
      if(lo>hi||!Number.isSafeInteger(t.rest_ms)||t.rest_ms>2147483647||
        (weighted&&!(Number(value('load'))>0))){
        notice(['Перевірте межі, вагу та відпочинок.','Check range, load and rest.'],true);
        return;
      }
      if(duration){t.duration_ms_min=Math.round(lo*1000);t.duration_ms_max=Math.round(hi*1000);}
      else{t.reps_min=lo;t.reps_max=hi;}
      if(weighted)t.load_kg=value('load');
      targets.push(t);
    }
    save('/api/program-exercises/'+x.id+'/targets',{targets},'PUT',null,workout.id);
  });
  const sets=add(fields,'div',null,'build-sets');
  function addTarget(number,side,source){
    const row=add(sets,'fieldset');
    row.dataset.number=number;row.dataset.side=side;
    const label=add(row,'legend');
    add(label,'span',['Підхід','Set']);
    add(label,'span',' '+number);
    if(sideNames[side]){add(label,'span',' · ');add(label,'span',sideNames[side]);}
    add(row,'p',unit,'small');
    const pair=add(row,'div',null,'build-pair');
    for(const key of ['min','max']){
      const input=field(pair,key,key==='min'?['Від','From']:['До','To'],'','number');
      input.max=duration?'9007199254740':'2147483647';
      if(duration){input.step=input.min='0.001';input.inputMode='decimal';}
      if(source)input.value=source.querySelector?source.querySelector('[name="'+key+'"]').value:
        duration?source['duration_ms_'+key]/1000:source['reps_'+key];
    }
    const rest=field(row,'rest',['Відпочинок, с','Rest, seconds'],'','number');
    rest.min='0';rest.step='0.001';rest.max='2147483.647';rest.inputMode='decimal';
    if(source)rest.value=source.querySelector?source.querySelector('[name=rest]').value:source.rest_ms/1000;
    if(weighted){
      const weight=field(row,'load',['Вага, кг','Load, kg']);
      weight.pattern='[0-9]+([.,][0-9]+)?';weight.inputMode='decimal';
      if(source)weight.value=source.querySelector?source.querySelector('[name=load]').value:source.load_kg;
    }
    button(row,'remove-set',['Прибрати','Remove'],()=>{
      row.remove();dirty=true;
      if(!sets.childElementCount)notice(['Після збереження всі підходи буде прибрано.','Saving will clear all sets.']);
    },'build-link');
  }
  function newSet(){
    const number=Number(sets.lastElementChild?.dataset.number||0)+1;
    const sides={none:['none'],bilateral:['both'],per_side:['left','right']}[x.side_mode];
    for(const side of sides){
      const last=[...sets.children].reverse().find(row=>row.dataset.side===side);
      addTarget(number,side,last);
    }
    notice();
  }
  if(x.targets.length)for(const t of x.targets)addTarget(t.set_number,t.side,t);
  else newSet();
  button(fields,'add-set',['+ Ще підхід','+ Add set'],()=>{newSet();dirty=true;});
}
function review(){
  reviewKey??=crypto.randomUUID();
  const {fields,submitter}=openPanel(['Перевірка програми','Programme review'],['Опублікувати','Publish'],
    ()=>save(url(draft.version_id)+'/publish',{},'POST',reviewKey));
  submitter.dataset.confirm='';
  add(fields,'p',draft.visibility==='catalog'?['Програму побачать усі учасники з підпискою.','All subscribers will see this programme.']:
    ['Програма буде доступна лише вам.','Only you will see this programme.']);
  let ready=true;
  const missing=(node,text)=>{ready=false;add(node,'p',text,'build-issue');};
  if(!draft.workouts.length)missing(fields,['Додайте заняття.','Add a session.']);
  for(const w of draft.workouts){
    const section=add(fields,'section',null,'build-summary');
    add(section,'h3',w.titles[lang()]+' · '+w.planned_minutes+tr(' хв',' min'));
    if(!w.blocks.length)missing(section,['Додайте блок вправ.','Add a block.']);
    for(const b of w.blocks){
      add(section,'h4',b.title[lang()]);
      if(!b.exercises.length)missing(section,['Додайте вправу.','Add an exercise.']);
      for(const x of b.exercises){
        add(section,'strong',title(x));
        if(x.available===false)missing(section,['Ця версія вправи недоступна для публікації.','This exercise version is unavailable for publishing.']);
        if(!x.targets.length)missing(section,['Додайте підходи.','Add sets.']);
        for(const t of x.targets){
          const side=sideNames[t.side];
          const target=t.reps_min!=null?t.reps_min+'–'+t.reps_max+tr(' повт.',' reps'):
            t.duration_ms_min/1000+'–'+t.duration_ms_max/1000+tr(' с',' s');
          add(section,'p',[t.set_number,side&&tr(...side),target,t.load_kg&&t.load_kg+tr(' кг',' kg'),
            tr('Відпочинок ','Rest ')+t.rest_ms/1000+tr(' с',' s')].filter(Boolean).join(' · '),'small');
        }
      }
    }
  }
  submitter.disabled=!ready;
  if(ready)add(fields,'p',['Щоб змінити опубліковану програму, потрібно буде створити нову версію.','Changes after publishing require a new version.'],'small');
}
document.addEventListener('studio:language-changed',()=>{
  if(draft||(form&&refreshExercises===null&&!form.querySelector('[data-save]:disabled')))draw();
  if(refreshExercises)refreshExercises();
  if(get('[data-confirm]')&&!busy){review();return;}
  for(const node of root.querySelectorAll('*')){
    const pair=translation.get(node);
    if(pair)node.textContent=tr(...pair);
  }
});
window.addEventListener('beforeunload',event=>{
  if(dirty){event.preventDefault();event.returnValue=true;}
});
window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
start();
