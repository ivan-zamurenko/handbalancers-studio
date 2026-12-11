import {createRequire} from 'node:module';import {mkdir} from 'node:fs/promises';import assert from 'node:assert/strict';
const {chromium}=createRequire(`${process.cwd()}/package.json`)('@playwright/test');
await mkdir('private-evidence/training-flow',{recursive:true});
const browser=await chromium.launch();const page=await browser.newPage({viewport:{width:1440,height:1000}});
const root=new URL('/_previews/training-flow/',process.env.STUDIO_PREVIEW_URL||'http://127.0.0.1:8765').href;const key='studio:prototype:training-flow:v1';
const go=q=>page.goto(root+'index.html?lang=en&'+q);
const click=a=>page.locator(`[data-action="${a}"]`).first().click();
const state=()=>page.evaluate(k=>JSON.parse(sessionStorage.getItem(k)),key);
const check=(value,label)=>{assert.ok(value,label);console.log('PASS '+label);};
try{
 await go('demo=fresh');await click('start');await click('finish');await click('confirm-finish');await click('submit');await page.waitForTimeout(2000);
 for(let v=1;v<=7;v++){
  await go(`v=${v}&screen=report`);const text=await page.locator('main').innerText();check(!text.includes('start of the hold is more consistent'),'no invented evidence in variant '+v);
 }
 await go('demo=progression');await page.goto(root+'gallery.html');await page.locator('.concept-links .primary').first().click();await go('screen=next');
 check((await page.locator('#next-exercises').innerText()).includes('brief release'),'progression fixture preserved across gallery');
 await go('demo=unclear');await page.locator('[data-action=nav][data-screen=homework]').click();
 await page.locator('[data-action=video][data-index="1"]').click();await page.locator('[data-action=attach][data-quality=good]').click();
 check(await page.evaluate(()=>document.activeElement?.matches('[data-action=video][data-index="1"]')),'video dialog returns focus');
 check((await state()).homework==='draft','new recording awaits resubmission');
 await go('screen=report');check(await page.locator('.exercise-review').count()===0,'unsubmitted replacement has no review');
 await go('screen=homework');await click('submit');await page.waitForTimeout(2000);check((await state()).homework==='ready','replacement review completes');
 await go('demo=fresh');await click('start');await page.locator('#actual').fill('18');await click('theme');await click('language');
 check(await page.locator('#actual').inputValue()==='18','theme and language retain input');await click('pause');await page.reload();
 check((await state()).status==='paused'&&await page.locator('#actual').inputValue()==='18','reload preserves paused draft');
 await click('resume');await page.locator('#set-form [type=submit]').click();await click('skip');await page.locator('[data-action=confirm-skip][data-reason=rest]').click();
 await page.locator('#actual').fill('16');await page.locator('#set-form [type=submit]').click();await click('finish');await click('confirm-finish');
 check((await state()).completion==='partial'&&(await state()).logs.length===3,'partial session preserves real sets and skip');
 await page.locator('[data-action=video][data-index="1"]').click();await page.locator('[data-action=attach][data-quality=uploading]').click();await click('submit');
 check((await state()).homework==='draft','pending upload blocks submission');
 await page.locator('[data-action=video][data-index="1"]').click();await page.locator('[data-action=attach][data-quality=good]').click();await click('submit');
 await page.locator('[data-action=nav][data-screen=overview]').last().click();await page.waitForTimeout(2000);check((await state()).homework==='ready','review completes away from homework');
 await go('screen=next');const next=await page.locator('#next-exercises').innerText();check(next.includes('Wall alignment practice')&&!next.includes('2/2'),'next contains changed exercise and no prior completion');
 await go('demo=error');await click('submit');await page.waitForTimeout(2000);check((await state()).homework==='ready','review error retries without losing recordings');
 for(const width of [390,320])for(const theme of ['dark','light']){
  await page.setViewportSize({width,height:900});await go(`demo=fresh&theme=${theme}`);await click('menu');
  await page.keyboard.press('Shift+Tab');check(await page.evaluate(()=>document.activeElement.closest('#flow-menu')!==null),'menu focus trap '+width+theme);
  await page.screenshot({path:`private-evidence/training-flow/menu-${width}-${theme}.png`});await page.keyboard.press('Escape');
  check(await page.locator('[data-action=menu]').getAttribute('aria-expanded')==='false','Escape closes menu '+width+theme);
  await click('start');await click('skip');await page.screenshot({path:`private-evidence/training-flow/dialog-${width}-${theme}.png`});await page.keyboard.press('Escape');
 }
 await page.setViewportSize({width:1440,height:1000});await go('demo=fresh');await click('start');
 for(let i=0;i<8;i++){await page.locator('#actual').fill(String(20+i));await page.locator('#set-form [type=submit]').click();}
 await click('finish');await click('confirm-finish');check((await state()).completion==='full','all eight sets finish fully');
 await go('demo=homework');await page.locator('[data-action=video][data-index="1"]').click();await page.locator('[data-action=attach][data-quality=none]').click();await click('submit');await page.waitForTimeout(2000);
 await go('v=7&screen=report');check(!(await page.locator('main').innerText()).includes('COMPARING COMPATIBLE'),'no unrelated wall comparison from a freestanding recording');
 for(let v=1;v<=7;v++){
  await page.setViewportSize({width:390,height:900});await go(`v=${v}&demo=active`);
  check(await page.locator('[data-action=preview]').first().isVisible(),'mobile example available in variant '+v);
 }
 await go('demo=active');await page.locator('#actual').fill('17');const saved=await state();
 await page.goto(root+'gallery.html');
 const popupPromise=page.context().waitForEvent('page');await page.locator('.concept-links a[href*="demo=report"]').first().click();const popup=await popupPromise;await popup.waitForLoadState();
 check(JSON.stringify(await state())===JSON.stringify(saved),'gallery report example preserves the original session');await popup.close();
 console.log('ALL INTERACTION CHECKS PASSED');
}finally{await browser.close();}
