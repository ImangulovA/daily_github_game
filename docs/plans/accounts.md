# Accounts: one sign-in, game history on every device

Status: APPROVED with the decisions in section 0 (2026-12-04). Implementation started.
Scope: every daily game on `imangulov.uk` plus the hub (site root `/`).

**Primary domain: `imangulov.uk`** (bought 2026-12-04, Cloudflare). It is a
Worker proxying the GitHub Pages site; `imangulova.github.io` stays up only for
the one-time progress move (`migrate.js`) and is NOT an origin accounts work on.
Everything below that says "the origin" means `https://imangulov.uk`.

## 0. DECISIONS (Amal, 2026-12-04) — these OVERRIDE anything below

1. Providers v1: **Google + email magic link**. No Yandex, no passkey, no Telegram in v1.
2. Email is in v1. Mail API: Resend (pluggable sender; `MAIL_MODE=log` for dev
   prints the link instead of sending). Amal must create the Resend account and
   add its DNS records on imangulov.uk; until then email runs in `log` mode.
3. Worker `games-accounts` + D1 `games-accounts` on the same Cloudflare account
   as the stats Workers and the imangulov-uk proxy. Code in
   `personal_projects/games-accounts/` (own git repo).
4. Header: a circle with the first letter of the name; click -> menu
   («Вошли как …», «Личный кабинет», «Выйти»). Signed out: «Войти».
   **Personal cabinet** page `https://imangulov.uk/account/` (file
   `ImangulovA.github.io/account/index.html`, plain JS like the hub) with short
   stats per game (played, finished/won, current streak, best streak, last
   played), sign-in methods, devices (sessions, revoke), export, sign out,
   delete account.
5. **Same origin, cookie session.** The API lives at `https://imangulov.uk/api/*`.
   The proxy Worker `imangulov-uk` forwards `/api/*` to `games-accounts` through
   a Service Binding (`ACCOUNTS`); everything else is proxied to Pages as now.
   Consequences (replace sections 2.2, 3, 4.1, 6.2 CORS, 7 config, 8 token risk):
   - Session = cookie `acct=<token>`; `HttpOnly; Secure; SameSite=Lax; Path=/api;
     Max-Age=15552000` (180 d, sliding). The token is never visible to page JS
     and never stored in localStorage. D1 stores only SHA-256(token).
   - No CORS at all in production (same origin). Dev: vite `server.proxy`
     `/api` -> `http://127.0.0.1:8787` (wrangler dev), so the client always calls
     relative `/api/...` with `credentials: 'same-origin'`.
   - CSRF: every state-changing request (POST) must carry header
     `X-Acct: 1` (forces a preflight cross-site; same-origin calls are free) and
     the Worker also checks `Origin` is `https://imangulov.uk` or a localhost dev
     origin when the header `Origin` is present.
   - The client learns sign-in state only from `GET /api/me` (200 or 401).
     It may cache `{name, initial}` in localStorage `acct_user` for instant
     header render; that cache is not a credential.
   - `config.js`: `ACCOUNTS_API = '/api'` (`''` = feature off).
   - Old origin `imangulova.github.io` gets no accounts (migrate.js redirects).

### 0.1 API contract (both the Worker and the client build exactly this)

All JSON. Errors: `{error:"<code>"}` with 4xx. Auth = the `acct` cookie.

| Route | Auth | Request | Response |
|---|---|---|---|
| `GET /api/auth/google/start?return=<url>` | - | `return` must start with `https://imangulov.uk/` or `http://localhost:<port>/` | 302 to Google (state+PKCE in `auth_states`, 10 min) |
| `GET /api/auth/google/callback` | - | from Google | sets cookie, 302 to `return` |
| `POST /api/auth/email/start` | - | `{email, return}` | `{ok:true}` always (no account enumeration); sends link `https://imangulov.uk/api/auth/email/verify?t=<one-time token>` valid 15 min, single use; rate limit 5/hour per email and per IP |
| `GET /api/auth/email/verify?t=` | - | | sets cookie, 302 to `return`; expired/used -> 302 to `https://imangulov.uk/account/?error=link` |
| `GET /api/me` | cookie | | `{user:{id,name,initial}, identities:[{provider,email}], sessions:[{id,current,userAgent,lastSeen}]}` or 401 |
| `PATCH`-like `POST /api/me` | cookie | `{name}` | `{user}` |
| `POST /api/sync` | cookie | `{game, since, records:[{day, blob, finished, finishedAt, updatedAt}]}` (max 256 KB) | `{records:[same shape, merged server state with updated_at > since, plus every pushed day], since:<new cursor>}` |
| `GET /api/pull-all?cursor=` | cookie | | `{records:[{game, day, blob, finished, finishedAt, updatedAt}], next:<cursor or null>}` (pages of 2000) |
| `POST /api/logout` | cookie | `{all?:bool}` | clears cookie (+ all sessions if `all`) |
| `POST /api/sessions/revoke` | cookie | `{id}` | `{ok:true}` |
| `GET /api/export` | cookie | | JSON of everything |
| `POST /api/delete-account` | cookie | `{confirm:"DELETE"}` | deletes everything, clears cookie |

