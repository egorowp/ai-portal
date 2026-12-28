/** The route for newcomers (/start/): library articles from simple to complex. */
export interface Part {
  title: string;
  note: string;
  /** "category/slug" of library articles; the ones not published yet are skipped. */
  entries: string[];
  /** Slug of a service comparison that helps in this part. */
  compare?: string;
}

/** The first parts are the basics every newcomer needs; the rest is read by interest. */
export const BASIC_PARTS = 2;

export const PARTS: Part[] = [
  {
    title: 'Что такое ИИ',
    note: 'Понятия, на которых держится всё остальное. Каждое следующее опирается на предыдущее.',
    entries: [
      'terms/iskusstvennyj-intellekt',
      'terms/mashinnoe-obuchenie',
      'terms/nejronnaya-set',
      'terms/generativnyj-ii',
      'terms/bolshaya-yazykovaya-model',
    ],
  },
  {
    title: 'Как пользоваться чат-ботом',
    note: 'Как задать вопрос, почему нейросеть ошибается и чего ей лучше не рассказывать.',
    entries: [
      'terms/prompt',
      'guides/kak-pisat-horoshie-prompty',
      'terms/gallyucinacii-ii',
      'guides/kak-proveryat-otvety-nejroseti',
      'guides/kak-bezopasno-polzovatsya-ii-pomoshchnikami',
    ],
    compare: 'chat-boty',
  },
  {
    title: 'Где ИИ уже работает',
    note: 'Примеры из жизни: тексты, старые фото, учёба, перевод, погода, медицина, транспорт и наука. А ещё подделки, проверка текста и закон.',
    entries: [
      'guides/kak-pisat-teksty-s-nejrosetyu',
      'guides/kak-ozhivit-staroe-foto',
      'cases/ii-v-obrazovanii-personalnye-pomoshchniki-dlya-ucheby',
      'guides/kak-uchitsya-s-nejrosetyu',
      'cases/ii-v-perevode-i-subtitrah',
      'cases/ii-v-prognoze-pogody',
      'cases/ii-v-medicine-analiz-medicinskih-snimkov',
      'cases/ii-v-bespilotnyh-avtomobilyah',
      'cases/ii-v-nauke-predskazanie-struktury-belkov',
      'guides/kak-raspoznat-dipfejk',
      'guides/mozhno-li-verit-proverke-teksta-na-ii',
      'guides/zakon-ob-ii-chto-izmenitsya',
    ],
    compare: 'servisy-dlya-prezentacij',
  },
  {
    title: 'Что умеют чат-боты',
    note: 'Сколько текста они помнят, как работают с картинками и документами и чем от них отличаются агенты.',
    entries: [
      'terms/token',
      'terms/kontekstnoe-okno',
      'terms/multimodalnaya-model',
      'terms/embedding',
      'terms/rag-generaciya-s-poiskom',
      'terms/ii-agent',
      'terms/vajb-koding',
    ],
  },
  {
    title: 'Известные модели',
    note: 'Кто их делает, что они умеют и какие из них можно скачать.',
    entries: [
      'models/alisa-ai',
      'models/gigachat',
      'models/gpt',
      'models/claude',
      'models/gemini',
      'terms/open-source-model',
      'models/deepseek',
      'models/qwen',
      'models/llama',
      'models/mistral',
      'models/whisper',
    ],
  },
  {
    title: 'Как модели учатся',
    note: 'Откуда берутся знания модели и как люди поправляют её поведение.',
    entries: [
      'terms/obuchayushchaya-vyborka',
      'terms/glubokoe-obuchenie',
      'terms/pereobuchenie',
      'terms/obuchenie-s-podkrepleniem',
      'terms/rlhf-obuchenie-s-obratnoj-svyazyu-ot-lyudej',
      'terms/doobuchenie-fine-tuning',
    ],
  },
  {
    title: 'Что внутри нейросетей',
    note: 'Как они разбирают текст, узнают предметы на снимках и рисуют картинки.',
    entries: [
      'terms/obrabotka-estestvennogo-yazyka',
      'terms/mehanizm-vnimaniya',
      'terms/transformer',
      'models/bert',
      'terms/kompyuternoe-zrenie',
      'terms/svertochnaya-nejronnaya-set',
      'terms/diffuzionnaya-model',
      'models/stable-diffusion',
    ],
  },
  {
    title: 'ИИ на своём компьютере',
    note: 'Как запустить нейросеть у себя и что для этого нужно.',
    entries: [
      'terms/inferens',
      'terms/kvantizaciya-modeli',
      'tools/ollama',
      'guides/kak-zapustit-yazykovuyu-model-na-svoem-kompyutere',
      'tools/llama-cpp',
      'tools/comfyui',
    ],
  },
  {
    title: 'Для тех, кто пишет код',
    note: 'От первой обученной модели до инструментов разработчика. Понадобится Python.',
    entries: [
      'tools/jupyter-notebook',
      'tools/google-colab',
      'tools/scikit-learn',
      'guides/kak-obuchit-svoyu-pervuyu-model-mashinnogo-obucheniya',
      'tools/pytorch',
      'tools/hugging-face-transformers',
      'guides/kak-ustroeno-doobuchenie-modeli-metodom-lora',
      'tools/langchain',
      'tools/vllm',
    ],
  },
];
