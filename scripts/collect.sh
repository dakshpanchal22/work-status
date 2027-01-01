#!/usr/bin/env bash
# Collector: runs in the tools box, where the `tools` CLI lives.
# Pulls the tracker and the agent list into /tmp/dash, then copies them to the
# workspace box where scripts/build.py turns them into data.json.
set -euo pipefail
D=/tmp/dash
mkdir -p "$D"
rm -f "$D/renders.ndjson"

tools todos list --json > "$D/open_todos.json"
for id in $(jq -r '.todos[].id' "$D/open_todos.json"); do
  tools todos get --todo-id "$id" --include all --json 2>/dev/null >> "$D/renders.ndjson" || true
  echo >> "$D/renders.ndjson"
done
tools tasks list --with-cost --json > "$D/tasks.json"
# private repos are invisible to the scoped token; the connected integration sees them
tools github list-repos --limit 100 --json > "$D/gh_repos.json" || echo '{"repos":[]}' > "$D/gh_repos.json"

tools workspace put --path "$D/open_todos.json,$D/renders.ndjson,$D/tasks.json,$D/gh_repos.json" >/dev/null
echo "collected $(jq '.todos|length' "$D/open_todos.json") open todos, $(wc -l < "$D/renders.ndjson") render lines"
