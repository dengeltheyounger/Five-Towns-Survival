"""World state and turn resolution. Pure mechanics: no LLM calls happen here.

A turn (one season) is resolved in phases:
  1. apply_orders()      - every group's orders, action slot by slot
  2. speech()            - what people said at the end of their actions
  3. (encounter talk and narrator rulings are applied by run.py via apply_* helpers)
  4. upkeep()            - eating, winter, sickness, births, deaths, harvest, regrowth
"""
import math
import random

from . import config as C
from . import herds as H
from . import world

RESOURCES = ("food", "seed", "wood", "stone", "sheets", "hide", "grass")   # put into the stores when people come home
WASTES = ("waste", "rotted waste")
ITEMS = RESOURCES + ("edge", "water", "waterskin", "bucket") + WASTES
OLD_ITEMS = {"tool": "edge", "weapon": "edge"}   # merged 2026-12-14: one hafted edge, used however people choose
FACTION_IDS = "ABCDEFGHIJ"


# ---------------------------------------------------------------- helpers ---
def new_id(state, prefix):
    state["next_id"] += 1
    return f"{prefix}{state['next_id']}"


def season_of(turn):
    return C.SEASONS[turn % C.YEAR]


def years(age_seasons):
    return age_seasons // C.YEAR


def alive_people(state, faction=None):
    return [p for p in state["people"].values()
            if p["alive"] and (faction is None or p["faction"] == faction)]


def people_at(state, xy):
    xy = list(xy)
    return [p for p in state["people"].values() if p["alive"] and p["xy"] == xy]


def settlement_at(state, xy):
    for s in state["settlements"].values():
        if s["xy"] == list(xy) and not s.get("abandoned"):
            return s
    return None


def own_settlement_here(state, p):
    s = settlement_at(state, p["xy"])
    return s if s and s["faction"] == p["faction"] else None


def label(p, viewer_faction=None):
    """How a person appears. Own people by name. Anyone else by id and what can be seen of them,
    with the name the viewer's own group has given them, if it has given one."""
    if viewer_faction is not None and p["faction"] != viewer_faction:
        who = "woman" if p["sex"] == "f" else "man"
        if years(p["age"]) < 16:
            who = "girl" if p["sex"] == "f" else "boy"
        n = p["inv"].get("edge", 0)
        extra = f", carrying {n:g} hafted edge{'s' if n != 1 else ''}" if n > 0 else ""
        given = (_FACTIONS.get(viewer_faction) or {}).get("names_for", {}).get(p["id"])
        return f"{given + ' ' if given else ''}({p['id']}, {who}, about {years(p['age'])}{extra})"
    return f"{p['name'] or 'unnamed'} ({p['id']})"


_FACTIONS = {}   # set by normalize(): lets label() look up the names a group has given to others


def other_sname(s, viewer_faction):
    """A settlement not the viewer's own, by the name the viewer's group gave it, if any."""
    given = (_FACTIONS.get(viewer_faction) or {}).get("names_for", {}).get(s["id"])
    return f"{given} ({s['id']})" if given else s["id"]


def sname(s):
    return f"{s['name'] or 'your unnamed settlement'} ({s['id']})"


def can_act(p):
    return p["alive"] and p["age"] >= C.NURSING_AGE and not p["restrained_by"]


def load(p):
    return round(sum(C.WEIGHT.get(k, 0) * v for k, v in p["inv"].items()), 2)


def led(p):
    return sum((p.get("animals") or {}).values())


def capacity(p):
    return round(C.CARRY_CAPACITY * age_factor(p) + H.pack_load(p.get("animals")), 1)


def vessel_room(inv):
    """How much water the vessels in this inventory or store can hold."""
    return sum(C.VESSELS[k] * inv.get(k, 0) for k in C.VESSELS)


def room_for(p, item):
    """How much more of an item this person can carry."""
    w = C.WEIGHT.get(item, 0)
    room = float("inf") if not w else max(0.0, round((capacity(p) - load(p)) / w, 1))
    if item == "water":
        room = min(room, max(0.0, vessel_room(p["inv"]) - p["inv"].get("water", 0)))
    return room


def move_range(p):
    yrs = years(p["age"])
    for limit, rng_ in sorted(C.CHILD_MOVE_RANGE.items()):
        if yrs < limit:
            return rng_
    return C.MOVE_RANGE


def frailty(p):
    young = C.CHILD_FRAILTY if C.NURSING_AGE <= p["age"] < C.CHILD_FOOD_AGE else 1.0
    return young * (1 + C.INBREEDING_FRAILTY * p.get("inbred", 0))


def kinship(state, a, b, memo=None):
    """Coefficient of kinship of two people (ids): the chance that a gene drawn from each is the same one,
    inherited from a shared ancestor. People who woke in the land, and unknown parents, count as unrelated."""
    memo = {} if memo is None else memo
    if not a or not b:
        return 0.0
    k = (a, b) if a <= b else (b, a)
    if k in memo:
        return memo[k]
    pa, pb = state["people"].get(a), state["people"].get(b)
    if not pa or not pb:
        v = 0.0
    elif a == b:
        v = 0.5 * (1 + kinship(state, pa["mother"], pa["father"], memo))
    else:
        if (pa["born"] if pa["born"] is not None else -1) < (pb["born"] if pb["born"] is not None else -1):
            pa, pb = pb, pa   # go up through the younger one, who cannot be the other's ancestor
        if pa["born"] is None:
            v = 0.0           # both woke in the land
        else:
            v = 0.5 * (kinship(state, pa["mother"], pb["id"], memo) + kinship(state, pa["father"], pb["id"], memo))
    memo[k] = v
    return v


def is_baby(p):
    return p["alive"] and p["age"] < C.NURSING_AGE


def nursing(state, mother):
    """Living babies this woman is nursing: her own, and any whose mother died and whom she took up."""
    return [q for q in alive_people(state) if (q.get("nurse") or q["mother"]) == mother["id"] and is_baby(q)]


def nurse_of(state, baby):
    """The woman who nurses a baby: its mother, unless another woman took it up after the mother died."""
    return state["people"].get(baby.get("nurse") or baby["mother"])


def age_factor(p):
    """Strength grows through childhood (half by 10, then steadily to full at 16) and declines in old age."""
    yrs = years(p["age"])
    if p["age"] < C.ADULT_AGE:
        if yrs < 10:
            return yrs / 20
        adult = C.ADULT_AGE // C.YEAR
        return 0.5 + 0.5 * (yrs - 10) / (adult - 10)
    if yrs > C.DECLINE_AGE:
        return max(C.ELDER_MIN_OUTPUT, 1 - C.ELDER_DECLINE_PER_YEAR * (yrs - C.DECLINE_AGE))
    return 1.0


def vigor(p):
    """How much a body can get done: follows health, age and weariness."""
    health = max(0.1, p["health"] / 100)
    weary = max(0.4, 1 - C.FATIGUE_OUTPUT_LOSS * p.get("fatigue", 0))
    return health * age_factor(p) * weary


def has(p, item):
    return p["inv"].get(item, 0) > 0


def pay(state, p, cost):
    """Pay a cost from what the person carries, then from their own settlement if standing in it."""
    s = own_settlement_here(state, p)
    for k, v in cost.items():
        avail = p["inv"].get(k, 0) + (s["stores"].get(k, 0) if s else 0)
        if avail + 1e-9 < v:
            return False
    for k, v in cost.items():
        from_p = min(p["inv"].get(k, 0), v)
        p["inv"][k] = round(p["inv"].get(k, 0) - from_p, 2)
        rest = v - from_p
        if rest > 0:
            s["stores"][k] = round(s["stores"][k] - rest, 2)
    return True


def cost_str(cost):
    return ", ".join(f"{v} {k}" for k, v in cost.items() if v)


# ------------------------------------------------------------------- init ---
def new_state(seed):
    m, towns = world.generate(seed)
    rng = random.Random(f"{seed}-people")
    state = {
        "seed": seed, "turn": 0, "map": m, "next_id": 0,
        "factions": {}, "settlements": {}, "people": {}, "structures": {},
        "writings": {}, "objects": {}, "fields": {}, "soil": {}, "features": {},
        "weather": None, "event": None, "history": [],
    }
    for i, (x, y) in enumerate(towns):
        fid = FACTION_IDS[i]
        sid = new_id(state, "s")
        state["settlements"][sid] = {
            "id": sid, "name": None, "faction": fid, "xy": [x, y], "founded": 0,
            "stores": dict({k: 0 for k in ITEMS}, **{k: rng.randint(lo, hi) for k, (lo, hi) in C.START_STORES.items()}),
            "writings": [], "objects": [], "herds": {},
        }
        state["factions"][fid] = new_faction(fid)
        n = rng.randint(*C.START_PEOPLE)
        kids = rng.randint(*C.START_CHILDREN)
        folk = [(sex, rng.randint(17, 32)) for sex in "fm" * C.START_YOUNG]
        folk += [(rng.choice("fm"), rng.randint(17, 45)) for _ in range(n - kids - len(folk))]
        folk += [(rng.choice("fm"), rng.randint(3, 14)) for _ in range(kids)]
        rng.shuffle(folk)
        for sex, age in folk:
            pid = new_id(state, "p")
            state["people"][pid] = new_person(pid, None, sex, age * C.YEAR + rng.randint(0, 3), fid, sid, [x, y])
    state["weather"] = world.roll_weather(random.Random(f"{seed}-weather-0"), season_of(0))
    update_perception(state)
    return state


def new_faction(fid):
    return {"id": fid, "alive": True, "notes": "", "explored": [], "strangers_seen": [],
            "inbox": [], "seen_writings": [], "first_turn": True}


def new_person(pid, name, sex, age, faction, home, xy, mother=None, father=None, born=None):
    return {
        "id": pid, "name": name, "sex": sex, "age": age, "health": 100, "faction": faction,
        "home": home, "xy": list(xy), "alive": True, "sick": 0, "pregnant": 0, "father_of_child": None,
        "restrained_by": None, "fatigue": 0, "inv": {k: 0 for k in ITEMS}, "writings": [], "objects": [],
        "mother": mother, "father": father, "born": born, "died": None, "cause": None,
        "flags": {}, "inbred": 0.0, "nurse": None,
    }


def normalize(state):
    """Bring a saved world up to the current item list (new items start at zero; tools and
    weapons from before the 2026-12-14 change become hafted edges)."""
    for inv in [p["inv"] for p in state["people"].values()] + [st["stores"] for st in state["settlements"].values()]:
        for old, new in OLD_ITEMS.items():
            if old in inv:
                inv[new] = round(inv.get(new, 0) + inv.pop(old), 2)
        for k in ITEMS:
            inv.setdefault(k, 0)
    for p in state["people"].values():
        p.setdefault("animals", {})
        p.setdefault("nurse", None)
    for p in sorted(state["people"].values(), key=lambda q: q["born"] if q["born"] is not None else -1):
        if "inbred" not in p:   # saved before kinship mattered
            p["inbred"] = round(kinship(state, p["mother"], p["father"]), 4)
    state.setdefault("waste", {})
    state.setdefault("foul", {})
    if "foul_in" not in state:   # saved before foulness was carried down the whole river in one season
        state["foul_in"] = world.foul_inputs_from(state)
    state["map"].setdefault("springs", [])
    for y, row in enumerate(state["map"]["res"]):   # saved before grass and predators were on the land: both start full
        for x, r in enumerate(row):
            caps = world.TERRAIN[world.terrain_at(state, x, y)]
            for k in ("grass", "predators"):
                r.setdefault(k, caps.get(k, 0))
    for s in state["settlements"].values():   # herds kept before wildness was counted were tame
        s.setdefault("herds", {})
        s.setdefault("wild", {})
        for sp in s["herds"]:
            s["wild"].setdefault(sp, 0.0)
    for f in state["factions"].values():
        f.setdefault("names_for", {})
    # tiles hold no more than the land can now hold (wild food, fish and game were scaled down on 2026-12-14)
    for y, row in enumerate(state["map"]["res"]):
        for x, r in enumerate(row):
            caps = world.TERRAIN[world.terrain_at(state, x, y)]
            for k in world.RESOURCE_KEYS:
                if k in r and r[k] > caps.get(k, 0):
                    r[k] = caps.get(k, 0)
                # saved while a tile could be overdrawn (fixed 2026-12-14): an overdrawn tile is bare ground
                if k in r and not (math.isfinite(r[k]) and r[k] >= 0):
                    r[k] = 0.0
    if "cleared" not in state["map"]:   # saved before cleared forest could grow back: find it from the first map
        first, _ = world.generate(state["seed"])
        state["map"]["cleared"] = {f"{x},{y}": 0 for y, row in enumerate(state["map"]["terrain"])
                                   for x, tn in enumerate(row)
                                   if tn == "plains" and first["terrain"][y][x] == "forest"}
    _FACTIONS.clear()
    _FACTIONS.update(state["factions"])


