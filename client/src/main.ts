import Phaser from 'phaser';
import { basicSetup, EditorView } from 'codemirror';
import { python } from '@codemirror/lang-python';
import { oneDark } from '@codemirror/theme-one-dark';
import { ArenaScene, paintSensor, type Arena, type Frame, type Quote } from './arena';
import { drawTurn, setupPanels, type Sources, type Switches } from './debugger';
import { theme } from './factory';
import './style.css';

type Profile = { name: string | null; points: number; tokens: number; weapons: string[]; cosmetics: string[]; example?: string; runner?: boolean };
type Version = { id: string; name: string; code: string };
type Replay = { sources?: Sources; seed: number; arena: Arena; frames: Frame[]; hz: number; human_names?: (string|null)[] };
type Lobby = { queued: boolean; current: string | null; matches: { id: string; phase: string }[] };
type Page = 'workshop' | 'lobby' | 'profile' | 'battle';
type Bet = {pick:'A'|'B';stake:number;paid?:number;odds:number;status:'pending'|'won'|'lost'|'refunded';payout:number};
type WalletReply={tokens:number;prediction:Bet|null};
type Packet={match:string|null;mode?:string;labels?:string[];human_names?:(string|null)[];participant?:boolean;arena?:Arena;frame?:Frame;seed?:number;sources?:Sources;tracing?:Switches;idle?:string};

const el = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const input = (id: string) => el<HTMLInputElement>(id);
const select = (id: string) => el<HTMLSelectElement>(id);
const scene = new ArenaScene();
scene.onChoicePosition=(x,y)=>{
  const marker=el('arena-choice');
  marker.style.setProperty('--choice-x',(100*x/960).toFixed(2)+'%');
  marker.style.setProperty('--choice-y',(100*Math.max(28,y-58)/440).toFixed(2)+'%');
};
const editor = new EditorView({
  doc: sessionStorage.getItem('scrap-draft') ?? '',
  parent: el('editor'),
  extensions: [basicSetup, python(), oneDark, EditorView.updateListener.of(update => {
    if (update.docChanged) sessionStorage.setItem('scrap-draft', update.state.doc.toString());
  })]
});
let profile: Profile;
let runnerReady = false;
let initialProgram = '';
let versions: Version[] = [];
let page: Page = 'battle';
let game: Phaser.Game | undefined;
let socket: WebSocket | undefined;
let viewedMatch: string | undefined;
let followedMatch: string | undefined;
let queued = false;
let replay: Replay | undefined;
let playing = false;
let playback = 0;
let shownIndex = -1;
let lastFrame = 0;
let lastEventTick = -1;
let lastActions: string[] = [];
let showPov = true;
let liveMode=false;
let participant=false;
let labels=['Robot A','Robot B'];
let currentQuote: Quote|null=null;
let bet: Bet|null=null;
let betLoading=false;
let finishingMatch:string|undefined;
let interacted=false;
let predictionReady=false;


async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch('/api' + path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Richiesta non riuscita');
  return result as T;
}

function notice(message: string) {
  el('notice').hidden = !message;
  el('notice').textContent = message;
}

function on(id: string, action: () => void | Promise<void>) {
  el(id).addEventListener('click', async () => {
    const button = el<HTMLButtonElement>(id);
    button.disabled = true;
    notice('');
    try {
      await action();
    } catch (error) {
      notice(error instanceof Error ? error.message : String(error));
    } finally {
      button.disabled = !runnerReady && ['test', 'train', 'queue'].includes(id);
      if(id.startsWith('predict-'))renderForecast();
    }
  });
}

function show(next: Page) {
  if (page === 'battle' && next !== 'battle') {
    socket?.close();
    socket = undefined;
    playing = false;
    liveMode=false;
    viewedMatch=undefined;
    bet=null;
    clearPredictionVisuals();
  }
  page = next;
  if(next==='workshop')editor.requestMeasure();
  el('live-nav').classList.toggle('selected', next==='battle' && liveMode);
  for (const section of ['workshop', 'lobby', 'profile', 'battle']) {
    el(section).hidden = section !== next;
    document.getElementById(section + '-nav')?.classList.toggle('selected', section === next);
  }
  if (game) {
    if (next === 'battle') {
      game.loop.wake();
      game.scale.refresh();
    } else game.loop.sleep();
  }
}

