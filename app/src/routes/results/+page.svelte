<script>
  // Daily results table ("таблица дня"). PLATFORM code, same in every game.
  // Plan: docs/_work/leaderboard.md, section 1. Data: platform/results.js.
  //
  // GAME hooks (optional):
  //   scoreLabel           column title for GAME.scoreOf; absent -> no score column
  //   fmtScore(score)      how to print the score (default: as is)
  //   resultCols(result)   {<column title>: value} sent with the result, shown as columns
  import { onMount } from 'svelte';
  import { base } from '$app/paths';
  import { replaceState } from '$app/navigation';
  import { GAME } from '$lib/game/index.js';
  import { availableDays, fmtDate, todayIndex } from '$lib/platform/days.js';
  import { loadDay } from '$lib/platform/storage.js';
  import { isUnlocked } from '$lib/platform/unlock.js';
  import { fmtTime } from '$lib/platform/timer.js';
  import { resultsEnabled, fetchResults, submitResult, rowName } from '$lib/platform/results.js';

  const FILTERS = [
    ['all', 'Все'],
    ['users', 'Вошедшие'],
    ['anon', 'Анонимы']
  ];

  let days = $state([]);
  let day = $state(null);
  let filter = $state('all');
  let data = $state(null); // last server answer (total, players, me, next)
  let rows = $state([]);
  let status = $state('loading'); // loading | locked | ready | error | off
  let more = $state(false);

  const showScore = !!GAME.scoreLabel;
  const fmtScore = (s) => (s === null || s === undefined ? '—' : GAME.fmtScore ? GAME.fmtScore(s) : String(s));

  // Column titles: union of resultCols keys, in first-seen order.
  const colKeys = $derived.by(() => {
    const keys = [];
    for (const r of [...rows, data?.me].filter(Boolean)) {
      for (const k of Object.keys(r.cols || {})) if (!keys.includes(k)) keys.push(k);
    }
    return keys;
  });
  const meOffPage = $derived(!!data?.me && !rows.some((r) => r.me));
  const idx = $derived(days.indexOf(day));
  const prevDay = $derived(idx > 0 ? days[idx - 1] : null);
  const nextDay = $derived(idx >= 0 && idx < days.length - 1 ? days[idx + 1] : null);

  onMount(() => {
    days = availableDays(new Date(), isUnlocked()).sort((a, b) => a - b);
    const raw = new URLSearchParams(location.search).get('day');
    const q = raw !== null && /^-?\d+$/.test(raw) ? Number(raw) : null;
    const today = todayIndex();
    day = q !== null && days.includes(q) ? q : days.includes(today) ? today : days.at(-1) ?? null;
    load();
  });

  async function load() {
    rows = [];
    data = null;
    if (!resultsEnabled()) return (status = 'off');
    if (day === null) return (status = 'error');
    const record = loadDay(day);
    // Today's table opens only after you finished it (no spoilers on time and score).
    if (day >= todayIndex() && !record.finished) return (status = 'locked');
    status = 'loading';
    if (record.finished) await submitResult(day, record); // backfill, no-op when already sent
    const d = await fetchResults(day, { filter });
    if (!d) return (status = 'error');
    data = d;
    rows = d.rows;
    status = 'ready';
  }

  async function loadMore() {
    if (!data?.next || more) return;
    more = true;
    const d = await fetchResults(day, { offset: data.next, filter });
    more = false;
    if (!d) return;
    rows = [...rows, ...d.rows];
    data = { ...d, me: d.me ?? data.me };
  }

  function go(d) {
    if (d === null) return;
    day = d;
    replaceState(`${base}/results/?day=${d}`, {});
    load();
  }

  function setFilter(f) {
    if (f === filter) return;
    filter = f;
    load();
  }
</script>

<svelte:head><title>Таблица дня · {GAME.title}</title></svelte:head>

