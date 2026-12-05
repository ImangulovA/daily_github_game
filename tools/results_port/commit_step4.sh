#!/bin/bash
# Leaderboard step 4: commit + push the results table in 5 games (one commit per repo).
cd "G:/My Drive/personal_projects" || exit 1
MSG='Results table: daily leaderboard page, place on the end screen, game columns

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_0136TNAiDguBjGqWSk8pqoNk'
for r in battleships anagram-daily ru-anagram-daily destination_unknown acrosstikh; do
  echo "== $r"
  git -C $r add app/src/lib/game/index.js app/src/routes/+layout.svelte app/src/routes/+page.svelte app/src/lib/platform/results.js app/src/routes/results
  git -C $r commit -q -m "$MSG" && git -C $r push -q origin main
  git -C $r log -1 --format='%h %s'
done
