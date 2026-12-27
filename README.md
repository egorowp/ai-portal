# AI Portal

Бесплатный русскоязычный портал об искусственном интеллекте. Архитектура первой версии: static-first, Git-as-database, Python agent, Astro и GitHub Actions.

## Что уже работает

- Сбор материалов из Hacker News, arXiv, GitHub и Hugging Face.
- Нормализация и дедупликация по URL.
- Сохранение карточек источников в `data/inbox/`.
- Генерация трёх уровней материала через единый AI Provider Manager: Gemini, Groq, OpenRouter и Cloudflare Workers AI.
- Без API-ключа материалы остаются в `review`, а не публикуются автоматически.
- Astro отображает материалы из `data/news/` и страницы разделов.
- GitHub Actions запускает сборщик по расписанию и собирает сайт.

## 1. Создать GitHub-репозиторий

1. Откройте https://github.com/new
2. Repository name: `ai-portal`
3. Выберите **Public** (GitHub Actions для публичного репозитория удобен для бесплатного MVP).
4. Не добавляйте README, `.gitignore` и License — они уже есть в проекте.
5. Создайте репозиторий.

## 2. Загрузить проект

Распакуйте архив, откройте терминал в папке `ai-portal` и выполните:

```bash
git init
git add .
git commit -m "Initial AI Portal scaffold"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/ai-portal.git
git push -u origin main
```

Замените `YOUR_GITHUB_USERNAME` на свой GitHub username.

## 3. Настроить AI-провайдеры

Агент использует OpenAI-compatible Chat Completions API. Провайдеры вызываются в порядке `AI_PROVIDER_ORDER`; при временной ошибке, недоступности или некорректном JSON ответе агент пробует следующий провайдер.

Добавьте ключи в `Settings → Secrets and variables → Actions → Secrets`:

- `GEMINI_API_KEY` — Google AI Studio.
- `GROQ_API_KEY` — Groq.
- `OPENROUTER_API_KEY` — OpenRouter.
- `CLOUDFLARE_API_TOKEN` — Cloudflare API token с доступом Workers AI.
- `CLOUDFLARE_ACCOUNT_ID` — Cloudflare Account ID (Secret или Actions Variable).

Необязательные настройки в `Settings → Secrets and variables → Actions → Variables`:

| Variable | Default                             |
|---|-------------------------------------|
| `AI_PROVIDER_ORDER` | `gemini,groq,openrouter,cloudflare` |
| `GEMINI_MODEL` | `gemini-3.8-flash`                  |
| `GROQ_MODEL` | `openai/gpt-oss-120b`               |
| `OPENROUTER_MODEL` | `openrouter/free`                   |
| `CLOUDFLARE_MODEL` | `@cf/meta/llama-3.1-8b-instruct`    |
| `AI_MAX_GENERATIONS_PER_RUN` | `6`                                 |
| `AI_MAX_RETRIES` | `1`                                 |
| `AI_TIMEOUT_SECONDS` | `90`                                |
| `AI_GEMINI_MAX_REQUESTS` | `12`                                |
| `AI_GROQ_MAX_REQUESTS` | `12`                                |
| `AI_OPENROUTER_MAX_REQUESTS` | `12`                                |
| `AI_CLOUDFLARE_MAX_REQUESTS` | `12`                                |

Если Variable не создана, код использует значение по умолчанию. Достаточно настроить только один API-ключ; остальные провайдеры без ключей автоматически пропускаются.

**Важно о бесплатности:** бесплатные тарифы, лимиты и доступность моделей меняются. OpenRouter `openrouter/free` маршрутизирует запросы только на бесплатные модели; для остальных провайдеров проверьте стоимость выбранной модели и условия аккаунта. Наличие API-ключа само по себе не гарантирует нулевую стоимость. Установите бюджет/ограничения у провайдера, если они доступны.

Очередь `data/inbox/` ранжируется так: половина веса — свежесть (вдвое меньше каждые `INBOX_FRESHNESS_HALF_LIFE_HOURS`, по умолчанию 48 часов), половина — популярность у источника (очки Hacker News, звёзды GitHub, лайки Hugging Face; у arXiv нейтральное значение). Источники идут по очереди, чтобы дневной лимит генераций не уходил целиком одному источнику. Карточки старше `INBOX_MAX_AGE_DAYS` (по умолчанию 14 дней) и карточки, где текста источника меньше `INBOX_MIN_DESCRIPTION_CHARS` (по умолчанию 60 символов; ссылки с Hacker News без текста допускаются), удаляются из очереди при каждом запуске.

