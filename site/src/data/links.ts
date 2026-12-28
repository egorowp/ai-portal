/**
 * Finds library entries mentioned in news texts. Pages use it at build time to
 * link news and library both ways, so new material is linked without editing.
 *
 * Terms, models and tools are recognised by their title out of the box (see
 * titlePatterns). MENTIONS replaces that for entries that have other names,
 * need protection from look-alikes, or are guides and cases, whose titles are
 * whole sentences and never appear in a text.
 */

const L = '\\p{L}*';
// Hyphens count as part of a word: "визуально-языковая модель" is not an LLM.
const BEFORE = '(?<![\\p{L}\\p{N}_/.@\\-‑])';
// "llama.cpp" is not Llama, but a full stop after a name is fine.
const AFTER = '(?![\\p{L}\\p{N}_]|\\.\\p{L})';
const VERSION = '(?:[-‑]?\\d+(?:\\.\\d+)*o?)?';

/** Russian phrases, any case and any ending. `~` stands for the ending. */
const words = (source: string) => new RegExp(`${BEFORE}(?:${source.replaceAll('~', L)})${AFTER}`, 'giu');
/** Proper names: letter case matters, a version number may follow. */
const name = (source: string) => new RegExp(`${BEFORE}(?:${source})${VERSION}${AFTER}`, 'gu');