`game` = the localStorage prefix owner id from the hub `GAMES` registry
(`battleships`, `train-tracks`, `worldplay-ru`, `acrostic-ru`, `anagram`,
`ruanagram`, `rucatfish`, `krugozor-ru`). Merge rule: section 6.1, implemented once in
`games-accounts/src/merge.js` and copied byte-identically to
`app/src/lib/platform/merge.js`.
Linking a second identity (section 4.3): signed-in user starts the same flow;
the Worker attaches the new identity to the current user (start URL gets
`&link=1`). Email identities may be linked automatically only after the link
in the email was clicked (verified), never from an unverified address.

## 1. Goal

A player signs in once and sees the same history (days played, results,
resume state, streak) on any device and in every game. Signing in is
optional: without it everything keeps working exactly as today
(localStorage only). Existing local history is never lost: it is merged into
the account on first sign-in.

Non-goals (v1): leaderboards, friends, public profiles, server-side
anti-cheat, migrating the anonymous stats Workers.

## 2. Key facts the design rests on

1. **One origin.** All games and the hub are served under
   `imangulov.uk/<repo>/` (hub at `/`). localStorage is per origin, so one session
   token saved once is visible to every game and to the hub. One sign-in =
   signed in everywhere on that browser. (Same fact the hub already relies on;
   see `games-hub/docs/RESEARCH_2026-09-04_domain_and_links.md`.)
2. **The backend is on another site** (`*.workers.dev`). Browsers block or
   restrict third-party cookies there (Safari ITP, Chrome), so the session
   **cannot be a cookie**. It is a bearer token in localStorage, sent in an
   `Authorization` header.
3. **Record shapes differ per game** but all are "one JSON blob per day under
   `<prefix><dayIdx>`" (hub `GAMES` registry):
   | kind | games | key prefix | "finished" field |
   |---|---|---|---|
   | platform | battleships, train-tracks, destination_unknown, acrosstikh, krugozor | `<GAME.id>_day` | `finished`, `finishedAt` |
   | anagram | anagram-daily, ru-anagram-daily | `anagram_day`, `ruanagram_day` | `finished` |
   | rucatfish | ru-catfishing | `rucatfish_day` | `done` |
   So the server stores the blob **opaque** and the client sends three small
   meta fields next to it (`finished`, `finishedAt`, `updatedAt`). The server
   merges on meta only and never parses game data.
4. **The streak is already one pure function** (`platform/streak.js`,
   `computeStreak(days[{idx, doneIdx}], today, puzzleDays)`). With synced
   records it gives the same streak on every device. No server-side streak.

## 3. Architecture

```
 browser (imangulov.uk, one origin)
 ┌──────────────────────────────────────────────┐
 │ game A  game B  ...  hub /games/             │
 │   platform/account.js  (shared module)       │
 │   localStorage: acct_token, acct_user,       │
 │                 <prefix><N> records (as now) │
 └───────────────┬──────────────────────────────┘
                 │ HTTPS, Authorization: Bearer <token>
 ┌───────────────▼──────────────────────────────┐
 │ Worker games-accounts (one for all games)    │
 │   /auth/<provider>/start, /callback          │
 │   /me, /logout, /sync, /pull-all, /delete    │
 │ D1 games-accounts                            │
 └──────────────────────────────────────────────┘
 Existing per-game stats Workers: unchanged.
```

One new Worker `games-accounts` on the existing `ru-catfishing.workers.dev`
account, one new D1 database. Stats Workers stay as they are (anonymous
aggregates, `clientId`).

