import { chromium, devices } from 'playwright-core';
import assert from 'node:assert/strict';

const browser = await chromium.launch({executablePath: process.env.CHROMIUM || '/usr/bin/chromium'});
const origin = process.env.SCRAP_TEST_URL || 'http://127.0.0.1:3000/';
const errors = [];
const name = 'capitano_'+Date.now().toString().slice(-9)+'_test';
const program = 'def turno(robot):\n    robot.muovi("fermo")\n    if robot.scan().a_portata:\n        robot.colpisci()';
const open = async opts => {
  const page = await browser.newPage(opts);
  page.setDefaultTimeout(45000);
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(origin);
  return page;
};
const headings = page => page.locator('#stats .stat h2').allTextContents();
const width = page => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
const waitNames = async (page, expected) => {
  await page.waitForFunction(expected => {
    const actual = [...document.querySelectorAll('#stats .stat h2')].map(e=>e.textContent);
    return JSON.stringify(actual)===JSON.stringify(expected);
  },expected);
  assert.deepEqual(await headings(page), expected);
  assert.deepEqual(await page.locator('#pov-overlay h2').allTextContents(),expected.map((text,index)=>'Vista '+'AB'[index]+' '+(index===0?'▲':'◆')+text.slice(('▲ Robot A').length)));
  assert.ok(await width(page));
};
try {
  const observer = await open(devices['iPhone 13']);
  await observer.getByText('DIRETTA · ESIBIZIONE',{exact:true}).waitFor();
  await waitNames(observer,['▲ Robot A','◆ Robot B']);
  const a = await open({viewport:{width:1360,height:940}});
  await a.click('#profile-nav');
  await a.fill('#username',name);
  await a.fill('#password','password-test-123');
  await a.locator('#account button[value=register]').click();
  await a.locator('#profile-info').filter({hasText:name}).waitFor();
  await a.click('#workshop-nav');
  await a.getByText('Runner WASI attivo').waitFor();
  await a.locator('.cm-content').fill(program);
  await a.click('#queue');
  await a.locator('#leave').waitFor();
  const b = await open(devices['iPhone 13']);
  await b.click('#workshop-nav');
  await b.locator('.cm-content').fill(program);
  await b.click('#queue');

  const expected = ['▲ Robot A · '+name, '◆ Robot B · Ospite'];
  await Promise.all([a,b,observer].map(page=>waitNames(page,expected)));
  assert.equal(await observer.locator('#debuggers .debug').count(),0);
  assert.equal(await observer.locator('#debuggers .public-actions').count(),2);
  assert.match(await observer.locator('#stats .stat p').first().textContent(),/Braccio pronto/);
  assert.ok(await a.locator('#game canvas').isVisible());
  if(process.env.SCRAP_TEST_SHOTS) {
    await a.screenshot({path:process.env.SCRAP_TEST_SHOTS+'/robots-desktop.png',fullPage:true});
    await observer.screenshot({path:process.env.SCRAP_TEST_SHOTS+'/robots-mobile.png',fullPage:true});
  }
  await a.locator('#battle-info').filter({hasText:/Pareggio|Vince il robot/}).waitFor();
  await a.click('#open-replay');
  await a.locator('#replay-controls').waitFor({state:'visible'});
  await waitNames(a,expected);
  assert.deepEqual(errors,[]);
  console.log('Robot identities: exhibition A/B, registered and guest names in multiplayer/spectator/POV/replay, compact mobile layout, and arm status OK.');
} finally { await browser.close(); }
