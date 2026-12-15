#!/usr/bin/env python3
"""Five Towns: a turn-based world where five groups, each run by an AI, start with nothing.

  python3 run.py new NAME [--seed N]         create a world
  python3 run.py step NAME [--turns N]       play N seasons (default 1); stops cleanly if usage runs out
  python3 run.py step NAME --offline         play with scripted agents (no tokens) to test the engine
  python3 run.py status NAME                 who is alive, stores, recent events
  python3 run.py prompt NAME FACTION         print what a group will see next turn
  python3 run.py daily NAME [--max-turns N]  play until usage runs out (or N seasons), log progress, rebuild viewer
  python3 run.py verify NAME                 check that no journal or log has been altered
  python3 run.py viewer NAME                 rebuild the viewer in runs/NAME/viewer/
  python3 run.py viewer NAME --out DIR --recent N --logs M   a smaller copy to publish (last N seasons, M logs)
  python3 run.py audit NAME                  list narrator handouts and towns trying their luck
  python3 run.py stats NAME                  numbers for checking the physics: deaths, thirst, sickness, waste, soil
  python3 run.py live NAME                   run forever with a live viewer at http://localhost:8765
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime

from sim import audit
from sim import config as C
from sim import engine as E
from sim import journal
from sim import llm
from sim import stats
from sim import viewer
from sim import prompts as P
from sim.turn import Brain, OfflineBrain, play_turn

ROOT = os.path.dirname(os.path.abspath(__file__))


def run_dir(name):
    return os.path.join(ROOT, "runs", name)


def load(name):
    with open(os.path.join(run_dir(name), "state.json")) as fh:
        return json.load(fh)


def save(name, state):
    d = run_dir(name)
    tmp = os.path.join(d, "state.json.tmp")
    with open(tmp, "w") as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(tmp, os.path.join(d, "state.json"))   # atomic: a crash never leaves a half-written world
    snap = os.path.join(d, "history", f"start_{state['turn']:04d}.json")
    shutil.copy(os.path.join(d, "state.json"), snap)


def write_chronicle(name, rec, state):
    d = os.path.join(run_dir(name), "chronicle")
    os.makedirs(d, exist_ok=True)
    year = rec["turn"] // C.YEAR + 1
    L = [f"# Season {rec['turn'] + 1}: {rec['season']} of year {year}", "", f"**Weather:** {rec['weather']}", ""]
    if rec["event"]:
        ev = rec["event"]
        where = "everywhere" if ev.get("everywhere") or ev.get("x") is None else f"around {[ev.get('x'), ev.get('y')]} r={ev.get('radius')}"
        L += [f"**Event ({ev.get('kind', '')}, {where}):** {ev['description']}", ""]
    for fid, r in rec["replies"].items():
        L += [f"## Group {fid}", "", "**Thoughts:** " + (r.get("thoughts") or "").replace("\n", " "), ""]
        for o in r.get("orders") or []:
            acts = "; ".join(" ".join(f"{k}={v}" for k, v in a.items()) for a in o.get("actions") or [])
            L.append(f"- `{o.get('person')}`: {acts}")
            for s in o.get("say") or []:
                L.append(f"    - says to {s.get('to', 'all')}: \"{s.get('words')}\"")
        L += ["", "<details><summary>Notes</summary>", "", r.get("notes") or "", "", "</details>", ""]
        if rec["inbox"].get(fid):
            L += ["**What they learn next season:**", ""] + [f"- {m}" for m in rec["inbox"][fid]] + [""]
    if rec["encounters"]:
        L += ["## Encounters", ""]
        for e in rec["encounters"]:
            for rep in e["reply"].get("replies") or []:
                for s in rep.get("say") or []:
                    L.append(f"- round {e['round']} {e['faction']}/{rep.get('person')}: \"{s.get('words')}\"")
                for g in rep.get("give") or []:
                    L.append(f"- round {e['round']} {e['faction']}/{rep.get('person')} gives {g}")
        L.append("")
    if rec["narration"]:
        L += ["## Narrator", ""] + [f"- **{r.get('ref')}**: {r.get('outcome')}" for r in rec["narration"].get("rulings") or []] + [""]
    L += ["## Engine log", ""] + [f"- {c}" for c in rec["chronicle"]]
    with open(os.path.join(d, f"turn_{rec['turn']:04d}.md"), "w") as fh:
        fh.write("\n".join(L))
    with open(os.path.join(d, f"turn_{rec['turn']:04d}.json"), "w") as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=1)


def cmd_new(a):
    d = run_dir(a.name)
    if os.path.exists(d):
        sys.exit(f"{d} already exists")
    os.makedirs(os.path.join(d, "history"))
    state = E.new_state(a.seed)
    save(a.name, state)
    print(f"Created world '{a.name}' (seed {a.seed}) in {d}")
    print(P.full_map(state))
    for s in state["settlements"].values():
        print(f"  group {s['faction']} starts at {s['xy']}")


def record_journals(name, rec):
    d = run_dir(name)
    for fid, r in rec["replies"].items():
        enc = [e["reply"] for e in rec["encounters"] if e["faction"] == fid]
        journal.append(d, f"town_{fid}", rec["turn"], {
            "season": rec["season"], "reply": r, "encounters": enc, "received": rec["inbox"].get(fid, [])})
    journal.append(d, "event", rec["turn"], {"season": rec["season"], "reply": rec["event_reply"]})
    if rec["narration"] is not None:
        journal.append(d, "narrator", rec["turn"], {"season": rec["season"], "reply": rec["narration"]})


def play(name, turns, offline=False):
    """Play up to `turns` seasons. Returns (seasons played, why it stopped)."""
    played = 0
    for _ in range(turns):
        state = load(name)
        if not any(f["alive"] for f in state["factions"].values()):
            return played, "every group has died out"
        cache = os.path.join(run_dir(name), "raw", f"turn_{state['turn']:04d}")
        brain = OfflineBrain(cache) if offline else Brain(cache)
        print(f"Season {state['turn'] + 1} ({E.season_of(state['turn'])}, year {state['turn'] // C.YEAR + 1})...",
              flush=True)
        try:
            rec = play_turn(state, brain)
        except llm.Paused as e:
            return played, f"paused: {e}"
        write_chronicle(name, rec, state)
        record_journals(name, rec)
        save(name, state)
        viewer.build(run_dir(name))
        status_line(state, rec)
        played += 1
    return played, "reached the season limit"


def cmd_step(a):
    played, why = play(a.name, a.turns, a.offline)
    viewer.build(run_dir(a.name))
    print(f"Played {played} season(s); {why}.")
    if why.startswith("paused"):
        print("Nothing from the interrupted season was saved except finished model replies, which will be reused.\n"
              "Run the same command again later to continue.")
        sys.exit(2)


def cmd_daily(a):
    start = load(a.name)["turn"]
    started = datetime.now()
    played, why = play(a.name, a.max_turns, a.offline)
    print(write_progress(a.name, start, started, played, why))


def write_progress(name, start, started, played, why):
    d = run_dir(name)
    state = load(name)
    born = [p for p in state["people"].values() if p["born"] is not None and p["born"] >= start]
    died = [p for p in state["people"].values() if p["died"] is not None and p["died"] >= start]
    events = [h for h in state["history"] if h["turn"] >= start and h.get("event")]
    problems = journal.verify(d)
    heads = {f[:-6]: journal.head(d, f[:-6])[:16] for f in sorted(os.listdir(os.path.join(d, "journals")))} \
        if os.path.isdir(os.path.join(d, "journals")) else {}
    L = [f"## {started:%Y-%m-%d %H:%M} to {datetime.now():%H:%M}", "",
         f"- Seasons played: {played} (season {start + 1} to {state['turn']}); stopped: {why}",
         f"- Next: {E.season_of(state['turn'])} of year {state['turn'] // C.YEAR + 1}",
         "- Population: " + ", ".join(f"{fid} {len(E.alive_people(state, fid))}" for fid in state["factions"]),
         f"- Births: {len(born)}; deaths: {len(died)}" + (" (" + ", ".join(f"{p['id']}: {p['cause']}" for p in died) + ")" if died else ""),
         f"- Settlements: {sum(1 for s in state['settlements'].values() if not s.get('abandoned'))}, "
         f"structures: {len(state['structures'])}, writings: {len(state['writings'])}"]
    L += [f"- Event, season {h['turn'] + 1}: {h['event']}" for h in events]
    L += ["- Journal heads: " + ", ".join(f"{k} {v}" for k, v in heads.items()),
          "- Integrity: " + ("all journals intact" if not problems else "PROBLEMS: " + "; ".join(problems)), ""]
    L += [audit.report(d, start, state["turn"]), ""]
    with open(os.path.join(d, "progress.md"), "a") as fh:
        fh.write("\n".join(L))
    viewer.build(d)
    return "\n".join(L)


def serve(name, port):
    """Serve the run's viewer on this machine only (127.0.0.1)."""
    import functools
    import http.server
    import threading

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=os.path.join(run_dir(name), "viewer"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def cmd_live(a):
    """Run forever: a season at a time, viewer updated after each; wait out usage limits and carry on."""
    import time
    viewer.build(run_dir(a.name))
    serve(a.name, a.port)
    url = f"http://localhost:{a.port}/"
    print(f"Live viewer: {url}  (Ctrl-C stops the run safely)", flush=True)
    if not a.no_open:
        import webbrowser
        webbrowser.open(url)
    start, started, played, total = load(a.name)["turn"], datetime.now(), 0, 0
    try:
        while True:
            if a.max_turns and total >= a.max_turns:
                print(write_progress(a.name, start, started, played, f"trial of {a.max_turns} seasons complete"))
                return
            n, why = play(a.name, 1, a.offline)
            played += n
            total += n
            if why.startswith("every group"):
                print(write_progress(a.name, start, started, played, why))
                print("The world is empty. The viewer stays up until Ctrl-C.")
                while True:
                    time.sleep(3600)
            if why.startswith("paused"):
                print(write_progress(a.name, start, started, played, why))
                print(f"Waiting {a.retry_minutes} minutes before trying again...", flush=True)
                time.sleep(a.retry_minutes * 60)
                start, started, played = load(a.name)["turn"], datetime.now(), 0
    except KeyboardInterrupt:
        print("\nStopping. Nothing from an unfinished season was saved.")
        if played:
            print(write_progress(a.name, start, started, played, "stopped by hand"))


def cmd_verify(a):
    problems = journal.verify(run_dir(a.name))
    print("All journals intact." if not problems else "\n".join(problems))
    sys.exit(1 if problems else 0)


def cmd_audit(a):
    print(audit.report(run_dir(a.name)))


def cmd_stats(a):
    print(stats.report(run_dir(a.name)))


def cmd_viewer(a):
    print(viewer.build(run_dir(a.name), out=a.out, recent=a.recent, recent_logs=a.logs))


def status_line(state, rec=None):
    pops = " ".join(f"{fid}:{len(E.alive_people(state, fid))}" for fid in state["factions"])
    ev = f" | event: {rec['event'].get('kind')}" if rec and rec.get("event") else ""
    print(f"  population {pops}{ev}")


def cmd_status(a):
    state = load(a.name)
    print(f"Next season: {state['turn'] + 1} ({E.season_of(state['turn'])}, year {state['turn'] // C.YEAR + 1})")
    for fid, f in state["factions"].items():
        people = E.alive_people(state, fid)
        setts = [s for s in state["settlements"].values() if s["faction"] == fid and not s.get("abandoned")]
        print(f"\nGroup {fid} ({'alive' if f['alive'] else 'extinct'}): {len(people)} people")
        for s in setts:
            print(f"  {s['name'] or s['id']} at {s['xy']}: " + ", ".join(f"{v:g} {k}" for k, v in s["stores"].items() if v))
        for p in people:
            print(f"  {p['id']} {p['name']} age {E.years(p['age'])} health {p['health']} at {p['xy']}")
    print(f"\nWritings: {len(state['writings'])}, structures: {len(state['structures'])}")
    for h in state["history"][-6:]:
        if h.get("event"):
            print(f"  season {h['turn'] + 1}: {h['event']}")


def cmd_prompt(a):
    state = load(a.name)
    print(P.TOWN_SYSTEM if a.system else P.town_prompt(state, a.faction)[0])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new"); n.add_argument("name"); n.add_argument("--seed", type=int, default=1)
    s = sub.add_parser("step"); s.add_argument("name"); s.add_argument("--turns", type=int, default=1)
    s.add_argument("--offline", action="store_true")
    st = sub.add_parser("status"); st.add_argument("name")
    pr = sub.add_parser("prompt"); pr.add_argument("name"); pr.add_argument("faction")
    pr.add_argument("--system", action="store_true")
    dl = sub.add_parser("daily"); dl.add_argument("name"); dl.add_argument("--max-turns", type=int, default=1000)
    dl.add_argument("--offline", action="store_true")
    v = sub.add_parser("verify"); v.add_argument("name")
    vw = sub.add_parser("viewer"); vw.add_argument("name")
    vw.add_argument("--out", help="write the viewer here instead of runs/NAME/viewer/")
    vw.add_argument("--recent", type=int, help="a smaller copy for publishing: the map for only the last N seasons")
    vw.add_argument("--logs", type=int, help="with --recent: season logs for only the last M seasons (default N)")
    au = sub.add_parser("audit"); au.add_argument("name")
    sa = sub.add_parser("stats"); sa.add_argument("name")
    lv = sub.add_parser("live"); lv.add_argument("name"); lv.add_argument("--port", type=int, default=8765)
    lv.add_argument("--retry-minutes", type=int, default=30); lv.add_argument("--offline", action="store_true")
    lv.add_argument("--no-open", action="store_true")
    lv.add_argument("--max-turns", type=int, default=0, help="stop after this many seasons (0 = never)")
    a = ap.parse_args()
    {"new": cmd_new, "step": cmd_step, "status": cmd_status, "prompt": cmd_prompt, "daily": cmd_daily,
     "verify": cmd_verify, "viewer": cmd_viewer, "audit": cmd_audit, "stats": cmd_stats, "live": cmd_live}[a.cmd](a)


if __name__ == "__main__":
    main()
