import {test, expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';

const templates=new Map();
const pid='81235d21-7d86-410e-b845-b4a3c30b376a';
const vid='72482da9-0289-4bb3-b371-4790feaf1e07';
const workout=i=>({id:'w'+i,week_number:1,planned_minutes:20,position:i,titles:{uk:'Практика '+i,en:'Practice '+i},blocks:[]});
const exercise={id:'exercise',version_id:'pinned',title:'Лінія на підлозі',tracking_kind:'duration'};
function example(){
  const item={id:'prescription',exercise_id:exercise.id,exercise_version_id:exercise.version_id,
    translations:{uk:{title:exercise.title},en:{title:'Floor line'}},targets:[],tracking_kind:'duration',side_mode:'none'};
  return {id:'block',block_kind:'main',title:{uk:'Основна частина',en:'Main practice'},exercises:[item]};
}
async function builder(page,{width=1440,theme='light',lang='uk',coach=false,existing=false}={}){
  expect(existsSync('server/templates/shared/program_builder.html'),'Shared programme builder required').toBe(true);
  const state={data:{id:pid,version_id:vid,version_number:1,title:'Handstand',visibility:'private',kind:'regular',
              revision:1,publication_state:'draft',workouts:existing?[workout(1),workout(2)]:[]},writes:[],conflict:false};
  if(existing)state.data.workouts[0].blocks.push(example());
  await page.setViewportSize({width,height:900});
  await page.addInitScript(theme=>localStorage.setItem('studio:theme:guest',theme),theme);
  await page.route('**/programs/**',route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    if(req.resourceType()!=='document')return route.fallback();
    const id=path.endsWith('/edit')?pid:'';
    if(!templates.has(lang+id))templates.set(lang+id,execFileSync('.venv/bin/python',['tests/fixtures/render_programs.py',lang,'builder',id],{encoding:'utf8'}));
    return route.fulfill({contentType:'text/html',body:templates.get(lang+id)});
  });
  await page.route('http://127.0.0.1:8765/api/**',route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    const d=state.data;
    const metadata=()=>Object.fromEntries(Object.entries(d).filter(([k])=>k!=='workouts'));
    const json=data=>route.fulfill({json:data});
    if(path==='/api/session')return json({authenticated:true,csrf_token:'token',user:{id:'actor',role:coach?'coach':'member'}});
    if(path==='/api/catalog/exercises')return json({items:[exercise],next:null});
    if(path==='/api/me/programs')return json({items:[],next:null});
    if(req.method()==='GET' && path==='/api/programs/'+pid)return d.publication_state==='draft'?json(metadata()):route.fulfill({status:404,json:{}});
    if(req.method()==='GET' && path==='/api/program-versions/'+vid+'/tree')return json(d);
    const body=req.postDataJSON();
    expect(req.headers()['x-csrf-token'],req.method()+' '+path).toBe('token');
    state.writes.push({path,body});
    if(state.conflict)return route.fulfill({status:409,json:{}});
    if(path==='/api/programs'){
      Object.assign(d,body);return json(metadata());
    }
    expect(body.expected_revision).toBe(d.revision);
    d.revision++;
    if(path.endsWith('/workouts')){
      expect(typeof body.standalone_allowed).toBe('boolean');
      const w={...workout(d.workouts.length+1),...body};d.workouts.push(w);return json({id:w.id,revision:d.revision});
    }
    if(path.endsWith('/blocks')){
      const b={...example(),...body,exercises:[]};d.workouts[0].blocks.push(b);return json({id:b.id,revision:d.revision});
    }
    if(path.endsWith('/exercises')){
      const x={...example().exercises[0],...body};d.workouts[0].blocks[0].exercises.push(x);return json({id:x.id,revision:d.revision});
    }
    if(path.endsWith('/targets'))d.workouts[0].blocks[0].exercises[0].targets=body.targets;
    else if(path.endsWith('/workout-order'))d.workouts=body.ids.map(id=>d.workouts.find(w=>w.id===id));
    else if(path.endsWith('/publish')){
      expect(req.headers()['idempotency-key']).toBeTruthy();d.publication_state='published';
    }else if(path.endsWith(pid))d.title=body.title;
    else throw Error(path);
    return json({version_id:vid,revision:d.revision,publication_state:d.publication_state});
  });
  await page.goto('http://127.0.0.1:8765/programs/'+(existing?pid+'/edit':'new')+'?lang='+lang);
  await page.locator(existing?'[data-workout]':'[name=title]').first().waitFor();
  return state;
}
async function create(page){
  await page.locator('[name=title]').fill('Handstand');
  await page.locator('[data-save]').click();
  await page.locator('[data-new-workout]').click();
  await page.locator('[name=uk]').fill('Лінія стійки');
  await page.locator('[name=en]').fill('Handstand line');
  await page.locator('[name=minutes]').fill('20');
  await page.locator('[data-save]').click();
}
test('end_to_end_draft_tree and publish_review',async({page})=>{
  const state=await builder(page);
  await create(page);
  await page.locator('[data-review]').click();
  await expect(page.locator('[data-confirm]')).toBeDisabled();
  await page.locator('[data-close]').click();
  await page.locator('[data-new-block]').click();
  await page.locator('[name=uk]').fill('Практика');
  await page.locator('[name=en]').fill('Practice');
  await page.locator('[data-save]').click();
  await page.locator('[data-new-exercise]').click();
  await page.locator('[name=exercise]').selectOption('pinned');
  await page.locator('[data-save]').click();
  await page.locator('[data-targets]').click();
  await page.locator('[name=min]').fill('10');
  await page.locator('[name=max]').fill('15');
  await page.locator('[name=rest]').fill('30');
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-targets]')).toContainText('1');
  expect(state.writes.at(-1).body.targets[0]).toMatchObject({duration_ms_min:10000,duration_ms_max:15000,rest_ms:30000});
  await page.reload();
  await expect(page.locator('[data-workout]')).toContainText(exercise.title);
  await page.locator('[data-review]').click();
  await expect(page.locator('[data-panel]')).toContainText(exercise.title);
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toContainText('Опубліковано');
});
test('member_no_catalog_publish and coach scope',async({page})=>{
  await builder(page);
  await expect(page.locator('[name=visibility]')).toHaveCount(0);
  await page.close();
});
test('coach can create catalogue versions',async({page})=>{
  await builder(page,{coach:true,lang:'en'});
  await page.locator('[name=visibility]').selectOption('catalog');
  await expect(page.locator('[name=visibility]')).toHaveValue('catalog');
});
test('conflict_keeps_draft',async({page})=>{
  const state=await builder(page,{existing:true,width:390});
  await page.locator('[data-new-workout]').click();
  await page.locator('[name=uk]').fill('Мій текст');
  await page.locator('[name=en]').fill('My text');
  await page.locator('[name=minutes]').fill('12');
  state.conflict=true;
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-status]')).toContainText('змін');
  await expect(page.locator('[name=uk]')).toHaveValue('Мій текст');
});
test('keyboard_order_controls',async({page})=>{
  await builder(page,{existing:true,width:320,theme:'dark'});
  await page.locator('[data-down]').first().focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('[data-workout]').first()).toContainText('Практика 2');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
test('loading saved values, sides, decimals, extra sets and changing language',async({page})=>{
  const state=await builder(page,{existing:true});
  const x=state.data.workouts[0].blocks[0].exercises[0];
  x.tracking_kind='reps_load';x.side_mode='per_side';
  x.targets=['left','right'].map((side,i)=>({side,id:'t'+i,tracking_kind:'reps_load',set_number:1,reps_min:3+i,reps_max:5,load_kg:'1.25',rest_ms:45000}));
  await page.reload();
  await page.locator('[data-targets]').click();
  await expect(page.locator('[name=min]').last()).toHaveValue('4');
  await page.locator('[name=load]').first().fill('1,5');
  await page.locator('a[lang=en]').click();
  await expect(page.locator('[name=load]').first()).toHaveValue('1,5');
  await page.locator('[data-add-set]').click();
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-targets]')).toContainText('2');
  const rows=state.writes.at(-1).body.targets;
  expect(rows).toHaveLength(4);
  expect(rows[0]).toEqual({side:'left',set_number:1,reps_min:3,reps_max:5,rest_ms:45000,load_kg:'1.5'});
  expect(rows[1].reps_min).toBe(4);
});

