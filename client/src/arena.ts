import Phaser from 'phaser';
import { lights, paintFactory, type Theme } from './factory';
import { BOT_TOP, colors, paintRobot, paintImpact } from './robot-art';

export interface Arena {
  theme?: Theme;
  blocks: [number, number, number, number][];
  chargers: [number, number][];
}
export interface Robot {
  x: number; y: number; hp: number; energy: number; shield: number;
  weapons: string[]; slot: number; cooldown: number; melee_cooldown?: number; action: string; facing: number; skin?: string;
  moves?: string[];
}
export interface Sensor {
  x: number; y: number; in_ricarica?: boolean;
  scan: { visibile: boolean; ricariche?: [number, number][]; x?: number; y?: number; raggi: [number, number, boolean][] };
}
import type { Turn } from "./debugger";
export type Quote = { tick: number; odds: Record<"A"|"B",number>; open: boolean };
export interface Frame extends Turn {
  tick: number; time: number; bots: Robot[]; sensors: Sensor[];
  combat?: { kind: 'colpo' | 'urto'; bot: number; target: number; damage: number }[];
  bullets: [number, number, number][]; events: { bot: number; message: string }[];
  winner: string | null; phase?: string; countdown?: number; quote?: Quote | null;
  finish_reason?: "tempo_scaduto" | "ko" | "doppio_ko" | "errore_script" | null;
}
export { colors };
export class ArenaScene extends Phaser.Scene {
  arena?: Arena;
  frame?: Frame;
  predictedRobot?: number;
  humanNames: (string | null)[] = [null, null];
  onChoicePosition?: (x:number,y:number)=>void;
  private background?: Phaser.GameObjects.Graphics;
  private layout?: Arena;
  private art?: Phaser.GameObjects.Graphics;
  private labels: Phaser.GameObjects.Text[] = [];
  private positions: { x: number; y: number }[] = [];
  private seenTick = -1;
  private hp: number[] = [];
  private hits = [0, 0];
  private punches = [0, 0];
  private impacts: { x: number; y: number; kind: 'colpo' | 'urto'; remaining: number }[] = [];
  private stride = [0, 0];

  create() {
    this.background = this.add.graphics();
    this.art = this.add.graphics();
    this.labels = ['▲ A', '◆ B'].map(text => this.add.text(0, 0, text, {
      fontFamily: 'monospace', fontStyle: 'bold', fontSize: '17px', color: '#ffffff',
      backgroundColor:'#111b25', padding: {x: 4, y: 1}
    }).setOrigin(0.5).setDepth(1));
  }

  resetPresentation() {
    this.frame = undefined;
    this.positions = []; this.seenTick = -1; this.hp = [];
    this.hits = [0, 0]; this.punches = [0, 0]; this.impacts = []; this.stride = [0, 0];
  }

  // Capture combat on receipt, not at animation time: several replay or live
  // frames may arrive between two browser draws.
  receiveFrame(frame: Frame) {
    if (frame.tick < this.seenTick) {
      this.positions = []; this.hp = []; this.hits = [0, 0]; this.punches = [0, 0]; this.impacts = []; this.stride = [0, 0];
    }
    if (this.seenTick !== frame.tick) {
      for (const [i, bot] of frame.bots.entries()) {
        if (this.hp[i] !== undefined && bot.hp < this.hp[i]) this.hits[i] = 220;
        this.hp[i] = bot.hp;
      }
      for (const hit of frame.combat ?? []) {
        const target = frame.bots[hit.target], attacker = frame.bots[hit.bot];
        if (!target || !attacker) continue;
        if (hit.kind === 'colpo') this.punches[hit.bot] = 180;
        this.impacts.push({ x: (target.x + attacker.x) / 2, y: (target.y + attacker.y) / 2 - 7,
          kind: hit.kind, remaining: 210 });
      }
      this.seenTick = frame.tick;
    }
    this.frame = frame;
  }

