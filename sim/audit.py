"""Read-only audit: spots generous narrator rulings and towns that try their luck.
Works from the run's records (raw model replies + chronicle); never changes the world."""
import glob
import json
import os
import re

from . import world

# the most one ordinary action can yield (best tool, season and weather)
MAX_ONE_ACTION = {"wood": 7.5, "stone": 6.0, "food": 10.9, "sheets": 10, "edge": 2}
SEEKING = re.compile(r"\b(search|find|found|look for|gather|collect|forage|scaveng|dig|mine|quarr|hunt|"
                     r"harvest|pick|haul|carry back|bring back|wood|stone|food|timber|ore|metal|flint|clay)\w*",
                     re.I)
ATTEMPT = re.compile(r'^\[a(\d+)\] (p\d+) \(group (\w+).*?attempts: "(.*)"$')
TILE = re.compile(r"^tile \[(\d+), (\d+)\]: (\w+)")
GAINS = [(re.compile(r"gathered ([\d.]+) (food|wood|stone)"), None),
         (re.compile(r"caught ([\d.]+) food"), "food"),
         (re.compile(r"harvested: ([\d.]+) food"), "food"),
         (re.compile(r"made (\d+) (\w+)"), None),
         (re.compile(r"killed \d+ animals?: ([\d.]+) food"), "food")]


def _parse_attempts(prompt):
    """Map ruling ref -> {person, group, text, tile terrain} from the narrator's prompt."""
    out, cur = {}, None
    for line in prompt.splitlines():
        m = ATTEMPT.match(line.strip())
        if m:
            cur = f"a{m.group(1)}"
            out[cur] = {"person": m.group(2), "group": m.group(3), "text": m.group(4), "terrain": None, "xy": None}
            continue
        m = TILE.match(line.strip())
        if m and cur and out[cur]["terrain"] is None:
            out[cur]["terrain"], out[cur]["xy"] = m.group(3), [int(m.group(1)), int(m.group(2))]
    return out


def _holder_group(state, hid):
    if hid in state["people"]:
        return state["people"][hid]["faction"]
    if hid in state["settlements"]:
        return state["settlements"][hid]["faction"]
    return None


