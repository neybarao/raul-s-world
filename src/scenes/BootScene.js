import Phaser from 'phaser';
import { TILE } from '../config.js';
import { LEVELS, ENEMIES } from '../levels/index.js';

// ?v= muda a cada build, entao o navegador sempre baixa a versao nova das imagens
const asset = (path) => `assets/${path}?v=${__BUILD_ID__}`;

export default class BootScene extends Phaser.Scene {
  constructor() {
    super('Boot');
  }

  preload() {
    const { width, height } = this.scale.gameSize;
    const bar = this.add.rectangle(width / 2 - 80, height / 2, 0, 6, 0xffd23f).setOrigin(0, 0.5);
    this.load.on('progress', (p) => (bar.width = 160 * p));

    this.load.spritesheet('raul', asset('sprites/raul.png'), { frameWidth: 64, frameHeight: 88 });
    this.load.spritesheet('raul-inverno', asset('sprites/raul-inverno.png'), { frameWidth: 64, frameHeight: 88 });
    this.load.spritesheet('dog', asset('sprites/dog.png'), { frameWidth: 52, frameHeight: 40 });
    this.load.spritesheet('enemy', asset('enemy.png'), { frameWidth: 32, frameHeight: 32 });
    this.load.spritesheet('hearts', asset('hearts.png'), { frameWidth: 18, frameHeight: 16 });
    this.load.spritesheet('raul-faces', asset('sprites/raul-faces.png'), { frameWidth: 56, frameHeight: 56 });
    // musicas (geradas no Magnific)
    for (const m of ['menu', 'quartel', 'floresta', 'aquario', 'bolinhas', 'praia', 'italia', 'dormir',
      'parque', 'escolinha', 'natacao', 'chile', 'vitoria', 'machucou']) this.load.audio(`musica-${m}`, asset(`music/${m}.mp3`));
    this.load.image('coin', asset('sprites/coin.png'));
    this.load.spritesheet('hud-buttons', asset('hud-buttons.png'), { frameWidth: 30, frameHeight: 30 });
    this.load.spritesheet('hud-counter', asset('hud-counter.png'), { frameWidth: 12, frameHeight: 12 });
    this.load.atlas('controls', asset('controls.png'), asset('controls.json'));
    this.load.image('logo', asset('logo.png'));
    this.load.spritesheet('bolinhas', asset('bolinhas.png'), { frameWidth: 18, frameHeight: 18 });
    this.load.spritesheet('mamae', asset('sprites/mamae.png'), { frameWidth: 96, frameHeight: 120 });
    this.load.image('tiles', asset('tiles.png'));
    // fases novas: chao, fundo, mola e inimigo de cada uma
    for (const lv of LEVELS) {
      if (lv.tiles !== 'tiles') this.load.image(lv.tiles, asset(`${lv.tiles}.png`));
      if (lv.bg) this.load.image(lv.bg, asset(`bg/${lv.id}.png`));
      this.load.image(`thumb-${lv.id}`, asset(`thumbs/${lv.id}.png`));
      this.load.spritesheet(lv.mola, asset(`${lv.mola}.png`), { frameWidth: 32, frameHeight: 24 });
    }
    for (const en of Object.values(ENEMIES)) {
      if (en.key !== 'enemy') this.load.spritesheet(en.key, asset(`${en.key}.png`), { frameWidth: en.frame[0], frameHeight: en.frame[1] });
    }
    this.load.image('cloud', asset('cloud.png'));
    this.load.image('hills-far', asset('hills-far.png'));
    this.load.image('trees-near', asset('trees-near.png'));
  }

  create() {
    const a = this.anims;
    const f = (key, frames) => frames.map((frame) => ({ key, frame }));
    a.create({ key: 'raul-idle', frames: f('raul', [0, 16]), frameRate: 2, repeat: -1 });
    a.create({ key: 'raul-run', frames: f('raul', [1, 2, 3, 4, 5, 6, 7, 8]), frameRate: 14, repeat: -1 });
    a.create({ key: 'raul-swim', frames: f('raul', [17, 18, 19, 20]), frameRate: 8, repeat: -1 });
    a.create({ key: 'raul-float', frames: f('raul', [21, 22]), frameRate: 2, repeat: -1 });
    a.create({ key: 'raul-jump', frames: f('raul', [9]) });
    a.create({ key: 'raul-fall', frames: f('raul', [15]) });
    a.create({ key: 'raul-hurt', frames: f('raul', [10]) });
    a.create({ key: 'raul-cry', frames: f('raul', [11, 12]), frameRate: 3, repeat: -1 });

    // Raul de roupa de frio (fase da neve): mesmas animacoes, com prefixo 'raulw'
    for (const key of ['idle', 'run', 'jump', 'fall', 'hurt', 'cry']) {
      const src = a.get(`raul-${key}`);
      a.create({
        key: `raulw-${key}`,
        frames: src.frames.map((fr) => ({ key: 'raul-inverno', frame: fr.frame.name })),
        frameRate: src.frameRate, repeat: src.repeat,
      });
    }
    // mamae (ChatGPT): 0-1 agachada de bracos abertos, 2 pegando o Raul, 3 com ele no colo,
    // 4 abraco, 5 abraco com coracao, 6-21 giro de uma volta (roda 2 voltas)
    a.create({ key: 'mamae-wait', frames: f('mamae', [0, 1]), frameRate: 2, repeat: -1 });
    a.create({ key: 'mamae-hug', frames: f('mamae', [2, 3]), frameRate: 6 });
    a.create({ key: 'mamae-hug-love', frames: f('mamae', [4]) });
    a.create({ key: 'mamae-spin', frames: f('mamae', Array.from({ length: 16 }, (_, i) => 6 + i)), frameRate: 16, repeat: 1 });
    a.create({ key: 'dog-run', frames: f('dog', [3, 4, 5, 6, 7, 8, 9, 10]), frameRate: 16, repeat: -1 });
    a.create({ key: 'dog-stand', frames: f('dog', [0, 11]), frameRate: 2, repeat: -1 });
    a.create({ key: 'dog-sit', frames: f('dog', [13, 14]), frameRate: 4, repeat: -1 });
    a.create({ key: 'dog-sleep', frames: f('dog', [2, 12]), frameRate: 1.5, repeat: -1 });
    // bolinha arremessada girando no ar
    a.create({ key: 'ball-spin', frames: f('bolinhas', [0, 1, 2, 3, 4, 5]), frameRate: 14, repeat: -1 });
    for (const en of Object.values(ENEMIES)) {
      a.create({ key: `${en.key}-walk`, frames: a.generateFrameNumbers(en.key, { frames: [0, 1] }), frameRate: 5, repeat: -1 });
    }

    this.registry.set('tile', TILE);
    this.scene.start('Menu');
    this.scene.launch('UI');
  }
}
