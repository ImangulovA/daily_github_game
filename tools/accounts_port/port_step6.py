# Step 6 of docs/plans/accounts.md: accounts client into anagram-daily,
# ru-anagram-daily (custom +page with afterNavigate/applyRoute) and krugozor
# (template-shaped +page). Usage: python port_step6.py anagram-daily ...
import sys, shutil, os
ROOT = 'G:/My Drive/personal_projects/'
T = ROOT + 'daily_github_game/'
def rd(p):
    with open(p, encoding='utf-8', newline='') as f: return f.read()
def wr(p, s):
    with open(p, 'w', encoding='utf-8', newline='') as f: f.write(s)
def sub1(s, old, new, path):
    crlf = '\r\n' in s
    o = old.replace('\n', '\r\n') if crlf else old
    n = new.replace('\n', '\r\n') if crlf else new
    assert s.count(o) == 1, (path, old[:60], s.count(o))
    return s.replace(o, n)

COPY = ['app/src/lib/platform/' + x for x in ['account.js', 'account.test.mjs', 'AccountButton.svelte', 'merge.js',
        'streak.js', 'streak.test.mjs', 'storage.js', 'stats.js']] + ['tools/acct_mock.mjs', 'app/vite.config.js', '.gitattributes']

ON_SYNCED_ANAGRAM = """  // Accounts: a sync that lands after the page rendered (slow network, first
  // sign-in) re-reads the shown day, unless the player is mid-game.
  function onSynced(e) {
    if (e.detail?.game !== GAME.id) return;
    if (view === 'home') {
      if (!e.detail.changed.includes(homeIdx)) return;
      const rec = loadRecord(homeIdx);
      homeStatus = rec.finished ? 'done' : rec.started ? 'progress' : 'new';
      return;
    }
    if (!e.detail.changed.includes(dayIdx)) return;
    if (view !== 'intro' && view !== 'end') return;
    record = loadRecord(dayIdx);
    if (record.finished && view !== 'end') {
      timer?.destroy();
      timer = makeTimer(record.elapsedMs || 0);
      view = 'end';
    }
  }
  if (typeof window !== 'undefined') window.addEventListener('acct:synced', onSynced);

  // Resolve the current URL into a view."""

def port(g):
    G = ROOT + g + '/'
    for f in COPY:
        os.makedirs(os.path.dirname(G + f), exist_ok=True)
        shutil.copyfile(T + f, G + f)
    p = G + 'app/src/lib/config.js'; s = rd(p)
    tail = rd(T + 'app/src/lib/config.js').split('// Player accounts', 1)[1].replace("ACCOUNTS_API = '';", "ACCOUNTS_API = '/api';")
    if 'ACCOUNTS_API' not in s: s = s.rstrip('\r\n') + '\n\n// Player accounts' + tail
    wr(p, s)
    p = G + 'app/src/routes/+layout.svelte'; s = rd(p)
    s = sub1(s, "  import { GAME } from '$lib/game/index.js';\n", "  import { GAME } from '$lib/game/index.js';\n  import AccountButton from '$lib/platform/AccountButton.svelte';\n", p)
    s = sub1(s, "    </button>\n  </nav>", "    </button>\n    <AccountButton />\n  </nav>", p)
    wr(p, s)
    p = G + 'app/src/routes/+page.svelte'; s = rd(p)
    if 'afterNavigate' in s:  # anagram shells
        s = sub1(s, "  import { applyUnlockFromUrl } from '$lib/platform/unlock.js';\n",
                 "  import { applyUnlockFromUrl } from '$lib/platform/unlock.js';\n  import { waitFirstSync } from '$lib/platform/account.js';\n", p)
        s = sub1(s, "  // Resolve the current URL into a view.", ON_SYNCED_ANAGRAM, p)
        s = sub1(s, "  function applyRoute() {\n    teardown();\n",
                 "  let routeGen = 0;\n  async function applyRoute() {\n    teardown();\n    const gen = ++routeGen;\n", p)
        s = sub1(s, "    const unlocked = applyUnlockFromUrl();\n",
                 "    const unlocked = applyUnlockFromUrl();\n"
                 "    // Accounts (feature on + signed in): wait up to 1.5 s for the first sync so\n"
                 "    // another device's progress shows; no-op when ACCOUNTS_API is ''.\n"
                 "    await waitFirstSync(GAME.id, 1500);\n"
                 "    if (gen !== routeGen) return; // a newer navigation took over\n", p)
        s = sub1(s, "  onDestroy(teardown);\n",
                 "  onDestroy(() => {\n    teardown();\n    if (typeof window !== 'undefined') window.removeEventListener('acct:synced', onSynced);\n  });\n", p)
    else:  # template shell (krugozor)
        s = sub1(s, "  import { applyUnlockFromUrl, isUnlocked } from '$lib/platform/unlock.js';\n",
                 "  import { applyUnlockFromUrl, isUnlocked } from '$lib/platform/unlock.js';\n  import { waitFirstSync } from '$lib/platform/account.js';\n", p)
        s = sub1(s, "  onMount(() => {\n", """  // Accounts: a sync that lands after the page rendered (slow network, first
  // sign-in) re-reads this day, unless the player is mid-game.
  function onSynced(e) {
    if (e.detail?.game !== GAME.id || !e.detail.changed.includes(dayIdx)) return;
    if (view !== 'intro' && view !== 'end') return;
    record = loadRecord(dayIdx);
    if (record.finished && view !== 'end') {
      timer?.destroy();
      timer = makeTimer(record.elapsedMs || 0);
      view = 'end';
    }
  }

  onMount(async () => {
    window.addEventListener('acct:synced', onSynced);
""", p)
        s = sub1(s, "    isFuture = dayIdx > todayIndex();\n    record = loadRecord(dayIdx);\n", """    isFuture = dayIdx > todayIndex();
    // Accounts (feature on + signed in): wait up to 1.5 s for the first sync so
    // another device's progress shows; no-op when ACCOUNTS_API is ''.
    await waitFirstSync(GAME.id, 1500);
    record = loadRecord(dayIdx);
""", p)
        s = sub1(s, "  onDestroy(() => {\n", "  onDestroy(() => {\n    if (typeof window !== 'undefined') window.removeEventListener('acct:synced', onSynced);\n", p)
    wr(p, s)
    p = G + 'app/src/lib/game/index.js'; s = rd(p)
    if g == 'anagram-daily' and 'lang:' not in s:
        s = sub1(s, "  dayIndexes: dataDayIndexes,", "  lang: 'en', // AccountButton text\n  dayIndexes: dataDayIndexes,", p)
        wr(p, s)
    print('ok', g)

for g in sys.argv[1:]: port(g)