## 4. Sign-in

### 4.1 Flow (same for every OAuth provider)

1. The player presses «Войти» in a game or in the hub and picks a provider.
2. The page goes (full redirect, no popup: popups break on iOS in-app
   browsers) to `WORKER/auth/<provider>/start?return=<current URL>`.
   `return` must start with `https://imangulov.uk/` or a localhost dev
   origin, else rejected (open-redirect guard).
3. The Worker stores `state` + PKCE verifier in D1 (`auth_states`, 10-minute
   TTL) and redirects to the provider.
4. The provider redirects to `WORKER/auth/<provider>/callback`. The Worker
   checks `state`, exchanges the code (client secret is a Worker secret),
   reads the stable user id (`sub`) and email, finds or creates the user,
   creates a session and redirects to `<return>#acct=<token>`.
5. `account.js` on page load sees `#acct=`, saves the token, removes the
   fragment with `history.replaceState` (fragments never reach any server or
   the Referer), calls `/me`, then runs the first sync (section 6).

### 4.2 Providers

| Provider | Cost | What the user (Amal) must set up | Notes |
|---|---|---|---|
| Google | free | Google Cloud project, OAuth consent screen ("External", scopes `openid email`), Web client with redirect URI `https://games-accounts.ru-catfishing.workers.dev/auth/google/callback` | Required by TODO. |
| Yandex ID | free | app at oauth.yandex.ru, same callback pattern | Recommended: most games are Russian. |
| Passkey (WebAuthn) | free | nothing | Needs no email or provider; passkeys sync through Google Password Manager / iCloud Keychain, so they are cross-device. Bound to the RP id `imangulov.uk` (the ceremony runs in the page, the Worker verifies). |
| Email magic link | needs a mail API | sender DNS records on `imangulov.uk` (SPF/DKIM) | Domain now exists; pick a mail API. |
| Telegram Login | free | bot + `/setdomain imangulov.uk` | Optional, later. |

**Email magic link needs a domain.** Transactional mail APIs (Resend,
Postmark, Brevo, Mailgun, ...) require you to send from a domain whose DNS you
control (SPF/DKIM). Sending "from" a gmail.com address fails DMARC and lands
in spam. Update 2026-12-04: the domain `imangulov.uk` is bought, so option (b)
below is open. Original options:
(a) skip email in v1 (Google + Yandex + passkey cover almost everyone);
(b) buy a domain (~10 USD/yr), which also enables the custom-domain move
researched on 2026-09-04, then use e.g. Resend (free tier 3,000 mails/month,
100/day).
Честно, эту часть я додумываю, но: the free-tier numbers above are from memory
and must be checked on the provider's site before choosing.

Recommendation: v1 = Google + Yandex + passkey; email when/if a domain exists.

### 4.3 Linking

One person may sign in with Google on the laptop and Yandex on the phone and
get two accounts. v1: when signed in, «Привязать ещё вход» adds another
identity to the same user (same OAuth flow with a `link` flag + the current
token). No automatic linking by email (an unverified email could hijack an
account).

## 5. Data model (D1)

```sql
CREATE TABLE users (
  id          TEXT PRIMARY KEY,          -- random UUID
  name        TEXT,                      -- display name from the provider, editable
  created_at  INTEGER NOT NULL
);
CREATE TABLE identities (
  provider    TEXT NOT NULL,             -- 'google' | 'yandex' | 'passkey' | 'email'
  subject     TEXT NOT NULL,             -- provider's stable id (Google sub, credential id, ...)
  user_id     TEXT NOT NULL REFERENCES users(id),
  email       TEXT,                      -- informational only, never used to link
  public_key  TEXT,                      -- passkey only
  sign_count  INTEGER,                   -- passkey only
  created_at  INTEGER NOT NULL,
  PRIMARY KEY (provider, subject)
);
CREATE TABLE sessions (
  token_hash  TEXT PRIMARY KEY,          -- SHA-256 of the token; the token itself is never stored
  user_id     TEXT NOT NULL REFERENCES users(id),
  created_at  INTEGER NOT NULL,
  last_seen   INTEGER NOT NULL,
  user_agent  TEXT                        -- shown in "your devices", lets the user revoke one
);
CREATE TABLE auth_states (
  state       TEXT PRIMARY KEY,
  verifier    TEXT,                       -- PKCE / WebAuthn challenge
  return_url  TEXT NOT NULL,
  link_user   TEXT,                       -- set when linking a 2nd identity
  expires_at  INTEGER NOT NULL
);
CREATE TABLE records (
  user_id     TEXT NOT NULL REFERENCES users(id),
  game        TEXT NOT NULL,              -- the storage prefix owner: GAME.id / hub registry id
  day         INTEGER NOT NULL,
  blob        TEXT NOT NULL,              -- the localStorage JSON, opaque
  finished    INTEGER NOT NULL,           -- 0/1, from the client
  finished_at INTEGER,                    -- ms epoch, from the client (null if unknown)
  updated_at  INTEGER NOT NULL,           -- ms epoch, from the client
  PRIMARY KEY (user_id, game, day)
);
```