# ------------------------------------------------------------- perception ---
def update_perception(state):
    for f in state["factions"].values():
        explored = set(map(tuple, f["explored"]))
        strangers = set()
        for p in alive_people(state, f["id"]):
            r = 2 if world.terrain_at(state, *p["xy"]) == "hills" else 1
            x, y = p["xy"]
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < C.MAP_W and 0 <= ny < C.MAP_H:
                        explored.add((nx, ny))
            for q in alive_people(state):
                if q["faction"] != f["id"] and world.dist(p["xy"], q["xy"]) <= r:
                    strangers.add(tuple(q["xy"]))
        f["explored"] = sorted(map(list, explored))
        f["strangers_seen"] = sorted(map(list, strangers))


# ----------------------------------------------------------------- orders ---
class Turn:
    """Collects everything that happened this turn: per-group inboxes and the observer chronicle."""

    def __init__(self, state):
        self.state = state
        self.rng = random.Random(f"{state['seed']}-turn-{state['turn']}")
        self.inbox = {fid: [] for fid in state["factions"]}
        self.chron = []           # observer-only log lines
        self.spoken = []          # (speaker_id, xy, to, words)
        self.freeform = []        # queued 'other' actions for the narrator
        self.pending_pregnancies = []   # conceived this season; made known at the season's end
        self.rested, self.cared = set(), {}
        self.tending = {}         # carer id -> ids of the people they tended this season
        self.visited = {}         # person id -> tiles walked through this season (they can drink along the way)
        self.worked = {}          # person id -> tiles they farmed this season
        self.heavy = {}
        self.tended = {}   # settlement id -> people who tended its herds this season

    def tell(self, fid, msg):
        if fid in self.inbox:
            self.inbox[fid].append(msg)

    def log(self, msg):
        self.chron.append(msg)


def apply_names(state, t, fid, names):
    for n in names or []:
        oid, name = n.get("id"), (n.get("name") or "").strip()[:40]
        if not name:
            continue
        if oid in state["people"] and state["people"][oid]["faction"] == fid:
            state["people"][oid]["name"] = name
            t.log(f"[{fid}] named {oid} '{name}'")
        elif oid in state["settlements"] and state["settlements"][oid]["faction"] == fid:
            state["settlements"][oid]["name"] = name
            t.log(f"[{fid}] named settlement {oid} '{name}'")
        elif oid in state["people"] or oid in state["settlements"]:
            # someone else, or someone else's settlement: the name is this group's own word for them
            state["factions"][fid].setdefault("names_for", {})[oid] = name
            t.log(f"[{fid}] calls {oid} '{name}'")


def apply_orders(state, t, orders_by_faction):
    """orders_by_faction: fid -> list of {person, actions:[...], say:[...]}"""
    plans = {}
    for fid, orders in orders_by_faction.items():
        for o in orders or []:
            p = state["people"].get(o.get("person"))
            if not p or p["faction"] != fid or not p["alive"]:
                continue
            if p["id"] in plans:
                continue
            if not can_act(p):
                why = "is restrained" if p["restrained_by"] else "is too young"
                if o.get("actions"):
                    t.tell(fid, f"{label(p)} {why} and could not act.")
                plans[p["id"]] = {"actions": [], "say": o.get("say") or []}
                continue
            acts = [a for a in (o.get("actions") or []) if isinstance(a, dict)]
            # lying together does not use up one of a person's actions (2026-12-14): it happens after them,
            # where the two end up, like speech. At most one a season.
            plans[p["id"]] = {"actions": [a for a in acts if a.get("verb") != "child"][:C.ACTIONS_PER_PERSON],
                              "child": [a for a in acts if a.get("verb") == "child"][:1],
                              "say": o.get("say") or []}
    for slot in range(C.ACTIONS_PER_PERSON):
        batch = [(pid, pl["actions"][slot]) for pid, pl in plans.items() if len(pl["actions"]) > slot]
        t.rng.shuffle(batch)
        batch.sort(key=lambda b: 0 if b[1].get("verb") == "move" else 1)  # moves first, rest random
        for pid, a in batch:
            p = state["people"][pid]
            if not can_act(p):
                continue
            verb = a.get("verb")
            if a.get("item") in OLD_ITEMS:   # notes written before the change still say tool or weapon
                a["item"] = OLD_ITEMS[a["item"]]
            fn = HANDLERS.get(verb)
            if fn:
                t.heavy[pid] = t.heavy.get(pid, 0) + C.HEAVY_WORK.get(verb, 0)
            if not fn:
                t.tell(p["faction"], f"{label(p)}: unknown action '{verb}'.")
                continue
            try:
                fn(state, t, p, a)
            except (KeyError, TypeError, ValueError) as e:
                t.tell(p["faction"], f"{label(p)} could not {verb}: bad instructions ({e}).")
    batch = [(pid, pl["child"][0]) for pid, pl in plans.items() if pl.get("child")]
    t.rng.shuffle(batch)
    for pid, a in batch:
        p = state["people"][pid]
        if not can_act(p):
            continue
        try:
            do_child(state, t, p, a)
        except (KeyError, TypeError, ValueError) as e:
            t.tell(p["faction"], f"{label(p)} could not lie with anyone: bad instructions ({e}).")
    return plans


def target_person(state, p, tid):
    q = state["people"].get(tid)
    if not q or not q["alive"]:
        return None, "no such living person"
    if q["xy"] != p["xy"]:
        return None, "they are not in the same place"
    if q["id"] == p["id"]:
        return None, "cannot target themselves"
    return q, None


def work_tile(state, p, a):
    if a.get("x") is None or a.get("y") is None:
        return tuple(p["xy"])
    xy = (int(a["x"]), int(a["y"]))
    if world.dist(xy, p["xy"]) > 1:
        raise ValueError("work must be on their own tile or an adjacent one")
    return xy


def power(state, t, p):
    if not p["alive"] or p["restrained_by"]:
        return 0.0
    v = vigor(p) * (1.5 if has(p, "edge") else 1.0)
    return v * t.rng.uniform(0.6, 1.4)


def side_power(state, t, p):
    """A person's strength plus some help from able companions of the same group in the same place."""
    total = power(state, t, p)
    for q in people_at(state, p["xy"]):
        if q["id"] != p["id"] and q["faction"] == p["faction"] and can_act(q):
            total += 0.3 * power(state, t, q)
    return total


def contest(state, t, a, b):
    return side_power(state, t, a) > side_power(state, t, b)


# ---------------------------------------------------------------- actions ---
def see_along_route(state, t, p, steps):
    """People see the land they walk through, and anyone they pass close by."""
    f = state["factions"][p["faction"]]
    explored = set(map(tuple, f["explored"]))
    glimpsed = {}
    for sx, sy in steps:
        r = 2 if world.terrain_at(state, sx, sy) == "hills" else 1
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                nx, ny = sx + dx, sy + dy
                if 0 <= nx < C.MAP_W and 0 <= ny < C.MAP_H:
                    explored.add((nx, ny))
        for q in alive_people(state):
            if q["faction"] != p["faction"] and world.dist(q["xy"], (sx, sy)) <= r:
                glimpsed.setdefault(q["id"], q)
        for s in state["settlements"].values():
            if s["faction"] != p["faction"] and not s.get("abandoned") and world.dist(s["xy"], (sx, sy)) <= r:
                glimpsed.setdefault(s["id"], s)
    f["explored"] = sorted(map(list, explored))
    for oid, o in glimpsed.items():
        if oid in state["settlements"]:
            t.tell(p["faction"], f"On the way, {label(p)} saw a settlement not your own ({other_sname(o, p['faction'])}) at {o['xy']}.")
        else:
            t.tell(p["faction"], f"On the way, {label(p)} saw {label(o, p['faction'])} at {o['xy']}.")
            t.tell(o["faction"], f"{label(o)} saw {label(p, o['faction'])} pass by near {o['xy']}.")


def carry_babies(state, mother, dest):
    """A baby goes where its mother goes, unless someone else holds it."""
    for q in nursing(state, mother):
        if q["xy"] == mother["xy"] and not q["restrained_by"]:
            q["xy"] = list(dest)


def do_move(state, t, p, a):
    goal = (int(a["x"]), int(a["y"]))
    if not world.passable(state, *goal):
        t.tell(p["faction"], f"{label(p)} could not go to {list(goal)}: it cannot be walked on.")
        return
    route = world.path(state, tuple(p["xy"]), goal)
    if route is None:
        t.tell(p["faction"], f"{label(p)} found no way to reach {list(goal)}.")
        return
    if not route:
        return
    steps = route[:move_range(p)]
    dest = list(steps[-1])
    t.visited.setdefault(p["id"], set()).update([tuple(p["xy"])] + [tuple(c) for c in steps])
    see_along_route(state, t, p, steps)
    for q in alive_people(state):
        if q["restrained_by"] == p["id"]:
            q["xy"] = dest
    carry_babies(state, p, dest)
    p["xy"] = dest
    if dest == list(goal):
        t.tell(p["faction"], f"{label(p)} walked to {dest}.")
    else:
        t.tell(p["faction"], f"{label(p)} walked toward {list(goal)} and reached {dest}.")
    t.log(f"{p['id']} moved to {dest}")


def wear(state, t, p, item, why):
    """Hafted edges break with use."""
    if has(p, item) and t.rng.random() < C.BREAK_CHANCE:
        p["inv"][item] -= 1
        t.tell(p["faction"], f"{label(p)}'s {item} broke while {why}.")
        t.log(f"{p['id']}'s {item} broke")


def _yield(t, base_lo, base_hi, avail, mult):
    amt = t.rng.uniform(base_lo, base_hi) * mult
    # rounded to tenths, never up past what the tile holds: a tile can be emptied but not overdrawn
    return max(0.0, min(round(amt, 1), math.floor(max(0.0, avail) * 10 + 1e-6) / 10))


