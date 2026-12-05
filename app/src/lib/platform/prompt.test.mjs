// Tests for prompt.js (pure, fake Storage). Run: node app/src/lib/platform/prompt.test.mjs
import { playedDays, promptDays, snoozePrompt, laterActive, PROMPT_LATER_MS } from './prompt.js';

let fail = 0;
function eq(name, got, want) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) fail += 1;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : `: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`}`);
}
function fake(obj = {}) {
  const m = new Map(Object.entries(obj).map(([k, v]) => [k, typeof v === 'string' ? v : JSON.stringify(v)]));
  return {
    get length() { return m.size; },
    key: (i) => [...m.keys()][i] ?? null,
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v))
  };
}
const at = (y, mo, d, h = 12) => new Date(y, mo, d, h).getTime();

eq('empty', playedDays(fake()), 0);
eq('null store', playedDays(null), 0);
const s1 = fake({
  'battleships_day5': { started: true, startedAt: at(2026, 10, 1) },
  'train-tracks_day9': { started: true, finished: true, startedAt: at(2026, 10, 1, 20) }, // same date
  'krugozor-ru_day1': { started: true, startedAt: at(2026, 11, 5) },
  'other_day3': { started: true, startedAt: at(2026, 11, 6) }, // unknown game: ignored
  'anagram_day2': { started: false }, // not played
  'rucatfish_day0': { i: 1, results: ['win', null] }, // no timestamp: puzzle date 2026-06-30
  'acct_user': '{"id":1}',
  'worldplay-ru_day4': 'not json'
});
eq('distinct days across games', playedDays(s1), 3);
eq('signed in: no prompt', promptDays({ id: 1 }, Date.now(), s1), 0);
eq('signed out, 3 days: prompt', promptDays(null, Date.now(), s1), 3);
const s2 = fake({ 'battleships_day5': { started: true, startedAt: at(2026, 10, 1) }, 'anagram_day1': { started: true, startedAt: at(2026, 10, 2) } });
eq('2 days: no prompt', promptDays(null, Date.now(), s2), 0);
const now = Date.now();
snoozePrompt(now, s1);
eq('later active', laterActive(now + 1000, s1), true);
eq('later hides prompt', promptDays(null, now + 1000, s1), 0);
eq('back after 7 days', promptDays(null, now + PROMPT_LATER_MS + 1, s1), 3);

if (fail) {
  console.log(`${fail} failed`);
  process.exit(1);
}
console.log('all passed');
