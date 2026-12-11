import {createRequire} from 'node:module';
import {mkdir,writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const {chromium,expect}=createRequire(`${process.cwd()}/package.json`)('@playwright/test');
const root=new URL('/_previews/training-flow/',process.env.STUDIO_PREVIEW_URL||'http://127.0.0.1:8765').href;
const dir='private-evidence/training-focus';await mkdir(dir,{recursive:true});
const browser=await chromium.launch();const page=await browser.newPage();page.setDefaultTimeout(5000);
const errors=[];const records=[];page.on('pageerror',e=>errors.push(e.message));
async function shot(name,width,theme,lang){
 const geometry=await page.evaluate(()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth}));
 assert.ok(geometry.scrollWidth<=geometry.width,`${name} overflow ${width} ${theme} ${lang}`);
 const path=`${dir}/${name}-${width}-${theme}-${lang}.png`;
 await page.screenshot({path,fullPage:true});records.push({name,width,theme,lang,path,geometry});
}
try{
 for(const width of [1440,390,320])for(const theme of ['dark','light'])for(const lang of ['uk','en']){
  await page.setViewportSize({width,height:width===1440?1000:900});
  const go=q=>page.goto(`${root}index.html?mode=focus&theme=${theme}&lang=${lang}&${q}`);
  const click=a=>page.locator(`[data-action="${a}"]`).first().click();
  await go('demo=fresh');await shot('today',width,theme,lang);
  await go('screen=program');await shot('program',width,theme,lang);
  await click('start');await shot('workout',width,theme,lang);
  const submit=await page.locator('#set-form [type=submit]').boundingBox();
  assert.ok(submit.y+submit.height<=900,`Primary action below phone viewport ${width}/${lang}`);
  await page.locator('.focus-plan summary').click();await shot('plan-open',width,theme,lang);
  await page.locator('#actual').fill('18');await page.locator('#set-form [type=submit]').click();
  await expect(page.locator('#rest-dialog')).toBeVisible();await shot('rest',width,theme,lang);
  const rect=await page.locator('#rest-dialog').boundingBox();assert.ok(rect.y>=44,'Touch backdrop has space');
  const buttons=await page.locator('#rest-dialog button').evaluateAll(bs=>bs.map(b=>({text:b.textContent,color:getComputedStyle(b).color,background:getComputedStyle(b).backgroundColor,height:b.getBoundingClientRect().height})));
  assert.equal(buttons.length,2);assert.ok(buttons.every(b=>b.height>=48));
  records.at(-1).buttons=buttons;
  await page.keyboard.press('Escape');await click('pause');await shot('pause',width,theme,lang);
  await click('leave-paused');await shot('paused-overview',width,theme,lang);
  await go('demo=homework');await shot('homework',width,theme,lang);
  await go('demo=report');await shot('report',width,theme,lang);
  await go('screen=next');await shot('next',width,theme,lang);
  await go('screen=progress');await shot('progress',width,theme,lang);
 }
 for(const theme of ['dark','light']){
  await page.setViewportSize({width:390,height:900});
  for(const [name,q] of [['empty-reports','demo=fresh&screen=reports'],['review-error','demo=error'],['unclear','demo=unclear']]){
   await page.goto(`${root}index.html?mode=focus&lang=uk&theme=${theme}&${q}`);
   if(name==='empty-reports')await page.locator('[data-action=nav][data-screen=reports]').first().click();
   await shot(name,390,theme,'uk');
  }
 }
 for(const width of [1440,390,320])for(const theme of ['dark','light']){
  await page.setViewportSize({width,height:900});await page.goto(root+'gallery.html');
  if(theme==='light')await page.locator('#gallery-theme').click();
  await expect(page.locator('a[href="./index.html?mode=focus"]')).toBeVisible();
  await shot('gallery',width,theme,'uk');
 }
 assert.deepEqual(errors,[]);
 await writeFile(`${dir}/visual-matrix.json`,JSON.stringify({records,errors},null,2)+'\n');
 console.log(`PASS ${records.length} screenshot states; no horizontal overflow or JavaScript errors. Personal visual review still required.`);
}finally{await browser.close();}
