"""Herds: grazing, browsing, feeding, wandering, predators, breeding and taming. Pure mechanics, no LLM calls.

A settlement's animals of each kind fall into up to three flocks each season:
  herded  - as many as the people who tended them (and their dogs) can handle: taken out up to HERDED_RANGE tiles
            to graze and drink, kept out of fields, rarely lost, guarded against predators;
  penned  - the rest, as far as the pens hold them: shut in, grazing only the home tile, fed from the stores;
  roaming - the rest: they wander as their kind does, into fields, and stray and are taken more often.
Agents are told only that animals need food and water, as people do.
"""
import re

from . import config as C
from . import world

_WORDS = [(k, re.compile(r"\b(" + "|".join(map(re.escape, d["words"])) + r")", re.I))
          for k, d in C.ANIMAL_KINDS.items()]
_WORDS.sort(key=lambda kw: 0 if kw[0] == "fowl" else 1)   # "wildfowl" before anything else
_FOWL_EXTRA = re.compile(r"fowl", re.I)


def kind_of(species):
    name = str(species or "")
    if _FOWL_EXTRA.search(name):
        return "fowl"
    for k, rx in _WORDS:
        if rx.search(name):
            return k
    return "sheep"


def kind(species):
    return C.ANIMAL_KINDS[kind_of(species)]


def wildness(holder, sp):
    return (holder.get("wild") or {}).get(sp, 0.0)


def add_animals(holder, herd_key, sp, n, wild):
    """Add n animals of a kind with the given wildness to a herd (settlement 'herds' or person 'animals'),
    keeping the herd's mean wildness."""
    if n <= 0:
        return
    herd = holder.setdefault(herd_key, {})
    w = holder.setdefault("wild", {})
    old = herd.get(sp, 0)
    w[sp] = round((old * w.get(sp, 0.0) + n * wild) / (old + n), 3)
    herd[sp] = old + n


def remove_animals(holder, herd_key, sp, n):
    herd = holder.get(herd_key) or {}
    herd[sp] = max(0, herd.get(sp, 0) - n)
    if not herd[sp]:
        herd.pop(sp, None)
        (holder.get("wild") or {}).pop(sp, None)


def pack_load(animals):
    return sum(n * (kind(sp)["pack"]) for sp, n in (animals or {}).items())


def feed_of(animals):
    return sum(n * kind(sp)["feed"] for sp, n in (animals or {}).items())


def _within(state, xy, r):
    x0, y0 = xy
    return [(x, y) for y in range(y0 - r, y0 + r + 1) for x in range(x0 - r, x0 + r + 1)
            if 0 <= x < C.MAP_W and 0 <= y < C.MAP_H and world.passable(state, x, y)]


def _game_missing(state, xy):
    tn = world.terrain_at(state, *xy)
    cap = world.TERRAIN[tn].get("game", 0)
    r = state["map"]["res"][xy[1]][xy[0]]
    return 0.0 if cap <= 0 else max(0.0, 1 - r.get("game", 0) / cap)


def predator_pressure(state, xy):
    """Predators on a tile, made hungrier where their prey has been hunted out."""
    r = state["map"]["res"][xy[1]][xy[0]]
    return r.get("predators", 0) * (1 + C.PREDATOR_HUNGER * _game_missing(state, xy))


def _avail_grass(state, xy, season):
    cap = world.TERRAIN[world.terrain_at(state, *xy)].get("grass", 0)
    g = state["map"]["res"][xy[1]][xy[0]].get("grass", 0)
    a = max(0.0, g - C.GRASS_RESIDUAL * cap)
    if season == "winter":
        a *= C.WINTER_REACH[state["weather"]["quality"]]
    return a