def do_gather(state, t, p, a):
    item = a.get("item")
    if item == "water":
        return gather_water(state, t, p)
    if item in WASTES:
        return gather_waste(state, t, p, a, item)
    if item not in ("food", "wood", "stone", "grass"):
        t.tell(p["faction"], f"{label(p)} can only gather food, wood, stone, grass, water, waste or rotted waste.")
        return
    if a.get("x") is None or a.get("y") is None:
        # no tile named: work the richest tile within reach
        opts = [tuple(p["xy"])] + list(world.neighbors8(*p["xy"]))
        opts = [xy for xy in opts if world.passable(state, *xy)]
        x, y = max(opts, key=lambda xy: state["map"]["res"][xy[1]][xy[0]][item])
    else:
        x, y = work_tile(state, p, a)
    if not world.passable(state, x, y):
        t.tell(p["faction"], f"{label(p)} cannot gather there.")
        return
    res = state["map"]["res"][y][x]
    if res[item] <= 0.05:
        t.tell(p["faction"], f"{label(p)} found no {item} left to gather at {[x, y]}.")
        return
    if item == "grass" and season_of(state["turn"]) == "winter":
        t.tell(p["faction"], f"{label(p)} found no grass worth cutting at {[x, y]}: what stands is dead and under snow.")
        return
    mult = (1.5 if has(p, "edge") else 1.0) * vigor(p)
    lo, hi = {"food": C.GATHER_FOOD, "wood": (3, 5), "stone": (2, 4), "grass": C.GATHER_GRASS}[item]
    if item == "food":
        mult *= world.SEASON_FOOD_MULT[season_of(state["turn"])] * state["weather"]["mult"]
    if item == "grass":   # cut grass dries well only in dry weather
        mult *= min(1.0, state["weather"]["mult"])
    got = _yield(t, lo, hi, res[item], mult)
    full = got > room_for(p, item)
    got = round(min(got, room_for(p, item)), 1)
    if got <= 0:
        t.tell(p["faction"], f"{label(p)} could carry no more (load {load(p):g} of {capacity(p):g}).")
        return
    wear(state, t, p, "edge", "gathering")
    res[item] = round(res[item] - got, 2)
    p["inv"][item] = round(p["inv"][item] + got, 1)
    wild_seed = 0
    if item == "food" and world.terrain_at(state, x, y) == "plains" and season_of(state["turn"]) in C.WILD_SEED_SEASONS:
        wild_seed = round(min(got * C.WILD_SEED_SHARE, room_for(p, "seed")), 1)
        p["inv"]["seed"] = round(p["inv"]["seed"] + wild_seed, 1)
    t.tell(p["faction"], f"{label(p)} gathered {got} {item} at {[x, y]}"
                         + (f", and {wild_seed} seed from wild grasses" if wild_seed else "")
                         + (f", as much as they could carry (load {load(p):g} of {capacity(p):g})." if full else "."))
    t.log(f"{p['id']} gathered {got} {item} at {[x, y]}")


def gather_water(state, t, p):
    srcs = world.sources_near(state, p["xy"])
    if not srcs:
        t.tell(p["faction"], f"{label(p)} found no water to draw on their tile or the tiles around it.")
        return
    if vessel_room(p["inv"]) <= 0:
        t.tell(p["faction"], f"{label(p)} had nothing to carry water in.")
        return
    got = round(room_for(p, "water"), 1)
    if got <= 0:
        t.tell(p["faction"], f"{label(p)} could carry no more water (load {load(p):g} of {capacity(p):g}, "
                             f"vessels hold {vessel_room(p['inv']):g}).")
        return
    p["inv"]["water"] = round(p["inv"]["water"] + got, 1)
    t.tell(p["faction"], f"{label(p)} drew {got} water.")
    t.log(f"{p['id']} drew {got} water")


def gather_waste(state, t, p, a, item):
    x, y = work_tile(state, p, a) if a.get("x") is not None else tuple(p["xy"])
    pool = "fresh" if item == "waste" else "rotted"
    w = world.waste_at(state, x, y)
    got = round(min(w[pool], room_for(p, item)), 1)
    if got <= 0:
        t.tell(p["faction"], f"{label(p)} found no {item} to pick up at {[x, y]}" if w[pool] < 0.05
               else f"{label(p)} could carry no more.")
        return
    w[pool] = round(w[pool] - got, 2)
    state["waste"][world.key((x, y))] = w
    p["inv"][item] = round(p["inv"][item] + got, 1)
    t.tell(p["faction"], f"{label(p)} picked up {got} {item} at {[x, y]}.")
    t.log(f"{p['id']} picked up {got} {item} at {[x, y]}")


def do_dump(state, t, p, a):
    item = a.get("item") or "waste"
    if item not in WASTES + ("water",):
        t.tell(p["faction"], f"{label(p)} can only dump waste, rotted waste or water.")
        return
    have = p["inv"].get(item, 0)
    n = round(min(float(a.get("qty") or have), have), 1)
    if n <= 0:
        t.tell(p["faction"], f"{label(p)} has no {item} to dump.")
        return
    x, y = work_tile(state, p, a)
    if not world.passable(state, x, y) and not world.is_open_water(state, x, y):
        t.tell(p["faction"], f"{label(p)} cannot reach {[x, y]}.")
        return
    p["inv"][item] = round(have - n, 1)
    if item == "waste":   # dumping on a river, lake or marsh tile puts it in the water
        world.add_waste(state, x, y, fresh=n, into_water=True)
    elif item == "rotted waste":
        world.add_waste(state, x, y, rotted=n, into_water=True)
    t.tell(p["faction"], f"{label(p)} dumped {n} {item} at {[x, y]}.")
    t.log(f"{p['id']} dumped {n} {item} at {[x, y]}")


def do_lead(state, t, p, a):
    s = own_settlement_here(state, p)
    sp = str(a.get("item") or "").strip().lower()
    herds = (s or {}).get("herds") or {}
    if not s or not herds.get(sp):
        t.tell(p["faction"], f"{label(p)} has no {sp or 'animals'} here to lead.")
        return
    n = max(1, min(int(a.get("qty") or 1), int(herds[sp]), C.PACK_MAX - led(p)))
    if led(p) >= C.PACK_MAX:
        t.tell(p["faction"], f"{label(p)} cannot lead more than {C.PACK_MAX} animals.")
        return
    w = H.wildness(s, sp)
    H.remove_animals(s, "herds", sp, n)
    H.add_animals(p, "animals", sp, n, w)
    t.tell(p["faction"], f"{label(p)} is leading {n} {sp} (load now {load(p):g} of {capacity(p):g}).")
    t.log(f"{p['id']} leads {n} {sp}")


def do_hunt(state, t, p, a):
    if a.get("x") is None or a.get("y") is None:
        opts = [tuple(p["xy"])] + list(world.neighbors8(*p["xy"]))
        opts = [xy for xy in opts if world.passable(state, *xy)]
        x, y = max(opts, key=lambda xy: state["map"]["res"][xy[1]][xy[0]].get("game", 0))
    else:
        x, y = work_tile(state, p, a)
    r = state["map"]["res"][y][x]
    game = r.get("game", 0)
    skill = vigor(p) * (1.5 if has(p, "edge") else 1.0)
    expected = C.HUNT_KILLS * skill
    tries = int(expected * t.rng.uniform(0.5, 1.5) + t.rng.random())
    killed = min(tries, int(game))
    if killed < tries and game > killed and t.rng.random() < game - killed:   # the last few can be hunted out too
        killed += 1
    wear(state, t, p, "edge", "hunting")
    if killed <= 0:
        t.tell(p["faction"], f"{label(p)} hunted around {[x, y]} but caught nothing"
                             + (" (game there is scarce)." if game < 1 else "."))
        return
    r["game"] = round(max(0.0, game - killed), 2)
    hides = min(killed, int(room_for(p, "hide")))
    p["inv"]["hide"] = p["inv"].get("hide", 0) + hides
    meat = round(min(killed * C.FOOD_PER_ANIMAL, room_for(p, "food")), 1)
    p["inv"]["food"] = round(p["inv"]["food"] + meat, 1)
    left = "" if meat >= killed * C.FOOD_PER_ANIMAL and hides == killed else \
        f" They could carry only {meat} food and {hides} hide{'s' if hides != 1 else ''}; the rest was left behind."
    t.tell(p["faction"], f"{label(p)} hunted at {[x, y]} and killed {killed} animal{'s' if killed > 1 else ''}: "
                         f"{killed * C.FOOD_PER_ANIMAL} food and {killed} hide{'s' if killed > 1 else ''}.{left}")
    t.log(f"{p['id']} hunted {killed} at {[x, y]} (game left {r['game']})")


def do_tend(state, t, p, a):
    s = own_settlement_here(state, p)
    if not s or not any((s.get("herds") or {}).values()):
        t.tell(p["faction"], f"{label(p)} has no herds here to tend.")
        return
    t.tended[s["id"]] = t.tended.get(s["id"], 0) + 1
    t.tell(p["faction"], f"{label(p)} tended the herds at {sname(s)}.")
    t.log(f"{p['id']} tended the herds at {s['id']}")


def do_butcher(state, t, p, a):
    s = own_settlement_here(state, p)
    kind = a.get("item")
    if not s or not s.get("herds", {}).get(kind):
        t.tell(p["faction"], f"{label(p)} has no {kind} here to slaughter.")
        return
    n = max(1, min(int(a.get("qty") or 1), int(s["herds"][kind])))
    k = H.kind(kind)
    H.remove_animals(s, "herds", kind, n)
    s["stores"]["food"] = round(s["stores"]["food"] + n * k["meat"], 2)
    s["stores"]["hide"] = s["stores"].get("hide", 0) + n * k["hide"]
    t.tell(p["faction"], f"{label(p)} slaughtered {n} {kind}: {n * k['meat']:g} food and {n * k['hide']} "
                         f"hide{'' if n * k['hide'] == 1 else 's'} went into the stores.")
    t.log(f"{p['id']} butchered {n} {kind} at {s['id']}")


def do_fish(state, t, p, a):
    best = None
    for xy in [tuple(p["xy"])] + list(world.neighbors8(*p["xy"])):
        r = state["map"]["res"][xy[1]][xy[0]]
        if world.TERRAIN[world.terrain_at(state, *xy)]["fish"] > 0 and (best is None or r["fish"] > best[1]["fish"]):
            best = (xy, r)
    if not best:
        t.tell(p["faction"], f"{label(p)} found no water with fish nearby.")
        return
    mult = (1.5 if has(p, "edge") else 1.0) * vigor(p) * state["weather"]["mult"]
    if season_of(state["turn"]) == "winter":
        mult *= 0.5
    got = round(min(_yield(t, *C.FISH_FOOD, best[1]["fish"], mult), room_for(p, "food")), 1)
    if got <= 0:
        t.tell(p["faction"], f"{label(p)} could carry no more (load {load(p):g} of {capacity(p):g}).")
        return
    wear(state, t, p, "edge", "fishing")
    best[1]["fish"] = round(best[1]["fish"] - got, 2)
    p["inv"]["food"] = round(p["inv"]["food"] + got, 1)
    t.tell(p["faction"], f"{label(p)} caught {got} food in fish.")
    t.log(f"{p['id']} fished {got}")


def do_farm(state, t, p, a):
    x, y = work_tile(state, p, a)
    season = season_of(state["turn"])
    fert = world.TERRAIN[world.terrain_at(state, x, y)]["fert"]
    if season == "winter":
        t.tell(p["faction"], f"{label(p)} tried to work the ground, but nothing can be planted in winter.")
        return
    if fert < 0.3 or not world.passable(state, x, y):
        t.tell(p["faction"], f"{label(p)} tried to plant at {[x, y]}, but the ground there is too poor.")
        return
    f = state["fields"].get(f"{x},{y}")
    sowing = not f or p["faction"] not in f["work"]
    if sowing and not pay(state, p, {"seed": C.SEED_PER_FIELD}):
        t.tell(p["faction"], f"{label(p)} had no seed to sow at {[x, y]} (sowing a field takes {C.SEED_PER_FIELD} seed).")
        return
    f = state["fields"].setdefault(f"{x},{y}", {"xy": [x, y], "work": {}})
    w = 1.0 * vigor(p) * (1.3 if has(p, "edge") else 1.0) * state["weather"]["mult"] * world.soil(state, x, y)
    f["work"][p["faction"]] = round(f["work"].get(p["faction"], 0) + w, 2)
    t.worked.setdefault(p["id"], set()).add((x, y))
    wear(state, t, p, "edge", "farming")
    t.tell(p["faction"], f"{label(p)} {'sowed' if sowing else 'tended'} a field at {[x, y]}. It will be ready at the end of autumn.")
    t.log(f"{p['id']} farmed {[x, y]}")


