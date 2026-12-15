"""Map generation, terrain, resources, movement and map rendering."""
import random
from collections import deque

from . import config as C

# terrain -> properties. caps are max resource on the tile; regen is per season.
TERRAIN_BASE = {
    "plains":    {"char": ".", "pass": True,  "fert": 1.0, "food": 4, "wood": 1,  "stone": 0,  "fish": 0, "game": 3},
    "forest":    {"char": "F", "pass": True,  "fert": 0.2, "food": 5, "wood": 12, "stone": 0,  "fish": 0, "game": 6},
    "hills":     {"char": "h", "pass": True,  "fert": 0.4, "food": 2, "wood": 2,  "stone": 30, "fish": 0, "game": 3},
    "river":     {"char": "~", "pass": True,  "fert": 1.4, "food": 3, "wood": 1,  "stone": 1,  "fish": 6, "game": 1},
    "marsh":     {"char": "m", "pass": True,  "fert": 0.3, "food": 3, "wood": 1,  "stone": 0,  "fish": 3, "game": 2},
    "lake":      {"char": "L", "pass": False, "fert": 0.0, "food": 0, "wood": 0,  "stone": 0,  "fish": 8, "game": 0},
    "mountains": {"char": "^", "pass": False, "fert": 0.0, "food": 0, "wood": 0,  "stone": 0,  "fish": 0, "game": 0},
    "sea":       {"char": "w", "pass": False, "fert": 0.0, "food": 0, "wood": 0,  "stone": 0,  "fish": 0, "game": 0},
}
# what tiles can hold now: wild food, fish and game scaled down by C.LAND_CAP_SCALE (2026-12-14)
TERRAIN = {t: dict({k: (round(v * C.LAND_CAP_SCALE[k], 2) if k in C.LAND_CAP_SCALE else v) for k, v in props.items()},
                   grass=C.GRASS_CAP.get(t, 0), predators=C.PREDATOR_CAP.get(t, 0))
           for t, props in TERRAIN_BASE.items()}
# peak regrowth per season (as a share of the tile's capacity), reached when the tile is half full.
# Regrowth follows what is left: a full tile has no room to grow, a stripped one has almost nothing to grow from.
REGEN = {"food": 0.35, "wood": 0.15, "stone": 0.0, "fish": 0.4, "game": 0.25, "predators": C.PREDATOR_REGEN}
SPREAD = {"food": 0.03, "wood": 0.01, "fish": 0.06, "game": 0.08, "predators": 0.1}   # seeding/wandering in from healthy neighbours
REGROW_FLOOR = 0.01   # of capacity a season, even from nothing (2026-12-14: everything can come back in time)
BARE_TO_GRASSLAND = 4         # seasons a forest stays stripped of wood before it is open ground
RESOURCE_KEYS = ("food", "wood", "stone", "fish", "game", "grass", "predators")   # grass grows by grow_grass

WEATHER = {
    # quality: (multiplier, text per season)
    "harsh": (0.4, {
        "spring": "Late frosts killed the early shoots, and cold rain fell for weeks.",
        "summer": "No rain fell all summer. The ground cracked and the grass turned brown.",
        "autumn": "Storms tore through in autumn, flattening plants and stripping trees.",
        "winter": "The winter was bitter. Deep snow lay for months and the water froze hard.",
    }),
    "poor": (0.7, {
        "spring": "Spring came late and cold.",
        "summer": "The summer was dry and hot; plants struggled.",
        "autumn": "Autumn was wet and grey; much that grew rotted.",
        "winter": "The winter was long and cold.",
    }),
    "normal": (1.0, {
        "spring": "Spring was mild, with steady rain.",
        "summer": "Summer was warm, with rain now and then.",
        "autumn": "Autumn was cool and clear.",
        "winter": "Winter was cold, with some snow.",
    }),
    "good": (1.2, {
        "spring": "Spring was warm and green; everything grew quickly.",
        "summer": "Summer was warm, with gentle rain at the right times.",
        "autumn": "Autumn was long and golden.",
        "winter": "Winter was gentle this year.",
    }),
    "bountiful": (1.45, {
        "spring": "Spring was extraordinary: warm sun, soft rain, the land bursting with growth.",
        "summer": "Summer was perfect. Plants grew heavy and the waters teemed.",
        "autumn": "Autumn brought more than anyone could gather.",
        "winter": "Winter barely came; the days stayed mild.",
    }),
}
WEATHER_WEIGHTS = [("harsh", 0.08), ("poor", 0.2), ("normal", 0.42), ("good", 0.2), ("bountiful", 0.1)]
SEASON_FOOD_MULT = {"spring": 0.8, "summer": 1.0, "autumn": 1.2, "winter": 0.3}