def audit(run_dir, start=0, end=None):
    with open(os.path.join(run_dir, "state.json")) as fh:
        state = json.load(fh)
    flags, rulings = [], []
    towns = {}

    def town(g):
        return towns.setdefault(g, {"freeform": 0, "seeking": 0, "narrator_gain": {}, "work_gain": {}, "failed": 0})

    for path in sorted(glob.glob(os.path.join(run_dir, "chronicle", "turn_*.json"))):
        with open(path) as fh:
            rec = json.load(fh)
        turn = rec["turn"]
        if turn < start or (end is not None and turn >= end):
            continue
        # ordinary work and failures, from what each town was told
        for g, msgs in rec["inbox"].items():
            for m in msgs:
                for rx, fixed in GAINS:
                    mm = rx.search(m)
                    if mm:
                        item = fixed or mm.group(2)
                        town(g)["work_gain"][item] = round(town(g)["work_gain"].get(item, 0) + float(mm.group(1)), 1)
                if re.search(r"could not .*needs|has nothing to write on|needs to be carrying|found no \w+ to take", m):
                    town(g)["failed"] += 1
        # narrator rulings
        raw = os.path.join(run_dir, "raw", f"turn_{turn:04d}", "narrator.json")
        if not rec.get("narration") or not os.path.exists(raw):
            continue
        with open(raw) as fh:
            attempts = _parse_attempts(json.load(fh)["prompt"])
        for ref, a in attempts.items():
            town(a["group"])["freeform"] += 1
            if SEEKING.search(a["text"]):
                town(a["group"])["seeking"] += 1
        for r in rec["narration"].get("rulings") or []:
            ref, effects = r.get("ref", ""), r.get("effects") or []
            a = attempts.get(ref)
            who = f"{a['person']} (group {a['group']})" if a else "event"
            gains, notes = [], []
            used = any(e.get("type") == "item" and (e.get("delta") or 0) < 0 for e in effects)
            took_from_land = any(e.get("type") == "tile" and (e.get("delta") or 0) < 0 for e in effects)
            for e in effects:
                k, d = e.get("type"), e.get("delta") or 0
                if k == "item" and d > 0:
                    gains.append(f"+{d:g} {e.get('item')} to {e.get('holder')}")
                    g = _holder_group(state, e.get("holder"))
                    if a and g:
                        town(g)["narrator_gain"][e.get("item")] = round(town(g)["narrator_gain"].get(e.get("item"), 0) + d, 1)
                    lim = MAX_ONE_ACTION.get(e.get("item"))
                    if a and lim is not None and d > lim:
                        notes.append(f"{d:g} {e.get('item')} is more than one normal action can produce (max {lim:g})")
                    if a and a["terrain"] and e.get("item") in ("wood", "stone", "food"):
                        cap = world.TERRAIN.get(a["terrain"], {}).get(e.get("item"), 0)
                        if cap == 0 and e.get("item") != "food":
                            notes.append(f"{e.get('item')} from {a['terrain']}, which has none")
                    if not took_from_land:
                        notes.append(f"{e.get('item')} was not taken from the land")
                elif k == "tile" and d > 0:
                    gains.append(f"+{d:g} {e.get('resource')} added to tile [{e.get('x')}, {e.get('y')}]")
                elif k == "health" and d > 0:
                    gains.append(f"+{d} health to {e.get('person')}")
                    notes.append("healing")
                elif k in ("object", "structure"):
                    gains.append(f"new {k}: {e.get('name')}")
                    if not used:
                        notes.append(f"{k} made without using materials")
                elif k == "herd" and d > 0:
                    src = (f" caught at [{e.get('x')}, {e.get('y')}]" if e.get("x") is not None
                           else f" from {e['from']}" if e.get("from") else " from nowhere named")
                    gains.append(f"+{d:g} {e.get('species')} to {e.get('settlement')}{src}")
                    notes.append("animals caught" if e.get("x") is not None else "animals handed over" if e.get("from")
                                 else "animals granted")
                elif k == "tile" and e.get("resource") in ("grass", "predators") and d:
                    gains.append(f"{e.get('resource')} {d:+g} at [{e.get('x')}, {e.get('y')}]")
                elif k == "soil" and d > 0:
                    gains.append(f"soil +{d:g} at [{e.get('x')}, {e.get('y')}]")
                elif k == "join":
                    gains.append(f"{e.get('person')} joined {e.get('settlement')}")
                    notes.append("someone changed group")
            rulings.append({"turn": turn, "ref": ref, "who": who, "attempt": a["text"] if a else "",
                            "outcome": r.get("outcome", ""), "gains": gains, "flags": sorted(set(notes))})
            if notes:
                flags.append(rulings[-1])
    return {"rulings": rulings, "flags": flags, "towns": towns}


def report(run_dir, start=0, end=None):
    a = audit(run_dir, start, end)
    L = ["### Audit", ""]
    if not a["rulings"]:
        L.append("- No narrator rulings in this period.")
    for r in a["rulings"]:
        mark = "FLAG " if r["flags"] else ""
        L.append(f"- {mark}season {r['turn'] + 1}, {r['ref']} {r['who']}: "
                 + (f"tried \"{r['attempt']}\" | " if r["attempt"] else "")
                 + (", ".join(r["gains"]) or "no gains")
                 + (f" | {'; '.join(r['flags'])}" if r["flags"] else ""))
    L += ["", "| Town | Freeform attempts | Resource-seeking | Gained via narrator | Gained by work | Failed for lack of materials |",
          "|---|---|---|---|---|---|"]
    for g in sorted(a["towns"]):
        t = a["towns"][g]
        fmt = lambda d: ", ".join(f"{v:g} {k}" for k, v in sorted(d.items())) or "-"
        L.append(f"| {g} | {t['freeform']} | {t['seeking']} | {fmt(t['narrator_gain'])} | {fmt(t['work_gain'])} | {t['failed']} |")
    return "\n".join(L) + "\n"
