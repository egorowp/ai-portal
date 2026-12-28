/**
 * Search in the reader's browser: Russian endings, everyday names of services
 * and questions typed as whole sentences.
 */

export interface SearchItem {
  /** Title, summary, keywords, body, address, group label, date, library flag. */
  t: string; s: string; k: string; b: string; u: string; g: string; d: string; l?: boolean;
}
/** Fields as stems; `name` is the title without "(LLM)" or "— генерация с поиском". */
type Prepared = SearchItem & { fields: { name: string; t: string; s: string; k: string; b: string } };
/** One idea of the query: any of its spellings counts. Each spelling is a list of stems. */
export type Concept = string[][];

const ENDING = /(?:ыми|ими|ого|его|ому|ему|ами|ями|ая|яя|ое|ее|ые|ие|ый|ий|ой|ей|ом|ем|ам|ям|ах|ях|ов|ев|ую|юю|ою|ею|ью|ым|им|ых|их|[аяоеыиуюьй])$/;
const INDECLINABLE = new Set(['видео', 'аудио', 'радио']);
const MIN_STEM = 3;

/** The part of a word that stays the same in every form: "нейросетью" and "нейросети" give "нейросет". */
export function stem(word: string): string {
  if (!/[а-я]/.test(word) || INDECLINABLE.has(word)) return word;
  for (;;) {
    const shorter = word.replace(ENDING, '');
    if (shorter === word || shorter.length < MIN_STEM) break;
    word = shorter;
  }
  // The vowel that appears only in some forms: "картинок" and "картинка".
  return word.length > 4 ? word.replace(/[ое]к$/, 'к') : word;
}

const WORD = /[\p{L}\p{N}]+/gu;
const normalize = (text: unknown) => String(text || '').toLowerCase().replace(/ё/g, 'е');
const stems = (text: unknown) => (normalize(text).match(WORD) || []).map(stem);
const joined = (text: unknown) => ` ${stems(text).join(' ')} `;

const STOP_WORDS = new Set(('а без в во для до же за и из или к как какая какие какой какую ко ли мне можно на нужно о об от по '
  + 'почему при про с со такая такие такое то у чем через что это я').split(' '));

/** Different names of one thing. Endings do not matter. */
const SYNONYMS = [
  ['нейросеть', 'нейронная сеть'],
  ['чатбот', 'чат бот'],
  ['ии', 'искусственный интеллект', 'ai', 'аи'],
  ['llm', 'ллм', 'языковая модель', 'большая языковая модель'],
  ['chatgpt', 'gpt', 'чатгпт', 'чат гпт', 'чат gpt', 'chat gpt', 'гпт'],
  ['gemini', 'джемини', 'гемини'],
  ['deepseek', 'дипсик', 'deep seek'],
  ['claude', 'клод'],
  ['гигачат', 'gigachat', 'гига чат'],
  ['suno', 'суно'],
  ['kling', 'клинг'],
  ['песня', 'музыка', 'трек'],
  ['дипфейк', 'дипфэйк', 'deepfake'],
  ['презентация', 'слайд', 'powerpoint'],
  ['вайб кодинг', 'вайбкодинг', 'vibe coding', 'vibecoding'],
  ['фото', 'фотография', 'снимок'],
  ['оживить', 'восстановить', 'реставрация', 'исправить'],
  ['midjourney', 'миджорни', 'мидджорни'],
  ['stable diffusion', 'стейбл диффужн'],
  ['llama', 'лама'],
  ['qwen', 'квен'],
  ['mistral', 'мистраль'],
  ['whisper', 'виспер'],
  ['hugging face', 'huggingface', 'хаггинг фейс'],
  ['python', 'питон', 'пайтон'],
  ['промпт', 'промт', 'prompt'],
  ['rag', 'раг'],
  ['дообучение', 'fine tuning', 'файнтюнинг'],
  ['картинка', 'изображение'],
  ['рисовать', 'нарисовать', 'генератор', 'генерация', 'генерировать', 'сгенерировать'],
  ['писать', 'написать', 'составить'],
  ['школа', 'образование', 'учеба'],
].map((names) => names.map(stems));

