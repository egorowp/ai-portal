import assert from 'node:assert/strict';
import { test } from 'node:test';
import { isAbout, linkMentions } from '../src/data/links.ts';

const entry = (category: string, slug: string, title: string) => ({ category, slug, title });
const llm = entry('terms', 'bolshaya-yazykovaya-model', 'Большая языковая модель (LLM)');
const llama = entry('models', 'llama', 'Llama');
const gpt = entry('models', 'gpt', 'GPT');
const claude = entry('models', 'claude', 'Claude');
const transformer = entry('terms', 'transformer', 'Трансформер');
const library = entry('tools', 'hugging-face-transformers', 'Hugging Face Transformers');

const linked = (text: string, ...entries: any[]) =>
  linkMentions(text, entries).filter((part) => part.entry).map((part) => part.text);

test('Russian endings are recognised', () => {
  assert.deepEqual(linked('Обучение больших языковых моделей дорожает.', llm), ['больших языковых моделей']);
  assert.deepEqual(linked('Внутри трансформера токены.', transformer), ['трансформера']);
  assert.deepEqual(linked('LLM‑агенты ошибаются.', llm), ['LLM']);
});

test('other names of a term are recognised', () => {
  const quantization = entry('terms', 'kvantizaciya-modeli', 'Квантизация модели');
  const fineTuning = entry('terms', 'doobuchenie-fine-tuning', 'Дообучение (fine-tuning)');
  const trainingSet = entry('terms', 'obuchayushchaya-vyborka', 'Обучающая выборка');
  assert.deepEqual(linked('Есть FP8‑квантование.', quantization), ['FP8‑квантование']);
  assert.deepEqual(linked('При квантовке до 4 бит', quantization), ['квантовке']);
  assert.deepEqual(linked('Квантовый компьютер и кванты', quantization), []);
  assert.deepEqual(linked('Подходит для тонкой настройки.', fineTuning), ['тонкой настройки']);
  assert.deepEqual(linked('В обучающей базе есть ошибки.', trainingSet), ['обучающей базе']);
  assert.deepEqual(linked('Обучающий курс', trainingSet), []);
});

test('names with versions match, look-alikes do not', () => {
  assert.deepEqual(linked('Вышла Llama 3.', llama), ['Llama']);
  assert.deepEqual(linked('Это Llama.', llama), ['Llama']);
  assert.deepEqual(linked('Сравнили с Llama-3.1 и другими.', llama), ['Llama-3.1']);
  assert.deepEqual(linked('Ollama, llama.cpp, LlamaIndex, meta-llama/Llama-3 и лама', llama), []);
  assert.deepEqual(linked('ChatGPT отвечает.', gpt), ['ChatGPT']);
  assert.deepEqual(linked('GPT-4o отвечает.', gpt), ['GPT-4o']);
  assert.deepEqual(linked('RankGPO, AutoGPT и GPT-NeoX', gpt), []);
  assert.deepEqual(linked('Claude Shannon придумал бит.', claude), []);
  assert.deepEqual(linked('визуально-языковая модель', llm), []);
});

test('the Transformers library is not the architecture', () => {
  assert.deepEqual(linked('Доступна в библиотеке transformers.', transformer), []);
  assert.deepEqual(linked('Доступна в библиотеке transformers.', library), ['библиотеке transformers']);
});

test('an entry nobody has described is found by its title', () => {
  const term = entry('terms', 'novyj-termin', 'Синтетические данные (synthetic data)');
  assert.deepEqual(linked('Модель учили на синтетических данных.', term), ['синтетических данных']);
  assert.deepEqual(linked('Датасет Synthetic data', term), []);
  assert.deepEqual(linked('Запуск через LM Studio.', entry('tools', 'lm-studio', 'LM Studio')), ['LM Studio']);
  assert.deepEqual(linked('Новый гид', entry('guides', 'novyj-gid', 'Новый гид')), []);
});

test('only the first mention is linked and the text stays intact', () => {
  const text = 'LLM и ещё раз LLM.\nСсылка https://example.com/LLM и `LLM`.';
  const parts = linkMentions(text, [llm]);
  assert.equal(parts.map((part) => part.text).join(''), text);
  assert.equal(parts.filter((part) => part.entry).length, 1);
  assert.deepEqual(linked('https://example.com/ LLM', llm), ['LLM']);
  assert.deepEqual(linked('См. https://llm.example/?q=LLM', llm), []);
});

test('a passing mention does not make an article about the entry', () => {
  const article = { title: 'Новый редактор', summary: '', tags: [], content: { kids: 'Робот', general: 'Редактор', pro: 'Работает с Claude.' } };
  assert.equal(isAbout(article, claude), false);
  assert.equal(isAbout({ ...article, tags: ['Claude'] }, claude), true);
  assert.equal(isAbout({ ...article, content: { ...article.content, general: 'Нужен Claude' } }, claude), true);
});