  update(_time: number, delta: number) {
    const art = this.art;
    if (!art || !this.background) return;
    art.clear();
    if (this.layout !== this.arena) {
      this.background.clear();
      if (this.arena) paintFactory(this.background, this.arena);
      this.layout = this.arena;
      this.positions = []; this.stride = [0, 0];
    }
    if (this.arena) lights(art, this.arena, _time);
    for (const [x, y] of this.arena?.chargers ?? []) {
      art.fillStyle(0x77d6a0, 0.18).fillRect(x - 20, y - 25, 40, 35);
      art.fillStyle(0x77d6a0).fillRect(x - 18, y + 9, 36, 3);
      art.fillRect(x - 2, y - 19, 4, 12).fillRect(x - 6, y - 15, 12, 4);
    }
    for (const [x, y, owner] of this.frame?.bullets ?? []) {
      art.fillStyle(colors[owner]).fillRect(x - 3, y - 2, 6, 4);
    }
    this.labels.forEach(label => label.setVisible(false));
    const frame = this.frame;
    if (!frame?.bots) return;
    const labelPositions: {x:number;y:number}[] = [];
    frame.bots.forEach((bot, i) => {
      const current = this.positions[i] ?? { x: bot.x, y: bot.y };
      const factor = Math.min(1, delta / 40);
      if (Math.hypot(current.x - bot.x, current.y - bot.y) > 100) {
        current.x = bot.x;
        current.y = bot.y;
      }
      const dx = (bot.x - current.x) * factor;
      current.x += dx;
      current.y += (bot.y - current.y) * factor;
      this.stride[i] += Math.abs(dx) * .2;
      if (Math.abs(dx) < .1) this.stride[i] = 0;
      this.positions[i] = current;
      const x = Math.round(current.x), y = Math.round(current.y);
      paintRobot(art, bot, i, x, y, this.stride[i], this.punches[i]/180, this.hits[i]/220);
      this.hits[i] = Math.max(0, this.hits[i] - delta);
      this.punches[i] = Math.max(0, this.punches[i] - delta);
      const full = this.humanNames[i];
      const name = full && full.length > 12 ? full.slice(0,11) + '…' : full;
      const label = this.labels[i];
      const text = ['▲ A','◆ B'][i] + (name ? ' · ' + name : '');
      if (label.text !== text) label.setText(text);
      label.setVisible(true);
      labelPositions[i] = { x: Phaser.Math.Clamp(x, label.width/2 + 3, 960-label.width/2-3),
                            y: Math.max(label.height/2 + 3, y-BOT_TOP-14) };
      if(this.predictedRobot===i)this.onChoicePosition?.(x,y);
    });
    // When the robots are next to each other, labels move apart instead of
    // covering one another. The connector keeps the identity unambiguous.
    if (labelPositions.length === 2 &&
        Math.abs(labelPositions[0].y-labelPositions[1].y) < 24) {
      const [left,right] = labelPositions[0].x <= labelPositions[1].x ? [0,1] : [1,0];
      const a = labelPositions[left], b = labelPositions[right];
      const minGap = (this.labels[left].width + this.labels[right].width)/2 + 5;
      if (b.x-a.x < minGap) {
        const shift = (minGap - (b.x-a.x)) / 2;
        a.x -= shift; b.x += shift;
        if(a.x < this.labels[left].width/2+3) {
          const correction = this.labels[left].width/2 + 3-a.x; a.x+=correction; b.x+=correction;
        }
        if(b.x > 957-this.labels[right].width/2) {
          const correction = b.x-(957-this.labels[right].width/2); a.x-=correction; b.x-=correction;
        }
      }
    }
    labelPositions.forEach((position,i) => {
      this.labels[i].setPosition(position.x,position.y);
      if(Math.abs(position.x-this.positions[i].x) > 6)
        art.lineStyle(1,0xf4eee2,.7).lineBetween(position.x,position.y+this.labels[i].height/2,
          this.positions[i].x,this.positions[i].y-BOT_TOP-1);
    });
    this.impacts = this.impacts.filter(impact => impact.remaining > 0);
    for(const impact of this.impacts) {
      paintImpact(art, impact.x, impact.y, impact.kind, impact.remaining/210);
      impact.remaining -= delta;
    }
  }
}

export function paintSensor(canvas: HTMLCanvasElement, sensor: Sensor | undefined, index: number) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.fillStyle = '#0c1116';
  ctx.fillRect(0, 0, 480, 220);
  if (!sensor) return;
  const x = sensor.x / 2, y = sensor.y / 2;
  const rays = sensor.scan.raggi;
  // Keep the minimap legible at its compact overlay dimensions.
  const scale = canvas.clientWidth > 0 ? canvas.clientWidth / canvas.width : 1;
  const point = Math.max(3, 1.5 / scale);
  ctx.strokeStyle = '#536e62';
  ctx.lineWidth = Math.max(1, .6 / scale);
  ctx.beginPath();
  for (const [rx, ry] of rays) {
    ctx.moveTo(x, y);
    ctx.lineTo(rx / 2, ry / 2);
  }
  ctx.stroke();
  ctx.fillStyle = '#9baf9e';
  for (const [rx, ry, solid] of rays) {
    if (solid) ctx.fillRect(rx / 2 - point / 2, ry / 2 - point / 2, point, point);
  }
  ctx.fillStyle = '#77d6a0';
  for (const [px, py] of sensor.scan.ricariche ?? []) {
    ctx.fillRect(px / 2 - 4, py / 2 - 1, 8, 2);
    ctx.fillRect(px / 2 - 1, py / 2 - 4, 2, 8);
  }
  ctx.font = 'bold ' + Math.max(12, 10 / scale) + 'px monospace';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillStyle = '#' + colors[index].toString(16);
  ctx.fillText('AB'[index], Math.max(point * 2, Math.min(480 - point * 2, x)), Math.max(point * 2, Math.min(220 - point * 2, y)));
  const target = sensor.scan;
  if (target.visibile && target.x !== undefined && target.y !== undefined) {
    ctx.fillStyle = '#' + colors[1 - index].toString(16);
    ctx.fillText('AB'[1 - index], Math.max(point * 2, Math.min(480 - point * 2, target.x / 2)), Math.max(point * 2, Math.min(220 - point * 2, target.y / 2)));
  }
}