def do_build(state, t, p, a):
    kind = a.get("kind") or "other"
    if kind not in C.BUILD_COSTS:
        kind = "other"
    name = (a.get("name") or kind).strip()[:60]
    desc = (a.get("text") or "").strip()[:400]
    material = a.get("material") if a.get("material") in ("wood", "stone") else "wood"
    cost = C.BUILD_COSTS[kind][material]
    if not pay(state, p, cost):
        t.tell(p["faction"], f"{label(p)} could not build '{name}': needs {cost_str(cost)}.")
        return
    bid = new_id(state, "b")
    s = settlement_at(state, p["xy"])
    state["structures"][bid] = {"id": bid, "faction": p["faction"], "settlement": s["id"] if s else None,
                                "xy": list(p["xy"]), "kind": kind, "material": material, "name": name,
                                "description": desc, "builder": p["id"], "built": state["turn"], "standing": True}
    if kind == "well" and not world.ground_holds_water(state, *p["xy"]):
        state["structures"][bid]["dry"] = True
        t.tell(p["faction"], f"{label(p)} dug '{name}' at {p['xy']}, but it found no water: the ground there is dry.")
        t.log(f"{p['id']} built {bid} well at {p['xy']}: dry")
        return
    t.tell(p["faction"], f"{label(p)} built '{name}' ({kind}, of {material}) at {p['xy']}.")
    t.log(f"{p['id']} built {bid} {kind} '{name}': {desc}")


def do_craft(state, t, p, a):
    item = a.get("item")
    if item not in C.CRAFT_COSTS:
        t.tell(p["faction"], f"{label(p)} cannot craft '{item}'. Options: {', '.join(C.CRAFT_COSTS)}.")
        return
    cost = C.CRAFT_COSTS[item]
    if not pay(state, p, cost):
        t.tell(p["faction"], f"{label(p)} could not make {item}: needs {cost_str(cost)}.")
        return
    n = C.SHEETS_PER_CRAFT if item == "sheets" else 1
    s = own_settlement_here(state, p)
    if s and any(b["kind"] == "workshop" and b["standing"] and b["settlement"] == s["id"]
                 for b in state["structures"].values()):
        n *= 2
    p["inv"][item] += n
    t.tell(p["faction"], f"{label(p)} made {n} {item}.")
    t.log(f"{p['id']} crafted {n} {item}")


def _place_writing(state, t, p, wid, place):
    if place == "post":
        state["writings"][wid]["at"] = {"tile": list(p["xy"])}
        state["writings"][wid].setdefault("weathered", 0)
        return f"posted it up at {p['xy']} where anyone passing can read it"
    if place == "keep":
        s = own_settlement_here(state, p)
        if s:
            s["writings"].append(wid)
            state["writings"][wid]["at"] = {"settlement": s["id"]}
            return f"kept it in {sname(s)}"
    p["writings"].append(wid)
    state["writings"][wid]["at"] = {"person": p["id"]}
    return "is carrying it"


def do_write(state, t, p, a):
    text = (a.get("text") or "").strip()[:C.WRITING_MAX_CHARS]
    if not text:
        t.tell(p["faction"], f"{label(p)} had nothing to write.")
        return
    if not pay(state, p, {"sheets": 1}):
        t.tell(p["faction"], f"{label(p)} has nothing to write on (needs 1 sheet; craft sheets from wood).")
        return
    wid = new_id(state, "w")
    state["writings"][wid] = {"id": wid, "text": text, "author": p["id"], "faction": p["faction"],
                              "turn": state["turn"], "copy_of": None, "at": None}
    where = _place_writing(state, t, p, wid, a.get("place", "carry"))
    t.tell(p["faction"], f"{label(p)} wrote {wid} and {where}.")
    t.log(f"{p['id']} wrote {wid}: {text!r}")


def readable_writings(state, p):
    out = set(p["writings"])
    for w in state["writings"].values():
        at = w.get("at") or {}
        if at.get("tile") == p["xy"]:
            out.add(w["id"])
        if at.get("settlement"):
            s = state["settlements"][at["settlement"]]
            if s["xy"] == p["xy"] and s["faction"] == p["faction"]:
                out.add(w["id"])
    for q in people_at(state, p["xy"]):
        if q["faction"] == p["faction"]:
            out.update(q["writings"])
    return out


def do_copy(state, t, p, a):
    src = a.get("target")
    if src not in readable_writings(state, p):
        t.tell(p["faction"], f"{label(p)} cannot copy {src}: it is not in front of them.")
        return
    if state["writings"][src].get("faded"):
        t.tell(p["faction"], f"{label(p)} cannot copy {src}: it has weathered past reading.")
        return
    if not pay(state, p, {"sheets": 1}):
        t.tell(p["faction"], f"{label(p)} has nothing to copy onto (needs 1 sheet).")
        return
    wid = new_id(state, "w")
    state["writings"][wid] = {"id": wid, "text": state["writings"][src]["text"], "author": p["id"],
                              "faction": p["faction"], "turn": state["turn"], "copy_of": src, "at": None}
    where = _place_writing(state, t, p, wid, a.get("place", "carry"))
    t.tell(p["faction"], f"{label(p)} copied {src} as {wid} and {where}.")
    t.log(f"{p['id']} copied {src} -> {wid}")


def _holder(state, p, tid):
    """Resolve a give/take target: a person or settlement in the same place."""
    if tid in state["settlements"]:
        s = state["settlements"][tid]
        if s["xy"] == p["xy"] and not s.get("abandoned"):
            return "settlement", s
        return None, None
    q, _ = target_person(state, p, tid)
    return ("person", q) if q else (None, None)


def _transfer(src_kind, src, dst_kind, dst, item, qty):
    """Move up to qty of item (or a writing/object id) from src to dst. Returns amount moved, or None."""
    src_inv = src["inv"] if src_kind == "person" else src["stores"]
    dst_inv = dst["inv"] if dst_kind == "person" else dst["stores"]
    if item in ITEMS:
        if item in WASTES and dst_kind == "settlement":
            return None
        n = round(min(float(qty or 0), src_inv.get(item, 0)), 1)
        if dst_kind == "person":
            n = round(min(n, room_for(dst, item)), 1)
        elif item == "water":
            n = round(min(n, max(0.0, vessel_room(dst_inv) - dst_inv.get("water", 0))), 1)
        if n <= 0:
            return None
        src_inv[item] = round(src_inv[item] - n, 2)
        dst_inv[item] = round(dst_inv.get(item, 0) + n, 2)
        return n
    for coll in ("writings", "objects"):
        if item in src[coll]:
            src[coll].remove(item)
            dst[coll].append(item)
            return 1
    return None


def _move_thing_location(state, item, kind, holder):
    if item in state["writings"]:
        state["writings"][item]["at"] = {kind: holder["id"]}


def do_give(state, t, p, a):
    kind, dst = _holder(state, p, a.get("target"))
    if not dst:
        t.tell(p["faction"], f"{label(p)} could not give: {a.get('target')} is not here.")
        return
    item = a.get("item")
    n = _transfer("person", p, kind, dst, item, a.get("qty", 1))
    if n is None:
        if kind == "person" and item in ITEMS and p["inv"].get(item, 0) > 0:
            t.tell(p["faction"], f"{label(p)} could not give {item}: {label(dst, p['faction'])} can carry no more.")
        else:
            t.tell(p["faction"], f"{label(p)} has no {item} to give.")
        return
    _move_thing_location(state, item, kind, dst)
    what = f"{n} {item}" if item in ITEMS else item
    if kind == "settlement":
        t.tell(p["faction"], f"{label(p)} put {what} into the stores of {dst['name'] or dst['id']}.")
        if dst["faction"] != p["faction"]:
            t.tell(dst["faction"], f"At {sname(dst)}, {label(p, dst['faction'])} left {what} in your stores.")
    else:
        t.tell(p["faction"], f"{label(p)} gave {what} to {label(dst, p['faction'])}.")
        if dst["faction"] != p["faction"]:
            t.tell(dst["faction"], f"{label(p, dst['faction'])} gave {what} to {label(dst)}.")
    t.log(f"{p['id']} gave {what} to {dst['id']}")


def do_take(state, t, p, a):
    tid, item = a.get("target"), a.get("item")
    # a writing posted up in this place
    if tid in state["writings"] and (state["writings"][tid].get("at") or {}).get("tile") == p["xy"]:
        p["writings"].append(tid)
        state["writings"][tid]["at"] = {"person": p["id"]}
        t.tell(p["faction"], f"{label(p)} took down {tid} and is carrying it.")
        t.log(f"{p['id']} took posted writing {tid}")
        return
    kind, src = _holder(state, p, tid)
    if not src:
        t.tell(p["faction"], f"{label(p)} could not take: {tid} is not here.")
        return
    mine = src["faction"] == p["faction"]
    what = item if item not in ITEMS else f"{item}"
    if kind == "person" and not mine and not src["restrained_by"] and can_act(src):
        if not contest(state, t, p, src):
            t.tell(p["faction"], f"{label(p)} tried to take {what} from {label(src, p['faction'])} but was prevented.")
            t.tell(src["faction"], f"{label(p, src['faction'])} tried to take {what} from {label(src)}, who stopped them.")
            t.log(f"{p['id']} failed to take {what} from {src['id']}")
            return
    if kind == "settlement" and not mine:
        defenders = [q for q in people_at(state, p["xy"]) if q["faction"] == src["faction"] and can_act(q)]
        walled = any(b["kind"] == "wall" and b["standing"] and b["settlement"] == src["id"]
                     for b in state["structures"].values())
        if defenders:
            best = max(defenders, key=lambda q: q["health"])
            if not contest(state, t, p, best):
                t.tell(p["faction"], f"{label(p)} tried to take {what} from the stores of a settlement but was stopped.")
                t.tell(src["faction"], f"At {sname(src)}, {label(p, src['faction'])} tried to take {what} from your stores; your people stopped them.")
                t.log(f"{p['id']} failed to take {what} from {src['id']} (defended)")
                return
        elif walled and t.rng.random() < 0.5:
            t.tell(p["faction"], f"{label(p)} could not get past the wall around the settlement's stores.")
            return
    n = _transfer(kind, src, "person", p, item, a.get("qty", 1))
    if n is None and item in ITEMS and room_for(p, item) <= 0:
        t.tell(p["faction"], f"{label(p)} could not take {item}: they can carry no more (load {load(p):g} of {capacity(p):g}).")
        return
    if n is None:
        t.tell(p["faction"], f"{label(p)} found no {what} to take from {tid}.")
        return
    _move_thing_location(state, item, "person", p)
    whatn = f"{n} {item}" if item in ITEMS else item
    if mine:
        t.tell(p["faction"], f"{label(p)} took {whatn} from {tid}.")
    else:
        t.tell(p["faction"], f"{label(p)} took {whatn} from {tid}.")
        if kind == "person":
            t.tell(src["faction"], f"{label(p, src['faction'])} took {whatn} from {label(src)}.")
        else:
            seen = any(q["faction"] == src["faction"] for q in people_at(state, p["xy"]))
            who = label(p, src["faction"]) if seen else "someone"
            t.tell(src["faction"], f"{whatn} is gone from the stores of {sname(src)}; {who} took it.")
    t.log(f"{p['id']} took {whatn} from {tid}")


