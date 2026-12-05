"""Port the results table (leaderboard step 4) from the template into a game repo.

Copies platform/results.js and routes/results/+page.svelte from daily_github_game,
patches +layout.svelte (nav link) and +page.svelte (place line on the end screen).
GAME fields (scoreLabel / fmtScore / resultCols / outcomeOf) are edited by hand.

Usage: python port_results.py <game_repo_dir> <en|ru>
Idempotent: refuses to patch a file that already imports results.js.
"""
import shutil
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[2] / 'app' / 'src'


def insert_after(text, anchor, add, start=0):
    i = text.find(anchor, start)
    if i < 0:
        raise SystemExit(f'anchor not found: {anchor!r}')
    j = i + len(anchor)
    return text[:j] + add + text[j:]


def insert_before(text, anchor, add):
    if text.count(anchor) != 1:
        raise SystemExit(f'anchor must occur once ({text.count(anchor)}): {anchor!r}')
    i = text.find(anchor)
    return text[:i] + add + text[i:]


def main():
    repo, lang = Path(sys.argv[1]), sys.argv[2]
    en = lang == 'en'
    src = repo / 'app' / 'src'

    (src / 'routes' / 'results').mkdir(exist_ok=True)
    shutil.copyfile(TEMPLATE / 'lib/platform/results.js', src / 'lib/platform/results.js')
    shutil.copyfile(TEMPLATE / 'routes/results/+page.svelte', src / 'routes/results/+page.svelte')

    # --- +layout.svelte: nav link -------------------------------------------
    lp = src / 'routes' / '+layout.svelte'
    t = lp.read_text(encoding='utf-8')
    if '/results' not in t:
        t = insert_after(t, "  import AccountButton from '$lib/platform/AccountButton.svelte';\n",
                         "  import { ACCOUNTS_API } from '$lib/config.js';\n")
        arch = '    <a href="{base}/archive">Archive</a>\n' if en else '    <a href="{base}/archive">Архив</a>\n'
        link = 'Leaderboard' if en else 'Таблица'
        t = insert_after(t, arch, '    {#if ACCOUNTS_API}<a href="{base}/results">' + link + '</a>{/if}\n')
        lp.write_text(t, encoding='utf-8', newline='\n')

    # --- +page.svelte: place line -------------------------------------------
    pp = src / 'routes' / '+page.svelte'
    t = pp.read_text(encoding='utf-8')
    if 'platform/results.js' in t:
        print('page already patched')
        return
    t = insert_after(t, "  import { waitFirstSync } from '$lib/platform/account.js';\n",
                     "  import { resultsEnabled, submitResult, fetchResults, cachedPlace } from '$lib/platform/results.js';\n")
    i = t.find('  let agg = $state(')
    t = insert_after(t, '\n', "  let place = $state(null); // { place, players } in the day's results table\n", i)
    t = insert_after(t, "    if (record.finished) {\n      view = 'end';\n", '      loadPlace();\n')
    t = insert_before(t, '    await submitFinish(dayIdx, ms,', '    loadPlace();\n')
    i = t.find('    await submitFinish(dayIdx, ms,')
    fn = '''
  // Results table: send the first finish (once; retried on later visits), then
  // read our place. Silent no-op when accounts/results are off.
  async function loadPlace() {
    if (!resultsEnabled()) return;
    place = cachedPlace(dayIdx);
    const sent = await submitResult(dayIdx, record);
    if (sent) place = sent;
    const d = await fetchResults(dayIdx);
    if (d?.me) place = { place: d.me.place, players: d.players };
  }
'''
    if en:
        fn += '''  const ordEn = (n) => {
    const m100 = n % 100, m10 = n % 10;
    const suf = m100 >= 11 && m100 <= 13 ? 'th' : m10 === 1 ? 'st' : m10 === 2 ? 'nd' : m10 === 3 ? 'rd' : 'th';
    return `${n}${suf}`;
  };
'''
    t = insert_after(t, '\n  }\n', fn, i)
    if en:
        line = ('          {#if place.place}You placed <b>{ordEn(place.place)}</b> of {place.players}'
                '{:else}Players: {place.players}{/if}\n'
                '          · <a href="{base}/results?day={dayIdx}">Daily leaderboard →</a>\n')
    else:
        line = ('          {#if place.place}Вы — <b>{place.place}-й</b> из {place.players}'
                '{:else}Игроков: {place.players}{/if}\n'
                '          · <a href="{base}/results?day={dayIdx}">Таблица дня →</a>\n')
    t = insert_before(t, '      <div class="actions">',
                      '      {#if place}\n        <p class="place">\n' + line + '        </p>\n      {/if}\n\n')
    t = insert_after(t, '<style>\n', '''  .place {
    margin: 4px 0 14px;
    font-size: 16px;
  }
  .place a {
    color: var(--ink);
    font-weight: 600;
  }
''')
    pp.write_text(t, encoding='utf-8', newline='\n')
    print('patched', repo.name)


if __name__ == '__main__':
    main()
