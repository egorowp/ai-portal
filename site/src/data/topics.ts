/**
 * Topics of the news. Tags are written by a model and differ in language and
 * spelling, so each topic lists the tags that belong to it. A new tag in Latin
 * letters makes no topic until it is added here; a Russian one does.
 */
export interface Topic { slug: string; label: string }

const TOPICS: Array<Topic & { tags: string[] }> = [
  { slug: 'yazykovye-modeli', label: 'Языковые модели', tags: ['LLM', 'языковые модели', 'большие языковые модели', 'large language models', 'text-generation', 'conversational', 'llm-tools', 'NLP', 'обработка естественного языка'] },
  { slug: 'mashinnoe-obuchenie', label: 'Машинное обучение', tags: ['машинное обучение', 'machine learning', 'ML', 'machine learning theory', 'deep learning', 'глубокое обучение', 'neural networks', 'нейросети', 'transfer learning', 'Data Science', 'scikit-learn', 'PyTorch', 'TensorFlow', 'KNIME'] },
  { slug: 'otkrytyj-kod', label: 'Открытый код', tags: ['open-source', 'открытый код'] },
  { slug: 'ii-agenty', label: 'ИИ-агенты', tags: ['agents', 'agent', 'AI agents', 'agentic AI', 'ИИ-агенты', 'агенты', 'мультиагентные системы', 'мультимодальные агенты', 'MCP', 'AI-assistant', 'desktop-automation'] },
  { slug: 'kompyuternoe-zrenie', label: 'Компьютерное зрение', tags: ['компьютерное зрение', 'computer vision', 'object detection', 'video analysis', 'camera geometry'] },
  { slug: 'multimodalnye-modeli', label: 'Мультимодальные модели', tags: ['мультимодальные модели', 'multimodal', 'image-text-to-text', 'VLM', 'CLIP', 'dual-encoder', 'мультимодальные агенты'] },
  { slug: 'kartinki-i-video', label: 'Картинки и видео', tags: ['image generation', 'video generation', 'text-to-image', 'text-to-video', 'генерация изображений', 'генерация видео', 'Diffusion', 'Diffusion Models', 'DiT', '3D animation', 'vector graphics', 'comic'] },
  { slug: 'obuchenie-s-podkrepleniem', label: 'Обучение с подкреплением', tags: ['обучение с подкреплением', 'reinforcement learning', 'RLVR', 'GRPO'] },
  { slug: 'programmirovanie', label: 'Программирование', tags: ['программирование', 'programming', 'coding', 'code generation', 'генерация кода', 'Rust', 'Python', 'TypeScript', 'JavaScript'] },
  { slug: 'ii-na-svoem-kompyutere', label: 'ИИ на своём компьютере', tags: ['gguf', 'llama.cpp', 'local inference', 'edge-ai', 'apple-silicon', 'offline-ai', 'ollama', 'локальные модели'] },
  { slug: 'golosovye-pomoshchniki', label: 'Голосовые помощники', tags: ['voice-assistant', 'voice-interface', 'голосовые помощники', 'speech recognition', 'распознавание речи'] },
  { slug: 'robototehnika', label: 'Робототехника', tags: ['робототехника', 'robotics', 'manipulation', 'cross-embodiment'] },
  { slug: 'bezopasnost', label: 'Безопасность', tags: ['безопасность', 'безопасность ИИ', 'security', 'AI safety', 'OWASP', 'fake detection'] },
  { slug: 'obrazovanie', label: 'Образование', tags: ['образование', 'education', 'knowledge-base'] },
  { slug: 'kosmos', label: 'Космос', tags: ['космос', 'space', 'спутники', 'Apollo 8'] },
  { slug: 'optimizaciya', label: 'Оптимизация моделей', tags: ['оптимизация', 'оптимизация нейросетей', 'speculative-decoding', 'mixed-precision', 'Feature Caching', 'Memory Efficiency', 'Token Efficiency', 'квантизация', 'quantization'] },
  { slug: 'claude', label: 'Claude', tags: ['Claude'] },
];

/** Addresses topics had when they were named after raw tags. */
export const MOVED_TOPICS: Record<string, string> = {
  llm: 'yazykovye-modeli', 'text-generation': 'yazykovye-modeli', transformers: 'yazykovye-modeli', multilingual: 'yazykovye-modeli',
  'machine-learning': 'mashinnoe-obuchenie', 'машинное-обучение': 'mashinnoe-obuchenie',
  opensource: 'otkrytyj-kod', mcp: 'ii-agenty', rust: 'programmirovanie', gguf: 'ii-na-svoem-kompyutere',
  'computer-vision': 'kompyuternoe-zrenie', 'компьютерное-зрение': 'kompyuternoe-zrenie',
  'image-text-to-text': 'multimodalnye-modeli', 'reinforcement-learning': 'obuchenie-s-podkrepleniem',
  'образование': 'obrazovanie', 'космос': 'kosmos', 'оптимизация': 'optimizaciya',
};

/** "Open Source", "open-source" and "OpenSource" are one tag. */
const tagKey = (tag: string): string => tag.toLowerCase().replace(/ё/g, 'е').replace(/[^\p{L}\p{N}]+/gu, '');

/** URL-safe slug that keeps Cyrillic letters. */
export const tagSlug = (tag: string): string => tag.trim().toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '');

const byTag = new Map<string, Topic[]>();
for (const { tags, slug, label } of TOPICS) {
  for (const key of new Set(tags.map(tagKey))) byTag.set(key, [...(byTag.get(key) || []), { slug, label }]);
}

// These words are on almost every card and do not describe a topic.
const GENERIC = new Set(['ии', 'искусственныйинтеллект', 'модели', 'новости', 'исследование', 'исследования']);

/** Topics of an article with these tags, without repeats. */
export function topicsOf(tags: unknown): Topic[] {
  const found = new Map<string, Topic>();
  for (const tag of Array.isArray(tags) ? tags : []) {
    if (typeof tag !== 'string') continue;
    const key = tagKey(tag);
    const known = byTag.get(key);
    if (known) known.forEach((topic) => found.set(topic.slug, topic));
    else if (/[а-я]/.test(key) && !GENERIC.has(key)) {
      const label = tag.trim();
      // One address for every spelling of the tag.
      const slug = tagSlug(tag.replace(/ё/gi, 'е'));
      found.set(slug, { slug, label: label[0].toUpperCase() + label.slice(1) });
    }
  }
  return [...found.values()];
}
