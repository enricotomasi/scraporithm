import type Phaser from 'phaser';
import type { Arena } from './arena';

type Graphics = Phaser.GameObjects.Graphics;
const themes = {
  fabbrica: { name: 'Fabbrica abbandonata', sky: 0x221f23, wall: 0x433434, light: 0xffae5c },
  deposito: { name: 'Deposito container', sky: 0x162632, wall: 0x284352, light: 0xffcf6e },
  laboratorio: { name: 'Laboratorio tecnologico', sky: 0x141f33, wall: 0x253858, light: 0x76ecd8 },
  centrale: { name: 'Centrale energetica', sky: 0x211c33, wall: 0x403153, light: 0xc59aff }
};
export type Theme = keyof typeof themes;
export function theme(arena: Arena) { return themes[arena.theme ?? 'fabbrica']; }

function pipe(g: Graphics, x: number, y: number, width: number, height: number) {
  g.fillStyle(0x101923).fillRect(x - 3, y, width + 6, height);
  g.fillStyle(0x43505c).fillRect(x, y, width, height);
  g.fillStyle(0x69717a).fillRect(x + 2, y, 3, height);
  for (let at = y + 20; at < y + height; at += 84) {
    g.fillStyle(0x17202b).fillRect(x - 4, at, width + 8, 8);
    g.fillStyle(0x526372).fillRect(x - 4, at, width + 8, 3);
  }
}

// Paint the static industrial backdrop once per layout. Bright bevels mark collision surfaces.
export function paintFactory(g: Graphics, arena: Arena) {
  const { sky, wall, light } = theme(arena);
  g.clear();
  g.fillStyle(sky).fillRect(0, 0, 960, 440);
  for (let x = 0; x < 960; x += 160) {
    g.fillStyle(wall).fillRect(x + 5, 0, 150, 405);
    g.fillStyle(sky).fillRect(x + 9, 97, 142, 309);
    g.fillStyle(0x111823).fillRect(x + 18, 30, 124, 54);
    for (let line = 0; line < 6; line++)
      g.fillStyle(wall).fillRect(x + 22, 34 + line * 8, 116, 4);
    if (arena.theme === 'deposito') {
      for (let level = 0; level <= (x / 160) % 3 + 1; level++) {
        const y = 340 - level * 63;
        g.fillStyle([0x713f36, 0x345368, 0x61553c][(level + x / 160) % 3], .68).fillRect(x + 4, y, 152, 60);
        for (let i = 12; i < 151; i += 12)
          g.fillStyle(0x0d1520, .35).fillRect(x + i, y + 4, 6, 52);
        g.fillStyle(0xcfbfa1, .24).fillRect(x + 17, y + 12, 21, 8);
      }
    } else if (arena.theme === 'laboratorio') {
      g.fillStyle(0x0e1828).fillRoundedRect(x + 31, 111, 98, 248, 28);
      g.fillStyle(0x285667).fillRoundedRect(x + 39, 130, 82, 196, 16);
      g.fillStyle(light, .27).fillRect(x + 49, 141, 5, 170);
      for (let y = 152; y < 300; y += 14)
        g.fillStyle(light, .38).fillRect(x + 103, y, 10, 2);
      g.fillStyle(wall).fillRect(x + 21, 112, 118, 22).fillRect(x + 21, 321, 118, 25);
    } else if (arena.theme === 'centrale') {
      pipe(g, x + 68, 0, 24, 405);
      for (let y = 120; y < 380; y += 80) {
        g.fillStyle(0x181a2b).fillCircle(x + 80, y, 39);
        g.lineStyle(7, wall).strokeCircle(x + 80, y, 32);
        g.lineStyle(3, light, .5).strokeCircle(x + 80, y, 22);
        g.fillStyle(light, .4).fillCircle(x + 80, y, 8);
      }
    } else {
      pipe(g, x + 18, 0, 12, 408);
      pipe(g, x + 44, 80, 20, 328);
      g.fillStyle(0x151b21).fillRect(x + 78, 124, 64, 190);
      for (let y = 138; y < 300; y += 22)
        g.fillStyle(0x994832).fillRect(x + 85, y, 50, 10);
      g.lineStyle(6, wall).lineBetween(x, 306, x + 160, 181);
    }
    g.fillStyle(0x131a22, .58).fillRect(x + 3, 355, 45, 54);
    g.fillStyle(light, .22).fillRect(x + 9, 362, 32, 13);
    g.fillStyle(wall, .5).fillRect(x + 12, 367, 16, 3);
  }
  g.fillStyle(0x0b121e, .46).fillRect(0, 0, 960, 440);
  for (let x = 0; x < 960; x += 96) {
    g.fillStyle(0x18202b).fillRect(x, 0, 96, 19);
    g.fillStyle(light, .65).fillRect(x + 28, 17, 40, 4);
    g.fillStyle(light, .06).fillTriangle(x + 48, 20, x + 2, 116, x + 94, 116);
  }
  for (const [x, y, w, h] of arena.blocks) {
    g.fillStyle(0x0d1219).fillRect(x - 1, y - 1, w + 2, h + 2);
    g.fillStyle(0x46525b).fillRect(x, y, w, h);
    g.fillStyle(0xb4bfbd).fillRect(x, y, w, 3);
    if (h > 18 && w < 100) {
      g.fillStyle(0x745637).fillRect(x + 3, y + 4, w - 6, h - 7);
      g.lineStyle(3, 0xc29758).lineBetween(x + 3, y + 5, x + w - 3, y + h - 4);
      g.lineBetween(x + w - 3, y + 5, x + 3, y + h - 4);
    } else {
      for (let tile = x + 4; tile < x + w - 6; tile += 16) {
        g.fillStyle(0x1d2630).fillRect(tile, y + 5, 9, 4);
        g.fillStyle(light).fillRect(tile, y + 5, 4, 3);
      }
    }
  }
}

export function lights(g: Graphics, arena: Arena, time: number) {
  const color = theme(arena).light;
  for (let x = 0; x < 960; x += 160) {
    const phase = (time / 25 + x * .25) % 160;
    if (arena.theme === 'laboratorio') {
      g.fillStyle(color, .5).fillCircle(x + 76, 304 - phase, 3);
      g.fillCircle(x + 91, 304 - (phase + 50) % 160, 2);
    } else if (arena.theme === 'centrale') {
      g.fillStyle(color, .65).fillCircle(x + 80, 120 + 80 * Math.floor(phase / 40), 6);
    }
    g.fillStyle(color, phase > 130 ? .3 : .85).fillRect(x + 10, 382, 4, 3);
  }
}