function button(label: string, action: () => void | Promise<void>) {
  const element = document.createElement('button');
  element.textContent = label;
  element.onclick = () => Promise.resolve().then(action).catch(error => notice(String(error.message ?? error)));
  return element;
}

function walletLabel(tokens:number) {
  if(profile) profile.tokens=tokens;
  el('session-label').textContent=(profile?.name??'Ospite')+' · '+tokens+' Token';
  el('wallet').textContent=tokens+' Token'+(tokens===1?' · protetto':'');
  const stake=input('stake');
  const max=Math.min(25,Math.max(1,tokens));
  stake.max=String(max);
  if(Number(stake.value)>max)stake.value=String(max);
}

function updateProfile() {
  walletLabel(profile.tokens);
  el('profile-info').textContent=profile.name ? profile.name+' · '+profile.tokens+' Token' :
    'Ospite · '+profile.tokens+' Token. Registrati per conservare saldo, componenti e script.';
  el('save-wallet').hidden=!!profile.name;
  el('account').hidden=!!profile.name;
  el('logout').hidden=!profile.name;
  const fieldset=el('weapons');
  const current=new Set(loadout().weapons);
  fieldset.querySelectorAll('label').forEach(label=>label.remove());
  for(const weapon of profile.weapons){
    const label=document.createElement('label'),check=document.createElement('input');
    check.type='checkbox';check.value=weapon;
    check.checked=current.size?current.has(weapon):weapon==='standard';
    check.onchange=()=>{if(loadout().weapons.length>2)check.checked=false};
    label.append(check,weapon);fieldset.append(label);
  }
  if(!loadout().weapons.length) fieldset.querySelector<HTMLInputElement>('input')!.checked=true;
  const skin=select('skin').value;
  select('skin').replaceChildren(...profile.cosmetics.map(item=>new Option(item==='standard'?'Standard':item,item)));
  if(profile.cosmetics.includes(skin))select('skin').value=skin;
  const unlocks=el('unlocks');unlocks.replaceChildren();
  for(const [item,price,path,owned] of [
    ['rapida',20,'unlock',profile.weapons],['pesante',35,'unlock',profile.weapons],
    ['strisce',10,'cosmetics',profile.cosmetics],['cornice',15,'cosmetics',profile.cosmetics]
  ] as const){
    if(owned.includes(item))continue;
    const control=button('Sblocca '+item+' · '+price+' Token',async()=>{
      profile=await api('/'+path+'/'+item,'POST');updateProfile();
    });
    control.disabled=profile.tokens<=price;unlocks.append(control);
  }
}

function loadout() {
  return {
    code: editor.state.doc.toString(),
    debug: input("trace").checked,
    skin: select('skin').value || 'standard',
    weapons: Array.from(document.querySelectorAll<HTMLInputElement>('#weapons input:checked'), item => item.value)
  };
}

function replaceCode(code: string) {
  editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: code } });
}

async function refreshVersions() {
  versions = profile.name ? await api('/versions') : [];
  select('versions').replaceChildren(new Option('Versioni salvate', ''));
  select('opponent').querySelectorAll('[data-version]').forEach(option => option.remove());
  for (const version of versions) {
    select('versions').add(new Option(version.name, version.id));
    const option = new Option('Versione · ' + version.name, version.id);
    option.dataset.version = 'true';
    select('opponent').add(option);
  }
}

select('versions').onchange = () => {
  const version = versions.find(item => item.id === select('versions').value);
  if (version) replaceCode(version.code);
};