const MENTIONS: Record<string, RegExp[]> = {
  // Terms
  'iskusstvennyj-intellekt': [words('искусственн~ интеллект~')],
  'mashinnoe-obuchenie': [words('машинн~ обучени~|machine learning')],
  'nejronnaya-set': [words('нейросет~|нейронн~ сет(?:ь|и|ью|ей|ям|ями|ях)|neural networks?')],
  'bolshaya-yazykovaya-model': [words('(?:больш~ )?языков~ модел~|LLMs?|large language models?')],
  transformer: [words('трансформер~|transformer|(?:diffusion|vision) transformers')],
  'diffuzionnaya-model': [words('диффузионн~ (?:модел~|трансформер~)|(?:stable|latent) diffusion|diffusion (?:models?|transformers?)')],
  'obuchenie-s-podkrepleniem': [words('обучени~ (?:\\p{L}+ ){0,3}с подкреплением|reinforcement learning')],
  'open-source-model': [words('открыт~ (?:\\p{L}+(?:ая|ой|ую|ые|ых|ым|ыми) )?модел~|открыт~ вес(?:а|ов|ами|ах)|open[- ]weights?')],
  prompt: [words('промпт~|prompt engineering')],
  'gallyucinacii-ii': [words('галлюцин~')],
  // Bare "токен" may be an access key or a coin.
  token: [words('(?:контекст~|расход~|количеств~|числ~|млн|тыс\\.|языков~|на каждый) токен~|токенизаци~|токенизатор~')],
  'kontekstnoe-okno': [words('контекстн~ окн~|окн~ контекста|контекст (?:до|в|на) [\\d\\s]+(?:млн |тыс\\. )?токен~|context window')],
  embedding: [words('эмбеддинг~|embeddings')],
  'doobuchenie-fine-tuning': [words('дообуч~|тонк~ настройк~|fine[- ]?tuning')],
  'rag-generaciya-s-poiskom': [name('RAG'), words('retrieval[- ]augmented generation')],
  'ii-agent': [words('(?:ИИ|AI|LLM|кодинг)[-‑ ]агент~|агентн~ ИИ|AI agents?|agentic AI')],
  'mehanizm-vnimaniya': [words('механизм~ (?:\\p{L}+ )?внимания|многоголов~ внимани~|сло(?:й|я|и|ёв|ев) внимания|self-attention')],
  'obuchayushchaya-vyborka': [words('обучающ~ (?:выборк~|данн~|набор~|баз~)|training (?:data|set)')],
  // "Переобучение" also means training a model anew.
  pereobuchenie: [words('(?:избега~|склонн~ к|риск~|признак~|борьб~ с) переобучени~|overfitting')],
  'multimodalnaya-model': [words('мультимодальн~ (?:\\p{L}+ )?(?:модел~|нейросет~|агент~|ИИ)|визуально[-‑]языков~ модел~|VLM')],
  'kompyuternoe-zrenie': [words('компьютерн~ зрени~|computer vision')],
  'obrabotka-estestvennogo-yazyka': [words('обработк~ естественного языка|natural language processing'), name('NLP')],
  'generativnyj-ii': [words('генеративн~ (?:ИИ|искусственн~ интеллект~|модел~|нейросет~)|generative AI')],
  'kvantizaciya-modeli': [words('(?:\\p{L}+\\d+[-‑])?(?:квантизаци~|квантизованн~|квантовани~|квантовк~|квантованн~)|quantization')],
  inferens: [words('инференс~')],
  'glubokoe-obuchenie': [words('глубок~ обучени~|deep learning')],
  'svertochnaya-nejronnaya-set': [words('св[её]рточн~ (?:нейронн~ )?(?:сет~|нейросет~)'), name('CNN')],
  'rlhf-obuchenie-s-obratnoj-svyazyu-ot-lyudej': [name('RLHF')],

  // Models
  gpt: [name('(?:Chat)?GPT(?![-‑](?:Neo|J))')],
  claude: [name('Claude(?! (?:Shannon|Monet|Debussy))')],
  gemini: [name('Gemini(?! (?:Exchange|Trust|Observatory))')],
  mistral: [name('Mistral(?: AI)?')],
  // Bare "Алиса" may be a person or a smart speaker.
  'alisa-ai': [name('Алис[аыеу](?:й|ю)? AI|Alice AI')],
  gigachat: [name('ГигаЧат(?:а|у|ом|е)?|GigaChat')],

  // Tools. The bare word "transformers" is too close to the architecture.
  'hugging-face-transformers': [words('(?:hugging face |библиотек~ )transformers|transformers от hugging face')],
  'jupyter-notebook': [name('Jupyter(?:Lab| Notebook)?')],
  'google-colab': [name('(?:Google )?Colab')],

  // Guides
  'kak-pisat-horoshie-prompty': [words('промпт[-‑ ]инжен~|prompt engineering|(?:писать|составлять|составлени~|улучш~) промпт~')],
  'kak-zapustit-yazykovuyu-model-na-svoem-kompyutere': [words('локальн~ (?:языков~ )?(?:модел~|LLM|инференс~)|local LLMs?|llama\\.cpp|GGUF')],
  'kak-proveryat-otvety-nejroseti': [words('галлюцин~|фактчекинг~|выдуманн~ (?:факт~|ссылк~|источник~)')],
  'kak-bezopasno-polzovatsya-ii-pomoshchnikami': [words('prompt injection|промпт[-‑ ]инъекци~|безопасност~ (?:языковых моделей|чат-ботов)|утечк~ (?:\\p{L}+ )?данных')],
  'kak-obuchit-svoyu-pervuyu-model-mashinnogo-obucheniya': [words('scikit-learn|основ~ (?:ИИ и )?машинного обучения')],
  'kak-ustroeno-doobuchenie-modeli-metodom-lora': [name('Q?LoRA')],

  'kak-raspoznat-dipfejk': [words('дип[- ]?фейк~|deepfakes?')],
  'kak-ozhivit-staroe-foto': [words('реставраци~ (?:стар~ )?(?:фото|фотографи~|снимк~)|стар~ (?:фото|фотографи~)')],
  'kak-pisat-teksty-s-nejrosetyu': [words('(?:письм~|резюме|пост~) с помощью (?:ИИ|нейросет~)')],
  'mozhno-li-verit-proverke-teksta-na-ii': [words('(?:ИИ|AI)[-‑ ]детектор~|детектор~ (?:ИИ|AI)|антиплагиат~')],
  // Not "закон об ИИ" alone: the news also write about laws of other countries.
  'zakon-ob-ii-chto-izmenitsya': [words('243[-‑]ФЗ|российск~ закон~ об (?:ИИ|искусственном интеллекте)')],
  'vajb-koding': [words('вайб[-‑ ]?кодинг~|vibe[-‑ ]?coding')],

  // Cases
  'ii-v-medicine-analiz-medicinskih-snimkov': [words('рентген~|маммогра~|томограф~|медицинск~ (?:снимк~|изображени~)')],
  'ii-v-obrazovanii-personalnye-pomoshchniki-dlya-ucheby': [words('(?:ИИ|AI)[-‑ ](?:репетитор~|тьютор~)|(?:ИИ|нейросет~) в (?:образовании|школ~)')],
  'ii-v-perevode-i-subtitrah': [words('машинн~ перевод~|субтитр~|(?:ИИ|AI)[-‑ ]перевод~')],
  'ii-v-prognoze-pogody': [words('прогноз~ погоды|предсказ~ погод~|метеоролог~')],
  'ii-v-bespilotnyh-avtomobilyah': [words('беспилотн~ (?:автомобил~|такси|транспорт~|машин~|грузовик~)|роботакси|автопилот~')],
  // Not "белки": the same word means squirrels.
  'ii-v-nauke-predskazanie-struktury-belkov': [words('структур~ белк~|сворачивани~ белк~'), name('AlphaFold')],
};

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const ENDING = /(?:ыми|ими|ого|его|ому|ему|ами|ями|ая|яя|ое|ее|ые|ие|ый|ий|ой|ей|ом|ем|ам|ям|ах|ях|[аяоеыиуюьй])$/iu;

