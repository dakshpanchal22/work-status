# Work status

One page that shows the true state of every piece of work: what is done, what is in progress,
what is blocked and on whom, what is next, which agent is on it, and what is waiting on you.

Live: https://dakshpanchal22.github.io/work-status/

## How it stays true

Nothing on the page is typed by hand. `data.json` is rebuilt from four live sources:

1. **The tracker** — every open todo, plus the closed ones each workstream is measured by
   (`tools todos list`, `tools todos get`).
2. **The agent list** — every task agent, what it was told to do, and when it last reported
   (`tools tasks list --with-cost`).
3. **GitHub** — each workstream's repository, last push time (`api.github.com`).
4. **The live sites** — an HTTP check on each configured URL, so a dead link shows as dead
   instead of looking fine.

`scripts/collect.sh` (runs where the `tools` CLI lives) dumps the tracker and the agent list.
`scripts/build.py` merges that with GitHub and the site checks and writes `data.json`.
The page reads `data.json` and renders it.

## Freshness

The generator runs on a three-hour schedule. The page shows the last refresh time and how old
each block is. If the generator stops, `data.json` ages and the page puts a red STALE banner at
the top with the real timestamp — it never shows yesterday as if it were today. A block whose
source returned nothing says "no data", never a green done.

## Files

- `index.html` — the page (no build step, no framework, no external requests)
- `data.json` — generated state
- `config.json` — which todos and links belong to which workstream, plus the asks waiting on him
- `scripts/collect.sh` — tracker + agents dump
- `scripts/build.py` — state merge and `data.json` writer
