import {requestApi} from '../../api/client.js';

const root = document.querySelector('.library');
const get = selector => root.querySelector(selector);
const list = get('[data-list]');
const tree = get('[data-tree]');
const notice = get('.library-notice');
const more = get('[data-more]');
const retry = get('[data-retry]');
const plans = get('[data-plans]');
const newProgram = get('[data-new-program]');
let copying=false;
const search = get('input[type=search]');
const locale = () => document.documentElement.lang === 'en' ? 'en' : 'uk';
const tr = (uk,en) => locale()==='en' ? en : uk;
let own=false, query='', items=[], next=null, active=null, detail=null;
let listRequest=0, treeRequest=0, lastMessage=null;

function add(parent,tag,text){
  const node=document.createElement(tag);
  if(text!=null) node.textContent=text;
  parent.append(node);
  return node;
}
function message(pair=null,action=null){
  lastMessage=pair?[pair,action]:null;
  notice.hidden=!pair;
  get('[data-message]').textContent=pair?tr(...pair):'';
  retry.hidden=typeof action!=='function';
  retry.onclick=retry.hidden?null:action;
  plans.hidden=action!=='plans';
}
function failure(error,again){
  if(error.status===401 || error.status===402 || error.status===403){
    ++listRequest; ++treeRequest;
    newProgram.hidden=true;
    items=[]; next=active=detail=null;
    renderList(); renderTree();
    if(error.status===401){ location.replace('/login?lang='+locale()); return; }
    message(['Для перегляду програм потрібна активна підписка.','You need an active subscription to view programmes.'],'plans');
  } else message(['Не вдалося завантажити програму. Перевірте з’єднання.','Could not load the programme. Check your connection.'],again);
}
function summary(item){
  if(item.publication_state==='draft') return tr('Чернетка','Draft')+' · '+tr('Занять','Sessions')+' '+item.workout_count;
  const plural=new Intl.PluralRules(locale());
  const unit=(n,one,few,many,en)=>{
    const choice=plural.select(n);
    return n+' '+tr(choice==='one'?one:choice==='few'?few:many,en+(choice==='one'?'':'s'));
  };
  return unit(item.week_count,'тиждень','тижні','тижнів','week')+' · '+unit(item.workout_count,'заняття','заняття','занять','session');
}
function renderList(){
  list.replaceChildren();
  for(const item of items){
    const button=add(list,'button');
    button.setAttribute('aria-pressed',String(item.version_id===active));
    button.dataset.id=item.version_id;
    add(button,'strong',item.title);
    add(button,'small',summary(item));
    add(button,'i','↗').setAttribute('aria-hidden','true');
    button.onclick=()=>loadTree(item.version_id,true);
  }
  more.hidden=!next;
}
function targetLabel(t){
  const format=n=>new Intl.NumberFormat(locale(),{maximumFractionDigits:3}).format(n);
  const range=(lo,hi)=>lo===hi?format(lo):format(lo)+'–'+format(hi);
  const side={left:tr('Ліва','Left'),right:tr('Права','Right'),both:tr('Обидві','Both')}[t.side];
  const seconds=tr(' с',' s');
  const value=t.duration_ms_min!=null?range(t.duration_ms_min/1000,t.duration_ms_max/1000)+seconds:
    range(t.reps_min,t.reps_max)+tr(' повт.',' reps');
  const rest=t.rest_ms>0?tr('Відпочинок ','Rest ')+format(t.rest_ms/1000)+seconds:null;
  return [side,value,t.load_kg?String(t.load_kg)+tr(' кг',' kg'):null,rest].filter(Boolean).join(' · ');
}
function showExercise(container,x){
  const copy=x.translations[locale()];
  add(container,'h5',copy.title);
  add(container,'p',copy.instructions);
  for(const note of [copy.coaching_cues,x.notes_snapshot?.[locale()]]) if(note)add(container,'p',note);
  if(x.targets.length){
    const targets=add(container,'ol');
    for(const t of x.targets){
      const target=add(targets,'li',targetLabel(t));
      target.value=t.set_number;
    }
  }
  if(x.demo?.status==='approved' && /^https:\/\/(?:youtu\.be\/|(?:www\.)?youtube\.com\/(?:watch\?v=|shorts\/))[a-zA-Z0-9_-]{11}$/.test(x.demo.url)){
    const demo=add(container,'a',tr('Подивитися виконання ↗','Watch demonstration ↗'));
    demo.href=x.demo.url;demo.rel='noopener noreferrer';demo.target='_blank';
  }
}
const editorPath=id=>'/programs/'+encodeURIComponent(id)+'/edit?lang='+locale();

async function cloneProgram(source,button){
  if(copying)return;
  copying=true;
  button.disabled=true;
  try{
    const session=await requestApi('/api/session');
    if(!session.authenticated){location.replace('/login?lang='+locale());return;}
    if(detail!==source)return;
    const draft=await requestApi('/api/program-versions/'+encodeURIComponent(source.version_id)+'/clone',{
      method:'POST',csrfToken:session.csrf_token,body:{mode:source.mine?'new_revision':'private_derivative'}
    });
    if(detail===source)location.assign(editorPath(draft.id));
  }catch(error){
    if(detail!==source)return;
    if(error.status===409)message(['Вже є чернетка. Відкрийте «Мої програми».','A draft already exists. Open My programmes.']);
    else if(error.status===404||error.status===422)message(['Цю версію вже не можна скопіювати.','This version can no longer be copied.']);
    else if([401,402,403].includes(error.status))failure(error);
    else message(['Перевірте «Мої програми», перш ніж повторювати копіювання.','Check My programmes before making another copy.']);
  }finally{copying=false;button.disabled=false;}
}

