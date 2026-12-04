# Accounts: one sign-in, game history on every device

Status: DRAFT for approval (2026-12-04, TODO step ж, session 1). No code yet.
Scope: every daily game on `imangulov.uk` plus the hub (site root `/`).

**Primary domain: `imangulov.uk`** (bought 2026-12-04, Cloudflare). It is a
Worker proxying the GitHub Pages site; `imangulova.github.io` stays up only for
the one-time progress move (`migrate.js`) and is NOT an origin accounts work on.
Everything below that says "the origin" means `https://imangulov.uk`.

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
