// Lista de fases e o visual de cada uma. A ordem aqui e a ordem no seletor de fases.
import floresta from './floresta.js';
import aquario from './aquario.js';
import bolinhas from './bolinhas.js';
import parque from './parque.js';
import praia from './praia.js';
import quartel from './quartel.js';
import escolinha from './escolinha.js';
import italia from './italia.js';
import dormir from './dormir.js';
import natacao from './natacao.js';
import chile from './chile.js';

// faceRight: o desenho olha para a direita (as artes do ChatGPT olham todas para a esquerda)
// tipos de inimigo:
//  walker  anda e vira na borda          floater  flutua subindo e descendo (nao cai)
//  bouncer quica pelo chao
export const ENEMIES = {
  besouro: { key: 'enemy', frame: [32, 32], body: [24, 19, 4, 13], kind: 'walker' },
  aguaviva: { key: 'enemy-aguaviva', frame: [32, 32], body: [24, 22, 4, 10], kind: 'floater', amp: [28, 26] },
  bola: { key: 'enemy-bola', frame: [32, 32], body: [24, 23, 4, 9], kind: 'bouncer' },
  patinho: { key: 'enemy-patinho', frame: [32, 32], body: [24, 23, 4, 9], kind: 'walker' },
  caranguejo: { key: 'enemy-caranguejo', frame: [32, 32], body: [24, 14, 4, 18], kind: 'walker' },
  capivara: { key: 'enemy-capivara', frame: [32, 32], body: [24, 17, 4, 15], kind: 'walker' },
  pombo: { key: 'enemy-pombo', frame: [32, 32], body: [24, 21, 4, 11], kind: 'walker' },
  ovelha: { key: 'enemy-ovelha', frame: [32, 32], body: [24, 25, 4, 7], kind: 'walker' },
  peixe: { key: 'enemy-peixe', frame: [32, 32], body: [24, 19, 4, 13], kind: 'swimmer' },
  pinguim: { key: 'enemy-pinguim', frame: [32, 32], body: [24, 23, 4, 9], kind: 'walker' },
  aviao: { key: 'enemy-aviao', frame: [32, 32], body: [24, 13, 4, 19], kind: 'floater', amp: [72, 12] },
};

export const LEVELS = [
  {
    id: 'floresta', name: 'Floresta', map: floresta, enemy: 'besouro',
    music: 'musica-ar-livre',
    sky: '#0671f7', tiles: 'tiles', mola: 'mola-floresta', bg: 'bg-floresta',
  },
  {
    id: 'aquario', name: 'Aquário', map: aquario, enemy: 'aguaviva',
    music: 'musica-ar-livre',
    sky: '#49c9cd', tiles: 'tiles-aquario', mola: 'mola-aquario', bg: 'bg-aquario',
    water: 0x2e7f8c, bubbles: true,
  },
  {
    id: 'bolinhas', name: 'Piscina de Bolinhas', map: bolinhas, enemy: 'bola',
    music: 'musica-ar-livre',
    sky: '#0544ba', tiles: 'tiles-bolinhas', mola: 'mola-bolinhas', bg: 'bg-bolinhas',
  },
  {
    id: 'parque', name: 'Parque Aquático', map: parque, enemy: 'patinho',
    music: 'musica-ar-livre',
    sky: '#2e9efa', tiles: 'tiles-parque', mola: 'mola-parque', bg: 'bg-parque',
    water: 0x6cc8e4,
  },
  {
    id: 'praia', name: 'Praia', map: praia, enemy: 'caranguejo',
    music: 'musica-ar-livre',
    sky: '#1ba4e7', tiles: 'tiles-praia', mola: 'mola-praia', bg: 'bg-praia',
    water: 0x3aa8c0,
  },
  {
    id: 'quartel', name: 'Quartel da Mamãe', map: quartel, enemy: 'capivara',
    music: 'musica-quartel',
    sky: '#5cab95', tiles: 'tiles-quartel', mola: 'mola-quartel', bg: 'bg-quartel',
  },
  {
    id: 'escolinha', name: 'Escolinha', map: escolinha, enemy: 'aviao',
    music: 'musica-ar-livre',
    sky: '#669607', tiles: 'tiles-escolinha', mola: 'mola-escolinha', bg: 'bg-escolinha',
  },
  {
    id: 'italia', name: 'Itália', map: italia, enemy: 'pombo',
    music: 'musica-ar-livre',
    sky: '#449ceb', tiles: 'tiles-italia', mola: 'mola-italia', bg: 'bg-italia',
  },
  {
    id: 'dormir', name: 'Hora de Dormir', map: dormir, enemy: 'ovelha',
    music: 'musica-menu',
    sky: '#6847a4', tiles: 'tiles-dormir', mola: 'mola-dormir', bg: 'bg-dormir',
  },
  {
    id: 'natacao', name: 'Escolinha de Natação', map: natacao, enemy: 'peixe',
    music: 'musica-ar-livre',
    sky: '#8bbbb3', tiles: 'tiles-natacao', mola: 'mola-natacao', bg: 'bg-natacao',
    water: 0x2fb8e0,
  },
  {
    id: 'chile', name: 'Neve no Chile', map: chile, enemy: 'pinguim', outfit: 'inverno',
    music: 'musica-ar-livre',
    sky: '#1d61fc', tiles: 'tiles-chile', mola: 'mola-chile', bg: 'bg-chile',
  },
];

export const levelById = (id) => LEVELS.find((l) => l.id === id) || LEVELS[0];