function updateRobotLabels(names: (string|null)[] | undefined) {
  scene.humanNames = [0,1].map(index => typeof names?.[index] === 'string' && names[index] ? names[index] : null);
  labels = scene.humanNames.map((name,index) => 'Robot '+ 'AB'[index] + (name ? ' · '+name : ''));
  const shapes = ['▲','◆'];
  el('pov-overlay').querySelectorAll('h2').forEach((heading,index) => {
    const title = 'Vista '+ 'AB'[index] + ' '+ shapes[index] + (scene.humanNames[index] ? ' · '+scene.humanNames[index] : '');
    if(heading.textContent!==title) heading.textContent=title;
  });
  el('stats').classList.toggle('long-names',scene.humanNames.some(name=>!!name && name.length>12));
  el('stats').querySelectorAll('h2').forEach((heading,index) => {
    const text = shapes[index] + ' '+ labels[index];
    if(heading.textContent!==text) heading.textContent=text;
  });
}

function startView(mode: string, keepSocket=false) {
  if(!keepSocket){socket?.close();socket=undefined;liveMode=false;}
  participant=false;
  updateRobotLabels(undefined);
  currentQuote=null;bet=null;predictionReady=false;finishingMatch=undefined;
  clearPredictionVisuals();
  el('forecast').hidden=true;
  replay = undefined;
  playing = false;
  lastEventTick = -1;
  lastActions = [];
  setupPanels({}, {});
  scene.resetPresentation();
  scene.arena = undefined;
  paintSensor(el('sensor-a'), undefined, 0);
  paintSensor(el('sensor-b'), undefined, 1);
  el('battle-mode').textContent = mode;
  el('events').textContent = '';
  el('stats').replaceChildren();
  el('replay-controls').hidden = true;
  el('open-replay').hidden = true;
  el('battle-info').textContent = 'Connessione…';
  el('battle-clock').hidden = true;
  updatePov();
  show('battle');
  if (!game) game = new Phaser.Game({
    type: Phaser.CANVAS, parent: 'game', width: 960, height: 440,
    pixelArt: true, scene, audio: { noAudio: true },
    scale: { mode: Phaser.Scale.FIT, autoCenter: Phaser.Scale.CENTER_BOTH }
  });
}

function statCard(index: number) {
  const card = document.createElement('article');
  card.className = 'panel stat robot-' + index;
  const h = document.createElement('h2');
  h.textContent = ['▲','◆'][index]+' '+labels[index];
  const badge=document.createElement('span');
  badge.className='prediction-badge';
  badge.textContent='✓ IL TUO ROBOT';
  badge.hidden=true;
  card.append(h,badge);
  for (const [label, field] of [['Integrità', 'hp'], ['Energia', 'energy']]) {
    const row = document.createElement('label');
    const text = document.createElement('span');
    text.textContent = label;
    const value = document.createElement('output');
    const bar = document.createElement('progress');
    bar.max = 100;
    bar.dataset.field = field;
    row.append(text, value, bar);
    card.append(row);
  }
  card.append(document.createElement('p'));
  return card;
}

function updatePov() {
  el('pov-overlay').hidden = !showPov;
  el('toggle-pov').setAttribute('aria-pressed', String(showPov));
  el('toggle-pov').textContent = showPov ? 'Nascondi viste' : 'Mostra viste';
  if (showPov && scene.frame) {
    paintSensor(el('sensor-a'), scene.frame.sensors?.[0], 0);
    paintSensor(el('sensor-b'), scene.frame.sensors?.[1], 1);
  }
}

function timeLabel(seconds: number) {
  const whole = Math.max(0, Math.ceil(seconds));
  return Math.floor(whole / 60).toString().padStart(2, '0') + ':' + (whole % 60).toString().padStart(2, '0');
}