Фильтры источников:

- **GitHub** — новые репозитории (созданы за последние `GITHUB_CREATED_WITHIN_DAYS`, по умолчанию 14 дней) с темами из `config/sources.json` (`llm`, `ai-agents`, `machine-learning`, `generative-ai`) и не меньше `GITHUB_MIN_STARS` звёзд (50), лучшие по звёздам.
- **Hugging Face** — общий список трендов, модели с `HF_MIN_LIKES` лайками и больше (20).
- **arXiv** — свежие статьи из категорий cs.AI, cs.CL, cs.LG, cs.CV.
- **Hacker News** — истории от `HN_MIN_POINTS` очков (20), в заголовке или тексте которых есть упоминание ИИ.
- **Ленты** (`feeds` в `config/sources.json`) — блоги OpenAI, Google DeepMind, Google Research, Hugging Face, Mistral AI, BAIR, новости Китая (Pandaily) и Кореи (Korea.net, раздел Sci/Tech) на английском и русскоязычные хабы Хабра «Искусственный интеллект» и «Машинное обучение». У каждой ленты есть `priority` (0–100), он заменяет популярность при ранжировании; ленту можно выключить через `"enabled": false`. `"ai_only": true` оставляет только новости с упоминанием ИИ; `max_items` считается после этого отбора. Ошибка одной ленты не мешает остальным.
- Для GitHub и Hugging Face отсекаются портфолио, курсовые и домашние задания, профили, учебные коды курсов и пиратские сборки (`is_junk` в `agent/main.py`).

Модель пишет русский заголовок `title`: ответ без русского заголовка не принимается, и агент пробует следующий провайдер. Заголовок источника сохраняется в `original_title`, а адрес страницы (`slug`) по-прежнему строится из него; русский заголовок записывается латиницей. Русские заголовки с Хабра остаются как есть. Краткое содержание и все три версии текста тоже должны быть на русском: ответ, где в любом из них латиницы больше, чем кириллицы (без ссылок и кода), не принимается. То же правило действует для библиотеки.

Модель дополнительно возвращает `fact_check` — утверждения, которые редактор должен сверить с первоисточником (показываются в редакторской панели), и может отказаться от материала (`worth_publishing: false`) — такая карточка удаляется из очереди и не попадает к редакторам.

Перед генерацией агент открывает страницу источника (`agent/source_text.py`) и пишет по её тексту, а не по анонсу. Для GitHub, arXiv и Википедии используются их API. Агент соблюдает `robots.txt` и пропускает страницы с пометкой `noai`. Текст источника уходит только в запрос к модели и в репозитории не хранится. Если страница не открылась, новость пишется коротко по анонсу, а редактор видит об этом пометку; если нет и анонса, материал остаётся в очереди.

Готовый черновик проходит вторую проверку (`agent/self_check.py`): модель сверяет его с источником и правит русский язык заменой отдельных предложений. Программа отдельно ищет цифры, которых нет в источнике (`agent/number_check.py`), и типичные языковые ошибки. Всё, что исправить не удалось, попадает первым в список «Проверить по первоисточнику» в редакторской панели. Материал не отклоняется: решает редактор.

На каждый материал уходит два запроса к модели. Бесплатный Groq пропускает около 8000 токенов в минуту, поэтому источник обрезается, а агент делает паузы. Лимит меняется переменной окружения `AI_GROQ_TOKENS_PER_MINUTE` (0 — без пауз).

Проверить агента без публикации: `Actions → AI Content Agent → Run workflow`, выбрать ветку и включить «Пробный запуск». Тексты появятся в журнале шага «Show the texts of a trial run», в репозиторий и Telegram ничего не уйдёт.

Агент повторно обрабатывает элементы `data/inbox/` после наступления `retry_after`. Число попыток ограничено `INBOX_MAX_ATTEMPTS` (по умолчанию 8). Неуспешные материалы не публикуются автоматически и остаются на проверке.

Важно: передавайте моделям только общедоступные материалы, которые допустимо отправлять стороннему API. Не отправляйте приватные данные.

## 4. Локальный запуск агента

Требуется Python 3.11+.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