<div class="head">
  <button class="nav" disabled={prevDay === null} onclick={() => go(prevDay)} aria-label="Предыдущий день">←</button>
  <div class="title">
    <h1>Таблица дня</h1>
    {#if day !== null}<p class="sub">№{day} · {fmtDate(day)}</p>{/if}
  </div>
  <button class="nav" disabled={nextDay === null} onclick={() => go(nextDay)} aria-label="Следующий день">→</button>
</div>

{#if day !== null}
  <p class="play"><a href="{base}/?day={day}">Играть этот день →</a></p>
{/if}

{#if status === 'off'}
  <p class="muted center">Таблица результатов пока не подключена.</p>
{:else if status === 'locked'}
  <div class="card center">
    <p>Таблица сегодняшнего выпуска откроется, когда вы его решите.</p>
    <a class="primary" href="{base}/?day={day}">Играть</a>
  </div>
{:else if status === 'error'}
  <p class="muted center">Не удалось загрузить таблицу. Попробуйте позже.</p>
{:else}
  <div class="chips" role="group" aria-label="Кого показывать">
    {#each FILTERS as [f, label]}
      <button class="chip" class:on={filter === f} onclick={() => setFilter(f)}>{label}</button>
    {/each}
  </div>

  {#if status === 'loading'}
    <p class="muted center">Загрузка…</p>
  {:else if rows.length === 0}
    <p class="muted center">
      {filter === 'all' ? 'В этот день ещё никто не играл.' : 'Здесь пока пусто.'}
    </p>
  {:else}
    <p class="count muted">
      Игроков: {data.players}{#if filter !== 'all'}{' · '}показано {data.total}{/if}
    </p>
    <div class="wrap">
      <table>
        <thead>
          <tr>
            <th class="num">#</th>
            <th>Игрок</th>
            {#if showScore}<th class="num">{GAME.scoreLabel}</th>{/if}
            {#each colKeys as k}<th class="num">{k}</th>{/each}
            <th class="num">Время</th>
          </tr>
        </thead>
        <tbody>
          {#each rows as r}
            {@render row(r)}
          {/each}
          {#if meOffPage}
            <tr class="gap"><td colspan={3 + (showScore ? 1 : 0) + colKeys.length}>⋯</td></tr>
            {@render row(data.me)}
          {/if}
        </tbody>
      </table>
    </div>
    {#if data.next}
      <p class="center"><button class="ghost-btn" onclick={loadMore} disabled={more}>{more ? 'Загрузка…' : 'Показать ещё'}</button></p>
    {/if}
  {/if}
{/if}

{#snippet row(r)}
  <tr class:me={r.me} class:gave={r.outcome === 'gave_up'}>
    <td class="num">{r.place ?? '—'}</td>
    <td class="name">
      <span class:anon={r.anon}>{rowName(r)}</span>
      {#if r.me}<span class="badge">Вы</span>{/if}
      {#if r.outcome === 'gave_up'}<span class="tag">сдался</span>{/if}
      {#if r.archive}<span class="tag">из архива</span>{/if}
    </td>
    {#if showScore}<td class="num">{fmtScore(r.score)}</td>{/if}
    {#each colKeys as k}<td class="num">{r.cols?.[k] ?? ''}</td>{/each}
    <td class="num">{fmtTime(r.ms)}</td>
  </tr>
{/snippet}

<style>
  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .title {
    text-align: center;
  }
  h1 {
    font-size: 24px;
    margin: 0;
  }
  .sub {
    margin: 2px 0 0;
    color: var(--muted);
    font-family: var(--mono);
    font-size: 13px;
  }
  .nav {
    border: var(--border);
    background: var(--surface);
    box-shadow: var(--shadow);
    border-radius: 10px;
    width: 40px;
    height: 40px;
    font-size: 18px;
    cursor: pointer;
    color: var(--ink);
  }
  .nav:disabled {
    opacity: 0.35;
    cursor: default;
    box-shadow: none;
  }
  .play {
    text-align: center;
    margin: 10px 0 14px;
  }
  .play a {
    color: var(--ink);
    font-weight: 600;
  }
  .muted {
    color: var(--muted);
  }
  .center {
    text-align: center;
  }
  .card {
    background: var(--surface);
    border: var(--border);
    box-shadow: var(--shadow);
    border-radius: 14px;
    padding: 22px;
  }
  .primary {
    display: inline-block;
    border: var(--border);
    background: var(--accent);
    color: #111;
    box-shadow: var(--shadow);
    border-radius: 10px;
    padding: 10px 22px;
    font-weight: 800;
    text-decoration: none;
  }
  .chips {
    display: flex;
    justify-content: center;
    gap: 8px;
    margin: 6px 0 12px;
    flex-wrap: wrap;
  }
  .chip {
    border: var(--border);
    background: var(--surface);
    color: var(--ink);
    border-radius: 999px;
    padding: 4px 14px;
    font-size: 14px;
    cursor: pointer;
  }
  .chip.on {
    background: var(--accent);
    color: #111;
    font-weight: 700;
  }
  .count {
    font-size: 13px;
    margin: 0 0 6px;
  }
  .wrap {
    overflow-x: auto;
    background: var(--surface);
    border: var(--border);
    box-shadow: var(--shadow);
    border-radius: 12px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 15px;
  }
  th,
  td {
    padding: 8px 10px;
    text-align: left;
    white-space: nowrap;
  }
  th {
    font-size: 12px;
    color: var(--muted);
    font-weight: 600;
    border-bottom: var(--border);
  }
  td.num,
  th.num {
    text-align: right;
    font-family: var(--mono);
  }
  td.name {
    white-space: normal;
    width: 100%;
  }
  tbody tr + tr td {
    border-top: 1px solid color-mix(in srgb, var(--muted) 25%, transparent);
  }
  tr.me td {
    background: color-mix(in srgb, var(--accent) 30%, transparent);
    font-weight: 700;
  }
  tr.gave td {
    color: var(--muted);
  }
  tr.gap td {
    text-align: center;
    color: var(--muted);
    padding: 2px;
  }
  .anon {
    color: var(--muted);
  }
  .badge {
    margin-left: 6px;
    font-size: 11px;
    border: var(--border);
    border-radius: 999px;
    padding: 0 6px;
    background: var(--accent);
    color: #111;
  }
  .tag {
    margin-left: 6px;
    font-size: 11px;
    color: var(--muted);
    font-weight: 400;
  }
  .ghost-btn {
    margin-top: 12px;
    border: var(--border);
    background: var(--surface);
    color: var(--ink);
    border-radius: 10px;
    padding: 8px 18px;
    cursor: pointer;
  }
</style>
