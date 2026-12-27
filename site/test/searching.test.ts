import assert from 'node:assert/strict';
import { test } from 'node:test';
import { find, highlight, parseQuery, prepare, stem } from '../src/data/searching.ts';

const page = (t: string, s = '', k = '', b = '') => ({ t, s, k, b, u: '/', g: '', d: '', l: true });
const items = prepare([
  page('GeoCompass', 'Каждый токен получает параметры камеры, что такое решение даёт'),
  page('Токен', 'Кусочек текста'),
  page('LLM в машинном обучении', 'LLM и машинное обучение', 'LLM, машинное обучение'),
  page('Большая языковая модель (LLM)'),
  page('Машинное обучение'),
  page('Нейронная сеть', 'Модель машинного обучения'),
  page('Какой ИИ-чат-бот выбрать', 'ChatGPT, DeepSeek и Алиса AI', 'сравнение цены'),
  page('Какой генератор картинок выбрать', 'Midjourney и Шедеврум', 'нейросеть сравнение'),
  page('Как писать хорошие промпты', 'Правила запроса'),
]);
const titles = (query: string) => find(items, parseQuery(query)).found.map((item) => item.t);

test('forms of a word have one stem', () => {
  for (const forms of [
    ['нейросеть', 'нейросети', 'нейросетью', 'нейросетей'],
    ['картинка', 'картинки', 'картинок', 'картинками'],
    ['обучение', 'обучения', 'обучением'],
    ['токен', 'токены', 'токенов', 'токенами'],
  ]) assert.equal(new Set(forms.map(stem)).size, 1, forms.join(', '));
  assert.equal(stem('видео'), 'видео');
  assert.equal(stem('python'), 'python');
});

test('questions, endings and other names are understood', () => {
  assert.equal(titles('что такое токен')[0], 'Токен');
  assert.equal(titles('токены')[0], 'Токен');
  assert.equal(titles('языковые модели')[0], 'Большая языковая модель (LLM)');
  assert.equal(titles('машинного обучения')[0], 'Машинное обучение');
  assert.equal(titles('Что такое нейросеть?')[0], 'Нейронная сеть');
  assert.deepEqual(titles('чатбот'), ['Какой ИИ-чат-бот выбрать']);
  assert.deepEqual(titles('сравнение чат-ботов'), ['Какой ИИ-чат-бот выбрать']);
  assert.deepEqual(titles('дипсик'), ['Какой ИИ-чат-бот выбрать']);
  assert.deepEqual(titles('нейросеть для картинок'), ['Какой генератор картинок выбрать']);
  assert.deepEqual(titles('как написать промт'), ['Как писать хорошие промпты']);
});

test('pages with some of the words are offered when none has all', () => {
  assert.deepEqual(find(items, parseQuery('токен велосипед')).exact, false);
  assert.equal(titles('токен велосипед')[0], 'Токен');
  assert.deepEqual(titles('велосипед'), []);
  assert.deepEqual(titles('?!'), []);
});

test('matching words are highlighted whole', () => {
  const hits = (text: string, query: string) => highlight(text, parseQuery(query)).filter((part) => part.hit).map((part) => part.text);
  assert.deepEqual(hits('Нейронные сети и нейросетью', 'нейросеть'), ['Нейронные сети', 'нейросетью']);
  assert.deepEqual(hits('ИИ и история', 'ии'), ['ИИ']);
  const text = 'Как писать промпты: правила.';
  assert.equal(highlight(text, parseQuery('промпт')).map((part) => part.text).join(''), text);
});
