#!/usr/bin/env python3
"""Build data.json for the Krypto Shesha build-state page.

Live sources only. The plan itself lives in plan.json and is not regenerated.
  /tmp/dash/renders.ndjson   tools todos get, one JSON per todo (collector)
  /tmp/dash/tasks.json       tools tasks list --with-cost (collector)
  GitHub API                 repo state for the terminal
  HTTP checks                the live hosts
"""
import json, os, re, urllib.request, urllib.error, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
NOW = dt.datetime.now(dt.timezone.utc)
OWNER = "dakshpanchal22"
TOKEN_PATH = "/home/sandbox/.vault/github-fine-grained-token-for-best-natural-morphosis-bcd913/password"
CTO_TODO = "todo-01MARE97EHA50Q20PGWNDDF89Q"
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
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def age_minutes(t):
    return None if not t else round((NOW - t).total_seconds() / 60.0)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def http_ok(url, timeout=12):
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "Mozilla/5.0 krypto-shesha-status"})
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
        errors.append("no github token available")
    req = urllib.request.Request("https://api.github.com" + path,
                                 headers={"Accept": "application/vnd.github+json",
                                          "Authorization": "Bearer " + token,
                                          "User-Agent": "krypto-shesha-status"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r), r.status
    except urllib.error.HTTPError as e:
        return {}, e.code
    except Exception as e:
        return {"_error": str(e)}, 0


def gh_anon(path):
    req = urllib.request.Request("https://api.github.com" + path,
                                 headers={"Accept": "application/vnd.github+json",
                                          "User-Agent": "krypto-shesha-status"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.load(r), r.status
    except urllib.error.HTTPError as e:
        return {}, e.code
    except Exception as e:
        return {"_error": str(e)}, 0


def load_renders():
    out = {}
    path = "/tmp/dash/renders.ndjson"
    if not os.path.exists(path):
        return out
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
            out[t["id"]] = {"title": t.get("title", ""), "status": t.get("status", ""),
                            "since": parse_todo_ts((re.search(r'\bsince="([^"]+)"', render) or [None, None])[1]),
                            "updates": updates}
    return out


def main():
    KEY = ("krypto", "shesha", "terminal")
    NOT_TERMINAL = ("groups",)  # shesha-groups is a different project
    todos = load_renders()
    try:
        tasks = json.load(open("/tmp/dash/tasks.json"))
    except Exception:
        tasks = {"task_agents": []}
        errors.append("agent list unreadable")

    # agents attached to the terminal track
    # Owners: he wants the terminal run like a company with separate build, verification
    # and documentation owners, so each agent carries its role on the page.
    TRACK_PHRASES = ("krypto shesha", "shesha verification", "shesha docs", "shesha engine",
                     "shesha terminal", "shesha resumed", "shesha system blueprint")
    def _role(name, text):
        # role comes from the agent's own name first; the task text mentions "build"
        # inside the docs and verification briefs too, which mislabels them.
        for src in (name, text):
            if "verification" in src or "verify" in src:
                return "verification"
            if any(k in src for k in ("docs", "documentation", "blueprint")):
                return "documentation"
            if any(k in src for k in ("engine", "terminal", "build", "resumed", "spine")):
                return "build"
            if "architecture" in src:
                return "documentation"
        return "coordination"

    # off-track agents that merely mention Krypto Shesha in passing (branding, the Delta desk)
    OFF_TRACK = ("linkedin", "desk", "delta", "algo", "quant", "startup", "internship", "youtube")

    agents = []
    for a in (tasks.get("task_agents") or []):
        linked = [lt["id"] for lt in (a.get("linked_todos") or [])]
        text = ((a.get("name") or "") + " " + (a.get("task") or "")).lower()
        nm_low = (a.get("name") or "").lower()
        off = any(k in nm_low for k in OFF_TRACK)
        on_track = (not off) and (CTO_TODO in linked or any(ph in text for ph in TRACK_PHRASES))
        if not on_track:
            continue
        la = parse_iso(a.get("last_active"))
        agents.append({"name": a.get("name") or "agent",
                       "role": _role(nm_low, text),
                       "doing": (a.get("task") or "").strip().split("\n")[0][:220],
                       "last_active": iso(la), "age_minutes": age_minutes(la),
                       "state": "working" if (la and (NOW - la).total_seconds() < 5400) else "idle"})
    agents.sort(key=lambda x: x["last_active"] or "", reverse=True)

    # every repo he owns, for the blueprint and the terminal-repo lookup
    listing, _ = gh("/user/repos?per_page=100&affiliation=owner")
    repos, seen = [], set()
    for r in (listing if isinstance(listing, list) else []):
        if r.get("full_name") and r["full_name"] not in seen:
            seen.add(r["full_name"]); repos.append(r)
    anon, _ = gh_anon("/users/%s/repos?per_page=100" % OWNER)
    for r in (anon if isinstance(anon, list) else []):
        if r.get("full_name") and r["full_name"] not in seen:
            seen.add(r["full_name"]); repos.append(r)

    # The scoped token and anonymous reads both miss private repos, which would make the
    # page read as complete while half the project is invisible. The collector pulls the
    # full owner list through the connected GitHub integration and we merge it here.
    try:
        extra = json.load(open("/tmp/dash/gh_repos.json"))
    except Exception:
        extra = {}
        errors.append("integration repo list unreadable")
    private_repos = set()
    for r in (extra.get("repos") or []):
        fn = r.get("full_name") or ""
        if not fn:
            continue
        nm = fn.split("/")[-1]
        if r.get("private"):
            private_repos.add(nm)
        if fn in seen:
            continue
        seen.add(fn)
        repos.append({"full_name": fn, "name": nm, "language": r.get("language"),
                      "pushed_at": r.get("updated_at"), "html_url": r.get("html_url"),
                      "private": bool(r.get("private"))})

    # terminal repo: follow whatever repo actually carries the terminal today
    def _rank(r):
        n = r["name"].lower()
        return (3 if "terminal" in n else (2 if "shesha" in n else 1), r.get("pushed_at") or "")
    term = sorted([r for r in repos if any(k in r["name"].lower() for k in KEY)], key=_rank, reverse=True)
    if term:
        r0 = term[0]
        repo_state = {"exists": True, "name": r0["name"], "url": r0.get("html_url"),
                      "pushed_at": r0.get("pushed_at"),
                      "note": "tracked repo; the original krypto-shesha repo was deleted 21-26 Dec and its restore window closes around late March 2027"}
    else:
        repo_state = {"exists": False, "name": "none", "url": None, "pushed_at": None,
                      "note": "no terminal repo found; the original krypto-shesha repo was deleted and its restore window closes around late March 2027"}

    deploy_url = "https://krypto-shesha.vercel.app/"
    engine_url = "https://krypto-shesha-engine.dakshp5455.workers.dev/"
    deploy_ok = http_ok(deploy_url)
    engine_ok = http_ok(engine_url)

    breakage = []
    if not repo_state["exists"]:
        breakage.append("terminal source is gone: repo deleted, no local copy")
    elif (repo_state.get("note") or "").startswith("tracked"):
        pass
    if not deploy_ok:
        breakage.append("primary host not serving")

    # ---- live blueprint: read the repos that belong to the terminal ----
    # A repo counts as terminal code only if its name says so. Generic word matching
    # across unrelated repos produced false positives (a clinic route.ts is not our API),
    # so the blueprint stays empty until real terminal code exists.
    PATTERNS = {
        "Order flow": ["orderflow", "order_flow", "depth", "tape", "footprint", "cvd", "liquidations"],
        "Derivatives and options": ["funding", "basis", "openinterest", "open_interest", "options", "skew", "volsurface"],
        "On-chain and ETF flows": ["onchain", "on_chain", "etf", "whales"],
        "Gold": ["gold", "paxg", "xaut", "comex", "mcx", "cot"],
        "Macro": ["macro", "dxy", "yields"],
        "News": ["news", "rss", "wires"],
        "AI analyst": ["analyst", "assistant", "llm", "prompts"],
        "Portfolio and risk": ["portfolio", "risk", "positions", "var_"],
        "Backtesting": ["backtest", "replay"],
        "Alerts": ["alerts", "rules", "notify"],
        "API": ["instrumentmaster", "venue", "composite", "adapters"],
    }
    CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".rs", ".go",
                ".sql", ".c", ".cc", ".cpp", ".h", ".java", ".toml"}
    KEY = ("krypto", "shesha", "terminal")
    NOT_TERMINAL = ("groups",)  # shesha-groups is a different project

    terminal = [r for r in repos if any(k in r["name"].lower() for k in KEY)
                and not any(x in r["name"].lower() for x in NOT_TERMINAL)]

    def is_test_path(path):
        lp = "/" + path.lower()
        if any(k in lp for k in ("/test/", "/tests/", "/__tests__/", "/spec/", ".test.", ".spec.", "_test.")):
            return True
        return os.path.basename(path).lower().startswith("test_")

    repo_facts = {}
    scan, evidence = [], {m["name"]: [] for m in json.load(open(os.path.join(ROOT, "plan.json")))["modules"]}
    for r in terminal:
        name, br = r["name"], (r.get("default_branch") or "main")
        tree, tcode = gh("/repos/%s/%s/git/trees/%s?recursive=1" % (OWNER, name, br))
        paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"] if isinstance(tree, dict) else []
        if tcode != 200:
            if name in private_repos:
                note = "private repo; the dashboard token cannot read it, so its file count is unknown"
            else:
                note = "empty repo, no commits yet" if tcode in (404, 409) else "tree not readable with this token"
            scan.append({"name": name, "language": r.get("language"), "files": 0,
                         "pushed_at": r.get("pushed_at"), "note": note,
                         "url": r.get("html_url"), "private": name in private_repos})
            continue
        SKIP = ("node_modules/", "vendor/", "dist/", "build/", ".next/")
        code_paths = [x for x in paths if os.path.splitext(x)[1] in CODE_EXT
                      and "/." not in x and not x.startswith(".") and not x.startswith(SKIP)]
        # tests and CI are counted from the files that exist, never typed into the page
        real = [x for x in paths if not x.startswith(SKIP) and "/node_modules/" not in x]
        tfiles = [x for x in real if is_test_path(x)]
        wfiles = [x for x in real if x.startswith(".github/workflows/") and x.endswith((".yml", ".yaml"))]
        repo_facts[name] = {"tests": len(tfiles), "workflows": len(wfiles),
                            "test_sample": tfiles[:3]}
        scan.append({"name": name, "language": r.get("language"), "files": len(code_paths),
                     "pushed_at": r.get("pushed_at"), "url": r.get("html_url"),
                     "private": name in private_repos})
        # substring, not whole-token: a file called venues.js carries the venue adapter,
        # and exact-token matching silently reported the module as missing.
        low = [(x, x.lower()) for x in code_paths]
        for mod, keys in PATTERNS.items():
            for path, lp in low:
                if any(k in lp for k in keys):
                    evidence[mod].append("%s/%s" % (name, path))

    # CI runs and newest commit, read from GitHub rather than written by hand
    test_files = sum(f["tests"] for f in repo_facts.values())
    workflows = sum(f["workflows"] for f in repo_facts.values())
    last_run, last_commit = None, None
    for nm in [r["name"] for r in terminal]:
        runs, rc = gh_anon("/repos/%s/%s/actions/runs?per_page=1" % (OWNER, nm))
        for run in ((runs or {}).get("workflow_runs") or []) if isinstance(runs, dict) else []:
            cand = {"repo": nm, "conclusion": run.get("conclusion"), "status": run.get("status"),
                    "when": run.get("updated_at") or run.get("created_at"),
                    "url": run.get("html_url"), "name": (run.get("name") or "")[:60]}
            if last_run is None or (cand["when"] or "") > (last_run["when"] or ""):
                last_run = cand
        cm, cc = gh_anon("/repos/%s/%s/commits?per_page=1" % (OWNER, nm))
        if isinstance(cm, list) and cm:
            c0 = cm[0]
            cand = {"repo": nm, "sha": (c0.get("sha") or "")[:7],
                    "message": ((c0.get("commit") or {}).get("message") or "").split("\n")[0][:120],
                    "when": ((c0.get("commit") or {}).get("author") or {}).get("date"),
                    "url": c0.get("html_url")}
            if last_commit is None or (cand["when"] or "") > (last_commit["when"] or ""):
                last_commit = cand

    if test_files == 0 and workflows == 0:
        tests_summary = "no test files and no CI workflows in %d terminal repos" % len(terminal)
        tests_state = "bad"
    elif test_files == 0:
        tests_summary = "no test files; %d CI workflow%s configured" % (workflows, "" if workflows == 1 else "s")
        tests_state = "bad"
    elif last_run and last_run.get("conclusion"):
        tests_summary = "%d test files, %d workflow%s; last CI run %s" % (
            test_files, workflows, "" if workflows == 1 else "s", last_run["conclusion"])
        tests_state = "good" if last_run["conclusion"] == "success" else "bad"
    else:
        tests_summary = "%d test files, %d workflow%s; no CI run recorded" % (
            test_files, workflows, "" if workflows == 1 else "s")
        tests_state = "wait"
    if workflows == 0 and last_run and "pages" in (last_run.get("name") or "").lower():
        tests_summary += "; the only runs are GitHub Pages deploys, not tests"
    tests_state_out = {"summary": tests_summary, "state": tests_state,
                       "files": test_files, "workflows": workflows,
                       "by_repo": {k: v["tests"] for k, v in repo_facts.items()},
                       "sample": [x for f in repo_facts.values() for x in f["test_sample"]][:5],
                       "last_run": last_run}

    # the tracked repo is whichever track repo moved most recently, so a new empty repo
    # does not leave the page pointing at a repo that has not been touched since 26 Dec
    if scan:
        top = sorted(scan, key=lambda x: x.get("pushed_at") or "", reverse=True)[0]
        with_code = [x for x in scan if x.get("files")]
        repo_state = {"exists": True, "name": top["name"], "url": top.get("url"),
                      "pushed_at": top.get("pushed_at"), "files": top.get("files"),
                      "note": top.get("note") or ("%d code files on the default branch" % top["files"]),
                      "others": ["%s: %s files, last push %s" % (x["name"], x.get("files"),
                                 (x.get("pushed_at") or "")[:10]) for x in scan if x["name"] != top["name"]],
                      "code_repo": (with_code[0]["name"] if with_code else None)}

    plan = json.load(open(os.path.join(ROOT, "plan.json")))
    blueprint = {
        "scanned": len(terminal),
        "watched": len(repos),
        "scanned_at": NOW.astimezone(IST).strftime("%H:%M IST"),
        "rule": "a repo counts as terminal code when its name contains krypto, shesha or terminal",
        "repos": scan,
        "modules": [{"name": m["name"], "verdict": m["verdict"], "files": len(evidence.get(m["name"], [])),
                     "sample": evidence.get(m["name"], [])[:3]} for m in plan["modules"]],
        "spine_files": len(evidence.get("API", [])),
    }
    snap_path = os.path.join(ROOT, "blueprint-snapshot.json")
    prev = None
    if os.path.exists(snap_path):
        try:
            prev = json.load(open(snap_path))
        except Exception:
            prev = None
    diff = []
    if prev:
        prev_mods = {m["name"]: m["files"] for m in prev.get("modules", [])}
        for m in blueprint["modules"]:
            was = prev_mods.get(m["name"])
            if was is None:
                diff.append("+ module %s" % m["name"])
            elif was != m["files"]:
                diff.append("%s %s: %d -> %d files" % ("+" if m["files"] > was else "-", m["name"], was, m["files"]))
        prev_repos, now_repos = {r["name"] for r in prev.get("repos", [])}, {r["name"] for r in scan}
        prev_files = {r["name"]: r.get("files", 0) for r in prev.get("repos", [])}
        for r in scan:
            was = prev_files.get(r["name"])
            if was is not None and was != r.get("files", 0):
                diff.append("%s %s: %d -> %d files" % ("+" if r.get("files", 0) > was else "-",
                                                       r["name"], was, r.get("files", 0)))
        for n in sorted(now_repos - prev_repos):
            diff.append("+ repo %s" % n)
        for n in sorted(prev_repos - now_repos):
            diff.append("- repo %s" % n)
        blueprint["since"] = prev.get("scanned_at")
    else:
        blueprint["since"] = None
        diff.append("first scan: baseline recorded")
    blueprint["diff"] = diff
    json.dump({"scanned_at": blueprint["scanned_at"], "repos": scan, "modules": blueprint["modules"]},
              open(snap_path, "w"), indent=1)

    # track status: parked is a fact only main can set, never inferred from git
    try:
        track = json.load(open(os.path.join(ROOT, "track.json")))
    except Exception:
        track = {"state": "unknown", "note": "no track.json"}
    parked = track.get("state") in ("parked", "paused")
    if parked:
        # a held track has no working owners, whatever their last report time says
        for a in agents:
            a["state"] = "held"
    newest_agent = max([a["age_minutes"] for a in agents if a.get("age_minutes") is not None], default=None)
    last_push_age = None
    lp = parse_iso(repo_state.get("pushed_at") or "")
    if lp:
        last_push_age = round((NOW - lp).total_seconds() / 60.0)
    quiet_hours = None
    if newest_agent is not None:
        quiet_hours = round(newest_agent / 60.0, 1)
    track["last_push_age_minutes"] = last_push_age
    track["newest_agent_age_minutes"] = newest_agent
    track["quiet_hours"] = quiet_hours
    track["stalled"] = bool((not parked) and newest_agent is not None and newest_agent > 180)

    data = {
        "track": track,
        "blueprint": blueprint,
        "generated_at": iso(NOW),
        "generated_at_ist": NOW.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "stale_after_minutes": 300,
        "engineering": {
            "repo": repo_state,
            "deploy": {"host": "vercel", "url": deploy_url, "ok": deploy_ok},
            "engine": {"url": engine_url, "ok": engine_ok},
            "tests": tests_state_out,
            "build": {"text": (("%s %s" % (last_commit["repo"], last_commit["sha"])) if last_commit else "no commits in any terminal repo"),
                      "message": (last_commit or {}).get("message"),
                      "when": (last_commit or {}).get("when"),
                      "url": (last_commit or {}).get("url")},
            "breakage": breakage,
            "checked_at": NOW.astimezone(IST).strftime("%H:%M IST"),
        },
        "agents": agents,
        "tracker": {CTO_TODO: {"status": todos.get(CTO_TODO, {}).get("status"),
                              "last_update": (todos.get(CTO_TODO, {}).get("updates") or [{}])[0].get("text", "")[:300]}},
        "errors": errors,
    }
    out = os.path.join(ROOT, "data.json")
    json.dump(data, open(out, "w"), indent=1)
    print("wrote", out, os.path.getsize(out), "bytes;", "agents", len(agents),
          "repo", repo_state["exists"], "deploy", deploy_ok, "engine", engine_ok, "errors", errors)


if __name__ == "__main__":
    main()