def _graze(state, flocks, season):
    """Share the grass on each tile among the flocks that reach it. Each flock seeks the grass that suits it,
    in proportion to how much there is. Returns nothing; fills each flock's 'fed' and 'ate_at'."""
    avail = {}
    want = {}
    for f in flocks:
        k = f["k"]
        if not k["grazes"] or f["need"] <= 1e-9:
            continue
        ws = {}
        for xy in f["tiles"]:
            if xy not in avail:
                avail[xy] = _avail_grass(state, xy, season)
            suit = k["suits"].get(world.terrain_at(state, *xy), 0.3)
            if avail[xy] > 0 and suit > 0:
                ws[xy] = (avail[xy] * suit, suit)
        denom = sum(w * suit for w, suit in ws.values())
        if denom <= 0:
            continue
        scale = (f["need"] - f["fed"]) / denom
        want[id(f)] = {xy: min(avail[xy], scale * w) for xy, (w, _) in ws.items()}
    total = {}
    for d in want.values():
        for xy, g in d.items():
            total[xy] = total.get(xy, 0) + g
    for f in flocks:
        d = want.get(id(f))
        if not d:
            continue
        for xy, g in d.items():
            take = g * min(1.0, avail[xy] / total[xy]) if total[xy] > 0 else 0
            if take <= 0:
                continue
            r = state["map"]["res"][xy[1]][xy[0]]
            r["grass"] = round(max(0.0, r["grass"] - take), 3)
            suit = f["k"]["suits"].get(world.terrain_at(state, *xy), 0.3)
            f["fed"] += take * suit
            f["ate_at"][xy] = f["ate_at"].get(xy, 0) + take
            f["suit_fed"] += take * suit * suit


def _browse(state, f):
    """Eat people's wild food where they range: wasteful for grazers, natural for browsers and pigs."""
    k = f["k"]
    if not k["grazes"]:
        return
    cost = C.HERD_STORE_FOOD * (1 + C.BROWSE_WASTE * (1 - k["browse"]))   # wild food lost per unit of feed
    tiles = [xy for xy in f["tiles"] if state["map"]["res"][xy[1]][xy[0]].get("food", 0) > 0]
    room = {xy: state["map"]["res"][xy[1]][xy[0]]["food"] * C.BROWSE_MAX for xy in tiles}
    have = sum(room.values())
    short = f["need"] - f["fed"]
    if have <= 0 or short <= 1e-9:
        return
    eat = min(have, short * cost)
    for xy in tiles:
        take = eat * room[xy] / have
        r = state["map"]["res"][xy[1]][xy[0]]
        r["food"] = round(max(0.0, r["food"] - take), 3)
        f["ate_at"][xy] = f["ate_at"].get(xy, 0) + take
        suit = k["suits"].get(world.terrain_at(state, *xy), 0.5)
        f["suit_fed"] += take / cost * max(suit, k["browse"])
    f["fed"] += eat / cost


def _from_stores(s, f, used):
    """Cut grass from the stores, then food."""
    short = f["need"] - f["fed"]
    if short <= 1e-9:
        return
    if f["k"]["grazes"]:
        hay = min(short, s["stores"].get("grass", 0))
        if hay > 0:
            s["stores"]["grass"] = round(s["stores"]["grass"] - hay, 2)
            f["fed"] += hay
            short -= hay
            used["grass"] = used.get("grass", 0) + hay
    if short > 1e-9:
        food = min(short * C.HERD_STORE_FOOD, s["stores"].get("food", 0))
        if food > 0:
            s["stores"]["food"] = round(s["stores"]["food"] - food, 2)
            f["fed"] += food / C.HERD_STORE_FOOD
            used["food"] = used.get("food", 0) + food


def _eat_waste(state, s, f):
    """Pigs root through the waste at home."""
    short = f["need"] - f["fed"]
    if not f["k"].get("eats_waste") or short <= 1e-9:
        return
    w = world.waste_at(state, *s["xy"])
    got = min(short, w["fresh"] * 0.3)
    if got > 0:
        w["fresh"] = round(w["fresh"] - got / 0.3, 2)
        state["waste"][world.key(s["xy"])] = w
        f["fed"] += got


def _int(x, rng):
    """A whole number of animals from an expected number."""
    return int(x) + (1 if rng.random() < x - int(x) else 0)