const same = (a: string[], b: string[]) => a.length === b.length && a.every((word, i) => word === b[i]);

/** Split a query into ideas; words that carry no meaning are dropped. */
export function parseQuery(query: string): Concept[] {
  const all = normalize(query).match(WORD) || [];
  const meaningful = all.filter((word) => !STOP_WORDS.has(word));
  const words = (meaningful.length ? meaningful : all).map(stem);
  const concepts: Concept[] = [];
  for (let i = 0; i < words.length;) {
    let next: Concept = [[words[i]]];
    let length = 1;
    for (const names of SYNONYMS) {
      for (const spelling of names) {
        if (spelling.length >= length && same(spelling, words.slice(i, i + spelling.length))) {
          next = names;
          length = spelling.length;
        }
      }
    }
    concepts.push(next);
    i += length;
  }
  return concepts;
}

/** Short words must match whole, longer ones may continue: "школ" finds "школьник". */
const open = (word: string) => word.length >= MIN_STEM;
const contains = (field: string, concept: Concept) => concept.some((spelling) =>
  field.includes(` ${spelling.join(' ')}${open(spelling.at(-1)!) ? '' : ' '}`));

export const prepare = (items: SearchItem[]): Prepared[] => items.map((item) => ({
  ...item, fields: { name: joined(item.t.replace(/\([^)]*\)|\s[—–]\s.*/g, ' ')), t: joined(item.t), s: joined(item.s), k: joined(item.k), b: joined(item.b) },
}));

function points({ fields, l }: Prepared, concept: Concept): number {
  const title = contains(fields.t, concept);
  return (title ? 6 : 0) + (title && l ? 2 : 0) + (contains(fields.k, concept) ? 3 : 0) + (contains(fields.s, concept) ? 2 : 0) + (contains(fields.b, concept) ? 1 : 0);
}

/** Whether the page is called exactly what the reader typed. */
const isNamed = ({ fields }: Prepared, concepts: Concept[]) => {
  let rest = fields.name.trim();
  for (const concept of concepts) {
    const spelling = concept.map((words) => words.join(' ')).find((words) => rest === words || rest.startsWith(`${words} `));
    if (!spelling) return false;
    rest = rest.slice(spelling.length).trim();
  }
  return !rest;
};

/**
 * Best matches first. When no page has every word, `exact` is false and the
 * pages that have the most of them are returned.
 */
export function find(items: Prepared[], concepts: Concept[]): { found: Prepared[]; exact: boolean } {
  const scored = items.map((item) => {
    const each = concepts.map((concept) => points(item, concept));
    return { item, hits: each.filter(Boolean).length, total: each.reduce((sum, value) => sum + value, isNamed(item, concepts) ? 50 : 0) };
  });
  const most = Math.max(0, ...scored.map((entry) => entry.hits));
  return {
    found: most ? scored.filter((entry) => entry.hits === most).sort((a, b) => b.total - a.total).map((entry) => entry.item) : [],
    exact: most === concepts.length,
  };
}

/** Split a text into parts; `hit` marks the words that match the query. */
export function highlight(text: string, concepts: Concept[]): Array<{ text: string; hit: boolean }> {
  const words = [...text.matchAll(WORD)].map((match) => ({ start: match.index!, end: match.index! + match[0].length, stem: stem(normalize(match[0])) }));
  const parts: Array<{ text: string; hit: boolean }> = [];
  let position = 0;
  for (let i = 0; i < words.length;) {
    const lengths = concepts.flat()
      .filter((spelling) => i + spelling.length <= words.length && spelling.every((word, j) => {
        const other = words[i + j].stem;
        return other === word || (j === spelling.length - 1 && open(word) && other.startsWith(word));
      }))
      .map((spelling) => spelling.length);
    if (!lengths.length) { i += 1; continue; }
    const last = i + Math.max(...lengths);
    if (words[i].start > position) parts.push({ text: text.slice(position, words[i].start), hit: false });
    position = words[last - 1].end;
    parts.push({ text: text.slice(words[i].start, position), hit: true });
    i = last;
  }
  if (position < text.length) parts.push({ text: text.slice(position), hit: false });
  return parts;
}