# Things happen in the sky and the earth that no one is told the cause of.
SKY_EVENTS = [
    "In the middle of the day the sun went dark. For a short while stars showed, the air turned cold, and then the light returned.",
    "For several nights, curtains of green and red light rippled across the northern sky.",
    "A bright star with a long pale tail appeared in the sky and stayed for many nights before fading.",
    "A light streaked across the night sky, and moments later a deep boom rolled over the land.",
    "The moon rose a deep red and stayed that color for most of the night.",
    "The ground shook. Loose stones fell from the hills and water in the river ran muddy for days.",
    "A ring of pale light circled the sun for most of a day.",
    "One night, many small lights fell across the sky, more than anyone could count.",
    "A thick haze covered the sky for days, and the sun was a dim orange disc.",
    "A great storm of lightning lit the sky for most of a night; a tree was struck and burned.",
]
SKY_CHANCE = 0.08


def terrain_at(state, x, y):
    if not (0 <= x < C.MAP_W and 0 <= y < C.MAP_H):
        return "mountains"
    return state["map"]["terrain"][y][x]


def passable(state, x, y):
    return TERRAIN[terrain_at(state, x, y)]["pass"]


def neighbors8(x, y):
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy:
                nx, ny = x + dx, y + dy
                if 0 <= nx < C.MAP_W and 0 <= ny < C.MAP_H:
                    yield nx, ny