python -m agent.main
```

Без настроенных AI API-ключей агент соберёт источники в `data/inbox/`.
Если настроен хотя бы один ключ, агент попробует сформировать три редакции и сохранит результат в `data/news/` со статусом `review` — автоматическая публикация выключена.

## 5. Локальный запуск сайта

Требуется Node.js 20+.

```bash
cd site
npm install
npm run dev
```

Откройте адрес, который покажет Astro (обычно http://localhost:4321).

Сборка:

```bash
npm run build
```

## 6. Включить GitHub Actions

После push откройте вкладку `Actions` репозитория и разрешите запуск workflows, если GitHub попросит подтверждение.

- `agent.yml` — ежедневно собирает новые материалы и коммитит результат.
- `pages.yml` — собирает Astro и публикует сайт в GitHub Pages.
- `ci.yml` — на каждый PR и push в `main` запускает тесты агента, проверку типов Editorial API и сборку сайта.

В настройках репозитория: `Settings → Pages → Build and deployment → Source: GitHub Actions`.

В `Settings → Secrets and variables → Actions` добавьте ключи нужных AI-провайдеров (см. раздел 3).
Расписание workflow задано в UTC. Ручной запуск доступен через `Actions → Run workflow`.

## 7. Что входит в модель данных

Каждый материал — JSON-файл с полями:
- `id`, `slug`, `title`, `url`, `source`, `published_at`
- `original_title` — заголовок первоисточника, если агент написал вместо него русский
- `summary`, `content.kids`, `content.general`, `content.pro`
- `tags`, `status`, `created_at`

Редакционные статусы: `review`, `revision`, `approved`, `published`, `rejected`. AI Agent создаёт статьи в `review`; публичная сборка включает только `approved` и `published`.

## 8. Текущие ограничения MVP

- Сборщики используют публичные API/ленты и могут столкнуться с rate limits.
- Git — хранилище контента, а не полноценная база данных. Не сохраняйте полные копии чужих статей.
- Проверяйте права на использование текстов, изображений и логотипов источников.
- Контент, созданный ИИ, требует редакционной проверки, особенно факты, цифры и выводы.
- Для продакшена добавьте мониторинг, тесты качества, политику исправлений и процедуру удаления материалов.

## Структура

```text
agent/                 Python-агент
config/                настройки источников
data/inbox/            собранные исходные карточки
data/news/             подготовленные публикации
data/library/          база знаний: <категория>/<slug>.json со status, summary и content.kids/general/pro
site/                  Astro frontend
.github/workflows/     автоматизация GitHub Actions
```

## 9. Редакторская панель

В проект добавлен редакционный модуль:

- `site/src/pages/editorial/index.astro` — интерфейс очереди и редактор трёх версий материала («Просто», «Понятно», «Подробно»).
- `editorial-api/` — Cloudflare Worker, который проверяет Cloudflare Access JWT и работает с GitHub Contents API.
- `data/news/*.json` — источник истины для статей, статусов и структурированной истории решений.
- `.github/workflows/pages.yml` — сборка и публикация Astro; после успешного deployment переводит `approved` в `published`.
- `.github/workflows/agent.yml` — запуск AI Agent по расписанию и вручную.

### Статусы

`review` → ожидает проверки; `revision` → отправлено на доработку; `approved` → одобрено и включается в следующую сборку; `published` → Pages deployment прошёл успешно; `rejected` → отклонено.

### Настройка Editorial API

Полная инструкция по Worker, учётным записям редакторов, GitHub token и переменной `PUBLIC_EDITORIAL_API_URL` находится в [`editorial-api/README.md`](editorial-api/README.md).

Коротко:

1. Разверните Worker (`npx wrangler deploy` в `editorial-api/`).
2. Передайте Worker secret `GITHUB_TOKEN` (fine-grained token только для этого репозитория, Contents read/write) и `SESSION_SECRET` (не короче 32 символов).
3. Для каждого редактора выполните `npm run hash-password -- <логин> "<Имя>"` и сохраните объединённый JSON как secret `EDITOR_ACCOUNTS`.
4. В GitHub Actions Variables добавьте `PUBLIC_EDITORIAL_API_URL` с адресом Worker.
5. Запустите Pages workflow повторно, чтобы собрать интерфейс с правильным API URL.

**Не добавляйте GitHub token в `site/`, `PUBLIC_*` variables, исходники браузера или репозиторий.** Он должен существовать только как Cloudflare Worker Secret.

### Editorial API endpoints

- `GET /api/articles?status=review|revision|all`
- `GET /api/articles/:filename`
- `GET /api/articles/:filename/history`
- `GET /api/articles/:filename/diff?commit=...`
- `PUT /api/articles/:filename`
- `POST /api/articles/:filename/approve`
- `POST /api/articles/:filename/revision`
- `POST /api/articles/:filename/reject`
- `POST /api/articles/:filename/restore`

Каждое сохранение создаёт Git commit и запись в `review.history`. Для защиты от параллельного редактирования используется SHA файла; устаревшая версия получает HTTP 409. Восстановление старой версии создаёт новый commit, не переписывая Git history.

### Библиотека

`python -m agent.library` пишет статьи библиотеки по темам из `config/library_topics.json` (термины, модели, инструменты, руководства, кейсы): до `LIBRARY_MAX_PER_RUN` статей за запуск (по умолчанию 2), со статусом `review` в `data/library/<категория>/<slug>.json`. Источники для темы перечислены в `config/library_sources.json`; если темы там нет, агент ищет статью в Википедии. Тема, у которой не открылся ни один источник, ждёт следующего запуска. Какие источники открываются, показывает `python -m agent.library --check-sources`. Темы, для которых файл уже есть в любом статусе (в том числе отклонённый), пропускаются. Шаг запускается в `agent.yml` после сбора новостей; его ошибка не отменяет коммит новостей.

В редакторской панели переключатель «Новости / Библиотека» над очередью. После одобрения статья библиотеки публикуется так же, как новость. Чтобы добавить темы, допишите их в `config/library_topics.json`, а источники — в `config/library_sources.json`.

### Поиск, RSS и SEO

- `/search/` — поиск по новостям и библиотеке в браузере, без сервера; индекс собирается при сборке сайта (`/search-index.json`).
- `/rss.xml` — 50 последних опубликованных новостей; ссылка на ленту есть в `<head>` каждой страницы.
- Новости и библиотека связываются сами при сборке (`site/src/data/links.ts`): в тексте новости первое упоминание термина, модели или инструмента становится ссылкой, рядом показаны подходящие статьи, а в статье библиотеки — свежие новости по теме. Ссылки ведут только на опубликованные страницы. Новые термины, модели и инструменты находятся по названию; для новых руководств и кейсов и для слов с несколькими значениями добавьте строку в `MENTIONS`.
- Каждая страница получает canonical, описание, Open Graph и Twitter-карточку (картинка `site/public/og-default.png`); новости и статьи библиотеки — разметку Schema.org (`NewsArticle` / `Article`). Редакторская панель закрыта от индексации и исключена из sitemap.
- `robots.txt` указывает поисковикам на `sitemap-index.xml`. В sitemap у материалов с известной датой публикации на сайте стоит `lastmod`.
- Права на сайт подтверждают код Google в `site/src/data/verification.ts` и файлы `google*.html` и `yandex_*.html` в `site/public/`. Не удаляйте их: Google и Яндекс проверяют их повторно.

### Telegram-канал

После каждого успешного деплоя `pages.yml` публикует в канал только что опубликованные новости и статьи библиотеки: заголовок, краткое содержание и ссылку. Анонсы приходят подписчикам без звука, а материал, который отредактировали и одобрили повторно, второй раз не анонсируется. Дайджест уходит в канал со звуком, когда его страница открылась на сайте. Тексты сообщений собирает `agent/channel.py`; посмотреть без отправки: `python -m agent.channel digest latest --dry-run`.

1. Создайте канал и добавьте того же бота, что присылает сводки (`TELEGRAM_BOT_TOKEN`), администратором с правом публикации.
2. В `Settings → Secrets and variables → Actions → Variables` добавьте `TELEGRAM_CHANNEL_ID`: `@имя_канала` для публичного канала или числовой id вида `-100…` для закрытого.

Без этой переменной шаг пропускается. Для публичного канала ссылка на него появится внизу сайта после следующего деплоя.

Чтобы проверить канал или отправить пропущенный выпуск: `Actions → Weekly digest → Run workflow`, отметьте «Отправить последний готовый дайджест в Telegram-канал ещё раз».

### Проверки качества

- `python -m agent.validate_data` проверяет все JSON-файлы в `data/` (обязательные поля, статусы, три версии текста у готовых материалов, причины отклонения, совпадение slug и имени файла, уникальность адресов опубликованных новостей). CI запускает проверку на каждый PR и push в `main`.
- `cd editorial-api && npm test` — тесты Editorial API: правила редактуры и причин отклонения, пути к файлам, сессии и ограничение попыток входа.
- Вход в редакторку ограничен Cloudflare Rate Limiting (10 попыток в минуту с одного IP) и блокировкой IP на 15 минут после 5 неудачных попыток.

### Адрес сайта

Сайт открывается по адресу из `Settings → Pages → Custom domain` (`aiponyatno.ru`). Сборка, анонсы в Telegram, дайджест и сводка редакторам берут его из настроек GitHub Pages. После смены домена запустите `Actions → Deploy AI Portal → Run workflow`, добавьте новый адрес в `ALLOWED_ORIGIN` (`editorial-api/wrangler.toml`), разверните Worker и замените токен аналитики: он привязан к домену.

### Аналитика

Сайт подключает [Cloudflare Web Analytics](https://developers.cloudflare.com/web-analytics/) (без cookies), только если задана Actions Variable `PUBLIC_CF_ANALYTICS_TOKEN`: в панели Cloudflare откройте Web Analytics → Add a site, укажите `aiponyatno.ru`, выберите ручную установку и скопируйте токен из сниппета. Редакторская панель не отслеживается.

### Еженедельный дайджест

`.github/workflows/digest.yml` по понедельникам в 06:00 UTC запускает `python -m agent.digest`: до `DIGEST_SIZE` (7) лучших опубликованных новостей прошедшей недели (свежесть + популярность) и новые статьи библиотеки сохраняются в `data/digests/<год>-W<неделя>.json`, публикуются на сайте (`/digest/`) и уходят в Telegram-канал, если задан `TELEGRAM_CHANNEL_ID`. Неделя, где меньше `DIGEST_MIN_ITEMS` (3) материалов, пропускается. `/digest/rss.xml` содержит каждый выпуск целиком и подходит для сервисов рассылки по RSS (RSS-to-email). Посмотреть выпуск без записи: `python -m agent.digest --dry-run`.

### Причины отклонения

При отклонении редактор выбирает причину: личный или учебный проект, нет содержания, не про ИИ, неинтересно читателям, дубль, фактические ошибки, реклама или пиратство, другое (для «другое» нужен комментарий). Причина сохраняется в `review.reject_reason` и в истории. Сводка причин по источникам печатается после каждого запуска агента (`python -m agent.report`) и помогает настраивать фильтры источников.

После изменения Worker его нужно развернуть заново: `cd editorial-api && npx wrangler deploy`.

### Уведомления в Telegram

После запуска агента редакторы получают сообщение со списком новых материалов на проверке, а при ошибке запуска — ссылку на лог.

1. Создайте бота у @BotFather и скопируйте токен.
2. Добавьте бота в чат редакции (или напишите ему сами) и узнайте `chat_id`, например через `https://api.telegram.org/bot<токен>/getUpdates`.
3. В `Settings → Secrets and variables → Actions → Secrets` добавьте `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID`.
4. Необязательно: Variable `TELEGRAM_NOTIFY_ALWAYS=true` — присылать сводку, даже если новых материалов нет.

Без этих секретов шаг просто печатает сводку в лог.

### Circuit Breaker AI providers

В AI Provider Manager добавлен простой circuit breaker: после двух последовательных временных ошибок провайдер пропускается до конца текущего запуска Agent. Настройка: `AI_CIRCUIT_BREAKER_THRESHOLD` (по умолчанию `2`). Успешный HTTP-ответ сбрасывает серию транспортных ошибок.


## Редакторская панель

Редакторская панель доступна по адресу:

`https://aiponyatno.ru/editorial/`

Она использует отдельный Cloudflare Worker из каталога `editorial-api/`. Worker хранит GitHub token только на сервере и предоставляет каждому редактору личный вход (логин и пароль), подписанную сессию на 8 часов, редактирование Kids / General / Pro, редакционные решения, историю, сравнение и восстановление версий.

Перед публикацией сайта задайте GitHub Actions Variable:

`PUBLIC_EDITORIAL_API_URL=https://ai-portal-editorial-api.ip-anna-fomenko.workers.dev`

Для обновления Worker откройте `editorial-api/README.md`. Не добавляйте `GITHUB_TOKEN`, `EDITOR_ACCOUNTS` или `SESSION_SECRET` в репозиторий.
