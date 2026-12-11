import {createRequire} from 'node:module';
import {mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const {chromium,expect}=createRequire(`${process.cwd()}/package.json`)('@playwright/test');
const dir='private-evidence/training-focus';await mkdir(dir,{recursive:true});
const browser=await chromium.launch();
const page=await browser.newPage({viewport:{width:390,height:900}});page.setDefaultTimeout(5000);
const root=new URL('/_previews/training-flow/',process.env.STUDIO_PREVIEW_URL||'http://127.0.0.1:8765').href;
const key='studio:prototype:training-focus:v1';
const go=q=>page.goto(root+'index.html?mode=focus&lang=uk&'+q);
const click=a=>page.locator(`[data-action="${a}"]`).first().click();
const state=()=>page.evaluate(k=>JSON.parse(sessionStorage.getItem(k)),key);
const errors=[];page.on('pageerror',e=>errors.push(e.message));
try{
 await go('demo=fresh');await click('start');
 await page.locator('#actual').fill('18');await page.locator('#set-form [type=submit]').click();
 await expect(page.locator('#rest-dialog')).toBeVisible();
 const actions=page.locator('#rest-dialog button');
 assert.deepEqual(await actions.allTextContents(),['+30 секунд','Пропустити']);
 await click('extend-rest');await click('extend-rest');
 assert.ok((await state()).rest.totalMs>=90000);
 await expect(page.locator('#rest-countdown')).toHaveText(/^01:/);
 const before=await state();await page.reload();await expect(page.locator('#rest-dialog')).toBeVisible();
 assert.equal((await state()).rest.deadline,before.rest.deadline);
 await page.keyboard.press('Escape');await expect(page.locator('#rest-dialog')).not.toBeVisible();
 await expect(page.locator('#set-form [type=submit]')).toBeDisabled();
 await click('open-rest');await page.mouse.click(5,5);
 await click('pause');await expect(page.locator('#pause-dialog')).toBeVisible();
 const frozen=(await state()).rest.frozenMs;
 await click('leave-paused');assert.equal((await state()).status,'paused');
 await page.reload();await click('start');
 await expect(page.locator('#rest-dialog')).toBeVisible();
 assert.ok(Math.abs((await state()).rest.deadline-Date.now()-frozen)<2000);
 await click('end-rest');assert.equal((await state()).logs.length,1);
 await page.locator('#actual').fill('16');await click('pause');await page.reload();
 await click('leave-paused');await click('start');await expect(page.locator('#actual')).toHaveValue('16');
 await page.locator('#actual').fill('');await page.locator('#set-form [type=submit]').click();
 await expect(page.locator('#input-error')).not.toBeEmpty();assert.equal((await state()).logs.length,1);
 await page.locator('.focus-more summary').click();await click('skip');
 await page.locator('[data-action=confirm-skip][data-reason=time]').click();
 await page.locator('.focus-more summary').click();await click('finish');await click('confirm-finish');
 assert.equal((await state()).completion,'partial');assert.equal((await state()).logs.length,2);
 await click('submit');await expect.poll(async()=>(await state()).homework).toBe('ready');
 await go('screen=report');await expect(page.locator('.focus-next-step')).toContainText('чинний план');
 await go('demo=report');await expect(page.locator('.focus-next-step')).toContainText('біля стіни');
 // Complete every set through the real Focus controls; rest must never invent a log.
 await go('demo=fresh');await click('start');
 for(let i=0;i<8;i++){
  await page.locator('#actual').fill(String(i===0?0:20));await page.locator('#set-form [type=submit]').click();
  if(i<7){await expect(page.locator('#rest-dialog')).toBeVisible();await click('end-rest');}
 }
 assert.equal((await state()).status,'active');await expect(page.locator('#rest-dialog')).not.toBeVisible();
 await click('finish');await click('confirm-finish');assert.equal((await state()).completion,'full');
 assert.equal((await state()).logs[0].value,0);
 // Only explicit submission triggers the synthetic review; upload failures retain facts.
 await page.locator('[data-action=video][data-index="1"]').click();
 await page.locator('[data-action=attach][data-quality=error]').click();await click('submit');
 assert.equal((await state()).homework,'draft');assert.equal((await state()).logs.length,8);
 await page.locator('[data-action=video][data-index="1"]').click();
 await page.locator('[data-action=attach][data-quality=good]').click();await click('submit');
 await expect.poll(async()=>(await state()).homework).toBe('ready');
 // Independent old gallery data cannot be replaced by a Focus demo.
 const saved=await state();await page.goto(root+'index.html?demo=fresh');
 assert.deepEqual(await state(),saved);
 // Deterministic browser time exercises the timer, rather than a sleeping test.
 await page.clock.install();await go('demo=fresh');await click('start');
 await page.locator('#actual').fill('12');await page.locator('#set-form [type=submit]').click();
 await page.locator('[data-action=extend-rest]').focus();await page.clock.runFor(2000);
 assert.equal(await page.evaluate(()=>document.activeElement.dataset.action),'extend-rest');
 await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.dataset.action),'end-rest');
 await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.dataset.action),'extend-rest');
 await page.clock.runFor(31000);await expect(page.locator('#rest-dialog')).not.toBeVisible();
 assert.equal((await state()).logs.length,1);assert.equal((await state()).status,'active');
 await expect(page.locator('#set-form [type=submit]')).toBeEnabled();
 // A collapsed countdown must return focus when its focused chip disappears.
 await page.locator('#actual').fill('13');await page.locator('#set-form [type=submit]').click();
 await page.keyboard.press('Escape');await expect(page.locator('#rest-chip')).toBeFocused();
 await page.clock.runFor(31000);await expect(page.locator('#actual')).toBeFocused();
 // Expiry must not steal focus from an independently opened demonstration.
 await page.locator('#actual').fill('14');await page.locator('#set-form [type=submit]').click();
 await page.keyboard.press('Escape');await click('preview');
 const previewFocus=await page.evaluate(()=>document.activeElement?.outerHTML);
 await page.clock.runFor(46000);
 assert.equal(await page.evaluate(()=>document.activeElement?.outerHTML),previewFocus);
 await page.keyboard.press('Escape');
 // Draft stays intact when preferences are changed through another page/reload.
 await page.locator('#actual').fill('19');await click('pause');await click('leave-paused');
 await click('language');await click('theme');await page.reload();await click('start');
 await expect(page.locator('#actual')).toHaveValue('19');
 assert.ok(new URL(page.url()).searchParams.get('mode')==='focus');
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.locator('#set-form [type=submit]').click();
 assert.equal(await page.locator('#rest-arc').evaluate(el=>getComputedStyle(el).transitionDuration),'0s');
 assert.deepEqual(errors,[]);console.log('PASS Focus rest/pause/recovery/partial/report behavior');
}finally{await browser.close();}