def dist(a, b):
    """Chebyshev distance (diagonal moves cost 1)."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def path(state, start, goal):
    """BFS path over passable tiles. Returns list of tiles after start, or None."""
    if start == goal:
        return []
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur == goal:
            break
        for n in neighbors8(*cur):
            if n not in prev and passable(state, *n):
                prev[n] = cur
                q.append(n)
    if goal not in prev:
        return None
    out = []
    cur = goal
    while cur != start:
        out.append(cur)
        cur = prev[cur]
    return out[::-1]


def _blob(t, rng, kind, count, rmin, rmax, protect=()):
    for _ in range(count):
        cx, cy = rng.randint(2, C.MAP_W - 3), rng.randint(2, C.MAP_H - 3)
        r = rng.uniform(rmin, rmax)
        for y in range(1, C.MAP_H - 1):
            for x in range(1, C.MAP_W - 1):
                if t[y][x] in protect:
                    continue
                if (x - cx) ** 2 + (y - cy) ** 2 <= (r * rng.uniform(0.7, 1.05)) ** 2:
                    t[y][x] = kind


def _make_terrain(rng):
    W, H = C.MAP_W, C.MAP_H
    t = [["plains"] * W for _ in range(H)]
    for x in range(W):
        t[0][x] = "mountains"
        t[H - 1][x] = "sea"
    for y in range(H):
        t[y][0] = "mountains"
        t[y][W - 1] = "sea"
    _blob(t, rng, "forest", 8, 1.5, 3.5)
    _blob(t, rng, "hills", 4, 1.2, 2.8)
    _blob(t, rng, "marsh", 2, 1.0, 1.8)
    _blob(t, rng, "mountains", 2, 1.0, 1.8)
    _blob(t, rng, "lake", 1, 1.3, 2.2, protect=("mountains",))
    # a river from the northern mountains winding to the southern sea
    x, y = rng.randint(5, W - 6), 1
    while y < H - 1:
        if t[y][x] != "lake":
            t[y][x] = "river"
        r = rng.random()
        if r < 0.22 and x > 2:
            x -= 1
        elif r < 0.44 and x < W - 3:
            x += 1
        else:
            y += 1
    return t


def _make_springs(t, rng):
    return sorted(f"{x},{y}" for y in range(C.MAP_H) for x in range(C.MAP_W)
                  if rng.random() < C.SPRING_CHANCE.get(t[y][x], 0))


def _place_towns(t, rng, springs=()):
    wet = {(x, y) for y in range(C.MAP_H) for x in range(C.MAP_W) if t[y][x] in OPEN_WATER}
    wet |= {tuple(map(int, k.split(","))) for k in springs}
    cands = [(x, y) for y in range(2, C.MAP_H - 2) for x in range(2, C.MAP_W - 2)
             if t[y][x] in ("plains", "forest", "hills", "river")
             and any(dist((x, y), w) <= C.START_WATER_WITHIN for w in wet)]
    for _ in range(4000):
        picks = []
        for c in rng.sample(cands, len(cands)):
            if all(dist(c, p) >= C.MIN_TOWN_SPACING for p in picks):
                picks.append(c)
                if len(picks) == C.NUM_TOWNS:
                    return picks
    return None


def _connected(state, towns):
    for t in towns[1:]:
        if path(state, towns[0], t) is None:
            return False
    return True


def generate(seed):
    """Return (map dict, list of starting town coords). Retries until all towns connect."""
    attempt = 0
    while True:
        rng = random.Random(f"{seed}-{attempt}")
        t = _make_terrain(rng)
        springs = _make_springs(t, rng)
        towns = _place_towns(t, rng, springs)
        res = [[{k: TERRAIN[t[y][x]][k] for k in RESOURCE_KEYS}
                for x in range(C.MAP_W)] for y in range(C.MAP_H)]
        m = {"terrain": t, "res": res, "springs": springs}
        if towns and _connected({"map": m}, towns):
            return m, towns
        attempt += 1


def regen(state, slow=None):
    """slow: {(x, y): multiplier} for tiles that regrow more slowly (worn ground around crowded settlements)."""
    slow = slow or {}
    t, res = state["map"]["terrain"], state["map"]["res"]
    bare = state["map"].setdefault("bare", {})
    frac = {}
    for y in range(C.MAP_H):
        for x in range(C.MAP_W):
            props = TERRAIN[t[y][x]]
            for k in REGEN:
                res[y][x].setdefault(k, props.get(k, 0))
                cap = props.get(k, 0)
                frac[(x, y, k)] = max(0.0, res[y][x][k] / cap) if cap else 0.0
    for y in range(C.MAP_H):
        for x in range(C.MAP_W):
            props = TERRAIN[t[y][x]]
            r = res[y][x]
            for k, rate in REGEN.items():
                cap = props.get(k, 0)
                if cap <= 0:
                    continue
                f = frac[(x, y, k)]
                if k == "predators":   # they follow their prey: where game is scarce, fewer of them can live
                    game_f = frac.get((x, y, "game"), 1.0) if props.get("game", 0) else 1.0
                    room = cap * (0.3 + 0.7 * game_f)
                    if r[k] > room:
                        r[k] = round(max(0.0, r[k] - (r[k] - room) * 0.3), 2)
                        continue
                    cap = room
                    f = r[k] / cap if cap else 1.0
                grow = cap * rate * 4 * f * (1 - f) if f < 1 else 0.0
                if f < 1:   # a little always seeds or wanders in from further off, so stripped land comes back in time
                    grow += cap * REGROW_FLOOR
                nb = [frac[(nx, ny, k)] for nx, ny in neighbors8(x, y) if TERRAIN[t[ny][nx]].get(k, 0) > 0]
                if nb and f < 1:
                    grow += cap * SPREAD.get(k, 0) * (sum(nb) / len(nb))
                grow *= slow.get((x, y), 1.0)
                r[k] = round(max(0.0, min(cap, r[k] + grow)), 2)
            # a forest stripped bare for long enough becomes open ground
            key = f"{x},{y}"
            if t[y][x] == "forest" and r["wood"] < 0.5:
                bare[key] = bare.get(key, 0) + 1
                if bare[key] >= BARE_TO_GRASSLAND:
                    t[y][x] = "plains"
                    state["map"].setdefault("cleared", {})[key] = 0
                    r["wood"] = min(r["wood"], TERRAIN["plains"]["wood"])
                    r["game"] = min(r.get("game", 0), TERRAIN["plains"]["game"])
                    r["predators"] = min(r.get("predators", 0), TERRAIN["plains"]["predators"])
                    del bare[key]
            elif key in bare:
                del bare[key]
    # cleared forest left unworked grows back into forest; a field or a settlement on it keeps it open
    cleared = state["map"].setdefault("cleared", {})
    homes = {f"{s['xy'][0]},{s['xy'][1]}" for s in state["settlements"].values() if not s.get("abandoned")}
    for key in list(cleared):
        x, y = map(int, key.split(","))
        if t[y][x] != "plains":
            del cleared[key]
        elif key in state.get("fields", {}) or key in homes:
            cleared[key] = 0
        else:
            cleared[key] += 1
            if cleared[key] >= C.FOREST_RETURN:
                t[y][x] = "forest"
                del cleared[key]


def grow_grass(state, season, weather_mult, slow=None):
    """Grass grows most in spring, less in summer and autumn, not at all in winter, when part of what stands
    withers. Grass cropped short regrows slowly; rich soil grows more, worn soil less."""
    slow = slow or {}
    t, res = state["map"]["terrain"], state["map"]["res"]
    rate = C.GRASS_GROW[season] * weather_mult
    for y in range(C.MAP_H):
        for x in range(C.MAP_W):
            cap = TERRAIN[t[y][x]].get("grass", 0)
            r = res[y][x]
            if cap <= 0:
                r["grass"] = 0.0
                continue
            g = min(cap, max(0.0, r.get("grass", cap)))
            if season == "winter":
                g *= 1 - C.GRASS_WINTER_WEATHERING
            else:
                f = g / cap
                leaf = min(1.0, C.GRASS_SHORT_GROW + (1 - C.GRASS_SHORT_GROW) * f / C.GRASS_SHORT)
                grow = cap * rate * (1 - f) * leaf * min(1.5, soil(state, x, y)) + (cap * REGROW_FLOOR if f < 1 else 0)
                g += grow * slow.get((x, y), 1.0)
            r["grass"] = round(min(cap, g), 2)


# ------------------------------------------------------------------ water ---
OPEN_WATER = ("river", "lake", "marsh")   # these freeze in a hard winter; springs and wells do not


def key(xy):
    return f"{xy[0]},{xy[1]}"


def is_open_water(state, x, y):
    return terrain_at(state, x, y) in OPEN_WATER


def has_spring(state, x, y):
    return key((x, y)) in state["map"].get("springs", [])


def ground_holds_water(state, x, y):
    """Whether a well dug here finds water: always, except on some hill tiles."""
    if terrain_at(state, x, y) != "hills":
        return True
    return random.Random(f"{state['seed']}-dry-{x},{y}").random() >= C.DRY_HILLS


def waste_at(state, x, y):
    return state.setdefault("waste", {}).get(key((x, y)), {"fresh": 0.0, "rotted": 0.0})


def add_waste(state, x, y, fresh=0.0, rotted=0.0, into_water=False):
    """Waste on a tile. A river or marsh tile is also land (its banks): waste lies there like anywhere else,
    and goes into the water only when it is put there on purpose (into_water) or washes in. A lake can't be
    stood on, so anything left there goes into the water."""
    if is_open_water(state, x, y) and (into_water or not passable(state, x, y)):
        foul_in = state.setdefault("foul_in", {})   # carried through the water when the season's flow is worked out
        foul_in[key((x, y))] = round(foul_in.get(key((x, y)), 0) + fresh + 0.5 * rotted, 2)
        return
    w = state.setdefault("waste", {}).setdefault(key((x, y)), {"fresh": 0.0, "rotted": 0.0})
    w["fresh"] = round(w["fresh"] + fresh, 2)
    w["rotted"] = round(w["rotted"] + rotted, 2)


def foul_at(state, x, y):
    return state.setdefault("foul", {}).get(key((x, y)), 0.0)


def sources_near(state, xy):
    """Water to drink within one tile of xy: [(kind, xy, foulness, freezes)]. kind is open | spring | well."""
    out = []
    wells = {tuple(b["xy"]) for b in state["structures"].values()
             if b["kind"] == "well" and b["standing"] and not b.get("dry")}
    for c in [tuple(xy)] + list(neighbors8(*xy)):
        seep = C.WELL_SEEP * waste_at(state, *c)["fresh"]
        if is_open_water(state, *c):
            out.append(("open", c, foul_at(state, *c), True))
        if has_spring(state, *c):
            out.append(("spring", c, seep, False))
        if c in wells:
            out.append(("well", c, seep, False))
    return out


def sea_distance(state):
    """For each river or lake tile that drains to the sea, how many tiles its water travels to get there."""
    t = state["map"]["terrain"]
    flowing = {(x, y) for y in range(C.MAP_H) for x in range(C.MAP_W) if t[y][x] in ("river", "lake")}
    d = {}
    q = deque()
    for c in sorted(flowing):
        if any(t[ny][nx] == "sea" for nx, ny in neighbors8(*c)):
            d[c] = 0
            q.append(c)
    while q:
        c = q.popleft()
        for n in neighbors8(*c):
            if n in flowing and n not in d:
                d[n] = d[c] + 1
                q.append(n)
    return d


def _carried(state, d, foul, c):
    """What reaches tile c from the water just above it: the mean of what each tile one step further from the
    sea passes on (rivers pass WATER_CARRY of their foulness, lakes LAKE_CARRY)."""
    ups = [u for u in neighbors8(*c) if d.get(u) == d[c] + 1]
    if not ups:
        return 0.0
    return sum(foul.get(key(u), 0) * (C.LAKE_CARRY if terrain_at(state, *u) == "lake" else C.WATER_CARRY)
               for u in ups) / len(ups)


def flow(state):
    """This season's foulness in every water tile. A river holds only what went into it this season: it is
    carried down the whole river at once, mixed across the river's width, and fades a little with each tile.
    Lakes keep part of theirs, settle part and pass a little on; marshes clear theirs."""
    old = state.setdefault("foul", {})
    inp = state.setdefault("foul_in", {})
    d = sea_distance(state)
    new = {}
    for lvl in sorted(set(d.values()), reverse=True):
        tiles = sorted(c for c, v in d.items() if v == lvl)
        for c in tiles:
            v = inp.get(key(c), 0) + _carried(state, d, new, c)
            if terrain_at(state, *c) == "lake":
                v += old.get(key(c), 0) * (1 - C.STILL_FADE - (C.LAKE_CARRY if lvl else 0))
            new[key(c)] = max(0.0, v)
        # river tiles side by side at the same distance from the sea are one stream: they share their water
        rivers = {c for c in tiles if terrain_at(state, *c) == "river"}
        while rivers:
            group, todo = set(), [rivers.pop()]
            while todo:
                c = todo.pop()
                group.add(c)
                for n in neighbors8(*c):
                    if n in rivers:
                        rivers.discard(n)
                        todo.append(n)
            mean = sum(new[key(c)] for c in group) / len(group)
            for c in group:
                new[key(c)] = mean
    t = state["map"]["terrain"]
    for y in range(C.MAP_H):   # water that does not drain to the sea (marshes, cut-off pools) keeps and clears its own
        for x in range(C.MAP_W):
            if t[y][x] in OPEN_WATER and (x, y) not in d:
                k = key((x, y))
                new[k] = max(0.0, old.get(k, 0) * (1 - C.STILL_FADE) + inp.get(k, 0))
    state["foul"] = {k: round(v, 2) for k, v in new.items() if v >= 0.01}
    state["foul_in"] = {}


def foul_inputs_from(state):
    """For a world saved before foulness was carried down the whole river at once: estimate what entered each
    river tile, so the first season under the new rule starts near where the old one left off."""
    foul = state.get("foul") or {}
    d = sea_distance(state)
    out = {}
    for k, v in foul.items():
        c = tuple(map(int, k.split(",")))
        if terrain_at(state, *c) == "river":
            came = _carried(state, d, foul, c) if c in d else 0.0
            if v - came >= 0.01:
                out[k] = round(v - came, 2)
    return out


def rot_waste(state, season):
    """Fresh waste rots down; rotted waste goes into the soil; fresh waste beside water washes into it."""
    spring = 2 if season == "spring" else 1
    soil_map = state.setdefault("soil", {})
    for k, w in list(state.setdefault("waste", {}).items()):
        x, y = map(int, k.split(","))
        if is_open_water(state, x, y):   # on the banks: it washes straight into this tile's water
            wet, runoff = [(x, y)], C.BANK_RUNOFF * spring
        else:
            wet, runoff = sorted(n for n in neighbors8(x, y) if is_open_water(state, *n)), C.WASTE_RUNOFF * spring
        if wet and w["fresh"] > 0:
            washed = w["fresh"] * runoff
            w["fresh"] -= washed
            add_waste(state, *wet[0], fresh=washed, into_water=True)
        rot = w["fresh"] * C.WASTE_ROT
        w["fresh"] -= rot
        w["rotted"] += rot
        taken = w["rotted"] * C.WASTE_ABSORB
        w["rotted"] -= taken
        if TERRAIN[terrain_at(state, x, y)]["fert"] > 0:
            soil_map[k] = round(min(C.SOIL_MAX, soil(state, x, y) + taken * C.SOIL_PER_WASTE), 2)
        w["fresh"], w["rotted"] = round(w["fresh"], 2), round(w["rotted"], 2)
        if w["fresh"] < 0.05 and w["rotted"] < 0.05:
            del state["waste"][k]
    for k, v in state.setdefault("foul", {}).items():
        x, y = map(int, k.split(","))
        r = state["map"]["res"][y][x]
        if r.get("fish"):
            r["fish"] = round(r["fish"] * (1 - min(0.6, C.FOUL_FISH * v)), 2)


def soil(state, x, y):
    return state.setdefault("soil", {}).get(f"{x},{y}", 1.0)


def roll_weather(rng, season):
    q = rng.choices([w for w, _ in WEATHER_WEIGHTS], [p for _, p in WEATHER_WEIGHTS])[0]
    return {"quality": q, "mult": WEATHER[q][0], "text": WEATHER[q][1][season]}


def roll_chance(state):
    """The dice for chance this season: None if it stays quiet, else the place and the part of nature
    where it stirs."""
    rng = random.Random(f"{state['seed']}-chance-{state['turn']}")
    if rng.random() >= C.CHANCE_STIRS:
        return None
    return {"x": rng.randrange(C.MAP_W), "y": rng.randrange(C.MAP_H), "domain": rng.choice(C.CHANCE_DOMAINS)}


def roll_sky(rng):
    return rng.choice(SKY_EVENTS) if rng.random() < SKY_CHANCE else None


def abundance(n, cap):
    if cap <= 0:
        return None
    f = n / cap
    return "plentiful" if f > 0.66 else "some" if f > 0.33 else "scarce" if f > 0.05 else "exhausted"


def describe_tile(state, x, y):
    tn = terrain_at(state, x, y)
    props = TERRAIN[tn]
    r = state["map"]["res"][y][x]
    parts = []
    for k, label in (("food", "wild food"), ("grass", "grass"), ("wood", "wood"), ("stone", "stone"),
                     ("fish", "fish"), ("game", "game")):
        a = abundance(r.get(k, 0), props.get(k, 0))
        if a and (props.get(k, 0) >= 3 if k == "grass" else TERRAIN_BASE[tn].get(k, 0) >= 2):   # judged on the old caps, so what is shown stays the same
            parts.append(f"{label}: {a}" + (f" ({', '.join(C.WILD_GAME[tn])})" if k == "game" and tn in C.WILD_GAME else ""))
    sl = soil(state, x, y)
    if sl < 0.95:
        parts.append("soil: " + ("tired" if sl > 0.7 else "worn" if sl > 0.45 else "exhausted"))
    elif sl > 1.1:
        parts.append("soil: rich")
    if has_spring(state, x, y):
        parts.append("a spring")
    if is_open_water(state, x, y) and foul_at(state, x, y) >= C.FOUL_SHOWN_AT:   # below that it looks like any water
        parts.append("water: murky, smells bad")
    w = waste_at(state, x, y)
    if w["fresh"] + w["rotted"] >= 0.5:
        parts.append(f"waste: {w['fresh']:g} fresh, {w['rotted']:g} rotted")
    return f"{tn}" + (f" ({', '.join(parts)})" if parts else "")


def render_known_map(state, faction_id):
    """ASCII map of what this group has seen. Own settlements 'H', others 'S',
    own people away from settlements 'p', strangers seen this season '*'."""
    f = state["factions"][faction_id]
    explored = set(map(tuple, f["explored"]))
    marks = {}
    for s in state["settlements"].values():
        if tuple(s["xy"]) in explored:
            marks[tuple(s["xy"])] = "H" if s["faction"] == faction_id else "S"
    for p in state["people"].values():
        if p["alive"] and p["faction"] == faction_id and tuple(p["xy"]) not in marks:
            marks[tuple(p["xy"])] = "p"
    for xy in f.get("strangers_seen", []):
        if tuple(xy) not in marks:
            marks[tuple(xy)] = "*"
    header = "    " + "".join(str(x // 10) if x >= 10 else " " for x in range(C.MAP_W))
    header2 = "    " + "".join(str(x % 10) for x in range(C.MAP_W))
    lines = [header, header2]
    for y in range(C.MAP_H):
        row = []
        for x in range(C.MAP_W):
            if (x, y) in marks:
                row.append(marks[(x, y)])
            elif (x, y) in explored:
                row.append(TERRAIN[terrain_at(state, x, y)]["char"])
            else:
                row.append("?")
        lines.append(f"{y:>3} " + "".join(row))
    return "\n".join(lines)


MAP_LEGEND = (". open grassland   F forest   h hills   ~ river   m marsh   L lake (impassable)\n"
              "^ mountains (impassable)   w sea (impassable)   ? not yet seen\n"
              "H your settlement   S someone else's settlement   p your people   * others seen")
