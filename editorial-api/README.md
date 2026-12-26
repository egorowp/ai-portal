# AI Portal Editorial API

Cloudflare Worker for the editorial dashboard at `https://aiponyatno.ru/editorial/`.

The Worker uses personal editor logins and short-lived HMAC-signed bearer sessions. It stores article JSON in the GitHub repository and uses the GitHub Contents API for edits. The GitHub token is never exposed to the browser.

## Cloudflare configuration

Worker name: `ai-portal-editorial-api`

The Worker can use its `workers.dev` address; a custom domain is not required.

### Variables

The following non-secret variables are configured in `wrangler.toml`:

- `GITHUB_OWNER = "egorowp"`
- `GITHUB_REPO = "ai-portal"`
- `GITHUB_BRANCH = "main"`
- `GITHUB_CONTENT_DIR = "data/news"`
- `ALLOWED_ORIGIN = "https://aiponyatno.ru,https://egorowp.github.io"` — comma-separated list of site origins

### Secrets

Configure these in Cloudflare Workers & Pages → `ai-portal-editorial-api` → Settings → Variables and Secrets:

- `GITHUB_TOKEN` — GitHub fine-grained token limited to this repository with Contents read/write.
- `EDITOR_ACCOUNTS` — personal editor accounts (JSON, see below).
- `SESSION_SECRET` — random signing secret, at least 32 characters.
- `EDITORIAL_ADMIN_PASSWORD` — legacy shared password. Used only while `EDITOR_ACCOUNTS` is not set; delete it after switching to personal accounts.

### Editor accounts

Every editor signs in with their own login. Their login and name are written to `review.history` (`actor`, `actor_name`) and to the Git commit message; if an `email` is set, it also becomes the Git commit author.

Create an entry for each editor (the password is typed without echo and never stored in plain text):

```powershell
cd editorial-api
npm run hash-password -- anna "Анна" anna@example.com
```

Combine the entries into one JSON object and store it as a secret:

```json
{
  "anna":  { "name": "Анна",  "email": "anna@example.com", "hash": "pbkdf2-sha256$100000$..." },
  "ivan":  { "name": "Иван",  "hash": "pbkdf2-sha256$100000$..." }
}
```

Save the JSON to a file and upload it from that file, then delete the file. Do not paste multi-line JSON at the wrangler prompt: it is cut at the first line break.

```powershell
Get-Content accounts.json -Raw | npx wrangler secret put EDITOR_ACCOUNTS
Remove-Item accounts.json
```

If the secret is malformed, sign-in answers 503 "the editor accounts configuration (EDITOR_ACCOUNTS) is invalid", and `/health` reports `authConfigured: false` with `authError`. The exact reason (invalid JSON, truncated value, a bad login or hash) is written to the Worker log; watch it with `npx wrangler tail`. Entries that are invalid are skipped with a warning in the same log.

To remove an editor, delete their entry and update the secret: their open sessions stop working immediately. To change a password, generate a new hash for the same login.

Do not put secret values in Git, Astro variables, or browser code.

## Deploy

From this directory:

```powershell
npm ci
npm run typecheck
npx wrangler login
npx wrangler deploy
```

Deploying updates the existing Worker named `ai-portal-editorial-api`. Existing dashboard Secrets remain attached to that Worker. Confirm that all three Secrets exist before deploying.

## GitHub Pages configuration

In GitHub → Settings → Secrets and variables → Actions → Variables, set:

`PUBLIC_EDITORIAL_API_URL=https://ai-portal-editorial-api.ip-anna-fomenko.workers.dev`

The value is public by design; it is only the API base URL.

The Pages workflow passes this variable to Astro during build. After pushing changes to `site/**`, GitHub Actions rebuilds and deploys the site.

## Login and session

- `POST /api/login` accepts `{ "login": "...", "password": "..." }` (with the legacy shared password, `login` may be omitted).
- Successful login returns a signed bearer token valid for 8 hours.
- The frontend keeps the token in `sessionStorage` and sends it as `Authorization: Bearer ...`.
- `GET /api/session` checks the current token and returns the signed-in editor.
- `GET /health` reports Worker and configuration status.

Login attempts are limited in two layers. The `LOGIN_LIMITER` binding in `wrangler.toml` uses [Cloudflare Rate Limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/) to allow at most 10 `POST /api/login` requests per minute per IP across Worker instances (it needs Wrangler 4.36 or later, which `package.json` pins). On top of that, an in-memory counter locks an IP out for 15 minutes after 5 failed attempts within one Worker isolate. Do not rely on CORS as authentication; all protected API routes verify the signed session.

## Tests

```bash
npm ci
npm test        # node:test via tsx: review rules, file paths, sessions, login limits
npm run typecheck
```

CI runs both on every pull request.

## API routes

- `GET /api/articles?status=review|revision|approved|rejected|published|all`
- `GET /api/articles/:filename`
- `GET /api/articles/:filename/history`
- `GET /api/articles/:filename/diff?commit=...`
- `PUT /api/articles/:filename` — save editable fields (`title`, `summary`, `content.kids/general/pro`, `tags`).
- `POST /api/articles/:filename/approve`
- `POST /api/articles/:filename/revision` — comment required.
- `POST /api/articles/:filename/reject` — comment required.
- `POST /api/articles/:filename/restore` — restore a commit in that file's history as a new commit.

All write operations require the current GitHub file SHA. A stale SHA returns HTTP 409 instead of overwriting newer edits. Every editorial action adds an event to `review.history` and creates a Git commit.

## Editorial lifecycle

- `review`: awaiting editorial review.
- `revision`: returned for corrections.
- `approved`: approved and included in the next Pages build.
- `published`: Pages deployment succeeded; the Pages workflow changes `approved` to `published` after deployment.
- `rejected`: declined and excluded from public pages.

The AI Agent creates generated articles as `review`. Public Astro pages should only include `approved` and `published` records.