function renderTree(preserve=false){
  const open=preserve?[...tree.querySelectorAll('details')].map(entry=>entry.open):[];
  tree.replaceChildren();
  tree.hidden=!active;
  if(!active)return;
  if(!detail){add(tree,'p',tr('Завантажуємо заняття…','Loading sessions…'));return;}
  add(tree,'h2',detail.title);
  add(tree,'p',summary(detail)+' · '+tr('Версія ','Version ')+detail.version_number);
  if(detail.publication_state==='draft' && detail.mine){
    const link=add(tree,'a',tr('Редагувати чернетку','Edit draft'));
    link.dataset.edit='';link.href=editorPath(detail.id);link.className='btn';
  } else if(detail.publication_state==='published' && (detail.mine || detail.kind==='regular')){
    const button=add(tree,'button',detail.mine?tr('Нова версія','New version'):tr('Створити власну копію','Make a private copy'));
    button.dataset.clone='';
    button.onclick=()=>cloneProgram(detail,button);
  }
  if(!detail.workouts.length)add(tree,'p',tr('У чернетці ще немає занять.','This draft has no sessions yet.'));
  let week=null;
  detail.workouts.forEach((w,index)=>{
    if(week!==w.week_number){
      week=w.week_number;
      add(tree,'h3',tr('Тиждень ','Week ')+week);
    }
    const session=add(tree,'details');
    session.open=!!open[index];
    const label=add(session,'summary',w.titles[locale()]);
    add(label,'span',w.planned_minutes+tr(' хв',' min'));
    for(const block of w.blocks){
      const container=add(session,'div');container.className='session-block';
      add(container,'h4',block.title[locale()]);
      for(const x of block.exercises)showExercise(container,x);
    }
    if(!w.blocks.length)add(session,'p',tr('Вправи ще не додано.','No exercises yet.'));
  });
}
async function loadTree(id,explicit=false){
  const current=++treeRequest;
  active=id;detail=null;message();
  for(const button of list.children)button.setAttribute('aria-pressed',String(button.dataset.id===id));
  renderTree();
  try{
    const result=await requestApi('/api/program-versions/'+encodeURIComponent(id)+'/tree');
    if(current!==treeRequest)return;
    detail=result;
    renderTree();
    if(explicit && matchMedia('(max-width:820px)').matches) tree.focus();
  } catch(error){
    if(current!==treeRequest)return;
    active=detail=null;renderList();renderTree();
    if(error.status===404){
      items=items.filter(item=>item.version_id!==id);
      renderList();
      message(['Ця програма більше недоступна.','This programme is no longer available.'],()=>load());
      return;
    }
    failure(error,()=>loadTree(id,explicit));
  }
}
async function load(append=false){
  const current=++listRequest;
  if(!append){
    ++treeRequest;items=[];next=active=detail=null;
    renderList();renderTree();
    message(['Завантажуємо програми…','Loading programmes…']);
  }
  more.disabled=true;
  const params=new URLSearchParams({query});
  if(append&&next)params.set('cursor',next);
  try{
    const data=await requestApi('/api/'+(own?'me':'catalog')+'/programs?'+params);
    if(current!==listRequest)return;
    newProgram.hidden=false;
    const start=items.length;
    items.push(...data.items);next=data.next;
    renderList();message();
    if(!items.length){
      if(query) message(['Нічого не знайдено. Спробуйте іншу назву.','No matches. Try a different title.']);
      else message(own?['Ваші програми й чернетки з’являться тут.','Your programmes and drafts will appear here.']:['У каталозі ще немає опублікованих програм.','No programmes have been published yet.']);
    } else if(!append)loadTree(items[0].version_id);
    else list.children[start]?.focus();
  }catch(error){
    if(current===listRequest)failure(error,()=>load(append));
  }finally{if(current===listRequest)more.disabled=false;}
}
function showSource(mine,term=''){
  own=mine;
  get('[data-shared]').setAttribute('aria-pressed',String(!own));
  get('[data-mine]').setAttribute('aria-pressed',String(own));
  search.value=query=term;
  load();
}
get('[data-shared]').onclick=()=>showSource(false);
get('[data-mine]').onclick=()=>showSource(true);
for(const topic of root.querySelectorAll('[data-topic]')){
  topic.onclick=()=>{
    showSource(false,topic.firstElementChild.textContent.trim());
    get('#catalogue').scrollIntoView({block:'start'});
    search.focus({preventScroll:true});
  };
}
get('form').onsubmit=event=>{event.preventDefault();query=search.value.trim();load();};
search.oninput=()=>{if(!search.value&&query){query='';load();}};
more.onclick=()=>load(true);
document.addEventListener('studio:language-changed',()=>{
  renderList();renderTree(true);if(lastMessage)message(...lastMessage);
});
window.addEventListener('pageshow',event=>{if(event.persisted)load();});
load();
