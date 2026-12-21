import {test, expect} from '@playwright/test';

for (const width of [1440,390,320]) for (const theme of ['dark','light']) for (const lang of ['uk','en']) {
  test(`specific value and honest tiers ${width} ${theme} ${lang}`, async ({page}) => {
    await page.setViewportSize({width,height:900});
    await page.addInitScript(t=>localStorage.setItem('studio:theme:guest',t),theme);
    await page.goto('/?lang='+lang);
    const uk = lang === 'uk';
    const hero = page.locator('.hero');
    await expect(hero).toContainText(uk?'стійки на руках':'Handstand school');
    await expect(hero).toContainText(uk?'біля стіни':'at the wall');
    await expect(hero.locator('img')).toHaveJSProperty('complete',true);
    expect(await hero.locator('img').evaluate(i=>i.naturalWidth)).toBeGreaterThan(800);
    await expect(hero.locator('[data-public-status]')).toContainText(uk?'оплата ще недоступні':'payments are not available');
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
    await hero.locator('a[href="#practice-example"]').click();
    await expect(page.locator('#practice-example')).toBeInViewport();
    await expect(page.locator('#practice-example')).toContainText(uk?'Наступне заняття':'Next session');
    await expect(page.locator('#practice-example')).toContainText(uk?'тренер':'coach');
    const details = page.locator('#practice-example details');
    await details.locator('summary').focus();
    await page.keyboard.press('Enter');
    await expect(details.locator('p')).toBeVisible();
    await page.keyboard.press('Enter');
    await expect(details.locator('p')).toBeHidden();
    await expect(page.locator('#plans')).toContainText(uk?'Спільний каталог':'Shared catalogue');
    await expect(page.locator('[data-plan=plus]')).toContainText('AI');
    await expect(page.locator('[data-plan=pro]')).toContainText(uk?'щотижнева':'weekly');
    await expect(page.locator('[data-plan=pro-plus]')).toContainText('30');
    await expect(page.locator('[data-availability]')).toContainText(uk?'AI-аналіз ще недоступний':'AI analysis are not available');
    await expect(page.locator('[data-availability]')).toContainText(uk?'не активує підписку':'does not activate a subscription');
    const terms = page.locator('#trial-terms');
    for (const phrase of uk?['картка','автоматично','один раз на акаунт']:['card','automatically','One trial per account']) {
      await expect(terms).toContainText(phrase);
    }
    await expect(page.locator('.trial-label')).toHaveText(uk
      ? ['7 днів пробного періоду','7 днів пробного періоду','Без пробного періоду','Без пробного періоду']
      : ['7-day trial','7-day trial','No trial period','No trial period']);
    expect(await page.locator('[data-plan]').evaluateAll(nodes=>nodes.map(n=>n.dataset.priceMinor))).toEqual(['1999','4999','17999','29999']);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await page.locator('[data-continue-plan]').click();
    await expect(page.getByRole('dialog')).toBeVisible();
  });
}

test('retained inputs from the landing page to plans and back',async ({page})=>{
  await page.goto('/');
  await page.locator('.hero a[href^="/onboarding"]').click();
  await page.locator('[name=goal_codes][value=handstand]').check();
  await page.locator('[name=self_reported_level][value="2"]').check();
  await page.locator('[data-guest-next]').click();
  await page.locator('[name=weekdays][value="1"]').check();
  await page.locator('[name=time_of_day][value=evening]').check();
  await page.locator('[name=session_minutes][value="30"]').check();
  await page.locator('[data-guest-submit]').click();
  await expect(page).toHaveURL(/\/plans\?lang=uk/);
  await page.locator('#plans a[href^="/onboarding"]').click();
  await expect(page.locator('[name=goal_codes][value=handstand]')).toBeChecked();
  await expect(page.locator('[name=self_reported_level][value="2"]')).toBeChecked();
  await page.locator('[data-guest-next]').click();
  await expect(page.locator('[name=weekdays][value="1"]')).toBeChecked();
  await expect(page.locator('[name=time_of_day][value=evening]')).toBeChecked();
  await expect(page.locator('[name=session_minutes][value="30"]')).toBeChecked();
});