Sessions: 30-byte random token, sliding expiry 180 days (`last_seen`), no
refresh tokens. Size: one record is ~0.2-2 KB; 1,000 players x 7 games x
365 days = 2.5 M rows ≈ 2-3 GB at worst. D1 free tier is 5 GB, so fine for
years. Честно, эту часть я додумываю, но the D1 limits are from memory and
must be rechecked at build time.

## 6. Sync

### 6.1 Merge rule (per game, per day; one function, client and server)

```
pick(a, b):
  if a.finished != b.finished: return the finished one
  if both finished:            return the one with the EARLIER finished_at
                               (first completion is the truth; keeps the
                                streak's "finished on its date" honest)
                               tie / null -> newer updated_at
  neither finished:            return the newer updated_at (latest resume state)
```

Lives in `platform/merge.js` (pure, tested like `streak.js`) and is copied
into the Worker.

### 6.2 API

| Route | Auth | Body / query | Answer |
|---|---|---|---|
| `GET /me` | token | | `{user:{id,name}, identities:[provider...]}` |
| `POST /sync` | token | `{game, since, records:[{day, blob, finished, finishedAt, updatedAt}]}` | server merges each pushed record, returns every server record of `game` with `updated_at > since` + new `since` cursor |
| `GET /pull-all` | token | | all records of all games (hub on a new device); paged |
| `POST /logout` | token | | deletes the session |
| `POST /delete-account` | token | `{confirm:"DELETE"}` | deletes user, identities, sessions, records |
| `GET /export` | token | | JSON of everything (personal data portability) |

All bodies `text/plain` JSON as now, but `Authorization` makes every call a
CORS preflight; the Worker answers `OPTIONS` with `Allow-Headers:
Authorization, Content-Type` and `Max-Age: 86400`. CORS allowlist:
`https://imangulov.uk`, localhost dev ports (not the old github.io origin).

### 6.3 When the client syncs

- On page load if signed in: push every local record changed since
  `acct_since_<game>`, pull the rest, write the merged result back into
  localStorage. The game renders from localStorage as today, so no game code
  changes; the platform only waits for the first sync (max ~1.5 s, then shows
  local data and updates when the answer comes).
- After `onfinish`: push that day immediately (keepalive fetch, like `api.js`).
- `onprogress`: push debounced (10 s) and on `visibilitychange: hidden`.
- **First sign-in on a device** = the same call with `since = 0` and all
  local records: union of local + server under the merge rule. Nothing is
  overwritten blindly, nothing asks the user.
- Sign-out: deletes the token only; local records stay on the device.

`updatedAt` is new: `saveDay` sets it on every write. Old records without it
use `finishedAt || startedAt || 0`.

## 7. Client changes

New `platform/account.js` (same file in every repo, like `streak.js`):
`signIn(provider)`, `signOut()`, `currentUser()`, `syncGame(game, adapter)`,
`pullAll(registry)`. Adapter per kind gives `{finished, finishedAt}` from a
blob; the platform adapter is built in, the hub carries the other two.

Changes inside the platform:
- `config.js`: `ACCOUNTS_API = 'https://games-accounts.ru-catfishing.workers.dev'`
  (`''` = feature off, same pattern as `STATS_API`).
- `storage.js`: `saveDay` stamps `updatedAt` and calls `account.queuePush`.
- Shell header: «Войти» / avatar-initial button; small sheet with providers,
  «Мои устройства», «Выйти», «Удалить аккаунт». Text in Russian; for English
  games in English (`GAME.lang`, default `ru`).
- Stats screen: unchanged, it already reads localStorage.

