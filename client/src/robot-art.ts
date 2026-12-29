import type Phaser from 'phaser';
import type { Robot } from './arena';

type Graphics = Phaser.GameObjects.Graphics;
export const colors = [0xff765f, 0x64c6fa];
export const BOT_TOP = 30;
const light = [0xffb9a2, 0xb7eaff];
const shadow = [0x963c3b, 0x2869a0];
const dark = 0x0b141e;
const steel = 0x52636c;

// Keep the actual 24 px collision body centered on the simulation point and
// the boots on the floor (+12). The decorative upper head/arm are not hitboxes.
export function paintRobot(g: Graphics, bot: Robot, i: number, x: number, y: number,
                           walk: number, punch: number, hit: number) {
  const facing = bot.facing < 0 ? -1 : 1;
  const armor = hit > 0 ? 0xf6e6c6 : colors[i];
  const edge = light[i], shade = shadow[i];
  const stride = Math.round(Math.sin(walk) * 2);
  const reach = 20 + Math.round(7 * punch);
  const front = (d: number) => x + facing * d;
  const sideRect = (a: number, top: number, w: number, h: number, r: number, color: number) => {
    g.fillStyle(color).fillRoundedRect(facing > 0 ? x + a : x - a - w, y + top, w, h, r);
  };

  // Twin articulated feet, shadowed joints and broad, rounded boots.
  for (const [offset, step] of [[-5, stride], [5, -stride]]) {
    g.fillStyle(dark).fillRoundedRect(x + offset - 4, y + 1 - Math.max(0, step), 8, 11, 2);
    g.fillStyle(steel).fillRoundedRect(x + offset - 2, y + 3 - Math.max(0, step), 4, 6, 1);
    g.fillStyle(shade).fillRoundedRect(x + offset - 5, y + 7 - Math.max(0, step), 10, 5, 2);
    g.fillStyle(edge).fillRect(x + offset - 3, y + 7 - Math.max(0, step), 6, 1);
  }
  g.fillStyle(dark).fillRoundedRect(x - 12, y - 17, 24, 21, 4);
  g.fillStyle(shade).fillRoundedRect(x - 11, y - 16, 22, 19, 3);
  g.fillStyle(armor).fillRoundedRect(x - 10, y - 15, 20, 15, 3);
  g.fillStyle(edge).fillRect(x - 7, y - 14, 14, 2);

  // Visible A/B identity is geometric as well as color-coded.
  g.fillStyle(dark).fillRoundedRect(x - 5, y - 11, 10, 9, 2);
  g.fillStyle(0xfaf2d9);
  if (i === 0) g.fillTriangle(x, y - 10, x - 3, y - 4, x + 3, y - 4);
  else g.fillPoints([{x, y: y - 10}, {x: x+3,y: y-7}, {x,y: y-4}, {x:x-3,y:y-7}], true);
  if (bot.skin === 'strisce') {
    g.fillStyle(0xe4f6ff).fillRect(x-9,y-2,18,2);
    g.fillRect(x-9,y-6,3,2).fillRect(x+6,y-6,3,2);
  }
  if (bot.skin === 'cornice') g.lineStyle(1,0xe4f6ff).strokeRoundedRect(x-9,y-14,18,16,3);

  // Friendly, large helmet and recessed visor. Eyes follow the front arm.
  g.fillStyle(dark).fillRoundedRect(x - 12, y - BOT_TOP, 24, 16, 5);
  g.fillStyle(shade).fillRoundedRect(x - 11, y - BOT_TOP + 1, 22, 14, 4);
  g.fillStyle(armor).fillRoundedRect(x - 10, y - BOT_TOP + 2, 20, 11, 4);
  g.fillStyle(edge).fillRoundedRect(x - 7, y - BOT_TOP + 3, 14, 2, 1);
  g.fillStyle(dark).fillRoundedRect(x - 8, y - BOT_TOP + 6, 16, 6, 3);
  const eyes = x + facing * 2;
  g.fillStyle(0xeaffff).fillRoundedRect(eyes - 4, y - BOT_TOP + 7, 3, 4, 1);
  g.fillRoundedRect(eyes + 1, y - BOT_TOP + 7, 3, 4, 1);
  g.fillStyle(edge).fillCircle(front(-10), y - BOT_TOP + 10, 2);
  // A small antenna avoids adding extra visual weight to the hitbox.
  g.lineStyle(2, dark).lineBetween(front(-6), y - BOT_TOP + 1, front(-8), y - BOT_TOP - 3);
  g.fillStyle(edge).fillCircle(front(-8), y - BOT_TOP - 3, 2);

  // Joint, telescoping forearm and knuckle at the front. During a public
  // melee event the arm visibly extends; old replays retain the idle arm.
  g.fillStyle(dark).fillCircle(front(9), y - 9, 6);
  g.fillStyle(shade).fillCircle(front(9), y - 9, 5);
  g.fillStyle(edge).fillCircle(front(9), y - 10, 2);
  sideRect(11, -12, reach - 11, 8, 3, dark);
  sideRect(12, -11, reach - 12, 6, 2, steel);
  sideRect(13, -11, reach - 14, 2, 1, edge);
  sideRect(reach - 4, -14, 7, 11, 2, dark);
  sideRect(reach - 3, -13, 5, 9, 2, armor);
  sideRect(reach - 2, -12, 3, 2, 1, edge);

  if (bot.shield) {
    g.lineStyle(2, 0xf0d861, 0.75).strokeEllipse(x, y - 8, 51, 52);
    g.lineStyle(1, 0xf6e6c6, .35).strokeEllipse(x, y - 8, 46, 47);
  }
  if (hit > 0) {
    g.lineStyle(2, 0xffe6a3, hit * .72).strokeCircle(x, y - 5, 19 + (1-hit)*9);
  }
}

export function paintImpact(g: Graphics, x: number, y: number, kind: 'colpo' | 'urto', remaining: number) {
  if (remaining <= 0) return;
  const size = 6 + (1 - remaining) * 11;
  g.lineStyle(2, kind === 'colpo' ? 0xffe9aa : 0xe9f9ff, remaining);
  for (let angle = 0; angle < Math.PI * 2; angle += Math.PI / 3) {
    const dx = Math.cos(angle), dy = Math.sin(angle);
    g.lineBetween(x + dx * size / 2, y + dy * size / 2, x + dx * size, y + dy * size);
  }
}
