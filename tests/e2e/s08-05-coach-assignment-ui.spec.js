import {test, expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';

const base='/coach/assignments/new';
const template=new Map();
async function open(page,{width=1440,theme='light',lang='uk',empty=false,error=0,duplicate=false}={}){
  expect(existsSync('server/templates/coach/assignment.html'),'Coach assignment form required').toBe(true);
  for(const name of ['assignment','coach'])if(!template.has(name+lang)){
    template.set(name+lang,execFileSync('.venv/bin/python',['tests/fixtures/render_programs.py',lang,name],{encoding:'utf8'}));
  }
  await page.setViewportSize({width,height:920});
  await page.addInitScript(theme=>{
    localStorage.setItem('studio:theme:guest',theme);
    localStorage.setItem('studio:account:coach-test:coach:theme',theme);
  },theme);
  const state={writes:[],previews:[],error,empty,account:'coach-test'};
  await page.route('**/programs?lang=*',r=>r.fulfill({contentType:'text/html',body:template.get('coach'+lang)}));
  await page.route('**/coach/assignments/new?lang=*',r=>r.fulfill({contentType:'text/html',body:template.get('assignment'+lang)}));
  await page.route('**/api/session',r=>r.fulfill({json:{authenticated:true,user:{id:state.account,role:'coach'},csrf_token:'synthetic'}}));
  await page.route('**/api/coach/clients*',r=>r.fulfill({json:{
    clients:state.empty?[]:[{id:'one',first_name:'Марія',last_name:'Кравець'},{id:'two',first_name:'Назар',last_name:'Левчук'}],next:null
  }}));
  await page.route('**/api/catalog/programs*',r=>r.fulfill({json:{items:[
    {kind:'assessment',title:'Перевірка техніки',version_number:1,version_id:'x',publication_state:'published',week_count:1,workout_count:1},
    {kind:'regular',title:'Чернетка',version_number:9,version_id:'y',publication_state:'draft',week_count:2,workout_count:3},
    ...(duplicate?[{kind:'regular',title:'Від стіни до балансу',version_number:3,version_id:'v4',publication_state:'published',week_count:2,workout_count:3}]:[]),
    {kind:'regular',title:'Від стіни до балансу',version_number:3,version_id:'v3',publication_state:'published',week_count:2,workout_count:3}
  ],next:null}}));
  await page.route('**/api/program-versions/*/tree',r=>r.fulfill({json:{title:'Від стіни до балансу',workouts:[],version_number:3}}));
  await page.route('**/api/coach/clients/*/assignments',r=>{
    const q=r.request(), body=q.postDataJSON();
    expect(q.headers()['x-csrf-token']).toBe('synthetic');
    expect(q.url()).toContain('/one/assignments');
    if(body.action==='confirm'){
      state.writes.push({body,key:q.headers()['idempotency-key']});
      return state.error?r.fulfill({status:state.error,json:{}}):r.fulfill({status:201,json:{id:'assignment'}});
    }
    state.previews.push(body);
    if(state.error===404||state.error==='busyDay')return r.fulfill({status:state.error===404?404:409,json:{}});
    const weekdays=body.weekdays||[1,3,5];
    const slots=weekdays.includes(1)?['2030-01-07','2030-01-09','2030-01-14']:['2030-01-09','2030-01-11','2030-01-16'];
    return r.fulfill({json:{version_number:3,title:'Від стіни до балансу',timezone:'Europe/Kyiv',
      starts_on:body.starts_on,available_weekdays:[1,3,5],weekdays,
      create:slots.map((scheduled_for,i)=>({scheduled_for,week_number:i===2?2:1,planned_minutes:30,
        titles:{uk:['Опора на долоні','Баланс біля стіни','Перший відрив стоп'][i],en:['Palm support','Balance at the wall','First toe pull'][i]}})),
      cancel:[{id:'old',scheduled_for:'2030-01-10'}],preview_token:'token-'+state.previews.length}});
  });
  await page.goto('/programs?lang='+lang);
  if(lang==='uk'&&width===1440){
    await page.locator('.locale-nav [lang=en]').click();
    await expect(page.locator('[data-assign-link]')).toContainText('Assign to a student');
    await page.locator('.locale-nav [lang=uk]').click();
  }
  await page.locator('[data-assign-link]').click();
  await expect(page.locator('[data-assignment]')).toBeVisible();
  return state;
}
async function choose(page){
  await page.locator('[name=client]').selectOption('one');
  await page.locator('[name=version]').selectOption('v3');
  await page.locator('[name=starts_on]').fill('2030-01-07');
  await page.locator('[data-preview]').click();
}
test('choose_exact_version and preview_before_assignment',async({page})=>{
  const state=await open(page);
  await expect(page.locator('[name=version] option[value=v3]')).toContainText('Версія 3');
  await expect(page.locator('[name=version] option')).toHaveCount(2);
  await choose(page);
  await expect(page.locator('[data-created] li')).toHaveCount(3);
  await expect(page.locator('[data-created]')).toContainText('Перший відрив стоп');
  await expect(page.locator('[data-summary]')).toContainText('Europe/Kyiv');
  expect(state.previews).toEqual([{action:'preview',program_version_id:'v3',starts_on:'2030-01-07'}]);
  expect(state.writes).toHaveLength(0);
  await page.locator('[name=weekday][value="1"]').focus();
  await page.keyboard.press('Space');
  await expect(page.locator('[data-confirm]')).toBeHidden();
  await page.locator('[data-preview]').click();
  await expect(page.locator('[data-created] time').first()).toHaveAttribute('datetime','2030-01-09');
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toContainText('Програму призначено');
  expect(state.writes[0].body).toEqual({...state.previews[0],action:'confirm',preview_token:'token-2',weekdays:[3,5]});
  expect(state.writes[0].key).toBeTruthy();
  await expect(page.locator('[data-confirm]')).toBeHidden();
});
test('no_completed_rewrite and stale calendar requires a new preview',async({page})=>{
  const state=await open(page,{error:409});
  await choose(page);
  await expect(page.locator('[data-cancel] time')).toHaveCount(1);
  await expect(page.locator('[data-cancel] time')).toHaveAttribute('datetime','2030-01-10');
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-confirm]')).toBeHidden();
  await expect(page.locator('[data-status]')).toHaveAttribute('role','alert');
  await expect(page.locator('[name=starts_on]')).toHaveValue('2030-01-07');
  expect(state.writes[0].body).not.toHaveProperty('cancel');
  expect(state.writes[0].body).not.toHaveProperty('create');
});
test('unauthorized_client_hidden after a grant is revoked',async({page})=>{
  const state=await open(page);
  await choose(page);
  await expect(page.locator('[data-confirm]')).toBeVisible();
  state.error=404;
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toHaveAttribute('role','alert');
  await expect(page.locator('[data-assignment]')).not.toContainText('Марія');
  await expect(page.locator('[data-confirm]')).toBeHidden();
  await expect(page.locator('[data-created] li')).toHaveCount(0);
});
test('retry an uncertain response with the same key and payload',async({page})=>{
  const state=await open(page,{error:503});
  await choose(page);
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toHaveAttribute('role','alert');
  state.error=0;
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toContainText('Програму призначено');
  expect(state.writes).toHaveLength(2);
  expect(state.writes[1]).toEqual(state.writes[0]);
});
for(const width of [1440,390,320])for(const theme of ['light','dark']){
  test('keyboard, language and safe widths '+width+' '+theme,async({page})=>{
    const state=await open(page,{theme,width});
    await choose(page);
    await expect(page.locator('[data-created] li')).toHaveCount(3);
    await page.locator('.locale-nav [lang=en]').click();
    await expect(page.locator('.editor-top a')).toContainText('Add exercise');
    await expect(page.locator('[data-created]')).toContainText('First toe pull');
    await expect(page.locator('[name=version]')).toHaveValue('v3');
    await page.locator('[name=client]').selectOption('two');
    await expect(page.locator('[data-confirm]')).toBeHidden();
    await expect(page.locator('[name=weekday]')).toHaveCount(0);
    expect(state.writes).toHaveLength(0);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  });
}
test('empty roster keeps assignment disabled',async({page})=>{
  await open(page,{empty:true,lang:'en'});
  await expect(page.locator('[data-status]')).toContainText('No clients');
  await expect(page.locator('[data-preview]')).toBeDisabled();
});
test('conflict on first preview allows a different weekday without moving the start',async({page})=>{
  const state=await open(page,{error:'busyDay',width:320});
  await choose(page);
  await expect(page.locator('[data-status]')).toHaveAttribute('role','alert');
  await expect(page.locator('[name=weekday]')).toHaveCount(7);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.locator('[name=weekday][value="3"]').check();
  await page.locator('[name=weekday][value="5"]').check();
  state.error=0;
  await page.locator('[data-preview]').click();
  await expect(page.locator('[data-confirm]')).toBeVisible();
  expect(state.previews[1]).toEqual({...state.previews[0],weekdays:[3,5]});
});
test('same title and version number remain distinguishable',async({page})=>{
  await open(page,{duplicate:true});
  await expect(page.locator('[name=version] option[value=v3]')).toContainText('v3');
  await expect(page.locator('[name=version] option[value=v4]')).toContainText('v4');
  await choose(page);
  await expect(page.locator('[data-summary]')).toContainText('v3');
});
test('changed session hides the prior roster when the tab is restored',async({page})=>{
  const state=await open(page);
  await choose(page);
  await expect(page.locator('[data-confirm]')).toBeVisible();
  state.account='another-coach';
  await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.locator('[data-assignment]')).not.toContainText('Марія');
  await expect(page.locator('[data-confirm]')).toBeHidden();
  expect(state.writes).toHaveLength(0);
});