def settlement_herds(state, t, s, season, rng):
    herds = s.setdefault("herds", {})
    for sp in [sp for sp, n in herds.items() if n <= 0]:
        remove_animals(s, "herds", sp, herds.get(sp, 0))
    if not herds:
        return
    name = s.get("name") or s["id"]
    home = tuple(s["xy"])
    fields = {tuple(f["xy"]) for f in state.get("fields", {}).values()}

    # who looks after them, and where they sleep
    dogs = sum(n for sp, n in herds.items() if kind_of(sp) == "dogs")
    herders = t.tended.get(s["id"], 0)
    dogs_out = min(dogs, herders * C.DOGS_PER_HERDER)
    care = herders * C.HERD_PER_TENDER + dogs_out * C.DOG_HERDING
    handling = sum(n * kind(sp)["units"] * (1 + C.WILD_HANDLING * wildness(s, sp)) for sp, n in herds.items())
    herded = min(1.0, care / handling) if handling else 1.0
    pens = sum(1 for b in state["structures"].values()
               if b["kind"] == "pen" and b["standing"] and b["settlement"] == s["id"])
    units = sum(n * kind(sp)["units"] for sp, n in herds.items())
    housed = min(1.0, pens * C.HERD_PER_PEN / units) if units else 1.0
    dog_guard = C.DOG_GUARD ** (dogs_out / herders) if herders else 1.0
    strain = min(1.0, handling / care) if care else 1.0   # how much of the herders' capacity is in use

    flocks = []
    for sp, n in herds.items():
        k = kind(sp)
        if not k["grazes"]:
            flocks.append({"sp": sp, "k": k, "group": "kept", "n": n, "tiles": []})
            continue
        shares = {"herded": herded, "penned": (1 - herded) * housed, "roaming": (1 - herded) * (1 - housed)}
        for g, sh in shares.items():
            if n * sh < 1e-6:
                continue
            if g == "herded":
                tiles = [xy for xy in _within(state, home, C.HERDED_RANGE) if xy not in fields or xy == home]
            elif g == "penned":
                tiles = [home]
            else:
                tiles = _within(state, home, k["roam"])
            flocks.append({"sp": sp, "k": k, "group": g, "n": n * sh, "tiles": tiles})
    for f in flocks:
        f.update(need=f["n"] * f["k"]["feed"], fed=0.0, ate_at={}, suit_fed=0.0)

    # feeding: browsers browse first, grazers graze first; then the stores
    for f in flocks:
        if f["k"]["browse"] >= 0.8:
            _browse(state, f)
    _graze(state, flocks, season)
    for f in flocks:
        if f["k"]["browse"] < 0.8:
            _browse(state, f)
        _eat_waste(state, s, f)
    used = {}
    for f in sorted(flocks, key=lambda f: {"penned": 0, "kept": 1, "herded": 2, "roaming": 3}[f["group"]]):
        _from_stores(s, f, used)

    # water: where they graze or by home; else from the stores
    home_water = bool(world.sources_near(state, home))
    for f in flocks:
        reach = {home} | set(f["ate_at"]) | (set(f["tiles"]) if f["group"] != "penned" else set())
        f["dry"] = 0.0
        if home_water or any(world.sources_near(state, xy) for xy in reach):
            continue
        need = f["n"] * C.HERD_WATER * f["k"]["feed"]
        drink = min(need, s["stores"].get("water", 0))
        s["stores"]["water"] = round(s["stores"].get("water", 0) - drink, 2)
        f["dry"] = (need - drink) / need if need else 0.0
    dry_home = not home_water and s["stores"].get("water", 0) < 0.5

    # crops: roaming animals get into the fields they reach
    if season != "winter":
        hit = {}
        for f in flocks:
            if f["group"] != "roaming":
                continue
            reach = [xy for xy in f["tiles"] if xy in fields]
            for xy in reach:
                hit[xy] = hit.get(xy, 0) + f["n"] * f["k"]["units"] / len(reach)
        for xy, u in hit.items():
            fl = state["fields"].get(world.key(xy))
            lost = min(0.6, C.CROP_DAMAGE * u)
            if not fl or lost < 0.01:
                continue
            fl["work"] = {fid: round(v * (1 - lost), 2) for fid, v in fl["work"].items()}
            for fid in fl["work"]:
                t.tell(fid, f"Animals got into the field at {list(xy)} and ate part of the crop.")
            t.log(f"crop eaten at {list(xy)} by {s['id']}'s animals: {round(lost * 100)}%")

    # dung: on the pasture they graze, and at home where they are kept
    for f in flocks:
        amt = C.WASTE_ANIMAL * f["k"]["feed"] * f["n"]
        at_home = {"herded": 0.5, "penned": 1.0, "kept": 1.0, "roaming": 0.0}[f["group"]]
        eaten = sum(f["ate_at"].values())
        if not eaten:
            at_home = 1.0
        world.add_waste(state, *home, fresh=amt * at_home)
        for xy, v in f["ate_at"].items():
            world.add_waste(state, *xy, fresh=amt * (1 - at_home) * v / eaten)

    # per kind: hunger, thirst, predators, straying, cold, sickness, breeding, taming
    quality = state["weather"]["quality"]
    for sp in list(herds):
        k = kind(sp)
        fs = [f for f in flocks if f["sp"] == sp]
        n = herds[sp]
        w = wildness(s, sp)
        need = sum(f["need"] for f in fs)
        short = max(0.0, need - sum(f["fed"] for f in fs)) / need if need else 0.0
        notes, dead = [], {}

        starve = sum(f["n"] * (max(0.0, 1 - f["fed"] / f["need"]) * C.HERD_STARVE if f["need"] else 0) for f in fs)
        thirst = sum(f["n"] * f["dry"] for f in fs)
        dead["hunger"] = min(n, _int(starve + thirst, rng))

        taken = 0.0
        for f in fs:
            eaten = sum(f["ate_at"].values())
            f["places"] = {xy: v / eaten for xy, v in f["ate_at"].items()} if eaten else {home: 1.0}
            f["press"] = sum(sh * predator_pressure(state, xy) for xy, sh in f["places"].items())
            if f["group"] == "kept":
                continue
            guard = C.PREDATOR_GUARD[f["group"]] * (dog_guard if f["group"] == "herded" else 1.0)
            share = C.PREDATOR_KILL * f["press"] * guard * (C.PREDATOR_WINTER if season == "winter" else 1.0)
            if kind_of(sp) == "fowl":
                share += C.FOWL_PREDATION * (0.2 if f["group"] == "penned" else 1.0)
            taken += f["n"] * min(0.8, share)
        dead["predators"] = min(n - dead["hunger"], _int(taken, rng))

        # straying: each group loses whole animals; a flock that goes off goes together
        strayed = 0
        wild_mult = 1 + C.WILD_STRAY * w
        for f in fs:
            if f["group"] == "herded":
                # herders bring most strays back, but fewer when they have too many to watch, in cover,
                # when the animals are hungry or thirsty, and when predators scatter them
                cover = sum(sh * C.HERD_COVER.get(world.terrain_at(state, *xy), 1.0) for xy, sh in f["places"].items())
                rate = (k["stray"] * C.HERDED_STRAY_SHARE * wild_mult * (C.HERDER_STRAIN_MIN + strain)
                        * cover * (1 + C.HUNGRY_STRAY * short) * (1 + C.HUNGRY_STRAY * f["dry"])
                        * (1 + C.PREDATOR_SCATTER * f["press"]))
                chunk = C.HERDED_FLOCK_LOSS
            elif f["group"] == "penned":
                rate, chunk = k["escape"] * wild_mult, None
            elif f["group"] == "roaming":
                rate = (k["stray"] * wild_mult * (1 + C.HUNGRY_STRAY * short)
                        * (C.DRY_HOME_STRAY if dry_home else 1.0))
                chunk = C.ROAMING_FLOCK_LOSS
            elif short > 0.3:   # hungry dogs leave to fend for themselves
                rate, chunk = k["stray"] * 10 * short, None
            else:
                continue
            rate = min(0.9, rate)
            if k["flock"] and chunk:
                lost = _int(f["n"] * rng.uniform(*chunk), rng) if rng.random() < rate else 0
            else:
                lost = _int(f["n"] * rate, rng)
            strayed += lost
        left = n - dead["hunger"] - dead["predators"]
        strayed = min(left, strayed)

        cold = 0
        if season == "winter":
            out = (left - strayed) * (1 - housed)
            cold = min(left - strayed, _int(out * min(0.9, C.HERD_WINTER_LOSS[quality] * k["cold"]), rng))

        sick = 0
        tended_share = herded if herders else 0.0
        eaten_suit = sum(f["suit_fed"] for f in fs)
        fed_total = sum(f["fed"] for f in fs)
        suit = eaten_suit / fed_total if fed_total > 0 else 1.0
        chance = (C.HERD_SICK_CHANCE * (1 + (C.HERD_UNTENDED_SICK - 1) * (1 - tended_share))
                  * (1 + 1.5 * max(0.0, 1 - suit)) * (1 + short))
        remain = left - strayed - cold
        if remain > 0 and rng.random() < chance:
            sick = min(remain, max(1, int(round(remain * rng.uniform(*C.HERD_SICK_LOSS)))))

        n_after = remain - sick
        born = 0
        if season in ("spring", "summer") and n_after >= 2 and short <= C.HERD_THIN:
            roam_sh = sum(f["n"] for f in fs if f["group"] == "roaming") / n if n else 0
            rate = k["breed"] * max(0.0, 1 - C.WILD_BREED * w) * (1 - roam_sh * (1 - C.ROAM_BREED))
            born = _int(n_after * rate, rng)

        # taming: the young born in captivity are tamer, and handling tames the rest a little
        if n_after + born > 0:
            w_new = (n_after * w + born * w * k["tame"]) / (n_after + born)
            w_new *= 1 - C.TAME_HANDLING * (1 - k["tame"]) / 0.4 * herded * (1 if herders else 0)
            s.setdefault("wild", {})[sp] = round(w_new, 3)

        # strays go feral, joining the wild animals near where they wandered
        if strayed:
            near = _within(state, home, max(1, k["roam"]) + 1)
            near = [xy for xy in near if world.TERRAIN[world.terrain_at(state, *xy)].get("game", 0) > 0] or near
            xy = rng.choice(near)
            r = state["map"]["res"][xy[1]][xy[0]]
            cap = world.TERRAIN[world.terrain_at(state, *xy)].get("game", 0)
            r["game"] = round(min(max(cap, r.get("game", 0)), r.get("game", 0) + strayed * min(1.0, k["feed"])), 2)

        herds[sp] = n_after + born
        if dead["hunger"]:
            notes.append(f"{dead['hunger']} died for want of food or water")
        if dead["predators"]:
            notes.append(f"{dead['predators']} {'was' if dead['predators'] == 1 else 'were'} killed by wild beasts")
        if strayed:
            notes.append(f"{strayed} strayed and {'was' if strayed == 1 else 'were'} lost")
        if cold:
            notes.append(f"{cold} died in the winter cold")
        if sick:
            notes.append(f"sickness went through them and {sick} died")
        if born:
            notes.append(f"{born} young {'was' if born == 1 else 'were'} born")
        if notes:
            t.tell(s["faction"], f"At {name}, the {sp}: " + "; ".join(notes) + f" (now {herds[sp]}).")
        elif short > C.HERD_THIN:
            t.tell(s["faction"], f"At {name}, the {sp} grew thin.")
        for cause, v in (("hunger", dead["hunger"]), ("predators", dead["predators"]), ("strayed", strayed),
                         ("cold", cold), ("sickness", sick), ("born", born)):
            if v:
                t.log(f"herd {cause} at {s['id']}: {v} {sp}")
        if not herds[sp]:
            remove_animals(s, "herds", sp, 0)
    if used:
        t.tell(s["faction"], f"At {name}, the animals ate "
               + " and ".join(f"{round(v, 1)} {'cut grass' if k == 'grass' else k}" for k, v in used.items())
               + " from the stores.")