test('discard is explicit and a subscription lapse keeps local inputs without allowing writes',async({page})=>{
  await builder(page,{existing:true});
  await page.locator('[data-new-workout]').click();
  await page.locator('[name=uk]').fill('Мій текст');
  await page.locator('[data-close]').click();
  await expect(page.locator('[name=uk]')).toHaveValue('Мій текст',{timeout:1200});
  await page.locator('[data-keep]').click();
  await page.locator('[name=en]').fill('My text');
  await page.locator('[name=minutes]').fill('30');
  await page.route('**/api/program-versions/*/workouts',r=>r.fulfill({status:402,json:{}}));
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-status] a')).toHaveAttribute('href','/subscription?lang=uk');
  await expect(page.locator('[name=uk]')).toHaveValue('Мій текст');
  await expect(page.locator('[data-save]')).toBeDisabled();
  await expect(page.locator('[data-workout]')).toHaveCount(0);
});

test('review does not publish an unavailable exercise',async({page})=>{
  const state=await builder(page,{existing:true});
  state.data.workouts.pop();
  const x=state.data.workouts[0].blocks[0].exercises[0];
  x.available=false;
  x.targets=[{set_number:1,side:'none',duration_ms_min:1000,duration_ms_max:2000,rest_ms:0}];
  await page.reload();
  await page.locator('[data-review]').click();
  await expect(page.locator('[data-confirm]')).toBeDisabled({timeout:1200});
  await expect(page.locator('[data-panel]')).toContainText('недоступна');
});

test('search resets a stale cursor and keeps notes across locale change',async({page})=>{
  await builder(page,{existing:true});
  await page.route('**/api/catalog/exercises?*',r=>{
    const params=new URL(r.request().url()).searchParams;
    return r.fulfill({json:{items:[{...exercise,title:params.get('locale')==='en'?'Line':exercise.title}],next:'cursor'}});
  });
  await page.locator('[data-new-exercise]').click();
  await page.locator('[name=exercise]').selectOption('pinned');
  await page.locator('[name=note_uk]').fill('Текст');
  await page.locator('a[lang=en]').click();
  await expect(page.locator('[name=exercise] option:checked')).toHaveText('Line',{timeout:1200});
  await expect(page.locator('[name=note_uk]')).toHaveValue('Текст');
  await page.locator('[name=query]').fill('rest');
  await expect(page.locator('[data-more]')).toBeHidden();
  await expect(page.locator('[data-save]')).toBeDisabled();
});