Hub (`games/index.html`, plain JS): the same button, and on sign-in
`pullAll` fills localStorage for every game in `GAMES`, so streaks and the
archive in the hub are right on a fresh device even before any game is opened.

## 8. Security and privacy

- Token in localStorage of a shared origin: any script on
  `imangulov.uk` can read it. All code there is Amal's own static
  sites, no third-party scripts, no user-generated HTML. The token can only
  read/write game history, so the risk is accepted. Do not add third-party
  analytics scripts to any page on this origin later.
- Stored personal data: provider id, email (optional, for "signed in as"),
  display name, game history, user agent of sessions. No passwords.
- A short privacy note (RU/EN) linked from the sign-in sheet: what is stored,
  why, how to export and delete it.
- Rate limit `/auth/*` per IP (Cloudflare rate-limiting binding or a D1
  counter). Request bodies capped at 256 KB.
- Secrets (`GOOGLE_CLIENT_SECRET`, `YANDEX_CLIENT_SECRET`) only via
  `wrangler secret put`; never in the repo.

## 9. Rollout (one step per session)

1. **This doc approved**, open questions answered.
2. Worker + D1 + `merge.js` with tests; local `wrangler dev`.
   Amal: `wrangler login`, Google/Yandex app setup, `wrangler secret put`.
3. Template `daily_github_game`: `account.js`, storage/shell changes, end-to-end
   check with two browser profiles = two devices.
4. destination_unknown, acrosstikh (newest platform, lowest risk). Also turn
   on their stats Workers (open item from step г).
5. battleships, train_tracks (older platform copies: also bring in
   `streak.js`).
6. anagram-daily, ru-anagram-daily (kind `anagram`), krugozor.
7. Hub (`ImangulovA.github.io` repo, site root): button + `pullAll`.
8. ru-catfishing (non-standard code, kind `rucatfish`): separate step.

Each step ends with a live check: play a day on one profile, see it on the other.

### Status (2026-12-04)

Done: steps 1-8 (all games + hub).
- Backend live: Worker `games-accounts` (repo ImangulovA/games-accounts), D1
  `games-accounts`, served at `imangulov.uk/api` via Service Binding in the
  `imangulov-uk` proxy. Google OAuth (app published, brand verification pending,
  logo `/brand/logo-120.png`, policy `/privacy/`) and email links via Resend
  (`MAIL_MODE="resend"`, secret `RESEND_API_KEY`). Both tested by Amal.
- Step 4: destination_unknown and acrosstikh run the template client with
  `ACCOUNTS_API = '/api'`; header shows «Войти». Server-level two-device sync
  check passed (temp user, then /api/delete-account). Their stats Workers are
  still off (STATS_API '').
- Hub button still gated: `/acct/acct.js` `gated()` shows it only with `?acct=1`
  (sticky `acct_beta`) or on `/account/`. Remove the gate in step 7.

How step 4 was ported (repeat for 5 and 6):
1. `git pull`, then `git format-patch 4daf7b8~1..576bdd7 -- app tools .gitattributes`
   in this template, `git am --3way` in the game. On conflict: `git apply
   --exclude=<file>` the rest and hand-merge that file (acrosstikh: vite.config.js).
2. Set `ACCOUNTS_API = '/api'` in `app/src/lib/config.js`.
3. `node --test src/lib/platform/`, push, wait for Actions, headless check of
   the header, API-level sync test with a temp user.
4. Check the game id matches the hub registry (`games-registry.js`).

- Step 5 (2026-12-04): battleships (3d5d4d7) and train_tracks (329262a). Old
  platform copies, so `git am` was not used: a script copied account.js,
  merge.js, AccountButton.svelte, streak.js (+tests), storage.js, stats.js,
  vite.config.js, tools/acct_mock.mjs, .gitattributes from the template and
  applied the 4daf7b8 hunks to +layout/+page by text (the template's RU
  end-screen streak block was NOT taken: these games are English).
  `GAME.lang = 'en'` added. Stats Workers stay on. Live check passed: temp user
  inserted into D1 (users + 2 sessions via `wrangler d1 execute --remote`),
  push on session A, pull on B for both ids, then /api/delete-account.
  Script: same approach works for step 6 if `git am` conflicts.

