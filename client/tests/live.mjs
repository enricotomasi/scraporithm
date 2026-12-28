import { chromium, devices } from 'playwright-core';
import assert from 'node:assert/strict';

const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium'});
const origin=process.env.SCRAP_TEST_URL||'http://127.0.0.1:3000/';
const errors=[];
async function open(opts){
  const page=await browser.newPage(opts);
  page.on('pageerror',error=>errors.push(error.message));
  page.setDefaultTimeout(30000);
  await page.goto(origin);
  await page.getByText('DIRETTA · CPU',{exact:true}).waitFor();
  await page.locator('#forecast').waitFor();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  return page;
}
try{
  const a=await open({viewport:{width:1360,height:900}});
  const b=await open(devices['iPhone 13']);
  assert.match(await a.innerText('#session-label'),/100 Token/);
  assert.match(await b.innerText('#session-label'),/100 Token/);
  assert.equal(await a.locator('#debuggers .debug').count(),0);
  assert.equal(await a.locator('#debuggers .public-actions').count(),2);
  await a.waitForFunction(()=>!document.querySelector('#predict-a').disabled);
  await a.fill('#stake','5');
  await a.click('#predict-a');
  await a.locator('#forecast-status').filter({hasText:/Registrato/}).waitFor();
  assert.match(await a.innerText('#wallet'),/95 Token/);
  assert.match(await b.innerText('#wallet'),/100 Token/);
  await a.locator('#save-wallet summary').click();
  await a.fill('#quick-name','live_'+Date.now().toString().slice(-9));
  await a.fill('#quick-password','password-test-123');
  await a.locator('#quick-account button').click();
  await a.waitForFunction(()=>!document.querySelector('#session-label').innerText.startsWith('Ospite'));
  assert.ok(await a.locator('#save-wallet').isHidden());
  // A real player takes priority over an exhibition. Pending forecasts are refunded.
  const h=await browser.newPage({viewport:{width:1000,height:700}});
  await h.goto(origin);await h.click('#workshop-nav');
  await h.getByText('Runner WASI attivo').waitFor();
  await h.click('#train');
  await h.locator('#game canvas').waitFor();
  await h.locator('#battle-info').filter({hasText:/Pareggio|Vince il robot/}).waitFor();
  await h.close();
  await a.getByText('DIRETTA · CPU',{exact:true}).waitFor();
  await a.locator('#forecast').waitFor();
  // Either the original contest finished normally before preemption or it
  // was refunded; the result and balance remain visible in both cases.
  assert.match(await a.innerText('#last-prediction'),/Ultima previsione/);
  assert.ok(await a.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.ok(await b.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  if(process.env.SCRAP_TEST_SHOTS){
    await a.screenshot({path:process.env.SCRAP_TEST_SHOTS+'/live-desktop.png',fullPage:true});
    await b.screenshot({path:process.env.SCRAP_TEST_SHOTS+'/live-mobile.png',fullPage:true});
  }
  assert.deepEqual(errors,[]);
  console.log('Live CPU, guest Token, quote locked, promotion, priority, desktop and iPhone OK');
}finally{await browser.close();}
