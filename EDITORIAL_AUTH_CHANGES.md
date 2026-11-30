# Что изменено в Editorial Review

## Авторизация
- Cloudflare Access JWT удалён из редакторского API.
- Добавлен вход по `EDITORIAL_ADMIN_PASSWORD`.
- Добавлена HMAC-SHA256 подпись сессии через `SESSION_SECRET`, срок действия — 8 часов.
- Все маршруты статей требуют Bearer token.
- Токен хранится в `sessionStorage` браузера.
- Добавлена базовая защита от частых попыток входа в пределах одного экземпляра Worker. Для production дополнительно настройте Cloudflare Rate Limiting.

## Интерфейс
- Добавлена форма входа.
- Добавлена проверка сессии при открытии страницы.
- Добавлена кнопка выхода.
- Все запросы отправляют `Authorization: Bearer ...`.
- Убраны cookie credentials; CORS разрешает только `https://egorowp.github.io`.

## API
- Сохранены редакционные операции, GitHub SHA conflict check, история, diff и restore.
- Добавлен `GET /health`.
- Добавлены `POST /api/login` и `GET /api/session`.
- В `wrangler.toml` удалены незаполненные переменные Cloudflare Access.

## Проверки
- JSON-файлы архива: 87, все корректно разбираются.
- YAML workflow-файлы: синтаксис проверен.
- TypeScript Worker: статическая проверка прошла на стандартных WebWorker/DOM типах.
- TypeScript клиентского скрипта редакторской страницы: проверка прошла.
- Полная сборка Astro и официальный `npm run typecheck` не выполнены: зависимости npm не удалось полностью установить в среде проверки.
- Python unit tests не выполнены: в среде проверки отсутствует пакет `openai`.

## Перед развёртыванием
1. Убедитесь, что в Cloudflare у Worker `ai-portal-editorial-api` существуют Secrets:
   - `GITHUB_TOKEN`
   - `EDITORIAL_ADMIN_PASSWORD`
   - `SESSION_SECRET` (не менее 32 символов)
2. В `editorial-api/` выполните `npm ci`, `npm run typecheck`, `npx wrangler login`, `npx wrangler deploy`.
3. В GitHub Actions Variables задайте:
   `PUBLIC_EDITORIAL_API_URL=https://ai-portal-editorial-api.ip-anna-fomenko.workers.dev`
4. Отправьте изменения репозитория в `main`, чтобы GitHub Pages пересобрал Astro-сайт.
5. Проверьте `/health`, затем откройте `/ai-portal/editorial/` и войдите паролем редактора.

Секреты не добавляйте в файлы проекта и не присылайте в чат.