def _hurt(state, t, q, dmg, cause):
    q["health"] = max(0, q["health"] - dmg)
    if q["health"] <= 0:
        kill(state, t, q, cause)


def do_strike(state, t, p, a):
    q, err = target_person(state, p, a.get("target"))
    if not q:
        t.tell(p["faction"], f"{label(p)} could not strike: {err}.")
        return
    if contest(state, t, p, q):
        dmg = t.rng.randint(20, 40) + (15 if has(p, "edge") else 0)
        _hurt(state, t, q, dmg, f"struck down by {p['id']}")
        state_word = "and killed them" if not q["alive"] else f"(their health is now {q['health']})"
        t.tell(p["faction"], f"{label(p)} struck {label(q, p['faction'])} {state_word}.")
        if q["faction"] != p["faction"]:
            t.tell(q["faction"], f"{label(p, q['faction'])} struck {label(q)} "
                                 f"{'and killed them' if not q['alive'] else f'(health now {q['health']})'}.")
    else:
        dmg = t.rng.randint(10, 25) + (10 if has(q, "edge") else 0)
        _hurt(state, t, p, dmg, f"killed fighting {q['id']}")
        t.tell(p["faction"], f"{label(p)} attacked {label(q, p['faction'])} but was beaten back "
                             f"{'and died' if not p['alive'] else f'(health now {p['health']})'}.")
        if q["faction"] != p["faction"]:
            t.tell(q["faction"], f"{label(p, q['faction'])} attacked {label(q)}, who fought them off.")
    if p["alive"]:
        wear(state, t, p, "edge", "fighting")
    if q["alive"]:
        wear(state, t, q, "edge", "fighting")
    t.log(f"{p['id']} struck {q['id']}: {q['health']} / {p['health']}")


def do_restrain(state, t, p, a):
    q, err = target_person(state, p, a.get("target"))
    if not q:
        t.tell(p["faction"], f"{label(p)} could not restrain: {err}.")
        return
    if q["restrained_by"]:
        t.tell(p["faction"], f"{label(q, p['faction'])} is already held.")
        return
    if contest(state, t, p, q):
        q["restrained_by"] = p["id"]
        t.tell(p["faction"], f"{label(p)} seized and bound {label(q, p['faction'])}. They now go wherever {label(p)} goes.")
        if q["faction"] != p["faction"]:
            t.tell(q["faction"], f"{label(q)} was seized and bound by {label(p, q['faction'])}.")
    else:
        t.tell(p["faction"], f"{label(p)} tried to seize {label(q, p['faction'])} but failed.")
        if q["faction"] != p["faction"]:
            t.tell(q["faction"], f"{label(p, q['faction'])} tried to seize {label(q)}, who broke free.")
    t.log(f"{p['id']} restrain {q['id']}: {q['restrained_by']}")


def do_release(state, t, p, a):
    q, err = target_person(state, p, a.get("target"))
    if not q or not q["restrained_by"]:
        t.tell(p["faction"], f"{label(p)} could not release: {err or 'they are not bound'}.")
        return
    captor = state["people"].get(q["restrained_by"])
    if captor and captor["faction"] != p["faction"] and captor["alive"] and not contest(state, t, p, captor):
        t.tell(p["faction"], f"{label(p)} tried to free {label(q, p['faction'])} but {label(captor, p['faction'])} prevented it.")
        t.tell(captor["faction"], f"{label(p, captor['faction'])} tried to free your captive {q['id']}; {label(captor)} prevented it.")
        return
    q["restrained_by"] = None
    t.tell(p["faction"], f"{label(p)} untied {label(q, p['faction'])}.")
    if q["faction"] != p["faction"]:
        t.tell(q["faction"], f"{label(q)} was untied by {label(p, q['faction'])}.")
    t.log(f"{p['id']} released {q['id']}")


def do_care(state, t, p, a):
    q, err = target_person(state, p, a.get("target"))
    if not q:
        t.tell(p["faction"], f"{label(p)} could not tend: {err}.")
        return
    t.cared[q["id"]] = t.cared.get(q["id"], 0) + 1
    t.tending.setdefault(p["id"], []).append(q["id"])
    t.tell(p["faction"], f"{label(p)} spent the season tending {label(q, p['faction'])}.")
    if q["faction"] != p["faction"]:
        t.tell(q["faction"], f"{label(p, q['faction'])} tended to {label(q)}.")


def do_rest(state, t, p, a):
    t.rested.add(p["id"])
    t.tell(p["faction"], f"{label(p)} rested.")