/** Patterns for an entry without MENTIONS: "Токен", "RAG — …", "Название (name)". */
function titlePatterns(title: string): RegExp[] {
  const main = title.split(/\s[—–]\s/)[0];
  const variants = [main.replace(/\([^)]*\)/g, ' '), ...[...main.matchAll(/\(([^)]+)\)/g)].map((match) => match[1])];
  return variants.map((variant) => variant.trim()).filter((variant) => variant.length > 1).map((variant) => {
    if (!/[а-яё]/i.test(variant)) return name(escape(variant).replace(/\s+/g, '[-\\s]'));
    return words(variant.split(/\s+/).map((word) => {
      const stem = word.replace(ENDING, '');
      return stem.length >= 3 && /[а-яё]$/i.test(word) ? `${escape(stem)}\\p{L}{0,3}` : escape(word);
    }).join('\\s+'));
  });
}

const cache = new Map<string, RegExp[]>();
function patterns(entry: any): RegExp[] {
  const key = `${entry.category}/${entry.slug}`;
  if (!cache.has(key)) {
    cache.set(key, MENTIONS[entry.slug]
      ?? (['terms', 'models', 'tools'].includes(entry.category) ? titlePatterns(String(entry.title)) : []));
  }
  return cache.get(key)!;
}

// Code samples and addresses keep their length, so positions stay valid.
const prose = (text: unknown) => String(text || '').replace(/```[\s\S]*?(?:```|$)|`[^`]*`|https?:\/\/\S+/g, (part) => ' '.repeat(part.length));

/** Whether a text names the entry. */
const mentions = (entry: any, text: unknown) => patterns(entry).some((pattern) => prose(text).search(pattern) >= 0);

/**
 * Whether an article is about the entry, not just mentions it in passing: the
 * entry is named in the headline, summary or tags, or in two levels of the text.
 */
export function isAbout(article: any, entry: any): boolean {
  return [article.title, article.original_title, article.summary, ...(article.tags || [])].some((text) => mentions(entry, text))
    || Object.values(article.content || {}).filter((text) => mentions(entry, text)).length >= 2;
}

/** Whether any level of the article names the entry, even once. */
export const isMentioned = (article: any, entry: any): boolean =>
  Object.values(article.content || {}).some((text) => mentions(entry, text));

export interface TextPart { text: string; entry?: any }

/**
 * Split a text so that the first mention of each entry can become a link.
 * Entries that come first win when mentions overlap or there are too many.
 * Guides and cases are left out: no word in a text stands for them.
 */
export function linkMentions(text: string, entries: any[], limit = 5): TextPart[] {
  const clean = prose(text);
  const found: Array<{ start: number; end: number; entry: any }> = [];
  for (const entry of entries) {
    if (found.length >= limit) break;
    if (entry.category === 'guides' || entry.category === 'cases') continue;
    const first = patterns(entry)
      .flatMap((pattern) => [...clean.matchAll(pattern)])
      .map((match) => ({ start: match.index!, end: match.index! + match[0].length, entry }))
      .filter((range) => found.every((other) => range.end <= other.start || range.start >= other.end))
      .sort((a, b) => a.start - b.start)[0];
    if (first) found.push(first);
  }
  const parts: TextPart[] = [];
  let position = 0;
  for (const { start, end, entry } of found.sort((a, b) => a.start - b.start)) {
    if (start > position) parts.push({ text: text.slice(position, start) });
    parts.push({ text: text.slice(start, end), entry });
    position = end;
  }
  if (position < text.length) parts.push({ text: text.slice(position) });
  return parts;
}