def led_animals(state, t, p, drank_from_source, season):
    """Animals people lead graze and browse around where they stop, then eat what is carried, and drink
    where their people drink or from what is carried."""
    for sp, n in list((p.get("animals") or {}).items()):
        k = kind(sp)
        f = {"sp": sp, "k": k, "group": "herded", "n": n, "need": n * k["feed"], "fed": 0.0, "ate_at": {},
             "suit_fed": 0.0, "tiles": _within(state, tuple(p["xy"]), 1) or [tuple(p["xy"])]}
        if k["browse"] >= 0.8:
            _browse(state, f)
        _graze(state, [f], season)
        _browse(state, f)
        short = f["need"] - f["fed"]
        for item, per in (("grass", 1.0), ("food", C.HERD_STORE_FOOD)):
            if short <= 1e-9 or (item == "grass" and not k["grazes"]):
                continue
            got = min(short * per, p["inv"].get(item, 0))
            p["inv"][item] = round(p["inv"].get(item, 0) - got, 2)
            short -= got / per
        dry = 0.0
        if not drank_from_source:
            need = n * C.HERD_WATER * k["feed"]
            sip = min(need, p["inv"].get("water", 0))
            p["inv"]["water"] = round(p["inv"].get("water", 0) - sip, 2)
            dry = (need - sip) / need if need else 0.0
        hungry = max(0.0, short) / f["need"] if f["need"] else 0.0
        lost = min(n, _int(n * (hungry * C.HERD_STARVE + dry), t.rng))
        if lost:
            remove_animals(p, "animals", sp, lost)
            t.tell(p["faction"], f"{lost} of the {sp} {p.get('name') or p['id']} was leading died for want of "
                                 f"{'water' if dry > 0.01 else 'food'}.")
            t.log(f"herd hunger (led) by {p['id']}: {lost} {sp}")