def do_child(state, t, p, a):
    q, err = target_person(state, p, a.get("target"))
    if not q:
        t.tell(p["faction"], f"{label(p)}: {err}.")
        return
    other = q["faction"] if q["faction"] != p["faction"] else None
    if any(x["age"] < C.FERTILE_MIN_AGE[x["sex"]] for x in (p, q)):
        # what happens to a body before puberty is not covered by the mechanics: the narrator rules on it
        t.freeform.append({"person": p["id"], "text": f"tries for a child with {q['id']}"})
        t.log(f"{p['id']} tried for a child with {q['id']} (age {years(q['age'])}): sent to the narrator")
        return
    pair = {p["sex"]: p, q["sex"]: q}
    if len(pair) != 2:
        t.tell(p["faction"], f"{label(p)} and {label(q, p['faction'])} lay together.")
        if other:
            t.tell(other, f"{label(p, other)} lay with {label(q)}.")
        return
    mother, father = pair["f"], pair["m"]
    # People observe that two lay together, and at the season's end that a woman is with child.
    # The world never says who fathered it: that is for people to infer, or not.
    t.tell(p["faction"], f"{label(p)} and {label(q, p['faction'])} lay together.")
    if other:
        t.tell(other, f"{label(p, other)} lay with {label(q)}.")
    if mother["age"] > C.FERTILE_MAX_AGE or mother["pregnant"]:
        return
    chance = C.CONCEIVE_CHANCE * (mother["health"] / 100) * (C.EARLY_FERTILITY if mother["age"] < C.ADULT_AGE else 1)
    babies = nursing(state, mother)
    if babies:   # a nursing mother seldom conceives, least of all while her baby is small
        chance *= C.NURSING_FERTILITY.get(min(b["age"] for b in babies) // C.YEAR, 1.0)
    if t.rng.random() < chance:
        mother["pregnant"] = C.PREGNANCY_TURNS
        mother["father_of_child"] = father["id"]   # hidden ground truth, for the record and the viewer only
        t.pending_pregnancies.append(mother["id"])
        t.log(f"{mother['id']} pregnant by {father['id']} (initiated by {p['id']})")


def do_found(state, t, p, a):
    if not world.passable(state, *p["xy"]):
        return
    near = [s for s in state["settlements"].values()
            if not s.get("abandoned") and world.dist(s["xy"], p["xy"]) < C.MIN_FOUNDING_DISTANCE]
    if near:
        t.tell(p["faction"], f"{label(p)} cannot found a settlement at {p['xy']}: too close to another "
                             f"(must be at least {C.MIN_FOUNDING_DISTANCE} tiles away).")
        return
    cost = C.FOUND_COST
    if any(p["inv"].get(k, 0) < v for k, v in cost.items()):
        t.tell(p["faction"], f"{label(p)} needs to be carrying {cost_str(cost)} to found a settlement.")
        return
    for k, v in cost.items():
        p["inv"][k] = round(p["inv"][k] - v, 2)
    sid = new_id(state, "s")
    name = (a.get("name") or "").strip()[:40] or None
    state["settlements"][sid] = {"id": sid, "name": name, "faction": p["faction"], "xy": list(p["xy"]),
                                 "founded": state["turn"], "stores": {k: 0 for k in ITEMS},
                                 "writings": [], "objects": [], "herds": {}}
    p["home"] = sid
    t.tell(p["faction"], f"{label(p)} founded a new settlement {sname(state['settlements'][sid])} at {p['xy']}.")
    t.log(f"{p['id']} founded {sid} '{name}' at {p['xy']}")


def do_repair(state, t, p, a):
    b = state["structures"].get(a.get("target"))
    if not b or b["xy"] != p["xy"]:
        t.tell(p["faction"], f"{label(p)} could not repair: {a.get('target')} is not here.")
        return
    if b["standing"]:
        cost = {"wood": C.UPKEEP_WOOD}
    else:
        kind = b["kind"] if b["kind"] in C.BUILD_COSTS else "other"
        cost = {k: max(1, round(v / 2)) for k, v in C.BUILD_COSTS[kind][b.get("material", "wood")].items()}
    if not pay(state, p, cost):
        t.tell(p["faction"], f"{label(p)} could not repair '{b['name']}': needs {cost_str(cost)}.")
        return
    was_ruined = not b["standing"]
    b["standing"], b["neglect"] = True, 0
    t.tell(p["faction"], f"{label(p)} {'rebuilt the ruin of' if was_ruined else 'repaired'} '{b['name']}' ({b['id']}).")
    t.log(f"{p['id']} repaired {b['id']} (was ruined: {was_ruined})")


def do_other(state, t, p, a):
    text = (a.get("text") or "").strip()[:600]
    if not text:
        t.tell(p["faction"], f"{label(p)} did nothing in particular.")
        return
    t.freeform.append({"person": p["id"], "text": text})


HANDLERS = {
    "move": do_move, "gather": do_gather, "fish": do_fish, "farm": do_farm, "build": do_build,
    "craft": do_craft, "write": do_write, "copy": do_copy, "give": do_give, "take": do_take,
    "strike": do_strike, "restrain": do_restrain, "release": do_release, "care": do_care,
    "rest": do_rest, "child": do_child, "found": do_found, "repair": do_repair, "hunt": do_hunt, "butcher": do_butcher, "tend": do_tend,
    "dump": do_dump, "lead": do_lead, "other": do_other,
}
VERBS = list(HANDLERS)


# ----------------------------------------------------------------- speech ---
def apply_speech(state, t, fid, person_id, say_list, tag="said"):
    p = state["people"].get(person_id)
    if not p or not p["alive"] or p["faction"] != fid or is_baby(p):
        return
    for s in (say_list or [])[:3]:
        words = (s.get("words") or "").strip()[:C.SPEECH_MAX_CHARS]
        to = s.get("to") or "all"
        if not words:
            continue
        here = [q for q in people_at(state, p["xy"]) if q["id"] != p["id"]]
        if to != "all":
            here = [q for q in here if q["id"] == to]
        t.spoken.append({"speaker": p["id"], "xy": list(p["xy"]), "to": to, "words": words})
        t.log(f"{p['id']} {tag} to {to} at {p['xy']}: {words!r}")
        listeners = {q["faction"] for q in here if q["faction"] != fid}
        for hf in listeners:
            target = "" if to == "all" else f" to {label(state['people'][to], hf)}"
            t.tell(hf, f"At {p['xy']}, {label(p, hf)} {tag}{target}: \"{words}\"")


def encounters(state):
    """Places where people of more than one group are together. Returns {xy_key: [factions]}."""
    out = {}
    for p in alive_people(state):
        out.setdefault(f"{p['xy'][0]},{p['xy'][1]}", set()).add(p["faction"])
    return {k: sorted(v) for k, v in out.items() if len(v) > 1}


# ---------------------------------------------------------- narrator hooks ---
def apply_effects(state, t, effects, source):
    """Apply narrator-decided effects. The narrator chooses freely; this only translates them into state."""
    def holder(hid):
        return state["people"].get(hid) or state["settlements"].get(hid)

    for e in effects or []:
        try:
            kind = e.get("type")
            q = state["people"].get(e.get("person"))
            if kind == "health" and q and q["alive"]:
                q["health"] = max(0, min(100, q["health"] + int(e.get("delta", 0))))
                if q["health"] <= 0:
                    kill(state, t, q, e.get("cause") or source)
            elif kind == "kill" and q and q["alive"]:
                kill(state, t, q, e.get("cause") or source)
            elif kind == "sickness" and q and q["alive"]:
                q["sick"] = max(q["sick"], int(e.get("seasons", 2)))
            elif kind == "item":
                h = holder(e["holder"])
                inv = h.get("inv") if h and "inv" in h else (h or {}).get("stores")
                if inv is not None:
                    e["item"] = OLD_ITEMS.get(e["item"], e["item"])
                    inv[e["item"]] = round(max(0, inv.get(e["item"], 0) + float(e.get("delta", 0))), 2)
            elif kind == "object":
                h = holder(e["holder"])
                if h is not None:
                    oid = new_id(state, "o")
                    state["objects"][oid] = {"id": oid, "name": str(e.get("name", "thing")),
                                             "description": str(e.get("description", "")), "made": state["turn"]}
                    h["objects"].append(oid)
            elif kind == "remove_object":
                for h in list(state["people"].values()) + list(state["settlements"].values()):
                    if e["object"] in h["objects"]:
                        h["objects"].remove(e["object"])
            elif kind == "tile":
                x, y = int(e["x"]), int(e["y"])
                r = state["map"]["res"][y][x]
                r[e["resource"]] = round(max(0, r.get(e["resource"], 0) + float(e.get("delta", 0))), 2)
            elif kind == "terrain" and e.get("terrain") in world.TERRAIN:
                x, y = int(e["x"]), int(e["y"])
                state["map"]["terrain"][y][x] = e["terrain"]
            elif kind == "field":
                f = state["fields"].get(f"{int(e['x'])},{int(e['y'])}")
                if f:
                    keep = max(0.0, float(e.get("keep", 1)))
                    f["work"] = {k: round(v * keep, 2) for k, v in f["work"].items()}
            elif kind == "structure":
                xy = [int(e["x"]), int(e["y"])]
                s = settlement_at(state, xy)
                bid = new_id(state, "b")
                state["structures"][bid] = {"id": bid, "faction": e.get("faction"), "settlement": s["id"] if s else None,
                                            "xy": xy, "kind": e.get("kind") or "other", "name": e.get("name") or "",
                                            "material": e.get("material") if e.get("material") in ("wood", "stone") else "wood",
                                            "description": e.get("description") or "", "builder": None,
                                            "built": state["turn"], "standing": True}
            elif kind == "destroy":
                b = state["structures"].get(e["structure"])
                if b:
                    b["standing"] = False
            elif kind == "move" and q and q["alive"]:
                carry_babies(state, q, [int(e["x"]), int(e["y"])])
                q["xy"] = [int(e["x"]), int(e["y"])]
            elif kind == "restrain" and q:
                q["restrained_by"] = e.get("by")
            elif kind == "release" and q:
                q["restrained_by"] = None
            elif kind == "soil":
                key = f"{int(e['x'])},{int(e['y'])}"
                state.setdefault("soil", {})[key] = round(max(0.1, world.soil(state, int(e["x"]), int(e["y"]))
                                                             + float(e.get("delta", 0))), 2)
            elif kind == "tend":
                st = state["settlements"].get(e.get("settlement"))
                if st:
                    t.tended[st["id"]] = max(0, t.tended.get(st["id"], 0) + int(round(float(e.get("delta", 1)))))
            elif kind == "herd":
                st = state["settlements"].get(e.get("settlement"))
                sp = str(e.get("species") or "").strip().lower()
                if st and sp:
                    d = int(round(float(e.get("delta", 0))))
                    src = state["settlements"].get(e.get("from"))
                    if d < 0:
                        H.remove_animals(st, "herds", sp, -d)
                    elif d > 0 and src:   # handed over from another settlement's herd, as tame as they were
                        d = min(d, (src.get("herds") or {}).get(sp, 0))
                        w = H.wildness(src, sp)
                        H.remove_animals(src, "herds", sp, d)
                        H.add_animals(st, "herds", sp, d, w)
                    elif d > 0 and e.get("x") is not None and e.get("y") is not None:   # caught from the wild there
                        r = state["map"]["res"][int(e["y"])][int(e["x"])]
                        d = min(d, int(r.get("game", 0)))
                        r["game"] = round(r.get("game", 0) - d, 2)
                        H.add_animals(st, "herds", sp, d, 1.0)
                        if d < int(round(float(e.get("delta", 0)))):
                            t.log(f"herd effect: only {d} {sp} could be taken from the game at {[e['x'], e['y']]}")
                    elif d > 0:   # from nowhere named: wild animals
                        H.add_animals(st, "herds", sp, d, 1.0)
            elif kind == "feature":
                fs = state.setdefault("features", {})
                fid = e.get("id") if e.get("id") in fs else new_id(state, "f")
                old = fs.get(fid, {})
                fs[fid] = {"id": fid, "name": str(e.get("name") or old.get("name") or "thing")[:60],
                           "xy": [int(e["x"]), int(e["y"])] if e.get("x") is not None else old.get("xy"),
                           "note": str(e.get("note") or e.get("description") or old.get("note") or "")[:C.FEATURE_NOTE_MAX],
                           "since": old.get("since", state["turn"]), "updated": state["turn"]}
            elif kind == "spring":
                k = world.key((int(e["x"]), int(e["y"])))
                springs = state["map"].setdefault("springs", [])
                if e.get("flowing", True) and k not in springs:
                    springs.append(k)
                elif not e.get("flowing", True) and k in springs:
                    springs.remove(k)
            elif kind == "waste":
                x, y = int(e["x"]), int(e["y"])
                d = float(e.get("delta", 0))
                if d >= 0:
                    world.add_waste(state, x, y, **{"rotted" if e.get("rotted") else "fresh": d})
                else:
                    w = world.waste_at(state, x, y)
                    pool = "rotted" if e.get("rotted") else "fresh"
                    w[pool] = round(max(0.0, w[pool] + d), 2)
                    state["waste"][world.key((x, y))] = w
            elif kind == "foul":
                k = world.key((int(e["x"]), int(e["y"])))   # enters the water there; the season's flow carries it on
                state.setdefault("foul_in", {})[k] = round(state["foul_in"].get(k, 0) + float(e.get("delta", 0)), 2)
            elif kind == "remove_feature":
                state.setdefault("features", {}).pop(e.get("id"), None)
            elif kind == "join" and q and q["alive"]:
                s = state["settlements"].get(e.get("settlement"))
                if s:
                    t.log(f"{q['id']} joined group {s['faction']} (was {q['faction']})")
                    q["faction"], q["home"] = s["faction"], s["id"]
            t.log(f"effect ({source}): {e}")
        except (KeyError, TypeError, ValueError, IndexError) as err:
            t.log(f"could not apply effect {e}: {err}")


def deliver_observations(state, t, observations):
    """Narrator says who perceives what: {xy:[x,y], radius:n} or {everywhere:true}, text."""
    for o in observations or []:
        text = (o.get("text") or "").strip()
        if not text:
            continue
        if o.get("everywhere"):
            factions = {f for f, v in state["factions"].items() if v["alive"]}
        elif o.get("faction"):
            factions = {o["faction"]}
        else:
            xy, r = o.get("xy") or [0, 0], int(o.get("radius", 1))
            factions = {p["faction"] for p in alive_people(state) if world.dist(p["xy"], xy) <= r}
        for f in factions:
            t.tell(f, text)


# ----------------------------------------------------------------- upkeep ---
def kill(state, t, p, cause):
    if not p["alive"]:
        return
    p["alive"], p["health"], p["died"], p["cause"] = False, 0, state["turn"], cause
    s = own_settlement_here(state, p)
    for k in ITEMS:
        if p["inv"].get(k):
            if k in WASTES:
                world.add_waste(state, *p["xy"], **{"fresh" if k == "waste" else "rotted": p["inv"][k]})
            elif s and k != "water":
                s["stores"][k] = round(s["stores"].get(k, 0) + p["inv"][k], 2)
            p["inv"][k] = 0
    for sp, n in (p.get("animals") or {}).items():
        if s:
            H.add_animals(s, "herds", sp, n, H.wildness(p, sp))
        else:   # with no one to lead them, they go feral where they are
            r = state["map"]["res"][p["xy"][1]][p["xy"][0]]
            r["game"] = round(r.get("game", 0) + n * min(1.0, H.kind(sp)["feed"]), 2)
    p["animals"], p["wild"] = {}, {}
    for wid in p["writings"]:   # writings left where they fell, for anyone to find
        state["writings"][wid]["at"] = {"tile": list(p["xy"])}
    p["writings"] = []
    for q in alive_people(state):
        if q["restrained_by"] == p["id"]:
            q["restrained_by"] = None
    t.tell(p["faction"], f"{label(p)} died ({cause}).")
    for q in people_at(state, p["xy"]):
        if q["faction"] != p["faction"]:
            t.tell(q["faction"], f"At {p['xy']}, {label(p, q['faction'])} died.")
    t.log(f"DEATH {p['id']} ({p['faction']}): {cause}")


def crowd_excess(state, s):
    """People in a settlement beyond what it holds without crowding."""
    if s.get("abandoned"):
        return 0
    return max(0, len(people_at(state, s["xy"])) - C.CROWD_AT)


def nurse_or_die(state, t):
    """A baby lives only on milk. If the woman nursing it dies, another woman of its group who is nursing a
    baby of her own and is in the same place takes it up; if there is none, the baby dies."""
    for b in [b for b in alive_people(state) if is_baby(b)]:
        m = nurse_of(state, b)
        if m and m["alive"]:
            if m["xy"] != b["xy"]:
                kill(state, t, b, "taken from their mother's milk")
            continue
        others = sorted((w for w in alive_people(state, b["faction"])
                         if w["xy"] == b["xy"] and w["sex"] == "f" and nursing(state, w)),
                        key=lambda w: (len(nursing(state, w)), -w["health"], w["id"]))
        if others:
            w = others[0]
            b["nurse"] = w["id"]
            t.tell(b["faction"], f"{label(w)} took up nursing {label(b)}, whose "
                                 f"{'mother' if m and m['id'] == b['mother'] else 'nurse'} had died.")
            t.log(f"{w['id']} now nurses {b['id']}")
        else:
            kill(state, t, b, "no mother to nurse them")


def upkeep(state, t):
    season = season_of(state["turn"])
    rng = t.rng

    # people standing in their own settlement put their goods into the stores, vessels and water included,
    # and the animals they led go back to the herd
    for p in alive_people(state):
        s = own_settlement_here(state, p)
        if s:
            p["home"] = s["id"]
            for k in RESOURCES:
                if p["inv"][k]:
                    s["stores"][k] = round(s["stores"][k] + p["inv"][k], 2)
                    p["inv"][k] = 0
            for k in ("waterskin", "bucket", "water"):   # vessels first, then the water they hold
                if p["inv"].get(k):
                    put = p["inv"][k] if k != "water" else \
                        round(min(p["inv"][k], max(0.0, vessel_room(s["stores"]) - s["stores"].get("water", 0))), 1)
                    s["stores"][k] = round(s["stores"].get(k, 0) + put, 2)
                    p["inv"][k] = round(p["inv"][k] - put, 2)
            for sp, n in (p.get("animals") or {}).items():
                H.add_animals(s, "herds", sp, n, H.wildness(p, sp))
            p["animals"], p["wild"] = {}, {}

    # water held without vessels to hold it runs out onto the ground
    for h, inv in [(p, p["inv"]) for p in alive_people(state)] + [(s, s["stores"]) for s in state["settlements"].values()]:
        over = round(inv.get("water", 0) - vessel_room(inv), 2)
        if over > 0:
            inv["water"] = round(inv["water"] - over, 2)
            who = label(h) if "inv" in h else sname(h)
            t.tell(h["faction"], f"{over:g} water held by {who} spilled: there was nothing to hold it.")

    # eating
    hungry = set()
    def food_need(p):
        if is_baby(p):
            return 0.0
        base = C.FOOD_PER_ADULT if p["age"] >= C.CHILD_FOOD_AGE else C.FOOD_PER_CHILD
        babies = [b for b in nursing(state, p) if b["xy"] == p["xy"]]
        return base + C.NURSING_FOOD * len(babies)

    for p in sorted(alive_people(state), key=lambda q: -q["age"]):
        need = full = food_need(p)
        if need <= 0:
            continue
        s = own_settlement_here(state, p)
        for kind in ("food", "seed"):
            for src in ([s["stores"]] if s else []) + [p["inv"]]:
                eat = min(need, src.get(kind, 0))
                if eat > 0:
                    src[kind] = round(src[kind] - eat, 2)
                    need -= eat
                    if kind == "seed":
                        t.tell(p["faction"], f"{label(p)} ate {round(eat, 2)} seed, for want of other food.")
        if need > 1e-6:
            hungry.add(p["id"])
            _hurt(state, t, p, int(C.STARVE_DAMAGE * need / full), "starvation")
            if p["alive"]:
                t.tell(p["faction"], f"{label(p)} went hungry (health {p['health']}).")
            for b in [b for b in nursing(state, p) if b["xy"] == p["xy"]]:   # a hungry mother has less milk
                hungry.add(b["id"])
                _hurt(state, t, b, int(C.STARVE_DAMAGE * need / full), "starvation")
                if b["alive"]:
                    t.tell(b["faction"], f"{label(b)} went hungry; {label(p)} had too little milk (health {b['health']}).")

    # drinking: at any water within a tile of where a person was this season, else from stores, else what they carry.
    # In a freezing winter, open water and all held water is ice: thawing it takes wood.
    # First, the water itself: whatever went into it this season or washed in at the end of the last is carried
    # down the rivers now, so everyone below drinks it this season.
    world.flow(state)
    freezing = season == "winter" and state["weather"]["quality"] in C.FREEZING_WEATHER
    thirsty, drank_foul = set(), {}

    def water_need(p):
        if is_baby(p):
            return 0.0
        base = C.WATER_NEED if p["age"] >= C.CHILD_FOOD_AGE else C.WATER_NEED_CHILD
        babies = [b for b in nursing(state, p) if b["xy"] == p["xy"]]
        return base + C.NURSING_WATER * len(babies)

    def thaw(p, s, amount):
        """Burn wood to thaw this much water; returns how much could be thawed."""
        wood_need = amount * C.THAW_WOOD
        got = 0.0
        for src in ([s["stores"]] if s else []) + [p["inv"]]:
            take = min(wood_need - got, src.get("wood", 0))
            if take > 0:
                src["wood"] = round(src["wood"] - take, 2)
                got += take
        return amount if wood_need <= 0 else amount * got / wood_need

    for p in sorted(alive_people(state), key=lambda q: -q["age"]):
        need = full = water_need(p)
        if need <= 0:
            continue
        s = own_settlement_here(state, p)
        tiles = t.visited.get(p["id"], set()) | {tuple(p["xy"])}
        srcs = [src for c in tiles for src in world.sources_near(state, c)]
        flowing = [src for src in srcs if not (freezing and src[3])]
        if flowing:
            best = min(flowing, key=lambda src: src[2])
            drank_foul[p["id"]] = best[2]
            continue
        if srcs:   # only ice
            got = thaw(p, s, need)
            if got > 0:
                drank_foul[p["id"]] = min(src[2] for src in srcs)
            need -= got
        for src in ([s["stores"]] if s else []) + [p["inv"]]:
            if need <= 1e-6:
                break
            take = min(need, src.get("water", 0))
            if take > 0 and freezing:
                take = thaw(p, s, take)
            if take > 0:
                src["water"] = round(src["water"] - take, 2)
                need -= take
        if need > 1e-6:
            thirsty.add(p["id"])
            _hurt(state, t, p, int(C.THIRST_DAMAGE * need / full), "thirst")
            if p["alive"]:
                t.tell(p["faction"], f"{label(p)} went thirsty (health {p['health']}).")
            for b in [b for b in nursing(state, p) if b["xy"] == p["xy"]]:   # a thirsty mother has less milk
                thirsty.add(b["id"])
                _hurt(state, t, b, int(C.THIRST_DAMAGE * need / full), "thirst")
    if freezing:
        for fid in {p["faction"] for p in alive_people(state)}:
            t.tell(fid, "The winter froze the rivers, lakes and marshes, and any water held in vessels: "
                        "it could be drunk only once thawed.")

    # animals people lead graze and browse where they stop, eat what is carried, and drink where their people drink
    for p in alive_people(state):
        if p.get("animals"):
            H.led_animals(state, t, p, p["id"] in drank_foul, season)

    # herds kept by a settlement: grazing and browsing, the stores, water, fields, dung, predators, straying,
    # cold, sickness, breeding and taming (see herds.py)
    for s in [s for s in state["settlements"].values() if s.get("herds") and not s.get("abandoned")]:
        H.settlement_herds(state, t, s, season, rng)

    # predators sometimes attack people
    H.predators_and_people(state, t, rng, lambda q, dmg, cause: _hurt(state, t, q, dmg, cause), label, season)

    # weariness: heavy work wears people down, lighter seasons and rest restore them
    for p in alive_people(state):
        if is_baby(p):
            continue
        before = p.get("fatigue", 0)
        delta = t.heavy.get(p["id"], 0) - C.FATIGUE_SUSTAINABLE - (2 if p["id"] in t.rested else 0)
        p["fatigue"] = round(max(0, min(C.FATIGUE_MAX, before + delta)), 1)
        if p["fatigue"] >= C.FATIGUE_HARM_AT:
            _hurt(state, t, p, int(C.FATIGUE_DAMAGE * (p["fatigue"] - C.FATIGUE_HARM_AT + 1)), "exhaustion")
            if p["alive"]:
                t.tell(p["faction"], f"{label(p)} is worn out from work (weariness {p['fatigue']:g}, health {p['health']}).")
        elif p["fatigue"] > before and p["fatigue"] >= 2:
            t.tell(p["faction"], f"{label(p)} is growing weary (weariness {p['fatigue']:g}).")

    # fire: in a crowded settlement, winter fires can break out among the wooden buildings and spread
    if season == "winter":
        for s in [s for s in state["settlements"].values() if crowd_excess(state, s)]:
            wooden = [b for b in state["structures"].values()
                      if b["settlement"] == s["id"] and b["standing"] and b.get("material") != "stone"]
            if not wooden or rng.random() >= min(0.5, C.CROWD_FIRE * crowd_excess(state, s)):
                continue
            first = rng.choice(wooden)
            burned = [first] + [b for b in wooden if b is not first and rng.random() < C.FIRE_SPREAD]
            for b in burned:
                b["standing"] = False
            lost = ""
            if any(b["kind"] == "storage" for b in burned):
                share = rng.uniform(*C.FIRE_STORE_LOSS)
                for k in ("food", "wood", "grass"):
                    s["stores"][k] = round(s["stores"].get(k, 0) * (1 - share), 2)
                lost = f" Much of the stored food, wood and cut grass burned with it ({round(share * 100)}%)."
            names = ", ".join(f"'{b['name']}' ({b['id']})" for b in burned)
            t.tell(s["faction"], f"In the winter a fire broke out at {sname(s)} and burned {names}.{lost}")
            t.log(f"FIRE at {s['id']}: {[b['id'] for b in burned]}{lost}")

    # winter cold
    cold = set()
    if season == "winter":
        for s in [s for s in state["settlements"].values() if not s.get("abandoned")]:
            here = sorted(people_at(state, s["xy"]), key=lambda q: q["faction"] != s["faction"])
            cap = C.DWELLING_CAPACITY * sum(1 for b in state["structures"].values()
                                            if b["settlement"] == s["id"] and b["kind"] == "dwelling" and b["standing"])
            fuel_need = C.WINTER_WOOD_PER_PERSON * len(here)
            burned = min(fuel_need, s["stores"]["wood"])
            s["stores"]["wood"] = round(s["stores"]["wood"] - burned, 2)
            warm_n = min(cap, int(len(here) * (burned / fuel_need))) if fuel_need else 0
            for i, q in enumerate(here):
                if i >= warm_n:
                    cold.add(q["id"])
                    _hurt(state, t, q, int(C.EXPOSURE_DAMAGE * frailty(q)), "cold")
                    if q["alive"]:
                        t.tell(q["faction"], f"{label(q)} suffered from the cold (not enough shelter or firewood).")
        for p in alive_people(state):
            if not settlement_at(state, p["xy"]):
                cold.add(p["id"])
                if p["inv"]["wood"] >= 1:
                    p["inv"]["wood"] -= 1
                    _hurt(state, t, p, int(C.EXPOSURE_DAMAGE // 2 * frailty(p)), "cold")
                else:
                    _hurt(state, t, p, int(C.EXPOSURE_DAMAGE * frailty(p)), "cold")
                if p["alive"]:
                    t.tell(p["faction"], f"{label(p)} spent the winter without shelter (health {p['health']}).")

    # sickness: it comes on its own (more in winter, to the hungry and the cold, and in crowded settlements)
    # and passes between people who share a tile, most of all to those who tend the sick
    def crowding(xy):
        s = settlement_at(state, xy)
        over = crowd_excess(state, s) if s else 0
        return 1 + C.CROWD_SICK_PER_PERSON * over

    onset = C.SICK_CHANCE_WINTER if season == "winter" else C.SICK_CHANCE
    sick_at = {}
    for q in alive_people(state):
        if q["sick"]:
            sick_at.setdefault(tuple(q["xy"]), []).append(q)
    newly = {}
    for p in alive_people(state):
        if p["sick"] or p.get("immune_until", -1) > state["turn"]:
            continue
        crowd = crowding(p["xy"])
        hard = C.SICK_HARDSHIP if (p["id"] in hungry or p["id"] in cold or p["id"] in thirsty) else 1.0
        tiles = {tuple(p["xy"])} | t.worked.get(p["id"], set())
        filth = max(world.waste_at(state, *c)["fresh"] for c in tiles)
        dirty = (1 + min(C.FRESH_WASTE_SICK_MAX, C.FRESH_WASTE_SICK * filth)
                 + min(C.FOUL_SICK_MAX, C.FOUL_SICK * drank_foul.get(p["id"], 0)))
        if rng.random() < onset * crowd * hard * dirty:
            newly[p["id"]] = rng.choices(range(len(C.SICKNESS)), [k[0] for k in C.SICKNESS])[0]
            continue
        near = [q for q in sick_at.get(tuple(p["xy"]), []) if q["id"] != p["id"]]
        tended = [state["people"][qid] for qid in t.tending.get(p["id"], []) if state["people"][qid]["sick"]]
        if near or tended:
            escape = (1 - min(0.95, C.CONTAGION * crowd)) ** len(near) * (1 - C.CARE_CONTAGION) ** len(tended)
            if rng.random() > escape:
                newly[p["id"]] = rng.choice(near + tended).get("sick_kind", 1)   # they catch what the sick one has
    for pid, kind in newly.items():
        p = state["people"][pid]
        _, _, lo, hi, words = C.SICKNESS[kind]
        p["sick"], p["sick_kind"] = rng.randint(lo, hi), kind
        t.tell(p["faction"], f"{label(p)} {words}.")
        t.log(f"{p['id']} fell sick (kind {kind})")

    for p in alive_people(state):
        care = t.cared.get(p["id"], 0)
        if p["sick"]:
            kind = p.get("sick_kind")
            dmg = C.SICKNESS[kind][1] if kind is not None else C.SICK_DAMAGE
            _hurt(state, t, p, int(max(0, dmg - C.CARE_RELIEF * care) * frailty(p)), "sickness")
            p["sick"] = max(0, p["sick"] - 1 - (1 if care else 0))
            if p["alive"] and not p["sick"]:
                p.pop("sick_kind", None)
                p["immune_until"] = state["turn"] + C.IMMUNE_SEASONS
                t.tell(p["faction"], f"{label(p)} recovered from illness.")
        elif p["id"] not in hungry and p["id"] not in thirsty and p["alive"]:
            heal = C.NATURAL_HEAL + (10 if p["id"] in t.rested else 0) + 15 * care
            p["health"] = min(100, p["health"] + heal)

    # early childhood: a young child can sicken and die suddenly, more often when it or its nursing mother
    # went hungry or cold this season
    for p in alive_people(state):
        yr = p["age"] // C.YEAR
        if yr not in C.CHILD_DEATH:
            continue
        m = nurse_of(state, p) if is_baby(p) else None
        hard = any(x and (x["id"] in hungry or x["id"] in cold or x["id"] in thirsty) for x in (p, m))
        if rng.random() < (C.CHILD_DEATH[yr] * (C.CHILD_DEATH_HARDSHIP if hard else 1)
                           * (1 + C.INBREEDING_CHILD_DEATH * p.get("inbred", 0))):
            kill(state, t, p, "a sudden illness of early childhood")

    nurse_or_die(state, t)

    # restrained people may slip free
    for p in alive_people(state):
        if p["restrained_by"] and rng.random() < 0.15:
            p["restrained_by"] = None
            t.tell(p["faction"], f"{label(p)} slipped their bonds and is free.")

    # pregnancies begun this season become known to the mother's group (who the father is, is not said)
    for mid in t.pending_pregnancies:
        m = state["people"][mid]
        if m["alive"]:
            t.tell(m["faction"], f"{label(m)} is with child.")
    t.pending_pregnancies = []

    # pregnancy and birth
    for p in alive_people(state):
        if p["pregnant"]:
            p["pregnant"] -= 1
            if p["pregnant"] == 0:
                young = C.YOUNG_MOTHER_RISK if p["age"] < C.ADULT_AGE else 1
                if rng.random() < 0.1 * (2 - p["health"] / 100) * young:
                    t.tell(p["faction"], f"{label(p)} lost the child she was carrying.")
                    continue
                cid = new_id(state, "p")
                child = new_person(cid, None, rng.choice("fm"), 0, p["faction"], p["home"], p["xy"],
                                   mother=p["id"], father=p["father_of_child"], born=state["turn"])
                state["people"][cid] = child
                child["inbred"] = round(kinship(state, child["mother"], child["father"]), 4)
                _hurt(state, t, p, int(rng.randint(5, 25) * young), "childbirth")
                t.tell(p["faction"], f"{label(p)} gave birth to a {'girl' if child['sex'] == 'f' else 'boy'} ({cid}), "
                                     f"not yet named.")
                if p["alive"] and rng.random() < C.MATERNAL_DEATH * young * (2 - p["health"] / 100):
                    kill(state, t, p, "childbirth")
                t.log(f"BIRTH {cid} to {p['id']} and {p['father_of_child']}")
    nurse_or_die(state, t)

    # aging
    for p in alive_people(state):
        p["age"] += 1
        if p["age"] > C.OLD_AGE and rng.random() < 0.02 + 0.01 * (p["age"] - C.OLD_AGE) / C.YEAR:
            kill(state, t, p, "old age")
        elif p["age"] == C.NURSING_AGE:
            t.tell(p["faction"], f"{label(p)} is weaned and walks on their own now.")
        elif p["age"] == C.ADULT_AGE:
            t.tell(p["faction"], f"{label(p)} is now fully grown.")

    # spoilage
    for s in state["settlements"].values():
        stored = any(b["kind"] == "storage" and b["standing"] and b["settlement"] == s["id"]
                     for b in state["structures"].values())
        rate = (C.SPOIL_RATE_STORED if stored else C.SPOIL_RATE) * (1 + C.CROWD_SPOIL * crowd_excess(state, s))
        s["stores"]["food"] = round(s["stores"]["food"] * (1 - min(1.0, rate)), 2)
    for p in alive_people(state):
        p["inv"]["food"] = round(p["inv"]["food"] * (1 - C.SPOIL_RATE), 2)
    for s in state["settlements"].values():   # cut grass rots unless it is kept dry under a roof
        if s["stores"].get("grass"):
            stored = any(b["kind"] == "storage" and b["standing"] and b["settlement"] == s["id"]
                         for b in state["structures"].values())
            s["stores"]["grass"] = round(s["stores"]["grass"] * (1 - (C.GRASS_SPOIL_STORED if stored else C.GRASS_SPOIL)), 2)
    for p in alive_people(state):
        if p["inv"].get("grass"):
            p["inv"]["grass"] = round(p["inv"]["grass"] * (1 - C.GRASS_SPOIL), 2)
    for h in [s["stores"] for s in state["settlements"].values()] + [p["inv"] for p in alive_people(state)]:
        if h.get("seed"):
            h["seed"] = round(h["seed"] * (1 - C.SEED_SPOIL_RATE), 2)

    # wood rots, more slowly under cover
    for s in state["settlements"].values():
        stored = any(b["kind"] == "storage" and b["standing"] and b["settlement"] == s["id"]
                     for b in state["structures"].values())
        rate = C.WOOD_ROT_STORED if stored else C.WOOD_ROT
        s["stores"]["wood"] = round(s["stores"]["wood"] * (1 - rate), 2)
    for p in alive_people(state):
        p["inv"]["wood"] = round(p["inv"]["wood"] * (1 - C.WOOD_ROT), 2)

    # buildings need upkeep: at the end of each winter, each takes wood from its settlement's stores
    if season == "winter":
        for b in sorted(state["structures"].values(), key=lambda b: b["built"]):
            if not b["standing"] or b.get("material") == "stone":
                continue
            s = state["settlements"].get(b["settlement"]) if b["settlement"] else None
            if s and not s.get("abandoned") and s["stores"]["wood"] >= C.UPKEEP_WOOD:
                s["stores"]["wood"] = round(s["stores"]["wood"] - C.UPKEEP_WOOD, 2)
                b["neglect"] = 0
                continue
            b["neglect"] = b.get("neglect", 0) + 1
            owner = b["faction"]
            if b["neglect"] >= C.NEGLECT_RUIN:
                b["standing"] = False
                if owner:
                    t.tell(owner, f"'{b['name']}' ({b['id']}) at {b['xy']} has fallen into ruin after going unkept.")
                t.log(f"{b['id']} fell into ruin")
            elif owner:
                t.tell(owner, f"'{b['name']}' ({b['id']}) at {b['xy']} went unkept this year (no wood for upkeep) "
                              f"and is weakening; another year like this and it falls.")

    # writing posted outdoors weathers away
    for w in state["writings"].values():
        if (w.get("at") or {}).get("tile") and not w.get("faded"):
            w["weathered"] = w.get("weathered", 0) + 1
            if w["weathered"] >= C.POSTED_WRITING_LIFE:
                w["faded"] = True
                t.log(f"{w['id']} weathered past reading")

    # harvest at the end of autumn
    if season == "autumn":
        soil_map = state.setdefault("soil", {})
        for key in list(soil_map):
            if key not in state["fields"]:
                v = soil_map[key]
                v = min(1.0, v + C.SOIL_FALLOW_RECOVERY) if v < 1.0 else max(1.0, v - C.SOIL_RICH_FADE)
                soil_map[key] = round(v, 2)
                if soil_map[key] == 1.0:
                    del soil_map[key]
        for key, f in list(state["fields"].items()):
            total = sum(f["work"].values())
            soil_map[key] = round(max(C.SOIL_FLOOR, world.soil(state, *f["xy"]) - C.SOIL_WEAR_PER_WORK * total), 2)
            fert = world.TERRAIN[world.terrain_at(state, *f["xy"])]["fert"]
            for fid, work in f["work"].items():
                food = round(work * C.HARVEST_FOOD_PER_WORK * fert, 1)
                seed = round(work * fert * C.HARVEST_SEED_PER_WORK, 1)
                homes = [s for s in state["settlements"].values()
                         if s["faction"] == fid and not s.get("abandoned") and world.dist(s["xy"], f["xy"]) <= 2]
                if homes and food > 0:
                    homes[0]["stores"]["food"] = round(homes[0]["stores"]["food"] + food, 2)
                    homes[0]["stores"]["seed"] = round(homes[0]["stores"].get("seed", 0) + seed, 2)
                    t.tell(fid, f"The field at {f['xy']} was harvested: {food} food and {seed} seed went into {sname(homes[0])}.")
                elif food > 0:
                    t.tell(fid, f"The field at {f['xy']} ripened, but it was too far from any settlement of yours "
                                f"(more than 2 tiles) and the crop rotted.")
            t.log(f"harvest {key}: {f['work']}")
        state["fields"] = {}

    # settlements with no one of their group left alive anywhere are abandoned
    for s in state["settlements"].values():
        if not s.get("abandoned") and not alive_people(state, s["faction"]):
            s["abandoned"] = True

    # waste: people and animals leave it where they are; it rots, feeds the soil and washes into water,
    # which carries it downstream next season
    for p in alive_people(state):
        amt = (C.WASTE_BABY if is_baby(p) else C.WASTE_CHILD if p["age"] < C.CHILD_FOOD_AGE else C.WASTE_ADULT)
        world.add_waste(state, *p["xy"], fresh=amt + C.WASTE_ANIMAL * H.feed_of(p.get("animals")))
    world.rot_waste(state, season)

    # a crowded settlement wears down the ground it stands on
    slow = {}
    for s in state["settlements"].values():
        over = crowd_excess(state, s)
        if not over:
            continue
        for xy in [tuple(s["xy"])] + list(world.neighbors8(*s["xy"])):
            slow[xy] = min(slow.get(xy, 1.0), max(0.3, 1 - C.CROWD_WORN_REGEN * over))

    world.regen(state, slow)
    world.grow_grass(state, season, state["weather"]["mult"], slow)


def end_turn(state, t):
    """Advance the clock, roll the next season's weather, refresh perception, set inboxes."""
    for fid, f in state["factions"].items():
        if f["alive"] and not alive_people(state, fid):
            f["alive"] = False
            t.log(f"GROUP {fid} has died out")
        f["inbox"] = t.inbox.get(fid, [])
        f["first_turn"] = False
    state["turn"] += 1
    state["weather"] = world.roll_weather(random.Random(f"{state['seed']}-weather-{state['turn']}"),
                                          season_of(state["turn"]))
    update_perception(state)
