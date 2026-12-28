import Phaser from 'phaser';
import { lights, paintFactory, type Theme } from './factory';

export interface Arena {
  theme?: Theme;
  blocks: [number, number, number, number][];
  chargers: [number, number][];
}
export interface Robot {
  x: number; y: number; hp: number; energy: number; shield: number;
  weapons: string[]; slot: number; cooldown: number; action: string; facing: number; skin?: string;
}
export interface Sensor {
  x: number; y: number; in_ricarica?: boolean;
  scan: { visibile: boolean; ricariche?: [number, number][]; x?: number; y?: number; raggi: [number, number, boolean][] };
}
import type { Turn } from "./debugger";
export type Quote = { tick: number; odds: Record<"A"|"B",number>; open: boolean };
export interface Frame extends Turn {
  tick: number; time: number; bots: Robot[]; sensors: Sensor[];
  bullets: [number, number, number][]; events: { bot: number; message: string }[];
  winner: string | null; phase?: string; countdown?: number; quote?: Quote | null;
  finish_reason?: "tempo_scaduto" | "ko" | "doppio_ko" | "errore_script" | null;
}
export const colors = [0xff765f, 0x64c6fa];
export class ArenaScene extends Phaser.Scene {
  arena?: Arena;
  frame?: Frame;
  predictedRobot?: number;
  onChoicePosition?: (x:number,y:number)=>void;
  private background?: Phaser.GameObjects.Graphics;
  private layout?: Arena;
  private art?: Phaser.GameObjects.Graphics;
  private labels: Phaser.GameObjects.Text[] = [];
  private positions: { x: number; y: number }[] = [];

  create() {
    this.background = this.add.graphics();
    this.art = this.add.graphics();
    this.labels = ['▲ A', '◆ B'].map(text => this.add.text(0, 0, text, {
      fontFamily: 'monospace', fontStyle: 'bold', fontSize: '18px', color: '#ffffff'
    }).setOrigin(0.5).setDepth(1));
  }

  update(_time: number, delta: number) {
    const art = this.art;
    if (!art || !this.background) return;
    art.clear();
    if (this.layout !== this.arena) {
      this.background.clear();
      if (this.arena) paintFactory(this.background, this.arena);
      this.layout = this.arena;
      this.positions = [];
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
    this.frame?.bots?.forEach((bot, i) => {
      const current = this.positions[i] ?? { x: bot.x, y: bot.y };
      const factor = Math.min(1, delta / 40);
      if (Math.hypot(current.x - bot.x, current.y - bot.y) > 100) {
        current.x = bot.x;
        current.y = bot.y;
      }
      current.x += (bot.x - current.x) * factor;
      current.y += (bot.y - current.y) * factor;
      this.positions[i] = current;
      const x = Math.round(current.x), y = Math.round(current.y);
      if (bot.shield) art.lineStyle(2, 0xf0d861, 0.85).strokeCircle(x, y, 18);
      art.fillStyle(colors[i]).fillRect(x - 10, y - 9, 20, 17);
      art.fillRect(x - 7, y - 13, 14, 7);
      art.fillStyle(0x11181d).fillRect(x - 5, y - 11, 10, 4);
      art.fillStyle(0xe4f6ff).fillRect(x + bot.facing * 3 - 1, y - 11, 2, 3);
      if (bot.skin === 'strisce') art.fillStyle(0xe4f6ff).fillRect(x-9,y-1,18,2).fillRect(x-9,y+3,18,2);
      if (bot.skin === 'cornice') art.lineStyle(2,0xe4f6ff).strokeRect(x-9,y-7,18,14);
      art.fillStyle(0x36434c).fillRect(x - 11, y + 6, 22, 6);
      art.fillStyle(colors[i]).fillRect(x + (bot.facing > 0 ? 8 : -15), y, 7, 4);
      this.labels[i].setVisible(true).setPosition(Phaser.Math.Clamp(x, 20, 940), y - 25);
      if(this.predictedRobot===i)this.onChoicePosition?.(x,y);
    });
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
