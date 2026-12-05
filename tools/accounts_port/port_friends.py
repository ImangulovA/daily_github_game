"""Port block 3 (TODO B3 soft sign-in prompt + B5 friends) from the template
into a game repo built on the platform.

Copies platform/prompt.js, AcctPrompt.svelte, AccountButton.svelte, results.js
and routes/results/+page.svelte; patches routes/+page.svelte (AcctPrompt on
the end screen, before the "next game" line).

Usage: python port_friends.py <game_repo_dir>
Idempotent: the +page.svelte patch is skipped when AcctPrompt is already there.
"""
import shutil
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / 'app' / 'src'
FILES = [
    'lib/platform/prompt.js',
    'lib/platform/AcctPrompt.svelte',
    'lib/platform/AccountButton.svelte',
    'lib/platform/results.js',
    'routes/results/+page.svelte',
]


def main():
    src = Path(sys.argv[1]) / 'app' / 'src'
    for f in FILES:
        shutil.copyfile(TEMPLATE / f, src / f)
    pp = src / 'routes' / '+page.svelte'
    t = pp.read_text(encoding='utf-8')
    if 'AcctPrompt' in t:
        print(pp, 'already patched')
        return
    imp = "  import { shareResult } from '$lib/platform/share.js';\n"
    end = '      <p class="nextgame">'
    for a in (imp, end):
        if t.count(a) != 1:
            raise SystemExit(f'{pp}: anchor must occur once ({t.count(a)}): {a!r}')
    t = t.replace(imp, imp + "  import AcctPrompt from '$lib/platform/AcctPrompt.svelte';\n")
    t = t.replace(end, '      <AcctPrompt />\n\n' + end)
    pp.write_text(t, encoding='utf-8', newline='\n')
    print(pp, 'patched')


if __name__ == '__main__':
    main()
