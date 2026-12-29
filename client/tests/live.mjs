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
  await page.getByText('DIRETTA · ESIBIZIONE',{exact:true}).waitFor();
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
  await a.locator('#stats .robot-0 h2').waitFor();
  assert.equal(await a.locator('#stats .robot-0 h2').innerText(),'▲ Robot A');
  assert.equal(await a.locator('#stats .robot-1 h2').innerText(),'◆ Robot B');
  assert.equal(await a.locator('#debuggers .public-actions').count(),2);
  // Use only free, virtual component purchases in the test wallet to
  // leave B with exactly 20 Tokens, then forecast its whole balance.
  for(const path of ['/unlock/rapida','/unlock/pesante','/cosmetics/strisce','/cosmetics/cornice']){
    const response=await b.evaluate(async path=>{
      const r=await fetch('/api'+path,{method:'POST'});
      return {ok:r.ok,status:r.status};
    },path);
    assert.ok(response.ok,'virtual component purchase '+path+': '+response.status);
  }
  await b.click('#profile-nav');
  await b.locator('#profile-info').filter({hasText:/20 Token/}).waitFor();
  await b.click('#live-nav');
  await b.getByText('DIRETTA · ESIBIZIONE',{exact:true}).waitFor();
  await b.locator('#forecast').waitFor();
  await b.locator('#wallet').filter({hasText:/20 Token/}).waitFor();
  await a.waitForFunction(()=>!document.querySelector('#predict-a').disabled);
  await a.fill('#stake','2');
  await a.click('#predict-a');
  await a.locator('#forecast-status').filter({hasText:/Registrato/}).waitFor();
  assert.match(await a.innerText('#wallet'),/98 Token/);
  assert.match(await b.innerText('#wallet'),/20 Token/);
  assert.equal(await b.locator('#locked-prediction').isVisible(),false);
  assert.equal(await b.locator('#arena-choice').isVisible(),false);
  assert.match(await a.innerText('#locked-summary'),/Hai puntato 2 Token su A ·/);
  const fixedA=await a.innerText('#locked-odds');
  assert.match(fixedA,/Quota fissata ×[0-9],[0-9]{2}/);
  assert.equal(await a.locator('#predict-a').getAttribute('aria-pressed'),'true');
  assert.equal(await a.locator('#predict-b').getAttribute('aria-pressed'),'false');
  assert.ok(await a.locator('#stats .robot-0 .prediction-badge').isVisible());
  assert.equal(await a.locator('#stats .robot-1 .prediction-badge').isVisible(),false);
  assert.match(await a.innerText('#arena-choice'),/IL TUO ROBOT · A/);
  assert.match(await a.locator('#predict-a .choice-live').innerText(),/Quota attuale ×[0-9],[0-9]{2}/);
  assert.equal(await a.locator('#predict-a').evaluate(node=>getComputedStyle(node).opacity),'1');
  assert.ok(await a.locator('#stats .robot-0').evaluate(card=>{
    const badge=card.querySelector('.prediction-badge').getBoundingClientRect();
    const meter=card.querySelector('label').getBoundingClientRect();
    return badge.bottom<=meter.top;
  }), 'badge must not overlap integrity meter');

  await b.waitForFunction(()=>!document.querySelector('#predict-b').disabled);
  await b.fill('#stake','20');
  await b.click('#predict-b');
  await b.locator('#forecast-status').filter({hasText:/Registrato/}).waitFor();
  assert.match(await b.innerText('#wallet'),/1 Token · protetto/);
  assert.equal(await b.locator('#stake').getAttribute('max'),'1');
  assert.match(await b.innerText('#locked-summary'),/Hai puntato 20 Token su B ·/);
  assert.match(await b.innerText('#locked-debit'),/Scalati 19 Token · 1 Token protetto/);
  assert.equal(await b.locator('#predict-b').getAttribute('aria-pressed'),'true');
  assert.equal(await b.locator('#predict-a').getAttribute('aria-pressed'),'false');
  assert.ok(await b.locator('#stats .robot-1 .prediction-badge').isVisible());
  assert.equal(await b.locator('#stats .robot-0 .prediction-badge').isVisible(),false);
  assert.match(await b.innerText('#arena-choice'),/IL TUO ROBOT · B/);
  assert.ok(await b.locator('#stats .robot-1').evaluate(card=>{
    const badge=card.querySelector('.prediction-badge').getBoundingClientRect();
    const meter=card.querySelector('label').getBoundingClientRect();
    return badge.bottom<=meter.top;
  }), 'mobile badge must not overlap integrity meter');
  assert.equal(await a.innerText('#locked-odds'),fixedA);
  if(process.env.SCRAP_TEST_SHOTS){
    await a.screenshot({path:process.env.SCRAP_TEST_SHOTS+'/prediction-A-desktop.png',fullPage:true});
    await b.screenshot({path:process.env.SCRAP_TEST_SHOTS+'/prediction-B-mobile.png',fullPage:true});
  }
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
  await a.getByText('DIRETTA · ESIBIZIONE',{exact:true}).waitFor();
  await a.locator('#forecast').waitFor();
  await a.waitForFunction(()=>document.querySelector('#locked-prediction').hidden && document.querySelector('#arena-choice').hidden);
  assert.equal(await a.locator('#stats .predicted-robot').count(),0);
  await b.getByText('DIRETTA · ESIBIZIONE',{exact:true}).waitFor();
  await b.waitForFunction(()=>document.querySelector('#locked-prediction').hidden && document.querySelector('#arena-choice').hidden);
  assert.equal(await b.locator('#stats .predicted-robot').count(),0);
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
  console.log('Live CPU, private A/B badges, fixed/live quotas, protected reserve, promotion, priority, desktop and iPhone OK');
}finally{await browser.close();}