function draw(frame: Frame, arena?: Arena, seed?: number) {
  if (arena && !scene.arena) scene.arena = arena;
  const reason = frame.finish_reason ? {
    tempo_scaduto: 'tempo scaduto', doppio_ko: 'doppio KO', ko: 'KO', errore_script: 'errori di esecuzione'
  }[frame.finish_reason] : '';
  const status = frame.winner ? (frame.winner === 'pareggio' ? 'Pareggio' : 'Vince il robot ' + frame.winner)
      + (reason ? ' · ' + reason : '') :
    frame.countdown ? 'Avvio tra ' + frame.countdown + ' s' :
      frame.phase && frame.phase !== 'in corso' ? frame.phase : 'In corso';
  const title = scene.arena ? theme(scene.arena).name + ' · ' : '';
  const info = title + status + (seed === undefined ? '' : ' · Seed ' + seed);
  if (el('battle-info').textContent !== info) el('battle-info').textContent = info;
  const clock = el('battle-clock');
  clock.hidden = !Number.isFinite(frame.time);
  if (!clock.hidden) {
    const time = timeLabel(frame.time);
    if (clock.textContent !== time) clock.textContent = time;
  }
  if (!frame.bots) return;
  scene.receiveFrame(frame);
  const stats = el('stats');
  if (!stats.children.length) stats.append(statCard(0), statCard(1));
  frame.bots.forEach((bot, index) => {
    const card = stats.children[index];
    card.querySelectorAll('progress').forEach(bar => {
      const field = bar.dataset.field as 'hp' | 'energy';
      bar.value = bot[field];
      const output = bar.previousElementSibling;
      if (output) output.textContent = String(bot[field]);
    });
    const details = card.querySelector('p');
    if (details) details.textContent = 'Scudo ' + (bot.shield ? 'attivo' : 'spento') + ' · ' +
      bot.weapons[bot.slot] + ' · Ricarica ' + (bot.cooldown / 30).toFixed(2) + ' s' +
      (bot.melee_cooldown === undefined ? '' : ' · Braccio ' + (bot.melee_cooldown ? (bot.melee_cooldown / 30).toFixed(2) + ' s' : 'pronto')) + ' · ' + bot.action;
  });
  if (showPov) {
    paintSensor(el('sensor-a'), frame.sensors?.[0], 0);
    paintSensor(el('sensor-b'), frame.sensors?.[1], 1);
  }
  if (frame.tick !== lastEventTick) {
    const log = el('events');
    const actions = frame.bots.flatMap((bot, index) => bot.action === lastActions[index] ? [] :
      [labels[index] + ' · ' + bot.action]);
    const messages = frame.events.map(event => labels[event.bot] + ' · ' + event.message);
    const combat = (frame.combat ?? []).map(hit => labels[hit.bot] + (hit.kind==='colpo' ? ' · Colpo ravvicinato' : ' · Urto') + ' → ' + labels[hit.target] + ' · −' + hit.damage + ' HP');
    const entries = actions.concat(combat,messages).map(text => '[' + (frame.tick / 30).toFixed(1) + ' s] ' + text);
    if (entries.length) log.textContent = (log.textContent + entries.join('\n') + '\n').slice(-5000);
    lastActions = frame.bots.map(bot => bot.action);
    lastEventTick = frame.tick;
  }
}

function oddsText(odds:number){
  return '×'+(odds/100).toLocaleString('it-IT',{minimumFractionDigits:2,maximumFractionDigits:2});
}
function setText(node:HTMLElement,text:string){
  if(node.textContent!==text)node.textContent=text;
}
function clearPredictionVisuals(){
  scene.predictedRobot=undefined;
  el('arena-choice').hidden=true;
  el('game').setAttribute('aria-label','Arena');
  el('locked-prediction').hidden=true;
  for(const control of el('forecast').querySelectorAll<HTMLButtonElement>('.forecast-controls button')){
    control.classList.remove('predicted-choice');
    control.setAttribute('aria-pressed','false');
    control.querySelector<HTMLElement>('.choice-mark')!.hidden=true;
  }
  for(const card of el('stats').querySelectorAll<HTMLElement>('.stat')){
    card.classList.remove('predicted-robot');
    card.querySelector<HTMLElement>('.prediction-badge')!.hidden=true;
  }
}

