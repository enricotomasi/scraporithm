import Phaser from 'phaser';

export interface Arena {
  blocks: [number, number, number, number][];
  chargers: [number, number][];
}
export interface Robot {
  x: number; y: number; hp: number; energy: number; shield: number;
  weapons: string[]; slot: number; cooldown: number; action: string; facing: number;
}
export interface Sensor {
  x: number; y: number;
  scan: { visibile: boolean; x?: number; y?: number; raggi: [number, number, boolean][] };
}
export interface Frame {
  tick: number; time: number; bots: Robot[]; sensors: Sensor[];
  bullets: [number, number, number][]; events: { bot: number; message: string }[];
  winner: string | null; phase?: string; countdown?: number;
}
export const colors = [0xff765f, 0x64c6fa];
export class ArenaScene extends Phaser.Scene {
  arena?: Arena;
  frame?: Frame;
  private art?: Phaser.GameObjects.Graphics;
  private labels: Phaser.GameObjects.Text[] = [];
  private positions: { x: number; y: number }[] = [];

  create() {
    this.art = this.add.graphics();
    this.labels = ['A', 'B'].map(text => this.add.text(0, 0, text, {
      fontFamily: 'monospace', fontStyle: 'bold', fontSize: '18px', color: '#ffffff'
    }).setOrigin(0.5).setDepth(1));
  }

  update(_time: number, delta: number) {
    const art = this.art;
    if (!art) return;
    art.clear();
    art.fillStyle(0x171d24).fillRect(0, 0, 960, 440);
    for (let x = 0; x < 960; x += 96) {
      art.fillStyle(0x202a32).fillRect(x + 9, 41, 5, 365);
      art.fillStyle(0x12171d).fillRect(x + 34, 87, 42, 166);
      art.fillStyle(0x26343e).fillRect(x + 36, 90, 38, 5);
      art.fillStyle(0x7d653e).fillRect(x + 43, 107, 12, 3);
    }
    for (const [x, y, w, h] of this.arena?.blocks ?? []) {
      art.fillStyle(0x37424b).fillRect(x, y, w, h);
      art.fillStyle(0x788791).fillRect(x, y, w, 3);
      art.fillStyle(0x242c32).fillRect(x, y + h - 4, w, 4);
      for (let tile = x + 12; tile < x + w - 4; tile += 24) {
        art.fillStyle(0x222a31).fillRect(tile, y + 6, 3, 3);
      }
    }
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
      art.fillStyle(0x36434c).fillRect(x - 11, y + 6, 22, 6);
      art.fillStyle(colors[i]).fillRect(x + (bot.facing > 0 ? 8 : -15), y, 7, 4);
      this.labels[i].setVisible(true).setPosition(x, y - 25);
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
  ctx.strokeStyle = '#344b40';
  ctx.beginPath();
  for (const [rx, ry] of rays) {
    ctx.moveTo(x, y);
    ctx.lineTo(rx / 2, ry / 2);
  }
  ctx.stroke();
  ctx.fillStyle = '#9baf9e';
  for (const [rx, ry, solid] of rays) {
    if (solid) ctx.fillRect(rx / 2 - 1, ry / 2 - 1, 3, 3);
  }
  ctx.font = 'bold 12px monospace';
  ctx.fillStyle = '#' + colors[index].toString(16);
  ctx.fillText('AB'[index], x - 4, y);
  const target = sensor.scan;
  if (target.visibile && target.x !== undefined && target.y !== undefined) {
    ctx.fillStyle = '#' + colors[1 - index].toString(16);
    ctx.fillText('AB'[1 - index], target.x / 2 - 4, target.y / 2);
  }
}
