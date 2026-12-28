import { chromium, devices, webkit } from 'playwright-core';
import assert from 'node:assert/strict';

const browser = process.env.WEBKIT === '1'
  ? await webkit.launch()
  : await chromium.launch({ executablePath: process.env.CHROMIUM || '/usr/bin/chromium' });
const origin = process.env.SCRAP_TEST_URL || 'http://127.0.0.1:3000/';
const errors = [];

async function mobile(page) {
  assert.ok(await page.evaluate(() => navigator.maxTouchPoints > 0));
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
}

async function restore(page, confirmed) {
  page.once('dialog', dialog => confirmed ? dialog.accept() : dialog.dismiss());
  await page.tap('#reset-example');
}

try {
  const page = await browser.newPage(devices['iPhone 13']);
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(origin);
  await page.click('#workshop-nav');
  await page.getByText('Runner WASI attivo').waitFor();
  await mobile(page);
  const draft = () => page.evaluate(() => sessionStorage.getItem('scrap-draft'));
  const example = await draft();
  assert.match(example, /distanza_ostacolo/);
  const editor = page.locator('.cm-content');
  await editor.fill('def turno(robot):\n    robot.scudo()');
  const custom = await draft();
  assert.match(custom, /robot.scudo/);
  await page.reload();
  await page.click('#workshop-nav');
  await page.getByText('Runner WASI attivo').waitFor();
  assert.equal(await draft(), custom);
  await restore(page, false);
  assert.equal(await draft(), custom);
  await restore(page, true);
  assert.equal(await draft(), example);
  await page.selectOption('#opponent', 'facile');
  await page.fill('#seed', '1291577648');
  await page.tap('#trace');
  await page.tap('#train');
  await page.waitForSelector('.executed');
  await page.tap('#toggle-pov');
  assert.equal(await page.locator('#pov-overlay').isVisible(), false);
  await page.tap('#toggle-pov');
  assert.equal(await page.locator('#pov-overlay').isVisible(), true);
  await mobile(page);
  assert.equal(await page.locator('.debug').count(), 1);
  assert.equal(await page.locator('.public-actions').count(), 1);
  await page.waitForSelector('#open-replay', { timeout: 60000 });
  await page.tap('#open-replay');
  await page.tap('#play');
  await page.tap('#step');
  await page.waitForSelector('.executed');
  await mobile(page);
  await page.tap('#back');
  assert.equal(await draft(), example);
  assert.deepEqual(errors, []);
  console.log('iPhone 13: touch, editor, bozza, ripristino, allenamento, debugger e replay OK');
} finally {
  await browser.close();
}
