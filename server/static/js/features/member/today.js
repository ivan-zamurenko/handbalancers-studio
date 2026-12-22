import {requestApi} from '../../api/client.js';

const root=document.querySelector('[data-today]');
const get=selector=>root.querySelector(selector);
const label=document.querySelector('[data-today-date]');
const card=get('[data-next]'),toggle=get('[data-outline-toggle]'),outline=get('[data-today-outline]');
const blocks=get('[data-blocks]'),message=get('[data-today-message]'),retry=get('[data-today-retry]');
const lang=()=>document.documentElement.lang==='en'?'en':'uk';
const tr=(uk,en)=>lang()==='en'?en:uk;
const api=url=>requestApi(url,{cache:'no-store',signal:AbortSignal.timeout(10000)});
let data=null, detail=null, generation=0, problem=0, fetching=false, expanded=false;

function date(iso){
  return new Intl.DateTimeFormat(lang(),{weekday:'short',year:'numeric',month:'long',day:'numeric',timeZone:'UTC'})
    .format(new Date(iso+'T00:00:00Z'));
}
function put(selector,value){get(selector).textContent=value||'';}
function add(parent,tag,text){
  const node=document.createElement(tag);
  if(text!=null)node.textContent=text;
  parent.append(node);
  return node;
}
function drawOutline(){
  outline.hidden=!expanded;
  toggle.setAttribute('aria-expanded',String(expanded));
  toggle.textContent=expanded?tr('Згорнути вправи','Hide exercises'):tr('Переглянути вправи','View exercises');
  blocks.replaceChildren();
  if(!expanded)return;
  if(fetching){add(blocks,'p',tr('Завантажуємо вправи…','Loading exercises…'));return;}
  if(!detail){
    add(blocks,'p',tr('Не вдалося завантажити вправи.','Could not load exercises.'));
    const button=add(blocks,'button',tr('Спробувати ще раз','Retry'));
    button.type='button';button.onclick=readOutline;
    return;
  }
  for(const block of detail.blocks){
    add(blocks,'h3',block.title[lang()]);
    const list=add(blocks,'ol');
    for(const exercise of block.exercises){
      const row=add(list,'li');
      if(exercise.available===false){
        add(row,'span',tr('Ця вправа зараз недоступна.','This exercise is currently unavailable.'));continue;
      }
      const copy=exercise.translations[lang()];
      const info=add(row,'div');
      add(info,'strong',copy.title);
      if(copy.instructions)add(info,'p',copy.instructions);
      if(copy.coaching_cues)add(info,'p',copy.coaching_cues);
    }
  }
  if(!detail.blocks.length)add(blocks,'p',tr('Вправи ще не додано.','No exercises yet.'));
}
function draw(){
  label.textContent=data?.today?date(data.today):tr('Розклад','Schedule');
  message.hidden=!!data;
  get('[data-today-content]').hidden=!data;
  get('[data-today-plans]').hidden=problem!==402;
  retry.hidden=!problem||problem===402;
  put('[data-today-label]',problem===402?tr('Для доступу до розкладу потрібна активна підписка.','An active subscription is required for your schedule.'):
    problem?tr('Не вдалося завантажити розклад.','Could not load your schedule.'):tr('Завантажуємо розклад…','Loading your schedule…'));
  const slot=data?.next,primary=data?.primary;
  const ongoing=slot?.status==='in_progress';
  const canOpen=!!(slot?.program_workout_id&&slot.program_version_id&&slot.titles);
  card.hidden=!slot;
  get('[data-today-empty]').hidden=!!slot;
  get('[data-start-panel]').hidden=!canOpen;
  toggle.hidden=!canOpen;
  if(slot)card.dataset.occurrence=slot.id;
  else delete card.dataset.occurrence;
  put('[data-workout-name]',slot?.titles?.[lang()]||(slot?tr('Заняття недоступне','Session unavailable'):''));
  put('[data-when]',ongoing?tr('Розпочате заняття','Session in progress'):
    slot?.is_today?tr('Сьогодні','Today'):tr('Наступне заняття','Next session'));
  const time=get('time');
  time.dateTime=slot?.scheduled_for||'';
  time.textContent=slot?date(slot.scheduled_for):'';
  if(slot?.scheduled_at){
    time.textContent+=' · '+new Intl.DateTimeFormat(lang(),{
      timeZone:slot.timezone,hour:'2-digit',minute:'2-digit'
    }).format(new Date(slot.scheduled_at));
  }
  if(slot?.timezone&&slot.timezone!==data.timezone)time.textContent+=' · '+slot.timezone;
  put('[data-minutes]',slot?.planned_minutes?slot.planned_minutes+tr(' хв',' min'):'');
  put('[data-workout-source]',slot?.program_title&&slot.program_version_id!==primary?.program_version_id?
    slot.program_title+(slot.version_number?tr(' · Версія ',' · Version ')+slot.version_number:''):'');
  put('[data-start]',ongoing?tr('Продовжити заняття','Resume session'):tr('Почати заняття','Start session'));
  const paused=data?.plan?.status==='paused';
  put('[data-waiting-title]',paused?tr('План на паузі','Plan paused'):primary?
    tr('Розклад ще не готовий','Schedule pending'):tr('Оберіть першу програму','Choose your first programme'));
  put('[data-waiting-note]',paused?tr('Після відновлення тут з’явиться найближче заняття.','Your next session will appear here once your plan resumes.'):
    primary?tr('Тут з’явиться дата наступного заняття.','Your next session date will appear here.'):
    tr('Почніть із розтяжки після роботи або виберіть рівень стійки на руках.','Start with an after-work stretch or choose your handstand level.'));
  put('[data-program-label]',primary?tr('Основна програма','Main programme'):tr('Журнал','Log'));
  put('[data-program-name]',primary?(primary.title||tr('Програма недоступна','Programme unavailable')):
    tr('Мої заняття','My sessions'));
  put('[data-program-note]',primary?tr('Початок · ','Starts · ')+date(primary.starts_on)+
    (primary.version_number?tr(' · Версія ',' · Version ')+primary.version_number:''):
    tr('Після першого запису тут можна буде порівняти тривалість спроб.','Once you log a session, you’ll be able to compare hold times.'));
  drawOutline();
}
function reset(){
  ++generation;
  data=detail=null;fetching=expanded=false;problem=0;draw();
}
async function load(){
  reset();
  if(document.hidden)return;
  const attempt=generation;
  try{
    const response=await api('/api/me/plan');
    if(attempt!==generation)return;
    data=response;
  }catch(error){
    if(attempt!==generation)return;
    if(error.status===401){location.replace('/login?lang='+lang());return;}
    problem=error.status||503;
  }
  draw();
}
async function readOutline(){
  if(fetching||!data?.next)return;
  const slot=data.next,attempt=generation;
  fetching=true;drawOutline();
  try{
    const tree=await api('/api/program-versions/'+encodeURIComponent(slot.program_version_id)+'/tree');
    if(attempt!==generation)return;
    if(tree.version_id===slot.program_version_id){
      detail=tree.workouts.find(row=>row.id===slot.program_workout_id);
    }
  }catch(error){
    if(attempt===generation&&[401,402,403,404].includes(error.status)){load();return;}
  }finally{
    if(attempt===generation){fetching=false;drawOutline();}
  }
}
toggle.onclick=()=>{
  expanded=!expanded;drawOutline();
  if(expanded){
    if(!detail)readOutline();
    outline.scrollIntoView({block:'nearest'});
  }
};
retry.onclick=load;
document.addEventListener('studio:language-changed',draw);
document.addEventListener('visibilitychange',load);
document.addEventListener('studio:account',event=>{if(!event.detail?.id)reset();});
window.addEventListener('studio:session-changed',load);
window.addEventListener('pageshow',event=>{if(event.persisted)load();});
load();
