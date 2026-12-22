import {requestApi} from '../../api/client.js';

const root=document.querySelector('[data-assignment]');
const get=selector=>root.querySelector(selector);
const form=get('form'),fields=get('[data-fields]'),status=get('[data-status]');
const student=form.elements.client,version=form.elements.version,date=form.elements.starts_on;
const preview=get('[data-preview]'),confirm=get('[data-confirm]'),retry=get('[data-retry]');
const choices=get('[data-choices]'),calendar=get('[data-calendar]');
const created=get('[data-created]'),cancel=get('[data-cancel]'),summary=get('[data-summary]');
const locale=()=>document.documentElement.lang==='en'?'en':'uk';
const tr=(uk,en)=>locale()==='en'?en:uk;
const base='/api/coach/clients';
const api=(url,options={})=>requestApi(url,{signal:AbortSignal.timeout(12000),...options});
let csrf, account, generation=0, busy=false, ready=false, message=null, current=null, days=[];
let students=[],versions=[],nextClient=null,nextVersion=null;

function add(parent,kind,text){
  const node=document.createElement(kind);
  if(text!=null)node.textContent=text;
  parent.append(node);
  return node;
}
function say(pair=null,alert=false){
  message=pair?[pair,alert]:null;
  status.setAttribute('role',alert?'alert':'status');
  status.textContent=pair?tr(...pair):'';
  if(alert)status.focus();
}
function selectedDays(){
  return [...choices.querySelectorAll(':checked')].map(input=>Number(input.value));
}
function lock(value){
  busy=value;
  fields.disabled=value||!ready;
  retry.disabled=value;
  confirm.disabled=value||!current||current.saved;
  preview.disabled=value||!ready||!student.value||!version.value||!date.value||
    (days.length>0&&!selectedDays().length)||selectedDays().length>3||!!current;
  root.setAttribute('aria-busy',String(value));
}
function suffix(row){
  return versions.some(other=>other!==row&&other.title===row.title&&other.version_number===row.version_number)
    ? ' · '+row.version_id.slice(0,8):'';
}
function drawOptions(){
  function options(select,rows,describe,key){
    const value=select.value;
    select.replaceChildren(select.options[0]);
    for(const row of rows)select.add(new Option(describe(row),row[key]));
    select.value=value;
  }
  options(student,students,row=>{
    const name=[row.first_name,row.last_name].filter(Boolean).join(' ');
    const duplicate=students.some(other=>other!==row&&other.first_name===row.first_name&&other.last_name===row.last_name);
    return (name||tr('Без імені','Unnamed'))+(duplicate||!name?' · '+row.id.slice(0,8):'');
  },'id');
  options(version,versions,row=>tr('Версія ','Version ')+row.version_number+suffix(row)+' · '+row.title,'version_id');
  get('[data-more-clients]').hidden=!nextClient;
  get('[data-more-versions]').hidden=!nextVersion;
}
function drawDays(selected){
  choices.replaceChildren();
  get('[data-check-days]').hidden=days.length!==7;
  get('[data-day-title]').textContent=days.length===7?tr('Інші дні','Other days'):tr('Доступні дні','Available days');
  for(const d of days){
    const label=add(choices,'label');
    const input=add(label,'input');
    input.type='checkbox';input.name='weekday';input.value=String(d);input.checked=selected.includes(d);
    const day=new Date(Date.UTC(2024,0,d));
    input.setAttribute('aria-label',day.toLocaleDateString(locale(),{weekday:'long',timeZone:'UTC'}));
    add(label,'span',day.toLocaleDateString(locale(),{weekday:'short',timeZone:'UTC'}));
  }
  get('[data-days]').hidden=!days.length;
  get('[data-hint]').hidden=!!days.length;
}
function drawCalendar(){
  summary.replaceChildren();created.replaceChildren();cancel.replaceChildren();
  get('[data-result]').hidden=!current;
  get('[data-empty]').hidden=!!current;
  get('[data-phase]').textContent=current?.saved?tr('Призначено','Assigned'):tr('Перегляд','Preview');
  confirm.hidden=!current||current.saved;
  preview.hidden=!!current;
  get('[data-preserve]').hidden=!!current?.saved;
  if(!current)return;
  const {plan,saved}=current;
  const format=new Intl.DateTimeFormat(locale(),{weekday:'short',day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
  function stamp(parent,iso){
    const time=add(parent,'time',format.format(new Date(iso+'T00:00:00Z')));
    time.dateTime=iso;
  }
  add(summary,'h3',plan.title);
  const chosen=versions.find(row=>row.version_id===current.body.program_version_id);
  add(summary,'p',student.selectedOptions[0].text+' · '+tr('Версія ','Version ')+plan.version_number+suffix(chosen)+' · '+plan.timezone);
  for(const item of plan.create){
    const row=add(created,'li');
    stamp(row,item.scheduled_for);
    const detail=add(row,'div');
    add(detail,'strong',item.titles[locale()]);
    add(detail,'p',tr('Тиждень ','Week ')+item.week_number+' · '+item.planned_minutes+tr(' хв',' min'));
  }
  cancel.hidden=!plan.cancel.length;
  if(plan.cancel.length){
    add(cancel,'strong',(saved?tr('Скасовано','Cancelled'):tr('Буде скасовано','To cancel'))+' · '+plan.cancel.length);
    const list=add(cancel,'ul');
    for(const item of plan.cancel)stamp(add(list,'li'),item.scheduled_for);
  }
}
function invalidate(resetDays=false){
  current=null;
  if(resetDays){ days=[];drawDays([]); }
  drawCalendar();say();lock(false);
}
function report(error){
  if(error.status===401){location.replace('/login?lang='+locale());return;}
  if(error.status===403||error.status===404||!ready){
    ready=false;current=null;days=[];students=[];versions=[];nextClient=nextVersion=null;
    drawDays([]);drawOptions();drawCalendar();
    retry.hidden=false;
    if(error.status===404||error.status===403){
      say(error.status===404?
        ['Учень або програма більше недоступні. Оновіть список.','Student or programme unavailable. Reload the list.']:
        ['Призначення недоступне. Перевірте доступ і чинність Pro або Pro+.','Assignment unavailable. Check access and the active Pro or Pro+ subscription.'],true);
    }else say(['Не вдалося завантажити списки. Спробуйте ще раз.','Could not load the lists. Please retry.'],true);
  }else if(error.status===409||error.status===422){
    invalidate();
    if(error.status===409&&!days.length){
      days=[1,2,3,4,5,6,7];
      drawDays([]);
    }
    say(error.status===409?
      ['Розклад змінився, дата зайнята або час перегляду минув. Перевірте дати ще раз.','Schedule changed, a date is taken or the preview expired. Check the dates again.']:
      ['Перевірте дату й анкету учня. На кожне заняття тижня потрібен окремий доступний день.','Check the start date and student availability. Each session in a week needs a separate day.'],true);
  }else if(current&&!current.saved){
    say(['Збереження не підтверджено. Повторіть підтвердження цієї ж програми.','Save not confirmed. Retry this same confirmation.'],true);
  }else say(['Помилка з’єднання. Повторіть запит.','Connection failed. Please retry.'],true);
}
function listState(){
  drawOptions();
  if(!students.length&&!nextClient)say(['Ще немає учнів із доступом для вас.','No clients are linked to your account.']);
  else if(!versions.length&&!nextVersion)say(['У каталозі ще немає опублікованих програм.','No published programmes in the catalogue yet.']);
  else say();
}
function include(page){
  versions.push(...page.items.filter(v=>v.kind==='regular'&&v.publication_state==='published'));
  nextVersion=page.next;
}
async function load(){
  if(busy)return;
  lock(true);retry.hidden=true;say(['Завантажуємо…','Loading…']);
  try{
    const session=await api('/api/session');
    if(!session.authenticated||!session.csrf_token||!session.user?.id)throw {status:401};
    if(session.user.role!=='coach')throw {status:403};
    csrf=session.csrf_token;account=session.user.id;
    document.dispatchEvent(new CustomEvent('studio:account',{detail:{id:session.user.id+':coach'}}));
    const [roster,catalog]=await Promise.all([api(base),api('/api/catalog/programs')]);
    await verifyAccount();
    students=roster.clients;nextClient=roster.next;versions=[];include(catalog);
    ready=true;listState();
  }catch(error){report(error);}
  finally{lock(false);}
}
async function more(clients){
  if(busy||!ready)return;
  lock(true);
  try{
    const page=await api(clients?base+'?after='+encodeURIComponent(nextClient):
      '/api/catalog/programs?cursor='+encodeURIComponent(nextVersion));
    await verifyAccount();
    if(!ready)return;
    if(clients){
      students.push(...page.clients);nextClient=page.next;
    }else include(page);
    listState();drawCalendar();
  }catch(error){report(error);}
  finally{lock(false);(clients?student:version).focus();}
}
function endpoint(){return base+'/'+encodeURIComponent(student.value)+'/assignments';}
form.onsubmit=async event=>{
  event.preventDefault();
  if(busy||!ready||current||preview.disabled)return;
  const body={action:'preview',program_version_id:version.value,starts_on:date.value};
  if(days.length)body.weekdays=selectedDays();
  lock(true);say(['Перевіряємо дати…','Checking dates…']);
  try{
    const plan=await api(endpoint(),{method:'POST',body,csrfToken:csrf});
    if(!ready)return;
    current={body:{...body,action:'confirm',preview_token:plan.preview_token},plan,key:crypto.randomUUID(),saved:false};
    days=plan.available_weekdays;drawDays(plan.weekdays);drawCalendar();say();
    calendar.focus();
  }catch(error){report(error);}
  finally{lock(false);}
};
confirm.onclick=async()=>{
  if(!current||current.saved||busy||!ready)return;
  lock(true);say(['Зберігаємо…','Saving…']);
  try{
    await api(endpoint(),{method:'POST',body:current.body,csrfToken:csrf,headers:{'Idempotency-Key':current.key}});
    if(!ready)return;
    current.saved=true;drawCalendar();
    say(['Програму призначено. Розклад збережено.','Programme assigned. Schedule saved.']);
    status.focus();
  }catch(error){report(error);}
  finally{lock(false);}
};
form.oninput=event=>{
  if(busy)return;
  invalidate(event.target===student);
  if(selectedDays().length>3)say(['Оберіть щонайбільше три дні.','Choose up to three days.'],true);
};
get('[data-reset-days]').onclick=()=>{invalidate(true);preview.focus();};
get('[data-more-clients]').onclick=()=>more(true);
get('[data-more-versions]').onclick=()=>more(false);
retry.onclick=load;
document.addEventListener('studio:language-changed',()=>{
  drawOptions();drawDays(selectedDays());drawCalendar();
  if(message)say(...message);
});
async function verifyAccount(){
  const session=await api('/api/session',{cache:'no-store'});
  if(!session.authenticated||session.user?.id!==account||session.user?.role!=='coach'||session.csrf_token!==csrf){
    throw {status:403};
  }
}
document.addEventListener('visibilitychange',async()=>{
  const attempt=++generation;
  root.hidden=true;
  if(document.hidden)return;
  try{
    if(account)await verifyAccount();
  }catch{
    if(attempt!==generation)return;
    report({status:403});lock(false);
  }finally{
    if(attempt===generation)root.hidden=false;
  }
});
window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
load();
