import {test,expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
const cache=new Map();
async function open(page,{width=1440,theme='light',lang='uk',status=200,mode='planned'}={}){
  if(!cache.has(lang))cache.set(lang,execFileSync('.venv/bin/python',['tests/fixtures/render_member_page.py','/dashboard',lang],{encoding:'utf8'}));
  await page.setViewportSize({width,height:960});
  const occurrence={id:'occurrence-17',program_version_id:'pinned-3',program_workout_id:'workout-6',
    titles:{uk:'Перший відрив стоп',en:'First toe pull'},program_title:'Від стіни до балансу',
    planned_minutes:25,status:'planned',scheduled_for:'2030-01-09',scheduled_at:null,origin_kind:'primary'};
  const plan={plan:{id:'plan',status:'active'},today:'2030-01-07',timezone:'Europe/Kyiv',
    primary:{id:'a',title:'Від стіни до балансу',version_number:3,program_version_id:'pinned-3',starts_on:'2030-01-07'},next:occurrence};
  if(mode==='waiting'||mode==='empty')plan.next=null;
  if(mode==='empty')plan.primary=plan.plan=null;
  if(mode==='paused'){plan.plan.status='paused';plan.next=null;}
  if(mode==='archived'){Object.assign(occurrence,{titles:null,program_title:null,program_workout_id:null,program_version_id:null});}
  if(mode==='ongoing')occurrence.status='in_progress';
  const state={plan,status,trees:0};
  await page.route('**/dashboard?lang=*',r=>r.fulfill({contentType:'text/html',body:cache.get(lang)}));
  await page.route('**/api/session',r=>r.fulfill({json:{authenticated:true,setup_required:false,user:{id:'student'},csrf_token:'synthetic'}}));
  await page.route('**/api/me/preferences',r=>r.fulfill({json:{theme_preference:theme,revision:0}}));
  await page.route('**/api/me/plan',r=>r.fulfill({status:state.status,json:state.status===200?state.plan:{}}));
  await page.route('**/api/program-versions/pinned-3/tree',r=>{
    state.trees++;
    return r.fulfill({json:{version_id:'pinned-3',workouts:[
      {id:'other',blocks:[{title:{uk:'Чужий блок',en:'Other block'}}]},
      {id:'workout-6',blocks:[{title:{uk:'Підготовка',en:'Preparation'},exercises:[
        {translations:{uk:{title:'Розминка зап’ясть'},en:{title:'Wrist warm-up'}}}
      ]}]}
    ]}});
  });
  await page.goto('/dashboard?lang='+lang);
  await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
  return state;
}
test('next_actual_occurrence and focused_today',async({page})=>{
  const state=await open(page);
  const card=page.locator('[data-occurrence="occurrence-17"]');
  await expect(card).toContainText('Перший відрив стоп');
  await expect(card).toContainText('25 хв');
  await expect(card.locator('time')).toHaveAttribute('datetime','2030-01-09');
  await expect(page.locator('[data-main-program]')).toContainText('Від стіни до балансу');
  await expect(page.locator('[data-start]')).toBeDisabled();
  await expect(page.locator('[data-today-empty]')).toBeHidden();
  expect(state.trees).toBe(0);
  await page.locator('[data-outline-toggle]').click();
  await expect(page.locator('[data-today-outline]')).toContainText('Розминка зап’ясть');
  await expect(page.locator('[data-today-outline]')).not.toContainText('Чужий блок');
  await page.locator('.locale-nav [lang=en]').click();
  await expect(page.locator('.today-heading a')).toContainText('Programmes');
  await expect(card).toContainText('First toe pull');
  await expect(page.locator('[data-today-outline]')).toContainText('Wrist warm-up');
  await page.locator('[data-outline-toggle]').click();
  await expect(page.locator('[data-today-outline]')).toBeHidden();
  expect(state.trees).toBe(1);
});
test('empty_plan_waiting and paused plan do not promise a session',async({page})=>{
  const state=await open(page,{mode:'waiting'});
  await expect(page.locator('[data-today-empty]')).toContainText('Розклад ще не готовий');
  await expect(page.locator('[data-main-program]')).toContainText('Від стіни до балансу');
  state.plan.plan.status='paused';
  await page.reload();
  await expect(page.locator('[data-today-empty]')).toContainText('на паузі');
  await expect(page.locator('[data-start]')).toBeHidden();
});
test('expiry and retry remove the wrong session',async({page})=>{
  const state=await open(page,{status:503});
  await expect(page.locator('[data-today-retry]')).toBeVisible();
  state.status=200;
  await page.locator('[data-today-retry]').click();
  await expect(page.locator('[data-occurrence]')).toBeVisible();
  state.status=402;
  await page.evaluate(()=>document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.locator('[data-today-plans]')).toBeVisible();
  await expect(page.locator('[data-occurrence]')).toHaveCount(0);
  await expect(page.locator('main')).not.toContainText('Перший відрив стоп');
});
for(const width of [1440,390,320])for(const theme of ['light','dark']){
  test('theme_responsive_c1 '+width+' '+theme,async({page})=>{
    const lang=theme==='light'?'uk':'en';
    await open(page,{width,theme,lang,mode:'ongoing'});
    await expect(page.locator('[data-start]')).toHaveText(lang==='uk'?'Продовжити заняття':'Resume session');
    await expect(page.locator('[data-start]')).toBeDisabled();
    await page.locator('[data-outline-toggle]').focus();
    await page.keyboard.press('Enter');
    await expect(page.locator('[data-today-outline]')).toContainText(lang==='uk'?'Підготовка':'Preparation');
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  });
}
test('the calendar keeps the original zone and precise source before a future replacement',async({page})=>{
  const state=await open(page);
  await expect(page.locator('[data-occurrence]')).toBeVisible();
  Object.assign(state.plan.next,{version_number:2,timezone:'America/New_York',scheduled_at:'2030-01-10T04:30:00Z'});
  Object.assign(state.plan.primary,{program_version_id:'new',starts_on:'2030-02-01'});
  await page.reload();
  await expect(page.locator('[data-workout-source]')).toContainText('Версія 2');
  await expect(page.locator('[data-main-program]')).toContainText('Версія 3');
  await expect(page.locator('[data-next] time')).toContainText('23:30');
  await expect(page.locator('[data-next] time')).toContainText('America/New_York');
});
