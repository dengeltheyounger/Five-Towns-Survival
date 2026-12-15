"""Builds runs/NAME/viewer/ : index.html (fixed page) + data.js (the run's data).
Loading data through a <script src> works both from disk (file://) and when published.
build(run_dir, out, recent=N, recent_logs=M) writes a smaller copy for publishing: the map for the last N seasons,
the season logs for the last M, and all people, writings and the population chart."""
import glob
import json
import os
import shutil

TCODE = {"plains": "p", "forest": "f", "hills": "h", "river": "r", "marsh": "m", "lake": "l",
         "mountains": "M", "sea": "s"}
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viewer.html")


def _frame(state):
    from . import engine as E
    return {
        "turn": state["turn"],
        "terrain": ["".join(TCODE[t] for t in row) for row in state["map"]["terrain"]],
        "people": [[p["id"], p["name"] or "", p["faction"], p["xy"][0], p["xy"][1], p["health"], p["sex"],
                    E.years(p["age"]), 1 if p["restrained_by"] else 0]
                   for p in state["people"].values() if p["alive"]],
        "settlements": [[s["id"], s["name"] or "", s["faction"], s["xy"][0], s["xy"][1],
                         {k: v for k, v in s["stores"].items() if v}]
                        for s in state["settlements"].values() if not s.get("abandoned")],
        "structures": [[b["id"], b["name"], b["kind"], b["faction"], b["xy"][0], b["xy"][1], b["description"],
                        1 if b["standing"] else 0] for b in state["structures"].values()],
    }


def _season_log(rec):
    groups = {}
    for fid, r in rec["replies"].items():
        groups[fid] = {
            "thoughts": r.get("thoughts") or "",
            "notes": r.get("notes") or "",
            "orders": [{"person": o.get("person"),
                        "actions": [{k: v for k, v in a.items()} for a in o.get("actions") or []],
                        "say": o.get("say") or []} for o in r.get("orders") or []],
            "learned": rec["inbox"].get(fid, []),
        }
    enc = []
    for e in rec.get("encounters") or []:
        for rep in e["reply"].get("replies") or []:
            for s in rep.get("say") or []:
                enc.append({"group": e["faction"], "person": rep.get("person"), "to": s.get("to"), "words": s.get("words")})
    return {
        "turn": rec["turn"], "season": rec["season"], "weather": rec["weather"], "event": rec.get("event"),
        "groups": groups, "encounters": enc,
        "rulings": [{"ref": r.get("ref"), "outcome": r.get("outcome")}
                    for r in (rec.get("narration") or {}).get("rulings") or []],
    }


def build(run_dir, out=None, recent=None, recent_logs=None):
    with open(os.path.join(run_dir, "state.json")) as fh:
        state = json.load(fh)
    frames = []
    for path in sorted(glob.glob(os.path.join(run_dir, "history", "start_*.json"))):
        with open(path) as fh:
            frames.append(_frame(json.load(fh)))
    logs = []
    for path in sorted(glob.glob(os.path.join(run_dir, "chronicle", "turn_*.json"))):
        with open(path) as fh:
            logs.append(_season_log(json.load(fh)))
    data = {
        "name": os.path.basename(run_dir.rstrip("/")),
        "seed": state["seed"],
        "frames": frames,
        "logs": logs,
        "people": {pid: {"name": p["name"], "sex": p["sex"], "group": p["faction"], "born": p["born"],
                         "died": p["died"], "cause": p["cause"], "mother": p["mother"], "father": p["father"]}
                   for pid, p in state["people"].items()},
        "writings": [{"id": w["id"], "text": w["text"], "author": w["author"], "group": w["faction"],
                      "turn": w["turn"], "copy_of": w["copy_of"]} for w in state["writings"].values()],
        "objects": list(state["objects"].values()),
        "population": [h["population"] for h in state["history"]],
    }
    if recent is not None:
        full_frames, full_logs = data["frames"], data["logs"]
        first = max(0, len(full_frames) - 1 - recent)
        keep_logs = len(full_logs) - (recent if recent_logs is None else recent_logs)
        data["start_population"] = {}
        for p in full_frames[0]["people"]:
            data["start_population"][p[2]] = data["start_population"].get(p[2], 0) + 1
        data["first"], data["played"] = first, len(full_logs)
        data["frames"] = full_frames[first:]
        # logs[k] is the season that led to frames[k]; older ones are left out of this copy
        data["logs"] = [full_logs[j] if 0 <= j < len(full_logs) and j >= keep_logs else None
                        for j in range(first - 1, first - 1 + len(data["frames"]))]
    out = out or os.path.join(run_dir, "viewer")
    os.makedirs(out, exist_ok=True)
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    files = (("data.js", "window.WORLD=" + blob + ";\n"),) if recent is not None else \
        (("data.js", "window.WORLD=" + blob + ";\n"), ("data.json", blob))
    for fname, text in files:
        tmp = os.path.join(out, fname + ".tmp")
        with open(tmp, "w") as fh:
            fh.write(text)
        os.replace(tmp, os.path.join(out, fname))   # the live page never reads a half-written file
    shutil.copy(TEMPLATE, os.path.join(out, "index.html"))
    return os.path.join(out, "index.html")