- Step 6 (2026-12-04): anagram-daily (9c05f0e), ru-anagram-daily (3884b63),
  krugozor (92eec66). The anagram games are on the platform now (storage.js =
  template, key `<GAME.id>_day`), so kind `anagram` in 2.3 is outdated: they
  sync like platform games. Script `tools/accounts_port/port_step6.py`: same
  file copies as step 5; for the anagram shells (afterNavigate/applyRoute) it
  awaits `waitFirstSync` inside applyRoute (with a route-generation guard) and
  re-reads the landing status on `acct:synced`. Anagrams now use streak.js
  (rule changed from "consecutive finished indexes"). `lang:'en'` only for
  anagram-daily. Live check passed (`live_check.py` with the three ids).
  Note: these commits also swept in a parallel session's share.js rollout
  (share.js + share code in +page); the committed state builds and tests pass.

- Step 7 (2026-12-04): hub. Button and `pullAll` were already in `/acct/acct.js`
  (20a606f); step 7 removed the pre-launch gate (`gated()`, `?acct=1`,
  `acct_beta`) in ImangulovA.github.io 8ef983c. Accounts are now visible to
  everyone on every game and the hub. Live check `tools/accounts_port/hub_check.py`
  passed: temp user, session A pushes battleships/150 and krugozor-ru/151, a clean
  headless browser with session B opens `/`: avatar shown, both days land in
  localStorage; signed-out clean browser sees «Sign in» (hub is `lang="en"`).
  `rucatfish` is in the hub registry but has no server records until step 8.

- Step 8 (2026-12-05): ru-catfishing (game-designer cb5ef1b). account.js,
  merge.js, AccountButton.svelte copied byte-identically; `lib/game/index.js`
  is a stub `{id:'rucatfish', lang:'ru'}` for the button. Instead of a custom
  meta adapter, the day blob now carries the platform meta itself:
  `lib/acct.js` writeDay() adds finished/finishedAt/updatedAt on every save and
  queues the push; normalizeLocal() (run in +layout before the button mounts)
  gives pre-step-8 records `finished` + `finishedAt:null`. Game page waits for
  the first sync (Играть disabled until then); archive/stats redraw on
  `acct:synced`. Button sits in the «Все игры» bar; template CSS token names
  mapped onto the game's tokens there. Live check
  `tools/accounts_port/rucatfish_check.py` passed (old-format finished day in
  browser A -> clean browser B sees it finished in the archive; signed-out
  shows «Войти»). Also fixed: hub registry `anchor` for rucatfish was still
  2026-06-04 after the game's BASE moved to 2026-06-30 (hub 01fb67f).

- Sign-in mail and screens (2026-12-05, beads s-2q2). Worker
  (games-accounts dd7ecac, `src/mailtext.js`): one language per mail (start
  request `lang`, else Accept-Language, else RU); HTML mail in the site look;
  confirm page "Остался один шаг" in the same look; EN links carry `l=en`, a
  dead EN link goes to `/account/?error=link&lang=en`. Hub (4fbeb80): sheet
  and cabinet show the spam / 15-minute hint, «Отправить ещё раз», «Другой
  адрес»; cabinet name field has a label and a "who sees it" hint, maxlength
  40. Games: AccountButton.svelte + account.js (template 7a261d4) copied to
  all 9 games, sends `lang`; ru-catfishing also needed nav.hubbar z-index 10
  (d54599c): the sheet was under the page cards. krugozor commit d787902 is
  local only, goes out with the s-n4m results-table push.

Open follow-ups: hub cards use the old streak rule (cabinet uses streak.js);
"Завершено" counts finished only; collapse the devices list in the cabinet;
"won" field.

## 10. Questions for Amal

1. Providers for v1: Google + Yandex + passkey (recommended), or other?
2. ~~Buy a domain?~~ Done: `imangulov.uk`. Remaining: email sign-in in v1
   (needs a mail API, e.g. Resend) or later?
5. New option now that `imangulov.uk` is our own Worker: serve the accounts API
   same-origin at `imangulov.uk/api/...` instead of `*.workers.dev`. Then no
   CORS preflights and the session could be an HttpOnly cookie instead of a
   token in localStorage (fixes the risk in section 8). Честно, эту часть я
   додумываю, но it looks strictly better; it changes sections 2, 4, 6, 8.
3. Worker name/location: `games-accounts` on the existing
   `ru-catfishing.workers.dev` account OK?
4. Display: show the player's name/initial in the header, or only an icon?
