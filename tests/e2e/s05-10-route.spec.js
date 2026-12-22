import {test,expect} from '@playwright/test';

for(const width of [1440,390,320]) for(const theme of ['light','dark']){
  test(`four routes and one catalogue ${width} ${theme}`,async({page})=>{
    await page.setViewportSize({width,height:900});
    await page.addInitScript(t=>localStorage.setItem('studio:theme:guest',t),theme);
    await page.goto('/?lang=uk');
    await page.locator('.hero a[href="#directions"]').click({timeout:1800});
    const levels = page.locator('[data-route-choice]');
    await expect(levels).toHaveCount(4);
    const panel = page.locator('[data-route-panel]:visible');
    for(const [i,phrase] of ['розтяжка','біля стіни','без стіни','індивідуально'].entries()){
      await levels.nth(i).click();
      await expect(levels.nth(i)).toHaveAttribute('aria-selected','true');
      await expect(panel).toHaveCount(1);
      await expect(panel).toContainText(phrase,{ignoreCase:true});
      await expect(panel.locator('[data-minimum]')).not.toBeEmpty();
      await expect(panel.locator('details')).toHaveCount(3);
      await panel.locator('summary').nth(1).click();
      await expect(panel.locator('details[open] p')).toBeVisible();
      expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    }
    await levels.last().focus();
    await page.keyboard.press('ArrowLeft');
    await expect(levels.nth(2)).toBeFocused();
    await expect(panel).toContainText(/без стіни/i);
    if(width<800)await page.locator('[data-menu-toggle]').click();
    await page.getByRole('link',{name:'EN',exact:true}).click();
    await expect(panel).toContainText(/without the wall/i);
    await panel.locator('a[href$="#plans"]').click();
    await expect(page.locator('#plans-title')).toBeInViewport();
    await expect(page.locator('[data-plan]')).toHaveCount(4);
    await expect(page.locator('[data-plan=plus]')).toContainText('AI');
    await expect(page.locator('[data-plan=pro]')).toContainText('Ivan');
    await expect(page.locator('[data-plan=pro-plus]')).toContainText('30');
    await page.getByRole('radio',{name:'Essential',exact:true}).check();
    await expect(page.locator('[data-continue-plan]')).toContainText('Essential');
    await expect(levels.nth(2)).toHaveAttribute('aria-selected','true');
  });
}

test('every level is readable without scripts',async({browser})=>{
  const context=await browser.newContext({javaScriptEnabled:false});
  const page=await context.newPage();
  await page.goto('http://127.0.0.1:8765/');
  await expect(page.locator('[data-route-panel]:visible')).toHaveCount(4);
  await context.close();
});

test('the first wall sessions follow the three opening course lessons', async ({page}) => {
  await page.goto('/?lang=uk');
  await page.locator('[data-route-choice]').nth(1).click();
  const sessions = page.locator('[data-route-panel]:visible summary strong');
  await expect(sessions).toHaveText([
    'Лінія тіла й перша опора',
    'Стійка зі стопами на стільці',
    'Як відштовхнутися від стіни',
  ]);
});

test('offline session can be reached with Tab without network access',async({page})=>{
  const {execFileSync}=await import('node:child_process');
  const {pathToFileURL}=await import('node:url');
  execFileSync(process.execPath,['tools/previews/training-flow/export-route.mjs']);
  const remote=[];
  page.on('request',r=>{if(/^https?:/.test(r.url()))remote.push(r.url())});
  await page.goto(pathToFileURL('private-evidence/s05/Studio-Ivan.html').href);
  await page.locator('.hero a[href="#demo"]').press('Enter');
  const frame=page.frameLocator('#demo iframe');
  await expect(frame.locator('.exercise-route')).toBeVisible();
  await page.locator('#demo>div button').press('Tab');
  await expect(page.locator('#demo iframe')).toBeFocused();
  await frame.locator('#actual').fill('17');
  await page.keyboard.press('Escape');
  await expect(page.locator('#demo')).not.toBeVisible();
  await expect(page.locator('.hero a[href="#demo"]')).toBeFocused();
  expect(remote).toEqual([]);
});
