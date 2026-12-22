import {test, expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';

const cached=new Map();
async function open(page,{width=1440,lang='uk',theme='light',error=0,empty=false}={}){
  expect(existsSync('server/templates/member/programs.html'),'Program catalogue template required').toBe(true);
  if(!cached.has(lang))cached.set(lang,execFileSync('.venv/bin/python',['tests/fixtures/render_programs.py',lang],{encoding:'utf8'}));
  await page.setViewportSize({width,height:900});
  await page.addInitScript(theme=>localStorage.setItem('studio:theme:guest',theme),theme);
  const items=(lang==='uk'?['Лінія стійки','Перенесення ваги','Контроль балансу']:['Handstand line','Weight transfer','Balance control']).map((title,i)=>({
    title,id:'program-'+i,version_id:'version-'+i,week_count:i+2,workout_count:3*(i+2),version_number:1,publication_state:'published',kind:'regular'
  }));
  const state={error,empty,items};
  await page.route('**/programs?lang=*',route=>route.fulfill({contentType:'text/html',body:cached.get(lang)}));
  for (const scope of ['catalog','me']) await page.route('**/api/'+scope+'/programs*',route=>{
    const term=new URL(route.request().url()).searchParams.get('query')||'';
    const list=state.empty||scope==='me'?[]:state.items.filter(item=>item.title.includes(term));
    return state.error?route.fulfill({status:state.error,json:{}}):route.fulfill({json:{items:list,next:null}});
  });
  await page.route('**/api/program-versions/*/tree',route=>{
    const item=items.find(entry=>route.request().url().includes('/'+entry.version_id+'/'));
    return route.fulfill({json:{...item, workouts:Array.from({length:item.workout_count},(_,i)=>({
      week_number:Math.floor(i/3)+1,titles:{uk:['Положення корпуса','Опора на руки','Лінія біля стіни'][i%3],en:['Body position','Hand support','Line at the wall'][i%3]},
      planned_minutes:20,blocks:[{title:{uk:'Практика',en:'Practice'},exercises:[{
      translations:{uk:{title:'Лінія на підлозі',instructions:'Зберігайте спокійне дихання.'},en:{title:'Floor line',instructions:'Keep breathing steadily.'}},
      demo:{status:'unavailable'},targets:[{side:'none',set_number:1,duration_ms_min:10000,duration_ms_max:15000,rest_ms:30000}]
      }]}]
    }))}});
  });
  await page.goto('http://127.0.0.1:8765/programs?lang='+lang);
  return state;
}

test('browse a real template and switch language without losing the selection',async({page})=>{
  await open(page);
  await expect(page.locator('[data-list] button')).toHaveCount(3);
  await page.locator('[data-list] button').nth(1).focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('[data-tree] h2')).toHaveText('Перенесення ваги');
  const summary=page.locator('summary').first();
  await summary.focus();await page.keyboard.press('Enter');
  await expect(page.getByText('Зберігайте спокійне дихання.',{exact:true}).first()).toBeVisible();
  await page.locator('a[lang="en"]').click();
  await expect(page.getByText('Keep breathing steadily.',{exact:true}).first()).toBeVisible();
  await page.locator('[data-mine]').click();
  await expect(page.locator('[data-list] button')).toHaveCount(0);
  await expect(page.locator('[data-tree]')).toBeHidden();
});

test('retry and search',async({page})=>{
  const state=await open(page,{width:320,error:503});
  await expect(page.locator('[data-retry]')).toBeVisible();
  state.error=0;
  await page.locator('[data-retry]').click();
  await expect(page.locator('[data-list] button')).toHaveCount(3);
  await page.locator('input[type=search]').fill('ваги');
  await page.keyboard.press('Enter');
  await expect(page.locator('[data-list] button')).toHaveCount(1);
  await expect(page.locator('[data-tree] h2')).toHaveText('Перенесення ваги');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

test('a stale card disappears instead of retrying an archived version',async({page})=>{
  await open(page);
  await expect(page.locator('[data-tree] h2')).toBeVisible();
  await page.route('**/api/program-versions/version-1/tree',route=>route.fulfill({status:404,json:{}}));
  await page.locator('[data-list] button').nth(1).click();
  await expect(page.locator('[data-list] button')).toHaveCount(2,{timeout:1500});
  await expect(page.locator('[data-message]')).toContainText('недоступна');
});
test('subscription link leads to the member page',async({page})=>{
  await open(page,{error:402});
  await expect(page.locator('[data-plans]')).toBeVisible();
  await expect(page.locator('[data-plans]')).toHaveAttribute('href','/subscription?lang=uk',{timeout:1500});
});

test('only active access offers a private copy and draft editor',async({page})=>{
  const state=await open(page);
  await expect(page.locator('[data-new-program]')).toHaveAttribute('href','/programs/new?lang=uk');
  await page.route('**/api/session',r=>r.fulfill({json:{authenticated:true,csrf_token:'token'}}));
  await page.route('**/api/program-versions/version-0/clone',r=>{
    expect(r.request().headers()['x-csrf-token']).toBe('token');
    expect(r.request().postDataJSON()).toEqual({mode:'private_derivative'});
    return r.fulfill({status:402,json:{}});
  });
  await page.locator('[data-clone]').click({timeout:2400});
  await expect(page.locator('[data-plans]')).toBeVisible();
  await expect(page.locator('[data-new-program]')).toBeHidden();
  state.items[0].mine=true;
  state.items[0].publication_state='draft';
  await page.route('**/api/me/programs*',r=>r.fulfill({json:{items:[state.items[0]],next:null}}));
  await page.locator('[data-mine]').click();
  await expect(page.locator('[data-edit]')).toHaveAttribute('href','/programs/program-0/edit?lang=uk');
  await expect(page.locator('[data-clone]')).toHaveCount(0);
});

for (const width of [1440,390,320]) test('find a published topic from a starting level '+width, async({page})=>{
  const state=await open(page,{width});
  const levels=page.locator('[data-route-choice]');
  await expect(levels).toHaveCount(4,{timeout:1600});
  const panel=page.locator('[data-route-panel]:visible');
  for(let i=0;i<4;i++){
    await levels.nth(i).click();
    await expect(panel.locator('[data-minimum]')).not.toBeEmpty();
    await expect(panel.locator('[data-topic]')).toHaveCount(3);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await levels.last().press('ArrowLeft');
  await expect(panel).toContainText('Перші секунди без стіни');
  await page.locator('a[lang=en]').click();
  await expect(panel).toContainText('First seconds without the wall');
  await page.locator('a[lang=uk]').click();
  await page.locator('[data-mine]').click();
  await expect(page.locator('[data-list] button')).toHaveCount(0);
  state.items[0].title='Як повернути баланс';
  await panel.locator('[data-topic]').nth(1).click();
  await expect(page.locator('[data-shared]')).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('input[type=search]')).toHaveValue('Як повернути баланс');
  await expect(page.locator('[data-tree] h2')).toHaveText('Як повернути баланс');
  await expect(page.locator('[data-list] button')).toHaveCount(1);
  await panel.locator('[data-topic]').last().click();
  await expect(page.locator('[data-tree]')).toBeHidden();
  await expect(page.locator('[data-message]')).toContainText('Нічого не знайдено');
  await page.locator('[data-shared]').click();
  await expect(page.locator('[data-list] button')).toHaveCount(3);
  state.error=402;
  await panel.locator('[data-topic]').first().click();
  await expect(page.locator('[data-plans]')).toBeVisible();
  await expect(page.locator('[data-new-program]')).toBeHidden();
  await expect(page.locator('[data-tree]')).toBeHidden();
});
