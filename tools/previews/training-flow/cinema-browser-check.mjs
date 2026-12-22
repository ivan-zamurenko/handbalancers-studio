import {createRequire} from 'node:module';
import {mkdir,writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const {chromium,expect}=createRequire(`${process.cwd()}/package.json`)('@playwright/test');
const root=new URL('/_previews/training-flow/',process.env.STUDIO_PREVIEW_URL||'http://127.0.0.1:8765').href;
const dir='private-evidence/cinema-focus';await mkdir(dir,{recursive:true});
const browser=await chromium.launch();const page=await browser.newPage();page.setDefaultTimeout(5000);
const errors=[],records=[];page.on('pageerror',e=>errors.push(e.message));
const click=a=>page.locator(`[data-action="${a}"]`).first().click();
const box=s=>page.locator(s).boundingBox();
async function shot(name,width,theme,lang){
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${name}: overflow ${width}/${theme}/${lang}`);
 const path=`${dir}/${name}-${width}-${theme}-${lang}.png`;
 await page.screenshot({path,fullPage:true});records.push({name,width,theme,lang,path});
}
try{
 for(const width of [1440,390,320])for(const theme of ['dark','light'])for(const lang of ['uk','en']){
  await page.setViewportSize({width,height:width===1440?1000:900});
  await page.goto(`${root}index.html?mode=focus&demo=fresh&theme=${theme}&lang=${lang}`);await click('start');
  await expect(page.locator('.cinema-media')).toBeVisible();
  await expect(page.locator('.exercise-description')).toContainText(lang==='uk'?'Опис вправи':'Exercise notes');
  assert.equal(await page.locator('.focus-plan[open],.focus-more[open]').count(),0);
  await page.locator('#set-form [type=submit]').click();await expect(page.locator('#input-error')).not.toBeEmpty();
  await shot('error',width,theme,lang);
  await page.locator('.focus-plan summary').click();await page.locator('.focus-more summary').click();
  await shot('expanded',width,theme,lang);
  await page.locator('.focus-plan summary').click();await page.locator('.focus-more summary').click();
  await page.locator('#actual').fill('19');await click('pause');await shot('pause',width,theme,lang);await page.locator('#pause-dialog [data-action=resume]').click();
  await expect(page.locator('#actual')).toHaveValue('19');
  for(let n=0;n<8;n++){
   const i=Math.floor(n/2);
   if(n%2===0){
    await page.evaluate(()=>scrollTo(0,0));
    const media=await box('.cinema-media'),description=await box('.exercise-description'),form=await box('#set-form'),submit=await box('#set-form [type=submit]');
    assert.ok(description.y>=media.y+media.height-1,'Description follows the media');
    assert.ok(form.y>=description.y+description.height-1,'Result follows the description');
    assert.ok(submit.y+submit.height<=900,'Primary action visible without scrolling at the tested viewport');
    assert.equal(await page.locator('.cinema-media img').count(),i===2?1:0,'Poster belongs only to freestanding handstand');
    if(i===2){
      const photo=page.locator('.cinema-media img');
      await expect(photo).toHaveAttribute('src','./assets/ivan-line.jpg');
      await photo.evaluate(el=>el.decode());
      assert.equal(await photo.evaluate(el=>el.naturalWidth),1440,'Original photo loaded');
    }
    await expect(page.locator('.workout-metadata')).toContainText(`0${i+1}`);
    await shot(`exercise-${i}`,width,theme,lang);
    if(i===2){
      await click('preview');
      const detail=page.locator('dialog[open] img');
      await expect(detail).toHaveAttribute('src','./assets/ivan-line.jpg');
      await detail.evaluate(el=>el.decode());
      await shot('demonstration',width,theme,lang);
      await page.keyboard.press('Escape');
    }
   }
   await page.locator('#actual').fill(n===0?'0':'20');await page.locator('#set-form [type=submit]').click();
   if(n<7){
    await expect(page.locator('#rest-dialog')).toBeVisible();
    const buttons=await page.locator('#rest-dialog button').all();assert.equal(buttons.length,2);
    assert.deepEqual(await page.locator('#rest-dialog button').allTextContents(),lang==='uk'?['+30 секунд','Пропустити']:['+30 seconds','Skip']);
    const a=await buttons[0].boundingBox(),b=await buttons[1].boundingBox(),dialog=await box('#rest-dialog');
    assert.ok(Math.abs(a.y-b.y)<1&&a.x+a.width<=b.x,'Two rest actions share one ordered row');
    assert.ok(a.height>=48&&b.height>=48,'Touch targets remain usable');
    assert.ok(a.width<=170&&b.width<=170,'Rest actions stay compact');
    assert.ok(dialog.y>=44&&dialog.y+dialog.height<=page.viewportSize().height-44,'Backdrop remains reachable');
    if(width===1440)assert.ok(dialog.width>dialog.height*1.7,'Desktop rest is a wide rectangle');
    assert.notEqual(await page.locator('#rest-dialog').evaluate(el=>getComputedStyle(el,'::backdrop').backdropFilter),'none');
    assert.equal(await page.locator('.rest-hint').count(),0);
    await expect(page.locator('#rest-next')).toContainText(n%2===0?'02 / 02':'01 / 02');
    assert.equal(await page.locator('#rest-next [aria-hidden=true]').evaluate(el=>{const r=document.createRange();r.selectNodeContents(el);return r.getClientRects().length;}),1,'Keep the next-set fraction on one line');
    await expect(page.locator('#rest-next')).toContainText(await page.locator('.focus-head h1').innerText());
    if(n===4){await shot('rest',width,theme,lang);await page.keyboard.press('Escape');await expect(page.locator('#rest-chip')).toBeFocused();await click('open-rest');}
    await click('end-rest');
   }
  }
  await expect(page.locator('#rest-dialog')).not.toBeVisible();
  await expect(page.locator('.set-card')).toContainText(lang==='uk'?'Усі підходи записані':'All sets recorded');
  await shot('complete',width,theme,lang);
 }
 assert.deepEqual(errors,[]);await writeFile(`${dir}/matrix.json`,JSON.stringify({records,errors},null,2)+'\n');
 console.log(`PASS Cinema layout/metadata/actions across 12 viewport-theme-language combinations; ${records.length} screenshots require personal review.`);
}finally{await browser.close();}