function renderForecast(){
  const show=!!viewedMatch && !participant && (liveMode || el('battle-mode').textContent==='SPETTATORE');
  el('forecast').hidden=!show;
  if(!show){clearPredictionVisuals();return;}
  const q=currentQuote;
  const open=!!q?.open && !bet && !betLoading && predictionReady;
  for(const side of ['A','B'] as const){
    const index=side==='A'?0:1;
    const control=el<HTMLButtonElement>('predict-'+side.toLowerCase());
    const selected=bet?.pick===side;
    control.disabled=!open;
    control.classList.toggle('predicted-choice',selected);
    control.setAttribute('aria-pressed',String(selected));
    control.querySelector<HTMLElement>('.choice-mark')!.hidden=!selected;
    setText(control.querySelector<HTMLElement>('.choice-name')!,(side==='A'?'▲':'◆')+' '+labels[index]);
    const odds=q?.odds[side];
    setText(control.querySelector<HTMLElement>('.choice-live')!,odds?'Quota attuale '+oddsText(odds):'Quota attuale —');
    const card=el('stats').children[index] as HTMLElement|undefined;
    if(card){
      card.classList.toggle('predicted-robot',selected);
      card.querySelector<HTMLElement>('.prediction-badge')!.hidden=!selected;
    }
  }
  scene.predictedRobot=bet?(bet.pick==='A'?0:1):undefined;
  const marker=el('arena-choice');
  marker.hidden=!bet||!scene.frame?.bots;
  el('locked-prediction').hidden=!bet;
  if(bet){
    const index=bet.pick==='A'?0:1;
    setText(el('arena-choice-side'),'· '+bet.pick);
    el('game').setAttribute('aria-label','Arena · Il tuo robot '+bet.pick+' · '+labels[index]);
    setText(el('locked-summary'),'Hai puntato '+bet.stake+' Token su '+bet.pick+' · '+labels[index]);
    setText(el('locked-odds'),'Quota fissata '+oddsText(bet.odds));
    const paid=bet.paid??bet.stake;
    el('locked-debit').hidden=paid===bet.stake;
    if(paid<bet.stake)setText(el('locked-debit'),paid===0?'Nessun Token scalato: riserva protetta.':'Scalati '+paid+' Token · 1 Token protetto.');
  }else{
    el('game').setAttribute('aria-label','Arena');
  }
  const status=bet? (bet.status==='pending'?'Registrato: il tuo robot è evidenziato.':
      ({won:'Vinto: +',lost:'Perso: ',refunded:'Rimborsato: +'}[bet.status])+ (bet.status==='lost'?(bet.paid??bet.stake):bet.payout)+' Token')
    :predictionReady?(open?'Scegli un robot e conferma i Token gratuiti.':'Pronostici chiusi o in attesa di avvio.')
    :'Caricamento saldo…';
  setText(el('forecast-status'),status);
}

async function refreshBet(key:string,finished=false){
  try{
    const reply=await api<WalletReply>('/predictions/'+key);
    walletLabel(reply.tokens);
    if(finished && reply.prediction && reply.prediction.status!=='pending'){
      const b=reply.prediction;
      el('last-prediction').textContent='Ultima previsione: '+({won:'vinta',lost:'persa',refunded:'rimborsata',pending:'in attesa'}[b.status])+' · '+(b.status==='lost'?(b.paid??b.stake):b.payout)+' Token';
    }
    if(viewedMatch===key){bet=reply.prediction;predictionReady=true;renderForecast();}
  }catch(error){if(viewedMatch===key)notice(String(error));}
}

async function placeBet(side:'A'|'B'){
  const key=viewedMatch,q=currentQuote,stake=Number(input('stake').value);
  if(!key||!q?.open||bet||participant||betLoading||!predictionReady)return;
  const max=Math.min(25,profile.tokens);
  if(!Number.isInteger(stake)||stake<1||stake>max){notice('Scegli da 1 a '+max+' Token.');return;}
  betLoading=true;renderForecast();
  try{
    const reply=await api<WalletReply>('/predictions/'+key,'POST',{pick:side,stake,odds:q.odds[side],tick:q.tick});
    walletLabel(reply.tokens);if(viewedMatch===key)bet=reply.prediction;
  }catch(error){notice(error instanceof Error?error.message:String(error));}
  finally{betLoading=false;renderForecast();}
}

