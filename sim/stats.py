"""Numbers for checking that a run's physics behaves as intended: deaths and their causes, early childhood,
thirst, sickness, water, waste and soil, settlements and herds. Read-only: it only reads the run's files."""
import glob
import json
import os
import re
from collections import Counter

from . import config as C
from . import world


def _share(s, xy, k, r=2):
    """How full the land within r tiles of xy is of resource k, against what it can hold."""
    have = cap = 0.0
    for y in range(xy[1] - r, xy[1] + r + 1):
        for x in range(xy[0] - r, xy[0] + r + 1):
            if 0 <= x < C.MAP_W and 0 <= y < C.MAP_H:
                have += s["map"]["res"][y][x].get(k, 0)
                cap += world.TERRAIN[world.terrain_at(s, x, y)].get(k, 0)
    return have / cap if cap else 0.0


def _records(run_dir):
    for path in sorted(glob.glob(os.path.join(run_dir, "chronicle", "turn_*.json"))):
        with open(path) as fh:
            yield json.load(fh)


def report(run_dir):
    with open(os.path.join(run_dir, "state.json")) as fh:
        s = json.load(fh)
    people = list(s["people"].values())
    alive = [p for p in people if p["alive"]]
    seasons = s["turn"]
    out = [f"# {os.path.basename(run_dir)}: {seasons} seasons played (year {seasons // C.YEAR + 1}), seed {s['seed']}", ""]

    out.append("## People")
    by_town = Counter(p["faction"] for p in alive)
    out.append(f"Alive: {len(alive)} ({', '.join(f'{f} {n}' for f, n in sorted(by_town.items()))})")
    dead = [p for p in people if not p["alive"]]
    causes = Counter(re.sub(r" by p\d+$| p\d+$", "", p["cause"] or "?") for p in dead)
    out.append(f"Deaths: {len(dead)}: " + (", ".join(f"{c} {n}" for c, n in causes.most_common()) or "none"))
    born = [p for p in people if p.get("born") is not None]
    out.append(f"Births: {len(born)}")
    old_enough = [p for p in born if seasons - p["born"] >= 5 * C.YEAR]
    if old_enough:
        died_young = [p for p in old_enough if not p["alive"] and p["died"] - p["born"] < 5 * C.YEAR]
        out.append(f"Died before 5, among children born at least 5 years ago: {len(died_young)} of {len(old_enough)} "
                   f"({len(died_young) / len(old_enough):.0%}; the aim is about 25%)")
    young_dead = [p for p in born if not p["alive"] and p["died"] - p["born"] < 5 * C.YEAR]
    out.append(f"All deaths under 5 so far: {len(young_dead)} of {len(born)} born "
               f"({Counter(p['cause'] for p in young_dead).most_common()})")
    out.append(f"Mothers who died in childbirth: {sum(1 for p in dead if p['cause'] == 'childbirth')}")
    kin = [p for p in born if p.get("inbred", 0) > 0]
    out.append(f"Children of related parents: {len(kin)}"
               + (f" (closest {max(p['inbred'] for p in kin):g}; died before 5: "
                  f"{sum(1 for p in kin if not p['alive'] and p['died'] - p['born'] < 5 * C.YEAR)})" if kin else ""))
    health = sorted(p["health"] for p in alive)
    if health:
        out.append(f"Health of the living: lowest {health[0]}, median {health[len(health) // 2]}")

    out += ["", "## Each season (from the chronicle)"]
    rows = []
    for rec in _records(run_dir):
        log = rec.get("chronicle", [])
        inbox = [m for msgs in (rec.get("inbox") or {}).values() for m in msgs]
        rows.append({
            "season": rec["turn"] + 1,
            "thirst": sum("went thirsty" in m for m in inbox),
            "hunger": sum("went hungry" in m for m in inbox),
            "cold": sum("suffered from the cold" in m or "without shelter" in m for m in inbox),
            "ill": sum("fell sick" in l for l in log),
            "deaths": sum(l.startswith("DEATH") for l in log),
            "births": sum(l.startswith("BIRTH") for l in log),
            "fire": sum(l.startswith("FIRE") for l in log),
            "herd sick": sum(int(l.split(": ")[1].split()[0]) for l in log if l.startswith("herd sickness")),
            "herd hungry": sum(int(l.split(": ")[1].split()[0]) for l in log if l.startswith("herd hunger")),
            "herd killed": sum(int(l.split(": ")[1].split()[0]) for l in log if l.startswith("herd predators")),
            "herd strayed": sum(int(l.split(": ")[1].split()[0]) for l in log if l.startswith("herd strayed")),
            "herd born": sum(int(l.split(": ")[1].split()[0]) for l in log if l.startswith("herd born")),
            "crops eaten": sum(l.startswith("crop eaten") for l in log),
            "beasts on people": sum(l.startswith("PREDATOR") for l in log),
            "drew water": sum(" drew " in l for l in log),
            "waste moved": sum(" picked up " in l for l in log),
            "dumped": sum(" dumped " in l for l in log),
            "founded": sum(" founded " in l for l in log),
            "frozen": int(any("froze the rivers" in m for m in inbox)),
        })
    if rows:
        keys = list(rows[0])
        out.append("| " + " | ".join(keys) + " |")
        out.append("|" + "---|" * len(keys))
        for r in rows:
            out.append("| " + " | ".join(str(r[k]) for k in keys) + " |")

    out += ["", "## Settlements"]
    for st in s["settlements"].values():
        if st.get("abandoned"):
            out.append(f"- {st['id']} ({st['faction']}) at {st['xy']}: abandoned")
            continue
        here = sum(1 for p in alive if p["xy"] == st["xy"])
        srcs = sorted({k for k, *_ in world.sources_near(s, st["xy"])}) if "springs" in s["map"] else []
        blds = Counter(b["kind"] + ("" if b["standing"] else " (ruin)") + (" (dry)" if b.get("dry") else "")
                       for b in s["structures"].values() if b["settlement"] == st["id"])
        w = world.waste_at(s, *st["xy"])
        stores = {k: round(v, 1) for k, v in st["stores"].items() if v and k in ("food", "seed", "wood", "grass", "water", "bucket", "waterskin")}
        out.append(f"- {st['id']} ({st['faction']}) '{st.get('name') or ''}' at {st['xy']} on "
                   f"{world.terrain_at(s, *st['xy'])}, founded season {st['founded'] + 1}: {here} here; water beside: "
                   f"{', '.join(srcs) or 'none'}; buildings {dict(blds)}; stores {stores}; herds {st.get('herds') or {}}"
                   + (f" (wildness {st.get('wild')})" if st.get("herds") else "")
                   + f"; grass within 2 tiles {_share(s, st['xy'], 'grass'):.0%}, wild food {_share(s, st['xy'], 'food'):.0%}; "
                   f"waste on its tile {w['fresh']:g} fresh, {w['rotted']:g} rotted")

    out += ["", "## Land and water"]
    foul = sorted((s.get("foul") or {}).items(), key=lambda kv: -kv[1])
    out.append(f"Fouled water tiles: {len(foul)}; worst: " + (", ".join(f"[{k}] {v:g}" for k, v in foul[:5]) or "none")
               + f" (people notice it, murky and smelling bad, from {C.FOUL_SHOWN_AT:g})")
    piles = sorted((s.get("waste") or {}).items(), key=lambda kv: -(kv[1]["fresh"] + kv[1]["rotted"]))
    town_tiles = {world.key(st["xy"]) for st in s["settlements"].values()}
    away = [(k, w) for k, w in piles if k not in town_tiles and w["fresh"] + w["rotted"] >= 1]
    out.append(f"Waste piles away from settlements (moved there or left by travellers): {len(away)}"
               + ("; " + ", ".join(f"[{k}] {w['fresh']:g}+{w['rotted']:g}" for k, w in away[:6]) if away else ""))
    soil = s.get("soil") or {}
    rich = sorted(((k, v) for k, v in soil.items() if v > 1.0), key=lambda kv: -kv[1])
    out.append(f"Soil above natural strength: {len(rich)} tiles" + ("; " + ", ".join(f"[{k}] {v:g}" for k, v in rich[:6]) if rich else ""))
    worn = sum(1 for v in soil.values() if v < 0.95)
    out.append(f"Soil worn below 0.95: {worn} tiles")
    fields = s.get("fields") or {}
    if fields:
        out.append("Fields growing: " + ", ".join(f"[{k}] soil {world.soil(s, *f['xy']):.2f}" for k, f in fields.items()))
    res = s["map"]["res"]
    for k in ("food", "fish", "game", "grass", "predators"):
        have = sum(r.get(k, 0) for row in res for r in row)
        cap = sum(world.TERRAIN[world.terrain_at(s, x, y)][k] for y in range(C.MAP_H) for x in range(C.MAP_W))
        out.append(f"{'Wild ' if k in ('food', 'fish', 'game') else ''}{k.capitalize() if k in ('grass', 'predators') else k} on the map: {have / cap:.0%} of what the land can hold" if cap else "")

    out += ["", "## The chance agent's last acts"]
    acts = [(rec["turn"] + 1, rec["event"]) for rec in _records(run_dir) if rec.get("event")]
    for turn, ev in acts[-8:]:
        out.append(f"- season {turn}: {ev.get('kind', '')}")
    if not acts:
        out.append("- none")
    return "\n".join(l for l in out if l is not None)
