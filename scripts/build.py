#!/usr/bin/env python3
"""Build data.json for the work-status page from real sources.

Inputs (written by the collector in the tools box, copied into this box):
  /tmp/dash/open_todos.json   tools todos list --json
  /tmp/dash/renders.ndjson    one tools todos get --include all per todo
  /tmp/dash/tasks.json        tools tasks list --with-cost --json
Plus config.json (block definitions) next to this script.
Network: GitHub API for repo state, HTTP check for each configured URL.
"""
import json, os, re, sys, time, urllib.request, urllib.error, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NOW = dt.datetime.now(dt.timezone.utc)
OWNER = "dakshpanchal22"
TOKEN_PATH = "/home/sandbox/.vault/github-fine-grained-token-for-best-natural-morphosis-bcd913/password"
errors = []


def parse_todo_ts(s):
    if not s:
        return None
    s = s.strip()
    for suf in (" IST", " UTC", " GMT"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    for fmt in ("%A, %B %d, %Y, %I:%M:%S %p", "%A, %B %d, %Y, %I:%M %p"):
        try:
            return dt.datetime.strptime(s, fmt).replace(tzinfo=IST)
        except ValueError:
            pass
    return None


def parse_iso(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def age_minutes(t):
    if not t:
        return None
    return round((NOW - t).total_seconds() / 60.0)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def http_ok(url, timeout=12):
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method,
                                         headers={"User-Agent": "Mozilla/5.0 work-status"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status < 400
        except urllib.error.HTTPError as e:
            if e.code in (403, 405) and method == "HEAD":
                continue
            return False
        except Exception:
            return False
    return False


def gh(path):
    token = ""
    try:
        with open(TOKEN_PATH) as f:
            token = f.read().strip()
    except OSError:
        pass
    req = urllib.request.Request("https://api.github.com" + path,
                                 headers={"Accept": "application/vnd.github+json",
                                          "Authorization": "Bearer " + token,
                                          "User-Agent": "work-status"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r)
    except Exception as e:
        return {"_error": str(e)}


def load_renders():
    todos = {}
    path = "/tmp/dash/renders.ndjson"
    if not os.path.exists(path):
        return todos
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                t = json.loads(line)["todo"]
            except Exception:
                continue
            render = t.get("render", "")
            upd = re.findall(r'<update at="([^"]+)" by="[^"]*">(.*?)</update>', render, re.S)
            updates = [{"at": parse_todo_ts(a), "text": re.sub(r"\s+", " ", b).strip()} for a, b in upd]
            updates.sort(key=lambda u: u["at"] or dt.datetime.min.replace(tzinfo=IST), reverse=True)
            desc = re.search(r"<description>\n(.*?)\n</description>", render, re.S)
            todos[t["id"]] = {
                "id": t["id"],
                "title": t.get("title", ""),
                "status": t.get("status", ""),
                "owner": t.get("owner", ""),
                "since": parse_todo_ts(re.search(r'\bsince="([^"]+)"', render).group(1)) if re.search(r'\bsince="([^"]+)"', render) else None,
                "owner_since": parse_todo_ts(re.search(r'owner_since="([^"]+)"', render).group(1)) if re.search(r'owner_since="([^"]+)"', render) else None,
                "description": re.sub(r"\s+", " ", desc.group(1)).strip() if desc else "",
                "updates": updates,
            }
    return todos


def main():
    cfg = json.load(open(os.path.join(ROOT, "config.json")))
    renders = load_renders()
    try:
        tasks = json.load(open("/tmp/dash/tasks.json"))
    except Exception:
        tasks = {"task_agents": []}
        errors.append("tasks list unreadable")
    agents = tasks.get("task_agents") or []
    if not renders:
        errors.append("no todo renders collected")

    agent_by_todo = {}
    for a in agents:
        for lt in (a.get("linked_todos") or []):
            agent_by_todo[lt["id"]] = a

    repo_cache, url_cache = {}, {}
    blocks_out = []
    for b in cfg["blocks"]:
        items = [renders[i] for i in b["todos"] if i in renders]
        missing = [i for i in b["todos"] if i not in renders]
        if missing:
            errors.append("%s: %d configured todo(s) not returned" % (b["id"], len(missing)))
        open_items = [t for t in items if t["status"] == "open"]
        done_items = [t for t in items if t["status"] == "completed"]
        wait_items = [t for t in open_items if t["owner"] == "user"]
        active_agents = []
        for t in open_items:
            a = agent_by_todo.get(t["id"])
            if a and a.get("last_active"):
                la = parse_iso(a["last_active"])
                if la and (NOW - la).total_seconds() < 7200:
                    active_agents.append({"name": a.get("name") or "agent", "last_active": iso(la),
                                          "age_minutes": age_minutes(la)})
        stamps = [t["since"] for t in items if t["since"]]
        stamps += [u["at"] for t in items for u in t["updates"][:1] if u["at"]]
        stamps += [parse_iso(a["last_active"]) for a in agents
                   if any(lt["id"] in b["todos"] for lt in (a.get("linked_todos") or [])) and a.get("last_active")]
        repos = []
        for rn in b.get("repos", []):
            if rn not in repo_cache:
                repo_cache[rn] = gh("/repos/%s/%s" % (OWNER, rn))
            r = repo_cache[rn]
            if r.get("full_name"):
                repos.append({"name": rn, "url": r["html_url"], "pushed_at": r.get("pushed_at"),
                              "private": r.get("private", False), "ok": True})
                p = parse_iso(r.get("pushed_at"))
                if p:
                    stamps.append(p)
            else:
                repos.append({"name": rn, "ok": False, "error": r.get("_error") or r.get("message", "not visible")})
        links = []
        for u in b.get("urls", []):
            if u["url"] not in url_cache:
                url_cache[u["url"]] = http_ok(u["url"])
            links.append({"label": u["label"], "url": u["url"], "ok": url_cache[u["url"]], "note": u.get("note")})
        last_change = max([s for s in stamps if s], default=None)
        newest = None
        for t in sorted(items, key=lambda x: x["since"] or dt.datetime.min.replace(tzinfo=IST), reverse=True):
            if t["updates"]:
                u = t["updates"][0]
                if newest is None or (u["at"] and newest["at"] and u["at"] > newest["at"]):
                    newest = {"text": u["text"], "at": u["at"], "todo": t["title"], "todo_id": t["id"]}
        if newest is None:
            for t in items:
                if t["description"] and (newest is None or (t["since"] and newest["at"] and t["since"] > newest["at"])):
                    newest = {"text": t["description"][:280], "at": t["since"], "todo": t["title"], "todo_id": t["id"]}
        status = "queued"
        if any(t.get("blocked") for t in open_items):
            status = "blocked"
        elif active_agents:
            status = "active"
        elif wait_items and not active_agents:
            status = "waiting"
        elif last_change and (NOW - last_change).days >= 5:
            status = "idle"
        elif open_items:
            status = "active" if active_agents else "queued"
        elif done_items:
            status = "done"
        else:
            status = "nodata"
        blocks_out.append({
            "id": b["id"], "name": b["name"], "compact": bool(b.get("compact")),
            "status": status,
            "headline": {"text": newest["text"], "at": iso(newest["at"]), "age_minutes": age_minutes(newest["at"]),
                         "todo": newest["todo"]} if newest else None,
            "done": [{"title": t["title"], "at": iso(t["since"]), "age_minutes": age_minutes(t["since"])} for t in
                     sorted(done_items, key=lambda x: x["since"] or dt.datetime.min.replace(tzinfo=IST), reverse=True)],
            "open": [{"title": t["title"], "owner": t["owner"], "since": iso(t["since"]),
                      "age_minutes": age_minutes(t["since"])} for t in open_items],
            "agents": active_agents,
            "last_change": iso(last_change), "last_change_age_minutes": age_minutes(last_change),
            "repos": repos, "links": links,
            "items": len(items), "missing": len(missing),
        })

    waiting = []
    for b in blocks_out:
        for o in b["open"]:
            if o["owner"] == "user":
                waiting.append({"text": o["title"], "why": "tracked as yours, in " + b["name"],
                                "since": o["since"], "age_minutes": o["age_minutes"], "source": "tracker"})
    for a in cfg.get("asks", []):
        t = parse_iso(a["since"])
        waiting.append({"text": a["text"], "why": a["why"], "since": iso(t),
                        "age_minutes": age_minutes(t), "source": "today"})
    waiting.sort(key=lambda w: (w["age_minutes"] if w["age_minutes"] is not None else 10**9))

    agents_out = []
    for a in sorted(agents, key=lambda x: x.get("last_active") or "", reverse=True):
        la = parse_iso(a.get("last_active"))
        brief = (a.get("task") or "").strip().split("\n")[0][:200]
        agents_out.append({
            "name": a.get("name") or "agent",
            "agent_id": a["agent_id"],
            "doing": brief,
            "last_active": iso(la), "age_minutes": age_minutes(la),
            "state": "working" if la and (NOW - la).total_seconds() < 5400 else "idle",
            "todos": [lt["title"] for lt in (a.get("linked_todos") or [])],
        })

    data = {
        "generated_at": iso(NOW),
        "generated_at_ist": NOW.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "stale_after_minutes": 300,
        "waiting_on_you": waiting,
        "agents": agents_out,
        "blocks": blocks_out,
        "errors": errors,
        "counts": {
            "waiting": len(waiting),
            "agents_working": sum(1 for a in agents_out if a["state"] == "working"),
            "blocks": len([b for b in blocks_out if not b["compact"]]),
            "open_todos": sum(len(b["open"]) for b in blocks_out),
            "urls_ok": sum(1 for b in blocks_out for l in b["links"] if l["ok"]),
            "urls_checked": sum(len(b["links"]) for b in blocks_out),
        },
    }
    out = os.path.join(ROOT, "data.json")
    with open(out, "w") as f:
        json.dump(data, f, indent=1)
    print("wrote", out, os.path.getsize(out), "bytes;",
          "waiting", data["counts"]["waiting"], "agents", data["counts"]["agents_working"],
          "blocks", data["counts"]["blocks"], "errors", errors)


if __name__ == "__main__":
    main()
