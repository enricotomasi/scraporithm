import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';

const browser = await chromium.launch({executablePath: process.env.CHROMIUM || '/usr/bin/chromium'});
const errors = [];
const pages = [];
async function make(width) {
  const page = await browser.newPage({viewport:{width, height:900}});
  page.on('pageerror', error => errors.push(error.message));
  page.setDefaultTimeout(20000);
  await page.goto(process.env.SCRAP_TEST_URL || 'http://127.0.0.1:3000/');
  await page.click('#workshop-nav');
  await page.getByText('Runner WASI attivo').waitFor();
  pages.push(page);
  return page;
}
const finished = p => p.locator('#battle-info').filter({hasText:/Vince il robot|Pareggio/}).waitFor({timeout:50000});
const code = tag => 'def helper(x):\n    return x * 2\ndef turno(robot):\n    '+tag+' = helper(11)\n    robot.muovi("destra")\n    robot.salta()';
async function width(page) {
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth));
}
async function overlay(page) {
  await page.waitForSelector('#battle-clock');
  assert.match(await page.locator('#battle-clock').innerText(), /^\d{2}:\d{2}$/);
  assert.equal(await page.locator('#pov-overlay canvas').count(), 2);
  assert.ok(await page.evaluate(() => {
    const arena = document.querySelector('#game').getBoundingClientRect();
    const [a, b] = Array.from(document.querySelectorAll('#pov-overlay .pov'), x => x.getBoundingClientRect());
    return a.left >= arena.left && b.right <= arena.right && a.right < b.left &&
      a.bottom < arena.top + arena.height * 0.45 && b.bottom < arena.top + arena.height * 0.45;
  }));
  await page.click('#toggle-pov');
  assert.equal(await page.locator('#pov-overlay').isVisible(), false);
  assert.equal(await page.locator('#toggle-pov').getAttribute('aria-pressed'), 'false');
  await page.click('#toggle-pov');
  assert.equal(await page.locator('#pov-overlay').isVisible(), true);
  await width(page);
}
try {
  const a = await make(1360), b = await make(375), s = await make(375);
  for (const debug of [true,false]) {
    await a.locator('.cm-content').fill(code('alpha'));
    await a.locator('#trace').setChecked(debug);
    await a.locator('#seed').fill(debug?'42':'1');
    await a.click('#train');
    await a.locator('#game canvas').waitFor();
    await overlay(a);
    if (debug) {
      await a.waitForSelector('.executed');
      assert.match(await a.locator('#debuggers').innerText(),/turno.alpha = 22/);
      await width(a);
      await a.uncheck('#debuggers input');
      await a.getByText('Tracciamento disattivato').waitFor();
      await a.check('#debuggers input');
      await a.waitForSelector('.executed');
    }
    await finished(a);
    await a.click('#open-replay');
    await a.click('#play');
    await a.locator('#seek').press('Home');
    await a.click('#step');
    assert.match(await a.locator('#debuggers .debug summary').innerText(),/tick 0$/);
    assert.equal(await a.locator('.executed').count(),debug?1:0);
    await a.click('#step');
    assert.match(await a.locator('#debuggers .debug summary').innerText(),/tick 5$/);
    await a.selectOption('#speed','2');
    await a.click('#play');
    await finished(a);
    await a.click('#use-seed');
    console.log('training, runtime toggle and replay',debug);
    await b.locator('.cm-content').fill(code('beta'));
    await b.locator('#trace').setChecked(debug);
    await a.click('#queue');
    await a.waitForSelector('#leave');
    await b.click('#queue');
    await a.waitForSelector('#battle canvas');
    await b.waitForSelector('#game canvas');
    await overlay(b);
    await s.click('#lobby-nav');
    await s.locator('#matches button').first().click();
    await s.waitForSelector('#stats .stat');
    await overlay(s);
    assert.equal(await s.locator('#debuggers .debug').count(),0);
    assert.equal(await a.locator('#debuggers .debug').count(),1);
    assert.equal(await b.locator('#debuggers .debug').count(),1);
    if(debug){
      await b.waitForSelector('.executed');
      await a.waitForSelector('.executed');
      assert.doesNotMatch(await b.innerText('#debuggers'),/alpha/);
      assert.doesNotMatch(await a.innerText('#debuggers'),/beta/);
      assert.equal(await b.locator('.public-actions').count(), 1);
    }
    assert.equal(await s.locator('.public-actions').count(), 2);
    await width(b);
    await width(s);
    await Promise.all([finished(a),finished(b),finished(s)]);
    for (const page of pages) {
      assert.match(await page.innerText('#battle-info'), /Pareggio · tempo scaduto/);
      assert.equal(await page.innerText('#battle-clock'), '00:00');
    }
    await Promise.all(pages.map(page=>page.click('#back')));
    console.log('multiplayer and spectator mobile',debug);
  }
  assert.deepEqual(errors,[]);
} catch(error) {
  console.log(errors);
  throw error;
} finally { await browser.close(); }