function applyPacket(packet:Packet){
  if(!packet.frame)return;
  participant=!!packet.participant;
  updateRobotLabels(packet.human_names);
  currentQuote=packet.frame.quote??null;
  draw(packet.frame,packet.arena,packet.seed);
  renderForecast();
  if(viewedMatch && ['conclusa','annullata','errore'].includes(packet.frame.phase??'') && finishingMatch!==viewedMatch){
    finishingMatch=viewedMatch;void refreshBet(viewedMatch,true);
  }
}

function watchLive(){
  interacted=true;
  startView('DIRETTA');
  liveMode=true;viewedMatch=undefined;show('battle');
  if(document.hidden){el('battle-info').textContent='Diretta in pausa: torna sulla pagina per riprendere.';return;}
  const protocol=location.protocol==='https:'?'wss:':'ws:';
  const channel=new WebSocket(protocol+'//'+location.host+'/ws/live');
  socket=channel;
  channel.onmessage=event=>{
    if(socket!==channel)return;
    const packet:Packet=JSON.parse(event.data);
    if(packet.match===null){
      if(viewedMatch){
        const previous=viewedMatch;void refreshBet(previous,true);
        startView('DIRETTA',true);liveMode=true;viewedMatch=undefined;
      }
      el('battle-info').textContent=packet.idle??'In attesa di una partita…';
      return;
    }
    if(viewedMatch!==packet.match){
      if(viewedMatch)void refreshBet(viewedMatch,true);
      startView(packet.mode==='esibizione'?'DIRETTA · ESIBIZIONE':'DIRETTA · ONLINE',true);
      liveMode=true;viewedMatch=packet.match;
      if(packet.match)void refreshBet(packet.match);
    }
    if(packet.frame){drawTurn(packet.frame);applyPacket(packet);}
  };
  channel.onclose=()=>{
    if(socket===channel && page==='battle' && liveMode){
      el('battle-info').textContent='Connessione interrotta. Riconnessione…';
      window.setTimeout(()=>{if(socket===channel && page==='battle' && liveMode)watchLive();},2500);
    }
  };
}

document.addEventListener('visibilitychange',()=>{
  if(page!=='battle'||!liveMode)return;
  if(document.hidden){
    const channel=socket;socket=undefined;channel?.close();
    el('battle-info').textContent='Diretta in pausa: torna sulla pagina per riprendere.';
  }else if(!socket){watchLive();}
});

function watch(key: string, mode: string) {
  startView(mode);
  viewedMatch = key;
  if(mode==='SPETTATORE')void refreshBet(key);
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const channel = new WebSocket(protocol + '//' + location.host + '/ws/' + key);
  socket = channel;
  channel.onmessage = event => {
    if (socket !== channel) return;
    const packet: Packet=JSON.parse(event.data);
    if(!packet.frame)return;
    if(packet.sources) setupPanels(packet.sources,packet.tracing??{},async (slot, enabled) => {
      await api('/debug/' + key + '/' + slot + '?enabled=' + enabled, 'POST');
    });
    drawTurn(packet.frame, packet.tracing, packet.frame.phase === 'conclusa');
    applyPacket(packet);
    if (packet.frame.phase === 'conclusa' && mode !== 'SPETTATORE') el('open-replay').hidden = false;
  };
  channel.onclose = () => {
    if (socket === channel && !scene.frame?.winner && page === 'battle') {
      notice('Connessione arena chiusa. Puoi riaprire la partita dalla lobby.');
    }
  };
}

