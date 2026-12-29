export type Sources = Record<number, string>;
export type Switches = Record<number, boolean>;
export interface Decision {
  trace?: {
    lines: [number, string][];
    locals: Record<string, Record<string, string | number | boolean | null>>;
    limited: boolean;
  };
  actions?: Record<string, unknown>;
  error?: string;
}
export interface Turn {
  turn?: number;
  debug?: Record<number, Decision>;
}
const labels: Record<string, string> = {
  move: 'Movimento', jump: 'Salto', fire: 'Fuoco', slot: 'Slot', aim: 'Mira', shield: 'Scudo', melee: 'Colpo ravvicinato'
};

function summary(element: HTMLElement, label: string) {
  const title = document.createElement('h3');
  title.textContent = label;
  const value = document.createElement('pre');
  element.append(title, value);
  return value;
}

class DebugPanel {
  private checkbox = document.createElement('input');
  private details = document.createElement('details');
  private code = document.createElement('ol');
  private lines: string[];
  private previous?: HTMLElement;
  private instructions: HTMLElement;
  private locals: HTMLElement;
  private actions: HTMLElement;
  private error = document.createElement('p');
  private stamp = document.createElement('span');

  constructor(parent: HTMLElement, source: string, index: number, toggle?: (enabled: boolean) => Promise<void>) {
    this.lines = source.split(/\r\n?|\n/);
    const title = document.createElement('summary');
    title.textContent = 'Debugger · ' + 'AB'[index];
    title.append(this.stamp);
    this.details.append(title);
    if (toggle) {
      this.checkbox.type = 'checkbox';
      const label = document.createElement('label');
      label.append(this.checkbox, ' Registra i prossimi turni');
      this.checkbox.onchange = async () => {
        this.checkbox.disabled = true;
        try {
          await toggle(this.checkbox.checked);
        } catch (error) {
          this.checkbox.checked = !this.checkbox.checked;
          this.error.textContent = String(error);
        } finally {
          this.checkbox.disabled = false;
        }
      };
      this.details.append(label);
    }
    const grid = document.createElement('div');
    grid.className = 'trace-grid';
    for (const line of this.lines) {
      const row = document.createElement('li');
      row.textContent = line || ' ';
      this.code.append(row);
    }
    const info = document.createElement('div');
    this.instructions = summary(info, 'Ultime righe');
    this.locals = summary(info, 'Variabili locali');
    this.actions = summary(info, 'Intenzioni');
    this.error.className = 'trace-error';
    info.append(this.error);
    grid.append(this.code, info);
    this.details.append(grid);
    parent.append(this.details);
  }

  update(enabled: boolean, ended: boolean) {
    if (!this.checkbox.disabled) this.checkbox.checked = enabled;
    if (ended) this.checkbox.parentElement?.remove();
  }

  draw(turn: number | undefined, decision: Decision | undefined) {
    this.previous?.classList.remove('executed');
    const trace = decision?.trace;
    const number = trace?.lines.at(-1)?.[0];
    const current = number ? this.code.children[number - 1] as HTMLElement : undefined;
    if (current) {
      current.classList.add('executed');
      if (this.details.open) {
        const offset = current.offsetTop - this.code.scrollTop;
        if (offset < 0 || offset > this.code.clientHeight - current.offsetHeight)
          this.code.scrollTop = current.offsetTop - this.code.clientHeight / 2;
      }
    }
    this.previous = current;
    this.stamp.textContent = turn === undefined ? '' : ' · tick ' + turn;
    this.instructions.textContent = trace ? trace.lines.map(([line, name]) =>
      line + ' ' + name + ' · ' + this.lines[line - 1].trim().slice(0, 100)).join('\n') :
      decision ? 'Traccia non disponibile' : 'Tracciamento disattivato';
    this.locals.textContent = Object.entries(trace?.locals ?? {}).flatMap(([scope, values]) =>
      Object.entries(values).map(([name, value]) => scope + '.' + name + ' = ' + JSON.stringify(value))
    ).join('\n') || '—';
    this.actions.textContent = Object.entries(decision?.actions ?? {}).map(([name, value]) =>
      (labels[name] ?? name) + ' ' + JSON.stringify(value)).join(' · ') || '—';
    this.error.textContent = decision?.error ?? (trace?.limited ? 'Limite di tracciamento raggiunto' : '');
  }

  expand() { this.details.open = true; }
}

interface PublicRobot {
  action: string;
  cooldown: number;
  shield: number;
  moves?: string[];
}

class PublicPanel {
  private history = document.createElement('ol');
  private last = '';

  constructor(parent: HTMLElement, index: number) {
    const details = document.createElement('details');
    const title = document.createElement('summary');
    title.textContent = 'Debugger pubblico · ' + 'AB'[index];
    details.open = true;
    const explanation=document.createElement('p');
    explanation.textContent='Azioni osservabili, non codice né intenzioni.';
    explanation.className='public-explanation';
    details.append(title, explanation, this.history);
    parent.append(details);
  }

  draw(bot: PublicRobot, tick: number, reset: boolean, charging=false) {
    if (reset) {
      this.history.replaceChildren();
      this.last = '';
    }
    const actions = bot.moves?.length ? bot.moves : [bot.action];
    const current = [...actions];
    if (bot.shield && !current.includes('scudo')) current.push('scudo attivo');
    if (bot.cooldown && !current.includes('fuoco')) current.push('ricarica arma');
    if(charging) current.push('ricarica energia');
    const text = current.join(' · ');
    if (text === this.last) return;
    this.last = text;
    const row = document.createElement('li');
    row.textContent = (tick / 30).toFixed(1) + ' s   ' + text;
    this.history.prepend(row);
    if (this.history.children.length > 8) this.history.lastElementChild?.remove();
  }
}

let panels: DebugPanel[] = [];
let publicPanels: PublicPanel[] = [];

export function setupPanels(sources: Sources, enabled: Switches, toggle?: (slot: number, value: boolean) => Promise<void>) {
  panels = [];
  publicPanels = [];
  const grid = document.getElementById('debuggers')!;
  grid.replaceChildren();
  grid.hidden = false;
  for (const index of [0, 1]) {
    const parent = document.createElement('article');
    grid.append(parent);
    if (!(index in sources)) {
      parent.className = 'panel public-actions';
      publicPanels[index] = new PublicPanel(parent, index);
      continue;
    }
    parent.className = 'panel debug';
    const panel = new DebugPanel(parent, sources[index], index, toggle && (value => toggle(index, value)));
    if (enabled[index] || !toggle) panel.expand();
    panels[index] = panel;
  }
}

export function drawTurn(frame: Turn & { bots: PublicRobot[]; tick: number; sensors?: {in_ricarica?:boolean}[] }, enabled?: Switches, ended = false, seek = false) {
  panels.forEach((panel, slot) => {
    if (enabled) panel.update(!!enabled[slot], ended);
    if (frame.turn !== undefined || seek) panel.draw(frame.turn, frame.debug?.[slot]);
  });
  if (frame.bots) publicPanels.forEach((panel, slot) => panel.draw(frame.bots[slot], frame.tick, seek, !!frame.sensors?.[slot]?.in_ricarica));
}
