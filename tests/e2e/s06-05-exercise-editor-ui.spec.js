import {test, expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';

const id='fffd6df1-b6f7-4470-bf95-d3118cb10fea';
const base='/coach/exercises';
const draft={
  id, revision:1, tracking_kind:'duration', category_codes:[],
  translations:[
    {locale:'uk',title:'Лінія на підлозі',instructions:'Ляжте на спину. Витягніть руки, зберігаючи спокійне дихання.',coaching_cues:'Не піднімайте ребра.'},
    {locale:'en',title:'Floor line',instructions:'Lie on your back. Reach overhead while breathing steadily.',coaching_cues:'Keep the ribs down.'},
  ],
};
const cached=new Map();
async function open(page,{edit=false,lang='uk',theme='light',error=0,width=1440}={}){
  expect(existsSync('server/templates/coach/exercise_editor.html'),'Coach editor template required').toBe(true);
  for (const suffix of ['', id]) if(!cached.has(lang+suffix)){
    cached.set(lang+suffix,execFileSync('.venv/bin/python',['tests/fixtures/render_exercise_editor.py',lang,suffix],{encoding:'utf8'}));
  }
  await page.setViewportSize({width,height:900});
  const state={saved:edit?structuredClone(draft):null, publishes:[],writes:0,error};
  await page.addInitScript(theme=>{
    localStorage.setItem('studio:theme:guest',theme);
    localStorage.setItem('studio:account:coach-test:coach:theme',theme);
  },theme);
  await page.route('**/coach/exercises**',async route=>{
    const req=route.request(), path=new URL(req.url()).pathname;
    if(req.resourceType()==='document')return route.fulfill({contentType:'text/html',body:cached.get(lang+(path.endsWith('/edit')?id:''))});
    if(req.method()==='GET')return route.fulfill({json:state.saved});
    expect(req.headers()['x-csrf-token']).toBe('synthetic');
    if(path.endsWith('/publish')){
      state.publishes.push({key:req.headers()['idempotency-key'],...req.postDataJSON()});
      if(!state.error){ state.saved.published_version=1;return route.fulfill({status:201,json:{version_number:1,id:'version'}}); }
    }else{
      state.writes++;
      if(req.method()==='POST')expect(req.headers()['idempotency-key']).toBeTruthy();
      if(!state.error){
        if(state.saved)expect(req.postDataJSON().expected_revision).toBe(state.saved.revision);
        state.saved={...req.postDataJSON(),id,revision:(state.saved?.revision||0)+1};
        return route.fulfill({json:state.saved,status:req.method()==='POST'?201:200});
      }
    }
    return route.fulfill({status:state.error,json:{error:{code:'conflict'}}});
  });
  await page.route('**/api/session',route=>route.fulfill({json:{authenticated:true,csrf_token:'synthetic',user:{id:'coach-test'}}}));
  await page.goto(base+(edit?'/'+id+'/edit':'')+'?lang='+lang);
  await expect(page.locator('#uk-title')).toBeEnabled();
  return state;
}
async function fill(page){
  for(const entry of draft.translations){
    for(const field of ['title','instructions','coaching_cues'])await page.locator('#'+entry.locale+'-'+field).fill(entry[field]);
  }
}
test('save_not_publish and reopen_same_draft',async({page})=>{
  const state=await open(page);
  await fill(page);
  await page.locator('[data-save]').click();
  await expect(page).toHaveURL(new RegExp(id+'/edit'));
  expect(state.publishes).toHaveLength(0);
  expect(state.writes).toBe(1);
  await page.reload();
  await expect(page.locator('#uk-title')).toHaveValue(draft.translations[0].title);
  await page.locator('#en-title').fill('Long line');
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-status]')).toContainText('збережено');
  expect(state.writes).toBe(2);
  expect(state.saved.revision).toBe(2);
  expect(state.publishes).toHaveLength(0);
});
test('publish_errors_located retains the previous draft', async({page})=>{
  const state=await open(page,{edit:true});
  await page.locator('#en-instructions').fill('  ');
  await page.locator('[data-publish]').click();
  await expect(page.locator('#en-instructions')).toBeFocused();
  await expect(page.locator('#en-instructions-error')).toBeVisible();
  expect(state.writes+state.publishes.length).toBe(0);
  expect(state.saved.translations[1].instructions).toBe(draft.translations[1].instructions);
});
test('publish requires confirmation, stable retry key and current revision',async({page})=>{
  const state=await open(page,{edit:true,error:503});
  await page.locator('[data-publish]').click();
  await page.keyboard.press('Escape');
  expect(state.publishes).toHaveLength(0);
  await page.locator('[data-publish]').click();
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toHaveAttribute('role','alert');
  state.error=0;
  await page.locator('[data-publish]').click();
  await page.locator('[data-confirm]').click();
  await expect(page.locator('[data-status]')).toContainText('Опубліковано');
  expect(state.publishes).toHaveLength(2);
  expect(state.publishes[0].key).toBeTruthy();
  expect(state.publishes[0]).toEqual(state.publishes[1]);
  expect(state.publishes[0].expected_revision).toBe(1);
  expect(state.writes).toBe(0);
  await page.reload();
  await expect(page.locator('[data-version]')).toContainText('Опубліковано');
  await expect(page.locator('[data-publish]')).toBeDisabled();
});
test('conflict preserves typed input and never publishes',async({page})=>{
  const state=await open(page,{edit:true,error:409});
  await page.locator('#uk-title').fill('Нова назва');
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-status]')).toHaveAttribute('role','alert');
  await expect(page.locator('#uk-title')).toHaveValue('Нова назва');
  expect(state.publishes.length).toBe(0);
});
for(const width of [1440,390,320])for(const theme of ['light','dark'])for(const lang of ['uk','en']){
  test('small_screen_accessible '+width+' '+theme+' '+lang,async({page})=>{
    await open(page,{edit:true,width,lang,theme});
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
    await expect(page.locator('#uk-title')).toHaveValue(draft.translations[0].title);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    if(width===1440)expect(await page.locator('[data-publish]').evaluate(el=>el.getBoundingClientRect().bottom)).toBeLessThanOrEqual(900);
    await page.locator('#uk-title').focus();
    await page.keyboard.press('Tab');
    await expect(page.locator('#uk-instructions')).toBeFocused();
    await page.locator('[data-theme-control]').click();
    await page.locator('a[lang="'+(lang==='uk'?'en':'uk')+'"]').click();
    await expect(page.locator('#uk-title')).toHaveValue(draft.translations[0].title);
    await expect(page.locator('html')).toHaveAttribute('lang',lang==='uk'?'en':'uk');
  });
}

test('demo URL never loads externally, invalid links stay local and encoded IDs reopen',async({page})=>{
  const state=await open(page,{edit:true});
  await page.goto(base+'/%7B'+id+'%7D/edit?lang=uk');
  await expect(page.locator('#uk-title')).toHaveValue(draft.translations[0].title);
  let external=false;
  await page.route('https://**',route=>{external=true;return route.abort()});
  await page.locator('#demo_url').fill('https://youtu.be.evil.invalid/ABCDEFGHIJK');
  await page.locator('[data-save]').click();
  await expect(page.locator('#demo_url-error')).toBeVisible();
  expect(state.writes).toBe(0);
  await page.locator('#demo_url').fill('https://youtu.be/ABCDEFGHIJK');
  await page.locator('[data-save]').click();
  await expect(page.locator('[data-status]')).toContainText('збережено');
  await page.reload();
  await expect(page.locator('#demo_url')).toHaveValue('https://youtu.be/ABCDEFGHIJK');
  expect(external).toBe(false);
});
