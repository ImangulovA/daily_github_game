"""Port block 3 (B3 prompt + B5 friends) into ru-catfishing (game-designer),
which has its own results page and end screen. Usage: python port_friends_rucatfish.py <repo>"""
import shutil
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / 'app' / 'src'


def patch(path, pairs):
    t = path.read_text(encoding='utf-8')
    for a, b in pairs:
        if t.count(a) != 1:
            raise SystemExit(f'{path}: anchor must occur once ({t.count(a)}): {a!r}')
        t = t.replace(a, b)
    path.write_text(t, encoding='utf-8', newline='\n')


src = Path(sys.argv[1]) / 'app' / 'src'
for f in ('lib/platform/prompt.js', 'lib/platform/AcctPrompt.svelte', 'lib/platform/AccountButton.svelte'):
    shutil.copyfile(TEMPLATE / f, src / f)

page = src / 'routes' / '+page.svelte'
if 'AcctPrompt' not in page.read_text(encoding='utf-8'):
    patch(page, [
        ("  import { shareResult } from '$lib/share.js';\n",
         "  import { shareResult } from '$lib/share.js';\n  import AcctPrompt from '$lib/platform/AcctPrompt.svelte';\n"),
        ('      {#if isToday}\n        <p class="nextgame">',
         '      <AcctPrompt />\n      {#if isToday}\n        <p class="nextgame">'),
    ])

res = src / 'routes' / 'results' / '+page.svelte'
if 'profileUrl' not in res.read_text(encoding='utf-8'):
    patch(res, [
        ("  } from '$lib/results.js';\n",
         "  } from '$lib/results.js';\n  import { cachedUser, onUserChange } from '$lib/platform/account.js';\n"),
        ("""  const FILTERS = [
    ['all', 'Все'],
    ['users', 'Вошедшие'],
    ['anon', 'Анонимы']
  ];
""", """  // «Друзья» (friends + me, TODO B5) only for a signed-in player: the API answers 401 otherwise.
  let signedIn = $state(!!cachedUser());
  const FILTERS = $derived([
    ['all', 'Все'],
    ...(signedIn ? [['friends', 'Друзья']] : []),
    ['users', 'Вошедшие'],
    ['anon', 'Анонимы']
  ]);
  // Public profile page on the hub (imangulov.uk/u/); only rows with a pid have one.
  const profileUrl = (pid) => `https://imangulov.uk/u/?id=${encodeURIComponent(pid)}`;
"""),
        ("""    load();
  });
""", """    load();
    return onUserChange((u) => {
      signedIn = !!u;
      if (!u && filter === 'friends') setFilter('all');
    });
  });
"""),
        ("""      <span class:anon={r.anon}>{rowName(r)}</span>""",
         """      {#if r.pid}<a class="who" href={profileUrl(r.pid)}>{rowName(r)}</a>{:else}<span class:anon={r.anon}>{rowName(r)}</span>{/if}"""),
        ("<style>\n", """<style>
  .who {
    color: inherit;
    text-decoration: none;
    border-bottom: 2px solid var(--accent-2, var(--accent));
  }
  .who:hover {
    border-bottom-color: var(--ink);
  }
"""),
    ])
print('ru-catfishing patched')