def predators_and_people(state, t, rng, hurt, label, season):
    """Predators attack people now and then: most often someone alone, a child, in forest or hills, in
    winter, and where people have hunted out the game."""
    by_tile = {}
    for p in state["people"].values():
        if p["alive"]:
            by_tile.setdefault(tuple(p["xy"]), []).append(p)
    towns = {tuple(s["xy"]) for s in state["settlements"].values() if not s.get("abandoned")}
    for xy, ps in by_tile.items():
        press = predator_pressure(state, xy)
        if press <= 0:
            continue
        for p in ps:
            if p["age"] < C.NURSING_AGE:   # babies are carried; what happens to the mother happens to them
                continue
            risk = C.PREDATOR_PERSON * press
            risk *= C.PREDATOR_ALONE if len([q for q in ps if q["age"] >= C.NURSING_AGE]) == 1 else 1.0
            risk *= C.PREDATOR_IN_SETTLEMENT if xy in towns else 1.0
            risk *= C.PREDATOR_CHILD if p["age"] < 10 * C.YEAR else 1.0
            risk *= C.PREDATOR_WINTER if season == "winter" else 1.0
            if rng.random() >= risk:
                continue
            beast = rng.choice(C.PREDATOR_NAMES.get(world.terrain_at(state, *xy), ("wolves",)))
            dmg = rng.randint(*C.PREDATOR_DAMAGE)
            if p["inv"].get("edge", 0) > 0:
                dmg = int(dmg * 2 / 3)
            hurt(p, dmg, f"attacked by {beast}")
            t.log(f"PREDATOR attack on {p['id']} at {list(xy)} by {beast}: {dmg} damage")
            if p["alive"]:
                t.tell(p["faction"], f"{label(p)} was attacked by {beast} at {list(xy)} and hurt (health {p['health']}).")