async function openReplay(key: string) {
  const data = await api<Replay>('/replay/' + key);
  startView('REPLAY');
  replay = data;
  updateRobotLabels(data.human_names);
  setupPanels(data.sources ?? {}, {});
  el('step').hidden = !data.frames.some(frame => frame.turn !== undefined);
  el('replay-controls').hidden = false;
  input('seek').max = String(data.frames.length - 1);
  input('seek').value = '0';
  playback = 0;
  shownIndex = -1;
  lastFrame = 0;
  select('speed').value = '1';
  playing = true;
  el('play').textContent = 'Pausa';
}

function animate(time: number) {
  if (replay && page === 'battle') {
    const frames = replay.frames;
    if (playing && lastFrame) playback += ((time - lastFrame) / 1000) * replay.hz * Number(select('speed').value);
    let next = Math.max(shownIndex, 0);
    while (next + 1 < frames.length && frames[next + 1].tick <= playback) next++;
    if (next !== shownIndex) {
      for (let i = Math.max(0, shownIndex + 1); i <= next; i++) {
        drawTurn(frames[i]);
        if (i === next || frames[i].events.length || frames[i].combat?.length) draw(frames[i], replay.arena, replay.seed);
      }
      shownIndex = next;
      input('seek').value = String(next);
    }
    if (next === frames.length - 1) {
      playing = false;
      el('play').textContent = 'Riproduci';
    }
    lastFrame = time;
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);

function seekTo(index: number) {
  if (!replay) return;
  input('seek').value = String(index);
  playback = replay.frames[index].tick;
  shownIndex = index;
  lastEventTick = -1;
  lastActions = [];
  el('events').textContent = '';
  let decision = index;
  while (decision > 0 && replay.frames[decision].turn === undefined) decision--;
  drawTurn({ ...replay.frames[index], turn: replay.frames[decision].turn, debug: replay.frames[decision].debug }, undefined, false, true);
  draw(replay.frames[index], replay.arena, replay.seed);
}
input('seek').oninput = () => seekTo(Number(input('seek').value));

on('step', () => {
  if (!replay) return;
  playing = false;
  el('play').textContent = 'Riproduci';
  const next = replay.frames.findIndex((frame, i) => i > shownIndex && frame.turn !== undefined);
  seekTo(next < 0 ? replay.frames.length - 1 : next);
});

async function poll() {
  const state = await api<Lobby>('/lobby');
  el('leave').hidden = !state.queued;
  el('queue-state').textContent = state.queued ? 'In coda · in attesa di un avversario' : '';
  const matches = el('matches');
  if (page === 'lobby') {
    matches.replaceChildren(...state.matches.map(match =>
      button(match.phase + ' · ' + match.id.slice(0, 6), () => watch(match.id, 'SPETTATORE'))));
    if (state.current) matches.prepend(button('Riapri la tua partita', () => watch(state.current!, 'PARTITA')));
    if (!matches.children.length) matches.textContent = 'Nessuna partita online in corso.';
  }
  if (queued && !state.queued && state.current && followedMatch !== state.current) {
    followedMatch = state.current;
    watch(state.current, 'MULTIPLAYER');
  }
  queued = state.queued;
}

async function showProfile() {
  profile = await api('/session');
  updateProfile();
  show('profile');
  const history = el('history');
  history.replaceChildren();
  if (!profile.name) {
    history.textContent = 'Lo storico è disponibile con un profilo.';
    return;
  }
  const matches = await api<{ match: string; seed: string; winner: string }[]>('/history');
  for (const match of matches) history.append(button(
    'Seed ' + match.seed + ' · ' + match.winner, () => openReplay(match.match)));
  if (!matches.length) history.textContent = 'Nessuna partita conclusa.';
}

on('live-nav', () => watchLive());
on('workshop-nav', () => {interacted=true;show('workshop');});
on('back', () => {interacted=true;show('workshop');});
on('predict-a',()=>placeBet('A'));
on('predict-b',()=>placeBet('B'));
on('toggle-pov', () => { showPov = !showPov; updatePov(); });
on('lobby-nav', async () => { interacted=true;show('lobby'); await poll(); });
on('profile-nav', async()=>{interacted=true;await showProfile();});
on('reset-example', () => {
  if (!window.confirm('Sostituire il programma nell’editor con l’esempio iniziale?')) return;
  replaceCode(initialProgram);
  select('versions').value = '';
  el('diagnostics').textContent = '';
  editor.focus();
});
on('save', async () => {
  if (!profile.name) {
    notice('Bozza salvata in questo browser. Accedi per salvare più versioni.');
    return;
  }
  const name = window.prompt('Nome della versione', 'Versione ' + (versions.length + 1));
  if (!name?.trim()) return;
  await api('/versions', 'POST', { name: name.trim(), code: loadout().code });
  await refreshVersions();
  notice('Versione salvata.');
});
on('test', async () => {
  const result = await api<{ error?: string; log?: string; actions?: object }>('/test', 'POST', loadout());
  el('diagnostics').textContent = [result.error ?? JSON.stringify(result.actions), result.log].filter(Boolean).join('\n');
});
on('train', async () => {
  const { match } = await api<{ match: string }>('/training', 'POST', {
    ...loadout(), opponent: select('opponent').value,
    seed: input('seed').value === '' ? null : Number(input('seed').value)
  });
  followedMatch = match;
  watch(match, 'ALLENAMENTO');
});
on('queue', async () => {
  const { match } = await api<{ match: string | null }>('/queue', 'POST', loadout());
  if (match) {
    followedMatch = match;
    watch(match, 'MULTIPLAYER');
  } else {
    queued = true;
    show('lobby');
    await poll();
  }
});
on('leave', async () => { await api('/queue', 'DELETE'); queued = false; await poll(); });
on('open-replay', async () => { if (viewedMatch) await openReplay(viewedMatch); });
on('play', () => {
  if (!replay) return;
  if (!playing && shownIndex === replay.frames.length - 1) {
    seekTo(0);
    el('events').textContent = '';
  }
  playing = !playing;
  el('play').textContent = playing ? 'Pausa' : 'Riproduci';
});
on('use-seed', () => {
  if (replay) input('seed').value = String(replay.seed);
  show('workshop');
});
on('logout', async () => {
  profile = await api('/logout', 'POST');
  replaceCode('');
  sessionStorage.removeItem('scrap-draft');
  location.reload();
});
el<HTMLFormElement>('account').onsubmit = async event => {
  event.preventDefault();
  const action = (event.submitter as HTMLButtonElement).value;
  try {
    profile = await api('/' + action, 'POST', { name: input('username').value, password: input('password').value });
    input('password').value = '';
    await refreshVersions();
    await showProfile();
  } catch (error) {
    notice(String((error as Error).message));
  }
};

el<HTMLFormElement>('quick-account').onsubmit=async event=>{
  event.preventDefault();
  try{
    profile=await api('/register','POST',{name:input('quick-name').value,password:input('quick-password').value});
    input('quick-password').value='';
    updateProfile();await refreshVersions();
    if(viewedMatch)await refreshBet(viewedMatch);
    notice('Profilo creato: Token e componenti conservati.');
  }catch(error){notice(String((error as Error).message));}
};

async function initialize() {
  profile = await api('/session');
  runnerReady = !!profile.runner;
  el('runner-status').textContent = runnerReady ? '● Runner WASI attivo' : 'Runner WASI indisponibile';
  for (const id of ['test', 'train', 'queue']) el<HTMLButtonElement>(id).disabled = !runnerReady;
  initialProgram = profile.example ?? '';
  el<HTMLButtonElement>('reset-example').disabled = !initialProgram;
  if (sessionStorage.getItem('scrap-draft') === null && !editor.state.doc.length && initialProgram) {
    replaceCode(initialProgram);
  }
  updateProfile();
  await refreshVersions();
  if(!interacted)watchLive();
  window.setInterval(() => {
    if (queued || page === 'lobby') poll().catch(error => notice(String(error.message)));
  }, 1000);
}
initialize().catch(error => notice(String(error.message)));
