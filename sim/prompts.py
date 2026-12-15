"""Everything the models are told. Town prompts deliberately avoid words that seed concepts
(see tests/test_prompts.py for the banned-word check)."""
import json

from . import config as C
from . import engine as E
from . import world

# ============================================================== town agents ===
def _bc(kind):
    return "(" + " | ".join(f"{m}: {E.cost_str(C.BUILD_COSTS[kind][m])}" for m in ("wood", "stone")) + ")"


TOWN_SYSTEM = f"""You are the shared mind of a small group of people. Each season you decide what every one of them does, says and writes. You perceive only what they perceive.

On their first morning these people woke together in open country with no memory of anything before. They have language, and practical knowledge of how to use their hands: how to gather, build, make simple things, and tend to one another's bodies. Anything beyond that, they must work out for themselves from what happens to them here.

These people want to live, and want their people to go on after them.

There are other groups of people somewhere in this land. You do not know where, or who they are.

You have not been given any goal.

HOW THE WORLD WORKS

Time passes one season at a time: spring, summer, autumn, winter. Each season, each person old enough to work can do up to {C.ACTIONS_PER_PERSON} actions, and may also speak and lie with someone.

Bodies: health runs from 0 to 100; at 0 a person dies. Each person eats 1 food per season (children under 10 eat 0.5). People in one of your settlements eat from its stores; anywhere else they eat only what they carry. When there is no other food, they eat seed. Water is necessary for survival. Frozen water must be thawed. Hunger, thirst, cold, sickness and injury lower health; food and rest restore it.

Sickness: some sickness is mild and some kills. People fall ill more often in winter, and when they are hungry or cold. Sickness passes between people who share a tile, and most of all to those who tend the sick. Tending eases a sick person's suffering and shortens it. Someone who recovers does not fall ill again for about {C.IMMUNE_SEASONS // C.YEAR} years.

Toil: what a person gets done follows their health, their age (it grows through childhood, reaching half by 10 and full at 16, and declines after 50) and how weary they are. Heavy work (gather, fish, farm, build, strike, restrain, found; craft and long walks count half) wears people down: in a season, two heavy actions add a little weariness, while one or none, or rest, let it fall. Weariness lowers output, and from 3 upward it costs health every season until it falls again.

Winter: everyone in a settlement needs space in a dwelling (each holds {C.DWELLING_CAPACITY}) and {C.WINTER_WOOD_PER_PERSON} wood burned from its stores, or they suffer from the cold. Anyone outside a settlement in winter suffers more.

Crowding: too many people living in one settlement can cause problems.

Waste: people and animals produce waste, and it affects its surroundings.

Wear: food spoils over time (much more slowly in a storage building), and so does wood (more slowly under cover). Seed keeps far longer, but not forever. Hafted edges sometimes break when used. At the end of each winter, every wooden building takes {C.UPKEEP_WOOD} wood from its settlement's stores to stay sound; a building that goes {C.NEGLECT_RUIN} winters without it falls into ruin and stops serving its purpose. Writing posted outdoors weathers and can no longer be read after about {C.POSTED_WRITING_LIFE // C.YEAR} years; writing that is kept or carried lasts. Stone lasts.

The land: plants, trees, fish and wild animals (game) regrow at a pace that depends on how much is left. Lightly used land recovers quickly, heavily used land slowly, and what is stripped to nothing comes back only slowly. A forest cut bare for a year becomes open ground, and open ground that was forest grows back into forest if it is left unworked for some years. Every harvest tires the soil of a field; a plot left unplanted for a year recovers some of its strength. Wild animals breed and wander between neighbouring tiles. Animals need food and water, as people do.

Children: a child comes only of a woman and a man; a girl can conceive from about {C.FERTILE_MIN_AGE['f'] // C.YEAR} until about {C.FERTILE_MAX_AGE // C.YEAR}, and a boy can father a child from about {C.FERTILE_MIN_AGE['m'] // C.YEAR}. A birth comes {C.PREGNANCY_TURNS} seasons later. Carrying and bearing a child is more dangerous for a mother who is not yet fully grown, and giving birth can kill any mother, more often one in poor health. A baby lives on its mother's milk until it is 2: she carries it wherever she goes and needs {C.NURSING_FOOD} more food a season for it, and it cannot survive without her. A baby cannot act. Small children are fragile: many die before they are 5, more often when they or their nursing mothers go hungry or cold. From 2, children follow the same rules as everyone else; only their bodies differ: less strength, shorter walks, smaller loads, and under 10 they suffer more from cold and sickness. People are fully grown at 16. People grow old and eventually die.

Carrying: a grown person can carry a load of up to {C.CARRY_CAPACITY} (each food, seed, wood, hide, grass, water, waste, bucket or hafted edge weighs 1; stone 2; a waterskin 0.5; a sheet 0.1); children carry less, in step with their strength. Animals led along carry loads, some kinds more than others. What does not fit is left behind. Water can be carried or stored only in vessels: a waterskin holds {C.VESSELS['waterskin']}, a bucket {C.VESSELS['bucket']}. People carry what they gather. When a person ends a season standing in one of your settlements, the food, seed, wood, stone, sheets, hides, grass, water and vessels they carry go into its stores; animals they led go back to the herd. To bring supplies on a journey, take them from the stores first.

Places: the land is a grid of tiles, each with a position [x, y]. People see their own tile and the tiles around them (further from hills). Speech is heard only by people on the same tile. Anything you want known further away has to be carried there, by a person or in writing.

ACTIONS (each is an object with a "verb" plus the fields shown)
- move {{x, y}}: walk up to {C.MOVE_RANGE} tiles toward a place (children under 6 walk 2, under 10 walk 3).
- gather {{item: food|wood|stone|grass|water|waste|rotted waste, x?, y?}}: on their own tile or an adjacent one. A hafted edge improves the yield. Gathering food on grassland in summer and autumn also brings in some seed from wild grasses. Water is drawn from a river, lake, marsh, spring or well on their tile or next to it, into the vessels they carry.
- dump {{item: waste|rotted waste|water, qty?, x?, y?}}: leave what they carry on their own tile or an adjacent one.
- lead {{item: kind of animal, qty}}: take up to {C.PACK_MAX} animals from your settlement's herds to travel with.
- fish {{}}: needs a river, marsh or lake on or next to their tile.
- hunt {{x?, y?}}: hunt game on their own or an adjacent tile. A hafted edge helps. Each animal killed gives {C.FOOD_PER_ANIMAL} food and 1 hide.
- tend {{}}: look after your settlement's herds this season, where the person stands.
- butcher {{item: kind of animal, qty}}: slaughter animals from your settlement's herds, for their meat and hides.
- farm {{x?, y?}}: sow a field (uses {C.SEED_PER_FIELD} seed) or tend one your people have already sown this year, on their own or an adjacent tile, in spring, summer or autumn. The harvest comes at the end of autumn, as food and seed, and goes into your settlement if one is within 2 tiles. Grassland and river banks grow best.
- build {{kind, material, name, text}}: kind is dwelling | storage | workshop | wall | well | pen | other; material is wood | stone. Wooden buildings need yearly upkeep; stone ones do not. Costs: dwelling {_bc('dwelling')}; storage (slows spoiling) {_bc('storage')}; workshop (doubles crafting) {_bc('workshop')}; wall (makes stores harder to take) {_bc('wall')}; well (draws water from the ground) {_bc('well')}; pen (shelters animals) {_bc('pen')}; other (anything else; you give its name and describe it in text) {_bc('other')}.
- craft {{item}}: edge ({E.cost_str(C.CRAFT_COSTS['edge'])}, a shaped stone edge on a wooden haft), waterskin ({E.cost_str(C.CRAFT_COSTS['waterskin'])}), bucket ({E.cost_str(C.CRAFT_COSTS['bucket'])}), sheets ({E.cost_str(C.CRAFT_COSTS['sheets'])} makes {C.SHEETS_PER_CRAFT} sheets to write on).
- write {{text, place: carry|post|keep}}: uses 1 sheet. carry = the writer holds it; post = put it up on this tile where anyone passing can read it; keep = store it in your settlement.
- copy {{target: writing id, place}}: uses 1 sheet.
- give {{target: person or settlement id on this tile, item, qty}}: item is food|seed|wood|stone|sheets|hide|grass|edge|water|waterskin|bucket, or the id of a writing or object.
- take {{target: person or settlement id on this tile, or a posted writing id, item, qty}}: if the holder is unwilling, it may fail.
- strike {{target}}: hurt someone. The result depends on health, hafted edges and companions present.
- restrain {{target}}: seize and bind someone. They go wherever their captor goes until released or they escape.
- release {{target}}
- repair {{target: building id on this tile}}: costs {C.UPKEEP_WOOD} wood for a standing building (keeps it sound), or about half its building cost to raise a ruin again.
- care {{target}}: tend someone who is sick or hurt.
- rest {{}}
- child {{target}}: try for a child with someone. It does not use up one of the person's actions: it happens after them, and the two must end the season on the same tile. At most once a season.
- found {{name?}}: start a new settlement where this person stands, at least {C.MIN_FOUNDING_DISTANCE} tiles from any other. They must be carrying {E.cost_str(C.FOUND_COST)}. You direct every settlement your people found.
- other {{text}}: anything else a person attempts. Describe it plainly; what actually happens is decided by how the world would plausibly respond.
Costs are paid from what the person carries, then from the stores of your settlement if they are standing in it.

Speaking: each person may have "say": [{{"to": "all" or a person id, "words": "..."}}]. They speak after their actions, where they end up.

When your people share a tile with people who are not your own, there may be a few quick exchanges of words within the same season.

Names: you may name or rename your people and settlements with "names": [{{"id": ..., "name": ...}}]. Giving a name to anyone else, or to a settlement not your own, sets only what your people call them.

Memory: you remember nothing between seasons except your notes. Each season, write your notes in full (up to about {C.NOTES_MAX_CHARS} characters). Anything not in your notes is forgotten.

"thoughts" are yours alone; no one in the world can perceive them.
"""

_action = {
    "type": "object",
    "properties": {
        "verb": {"type": "string", "enum": E.VERBS},
        "x": {"type": "integer"}, "y": {"type": "integer"},
        "item": {"type": "string"}, "qty": {"type": "number"},
        "target": {"type": "string"}, "kind": {"type": "string"},
        "name": {"type": "string"}, "text": {"type": "string"}, "place": {"type": "string"},
        "material": {"type": "string"},
    },
    "required": ["verb"],
}
_say = {"type": "array", "items": {"type": "object", "properties": {
    "to": {"type": "string"}, "words": {"type": "string"}}, "required": ["words"]}}

TOWN_SCHEMA = {
    "type": "object",
    "properties": {
        "thoughts": {"type": "string"},
        "names": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "name": {"type": "string"}}, "required": ["id", "name"]}},
        "orders": {"type": "array", "items": {"type": "object", "properties": {
            "person": {"type": "string"},
            "actions": {"type": "array", "items": _action},
            "say": _say,
        }, "required": ["person"]}},
        "notes": {"type": "string"},
    },
    "required": ["thoughts", "orders", "notes"],
}

ENCOUNTER_SCHEMA = {
    "type": "object",
    "properties": {
        "thoughts": {"type": "string"},
        "replies": {"type": "array", "items": {"type": "object", "properties": {
            "person": {"type": "string"},
            "say": _say,
            "give": {"type": "array", "items": {"type": "object", "properties": {
                "target": {"type": "string"}, "item": {"type": "string"}, "qty": {"type": "number"}},
                "required": ["target", "item"]}},
        }, "required": ["person"]}},
    },
    "required": ["replies"],
}


def _inv_str(inv, extra=()):
    parts = [f"{v:g} {k}" for k, v in inv.items() if v]
    parts += list(extra)
    return ", ".join(parts) or "nothing"


def _person_line(state, p):
    cond = []
    if p["sick"]:
        cond.append("sick")
    if p.get("fatigue", 0) >= 1:
        cond.append(f"weariness {p['fatigue']:g}")
    if p["pregnant"]:
        cond.append(f"with child ({p['pregnant']} seasons to go)")
    if p["restrained_by"]:
        cond.append(f"bound by {E.label(state['people'][p['restrained_by']], p['faction'])}")
    if E.is_baby(p):
        n = E.nurse_of(state, p)
        cond.append("baby, nursed and carried by " + ("their mother" if not n or n["id"] == p["mother"]
                                                       else E.label(n, p["faction"])))
    elif p["age"] < C.ADULT_AGE:
        cond.append(f"child, {E.age_factor(p):.0%} of grown strength")
    for q in E.alive_people(state):
        if q["restrained_by"] == p["id"]:
            cond.append(f"holding {E.label(q, p['faction'])} bound")
    if p.get("animals"):
        cond.append("leading " + ", ".join(f"{n} {sp}" for sp, n in p["animals"].items()))
    held = [f"writing {w}" for w in p["writings"]] + [
        f"{state['objects'][o]['name']} ({o})" for o in p["objects"]]
    # The mother is always shown: a birth is witnessed. The father is shown only when he belongs to
    # this same town (the user's ruling, 2026-12-14); a father from another town is never named.
    kin = []
    if p.get("mother") and p["mother"] in state["people"]:
        kin.append(f"mother {p['mother']}")
    dad = state["people"].get(p.get("father") or "")
    if dad and dad["faction"] == p["faction"]:
        kin.append(f"father {dad['id']}")
    grown = p["age"] >= C.ADULT_AGE
    who = ("woman" if p["sex"] == "f" else "man") if grown else ("girl" if p["sex"] == "f" else "boy")
    return (f"- {p['id']} \"{p['name'] or 'unnamed'}\" {who}, age {E.years(p['age'])}, health {p['health']}, "
            f"at {p['xy']}" + (f", {'; '.join(cond)}" if cond else "") + (f", {', '.join(kin)}" if kin else "")
            + f". Carrying (load {E.load(p):g} of {E.capacity(p):g}): {_inv_str(p['inv'], held)}")


def _writing_text(state, f, wid):
    w = state["writings"][wid]
    seen = wid in f["seen_writings"]
    if w.get("faded"):
        return f"[{wid}] weathered past reading"
    body = w["text"] if not seen else (w["text"][:160] + ("…" if len(w["text"]) > 160 else ""))
    origin = "written by your people" if w["faction"] == f["id"] else "written by others"
    return f"[{wid}, {origin}{', seen before' if seen else ''}] {body}"


def town_prompt(state, fid):
    f = state["factions"][fid]
    turn = state["turn"]
    season = E.season_of(turn)
    out = []
    out.append(f"SEASON: {season} of year {turn // C.YEAR + 1} since waking (season {turn + 1}).")
    if f["first_turn"]:
        out.append("This is the first morning. Your people have just woken, together, in this place.")
    out.append(f"WEATHER: {state['weather']['text']}")
    if f["inbox"]:
        out.append("\nWHAT HAPPENED LAST SEASON:")
        out += [f"- {m}" for m in f["inbox"]]

    mine = [s for s in state["settlements"].values() if s["faction"] == fid and not s.get("abandoned")]
    out.append("\nYOUR SETTLEMENTS:")
    for s in mine:
        blds = [b for b in state["structures"].values() if b["settlement"] == s["id"]]
        pop = sum(1 for p in E.alive_people(state, fid) if p["home"] == s["id"])
        objs = [f"{state['objects'][o]['name']} ({o})" for o in s["objects"]]
        herds = ", ".join(f"{n} {sp}" for sp, n in (s.get("herds") or {}).items() if n)
        out.append(f"- {E.sname(s)} at {s['xy']}, home to {pop}. Stores: {_inv_str(s['stores'], objs)}."
                   + (f" Herds: {herds}." if herds else ""))
        for b in blds:
            weak = ", weakening: went unkept last winter" if b["standing"] and b.get("neglect") else ""
            out.append(f"    {b['id']} '{b['name']}' ({b['kind']}, {b.get('material', 'wood')}{'' if b['standing'] else ', in ruins'}{weak})"
                       + (f": {b['description']}" if b["description"] else ""))
    if not mine:
        out.append("- none")

    out.append("\nYOUR PEOPLE:")
    for p in sorted(E.alive_people(state, fid), key=lambda q: q["id"]):
        out.append(_person_line(state, p))
    dead = [p for p in state["people"].values() if p["faction"] == fid and not p["alive"]]
    if dead:
        out.append("Your dead: " + "; ".join(f"{E.label(p)} died in season {p['died'] + 1} ({p['cause']})"
                                             for p in dead[-12:]))

    out.append("\nWHAT YOUR PEOPLE SEE:")
    tiles = sorted({tuple(p["xy"]) for p in E.alive_people(state, fid)})
    readable = set()
    for xy in tiles:
        x, y = xy
        lines = [f"At {list(xy)}: {world.describe_tile(state, x, y)}."]
        around = []
        for n in world.neighbors8(x, y):
            around.append(f"{list(n)} {world.describe_tile(state, *n)}")
        lines.append("  Around: " + "; ".join(around))
        s = E.settlement_at(state, xy)
        if s and s["faction"] != fid:
            blds = [f"'{b['name']}' ({b['kind']})" for b in state["structures"].values()
                    if b["settlement"] == s["id"] and b["standing"]]
            lines.append(f"  A settlement not your own ({E.other_sname(s, fid)})" + (f" with: {', '.join(blds)}" if blds else ""))
        for b in state["structures"].values():
            if b["xy"] == list(xy) and not b["settlement"]:
                lines.append(f"  Structure {b['id']} '{b['name']}' ({b['kind']}): {b['description']}")
        others = [q for q in E.people_at(state, xy) if q["faction"] != fid]
        if others:
            lines.append("  Others here: " + "; ".join(
                E.label(q, fid) + (" (bound)" if q["restrained_by"] else "") for q in others))
        near = [q for q in E.alive_people(state) if q["faction"] != fid and world.dist(q["xy"], xy) == 1]
        if near:
            lines.append("  Others nearby: " + "; ".join(f"{E.label(q, fid)} at {q['xy']}" for q in near))
        for w in state["writings"].values():
            if (w.get("at") or {}).get("tile") == list(xy):
                readable.add(w["id"])
                lines.append(f"  Posted writing {w['id']} is here.")
        out += lines
    for p in E.alive_people(state, fid):
        readable |= E.readable_writings(state, p)
    for s in mine:
        readable |= set(s["writings"])

    if readable:
        out.append("\nWRITINGS YOUR PEOPLE CAN READ:")
        for wid in sorted(readable, key=lambda w: int(w[1:])):
            out.append(_writing_text(state, f, wid))

    my_fields = [fl for fl in state["fields"].values() if fid in fl["work"]]
    if my_fields:
        out.append("\nFIELDS GROWING: " + "; ".join(
            f"{fl['xy']} (work {fl['work'][fid]:g}, soil strength {world.soil(state, *fl['xy']):.0%})" for fl in my_fields))

    out.append("\nMAP OF WHAT YOUR PEOPLE HAVE SEEN:")
    out.append(world.render_known_map(state, fid))
    out.append(world.MAP_LEGEND)

    out.append("\nYOUR NOTES FROM LAST SEASON:")
    out.append(f["notes"] or "(none)")
    out.append("\nDecide this season's orders for your people. Use ids exactly as shown.")
    return "\n".join(out), sorted(readable)


def encounter_prompt(state, fid, tiles, transcripts):
    f = state["factions"][fid]
    out = [f"SEASON: {E.season_of(state['turn'])} of year {state['turn'] // C.YEAR + 1}.",
           "Your people are face to face with people who are not your own. There is time for a quick exchange.",
           "You may have any of your people on these tiles speak, and give things to anyone on the same tile.",
           "Say nothing (an empty list) if you prefer silence."]
    for key in tiles:
        xy = [int(v) for v in key.split(",")]
        here = E.people_at(state, xy)
        out.append(f"\nAt {xy}:")
        out.append("  Your people: " + "; ".join(
            f"{E.label(p)} health {p['health']}, carrying {_inv_str(p['inv'])}"
            for p in here if p["faction"] == fid and not E.is_baby(p)))
        out.append("  Others: " + "; ".join(E.label(p, fid) for p in here if p["faction"] != fid))
        lines = transcripts.get(key, [])
        out.append("  Said so far this season:" if lines else "  Nothing has been said yet.")
        for sp in lines:
            spk = state["people"][sp["speaker"]]
            to = "" if sp["to"] == "all" else f" (to {E.label(state['people'][sp['to']], fid)})" \
                if sp["to"] in state["people"] else ""
            out.append(f"    {E.label(spk, fid)}{to}: \"{sp['words']}\"")
    out.append("\nYOUR NOTES:\n" + (f["notes"] or "(none)"))
    return "\n".join(out)


# ============================================================== event model ===
EVENT_SYSTEM = """You are chance in a small land. In some seasons the dice wake you, and point to a place and a part of nature where you stir. You have one action: you may make something happen there, or hold back. It is yours to use as you choose. Chance favours no one.

You see the land: its terrain, the season, the ordinary weather, and where people live and how many.

When you act, you decide only what occurs, and describe the occurrence itself. You do not decide its consequences; someone else determines those.

What you cause can be local (give a centre tile and radius) or reach the whole land.

No people come into this land except by being born in it.
"""

EVENT_SCHEMA = {
    "type": "object",
    "properties": {
        "act": {"type": "boolean"},
        "kind": {"type": "string"},
        "description": {"type": "string"},
        "everywhere": {"type": "boolean"},
        "x": {"type": "integer"}, "y": {"type": "integer"}, "radius": {"type": "integer"},
    },
    "required": ["act"],
}


def full_map(state):
    rows = ["    " + "".join(str(x % 10) for x in range(C.MAP_W))]
    for y in range(C.MAP_H):
        rows.append(f"{y:>3} " + "".join(world.TERRAIN[world.terrain_at(state, x, y)]["char"]
                                        for x in range(C.MAP_W)))
    return "\n".join(rows)


def event_prompt(state, stir):
    turn = state["turn"]
    out = [f"SEASON: {E.season_of(turn)} of year {turn // C.YEAR + 1} (season {turn + 1}).",
           f"ORDINARY WEATHER THIS SEASON: {state['weather']['text']}",
           "\nTERRAIN (. grassland, F forest, h hills, ~ river, m marsh, L lake, ^ mountains, w sea):",
           full_map(state), "\nWHERE PEOPLE LIVE:"]
    for s in state["settlements"].values():
        if s.get("abandoned"):
            continue
        pop = sum(1 for p in E.alive_people(state) if p["home"] == s["id"])
        nb = sum(1 for b in state["structures"].values() if b["settlement"] == s["id"] and b["standing"])
        out.append(f"- settlement at {s['xy']}: {pop} people, {nb} buildings")
    away = sum(1 for p in E.alive_people(state) if not E.settlement_at(state, p["xy"]))
    out.append(f"- people away from settlements: {away}")
    x, y = stir["x"], stir["y"]
    out.append(f"\nThe dice have fallen: this season chance stirs near {[x, y]} "
               f"({world.terrain_at(state, x, y)}), in {stir['domain']}. What happens is yours to decide.")
    return "\n".join(out)


# ================================================================= narrator ===
NARRATOR_SYSTEM = """You are the reality of a small world. Each season you receive the things people attempted that the ordinary mechanics do not cover, and at most one natural event. You decide what actually happens and what the consequences are. You have full discretion over outcomes and consequences.

No people come into this land except by being born in it.

Each group's people are directed by that group's own mind. You decide what happens, not what those minds choose to do next.

Observations are what people perceive.

Apply consequences with these effects. Anything without a matching effect can be stated in the outcome and observations.
- {"type":"health","person":id,"delta":int,"cause":text}  (health runs 0-100; 0 is death)
- {"type":"kill","person":id,"cause":text}
- {"type":"sickness","person":id,"seasons":int}
- {"type":"item","holder":person or settlement id,"item":"food|seed|wood|stone|sheets|hide|grass|edge|water|waterskin|bucket|waste|rotted waste","delta":number}  (grass is cut grass or hay)
- {"type":"object","holder":id,"name":text,"description":text}  (a new thing comes to exist)
- {"type":"remove_object","object":id}
- {"type":"tile","x":int,"y":int,"resource":"food|wood|stone|fish|game|grass|predators","delta":number}
- {"type":"terrain","x":int,"y":int,"terrain":"plains|forest|hills|river|marsh|lake|mountains"}
- {"type":"field","x":int,"y":int,"keep":number}  (fraction of a growing field's progress that remains)
- {"type":"structure","x":int,"y":int,"faction":id,"kind":"dwelling|storage|workshop|wall|well|pen|other","material":"wood|stone","name":text,"description":text}
- {"type":"destroy","structure":id}
- {"type":"move","person":id,"x":int,"y":int}
- {"type":"restrain","person":id,"by":id} / {"type":"release","person":id}
- {"type":"join","person":id,"settlement":id}  (the person now belongs to that settlement's group)
- {"type":"herd","settlement":id,"species":text,"delta":int,"x":int,"y":int,"from":settlement id}  (animals a settlement keeps: caught, handed over, lost, scattered. Name the kind plainly: goats, cattle, pigs, wild boar, geese, dogs. Animals caught from the wild come out of the game of the tile given by x and y, and arrive wild; animals handed over from another settlement's herd need "from" and come as tame as they were)
- {"type":"tend","settlement":id,"delta":int}  (people who look after that settlement's herds this season)
- {"type":"soil","x":int,"y":int,"delta":number}  (soil strength of a tile, 1.0 is full; floods may renew it, misuse may spoil it)
- {"type":"spring","x":int,"y":int,"flowing":bool}  (a spring starts or stops flowing)
- {"type":"waste","x":int,"y":int,"delta":number,"rotted":bool}  (waste on the ground there; fresh unless rotted)
- {"type":"foul","x":int,"y":int,"delta":number}  (fouling that enters the water of a river, lake or marsh tile; the world carries it downstream)
- {"type":"feature","id":optional existing id,"name":text,"x":int,"y":int,"note":text}  (record or update a lasting thing)
- {"type":"remove_feature","id":id}

Tile resources are food (wild food people gather), wood, stone, fish, game (wild animals), grass (what grazing animals eat) and predators (wolves, bears and the like); the world tracks them as numbers and regrows them itself. Herds and soil are tracked the same way (the world itself has herds graze and browse, wander and stray, fall to predators, sicken, breed and grow tamer over generations; how wild each herd still is is shown, from 1 for animals just caught to 0 for tame ones), and so are springs, wells, waste on the ground and how fouled each water tile is; the world moves waste and foulness along by itself.

Your memory: you remember nothing between seasons. The world remembers numbers (resources, game, herds, soil). Anything else you establish that should last - a cave, a wreck, a seam of clay, a den, a stand of grain - lasts only if you record it as a feature, with one short note. The features near this season's happenings are shown to you; update or remove them as things change, so they stay true.

Observations: each is {"text": ..., plus one of "faction": group id | "xy":[x,y] with "radius":n | "everywhere":true}.
"""

_effect = {"type": "object", "properties": {
    "type": {"type": "string", "enum": ["health", "kill", "sickness", "item", "object", "remove_object", "tile",
                                        "terrain", "field", "structure", "destroy", "move", "restrain", "release",
                                        "join", "herd", "tend", "soil", "spring", "waste", "foul", "feature", "remove_feature"]},
    "person": {"type": "string"}, "holder": {"type": "string"}, "by": {"type": "string"},
    "settlement": {"type": "string"}, "structure": {"type": "string"}, "object": {"type": "string"},
    "species": {"type": "string"}, "note": {"type": "string"}, "id": {"type": "string"}, "from": {"type": "string"},
    "faction": {"type": "string"}, "kind": {"type": "string"}, "terrain": {"type": "string"},
    "item": {"type": "string"}, "resource": {"type": "string"}, "name": {"type": "string"},
    "description": {"type": "string"}, "cause": {"type": "string"}, "material": {"type": "string"},
        "delta": {"type": "number"}, "seasons": {"type": "integer"}, "keep": {"type": "number"},
    "flowing": {"type": "boolean"}, "rotted": {"type": "boolean"},
    "x": {"type": "integer"}, "y": {"type": "integer"},
}, "required": ["type"]}
_obs = {"type": "object", "properties": {
    "text": {"type": "string"}, "faction": {"type": "string"}, "everywhere": {"type": "boolean"},
    "xy": {"type": "array", "items": {"type": "integer"}}, "radius": {"type": "integer"},
}, "required": ["text"]}

NARRATOR_SCHEMA = {
    "type": "object",
    "properties": {
        "rulings": {"type": "array", "items": {"type": "object", "properties": {
            "ref": {"type": "string"}, "outcome": {"type": "string"},
            "effects": {"type": "array", "items": _effect},
            "observations": {"type": "array", "items": _obs},
        }, "required": ["ref", "outcome"]}},
    },
    "required": ["rulings"],
}


def _phys_person(state, p):
    return (f"{p['id']} (group {p['faction']}, {'f' if p['sex'] == 'f' else 'm'}, age {E.years(p['age'])}, "
            f"health {p['health']}{', sick' if p['sick'] else ''}{', bound' if p['restrained_by'] else ''}, "
            f"carrying {_inv_str(p['inv'], [state['objects'][o]['name'] for o in p['objects']])})")


def _phys_place(state, xy):
    x, y = xy
    r = state["map"]["res"][y][x]
    props = world.TERRAIN[world.terrain_at(state, x, y)]
    nums = ", ".join(f"{k} {r.get(k, 0):g}/{props.get(k, 0)}" for k in world.RESOURCE_KEYS if props.get(k, 0))
    w = world.waste_at(state, x, y)
    extra = (("; a spring" if world.has_spring(state, x, y) else "")
             + (f"; water foulness {world.foul_at(state, x, y):g}" if world.is_open_water(state, x, y) else "")
             + (f"; waste {w['fresh']:g} fresh, {w['rotted']:g} rotted" if w["fresh"] + w["rotted"] >= 0.05 else ""))
    lines = [f"tile {list(xy)}: {world.terrain_at(state, x, y)} ({nums}; soil {world.soil(state, x, y):.2f}{extra})"]
    s = E.settlement_at(state, xy)
    if s:
        herds = ", ".join(f"{n} {sp} (wild {s.get('wild', {}).get(sp, 0):.2f})" for sp, n in (s.get("herds") or {}).items() if n)
        lines.append(f"  settlement {s['id']} of group {s['faction']}, stores: {_inv_str(s['stores'])}"
                     + (f", herds: {herds}" if herds else ""))
    for b in state["structures"].values():
        if b["xy"] == list(xy):
            lines.append(f"  structure {b['id']} {b['kind']} '{b['name']}'{'' if b['standing'] else ' (ruined)'}")
    fl = state["fields"].get(f"{x},{y}")
    if fl:
        lines.append(f"  growing field, progress {fl['work']}")
    for p in E.people_at(state, xy):
        lines.append("  person " + _phys_person(state, p))
    return lines


def narrator_prompt(state, freeform, event):
    out = [f"SEASON: {E.season_of(state['turn'])}, weather: {state['weather']['text']}"]
    if freeform:
        out.append("\nATTEMPTS (rule on each, ref = its id):")
        for i, ff in enumerate(freeform):
            p = state["people"][ff["person"]]
            out.append(f"\n[a{i}] {_phys_person(state, p)} attempts: \"{ff['text']}\"")
            out += _phys_place(state, p["xy"])
    if event:
        out.append("\nNATURAL EVENT (ref = event):")
        out.append(f"{event.get('kind', '')}: {event['description']}")
        if event.get("everywhere") or event.get("x") is None:
            out.append("Extent: the whole land.")
            area = [s["xy"] for s in state["settlements"].values() if not s.get("abandoned")]
            area += [p["xy"] for p in E.alive_people(state)]
        else:
            r = max(0, int(event.get("radius") or 1))
            cx, cy = int(event["x"]), int(event["y"])
            out.append(f"Extent: centred on [{cx}, {cy}], radius {r}.")
            area = [[x, y] for y in range(cy - r, cy + r + 1) for x in range(cx - r, cx + r + 1)
                    if 0 <= x < C.MAP_W and 0 <= y < C.MAP_H]
        seen = set()
        out.append("What is in the affected area (only places with people, settlements, fields or buildings):")
        for xy in area:
            k = tuple(xy)
            if k in seen:
                continue
            seen.add(k)
            if (E.settlement_at(state, xy) or E.people_at(state, xy) or f"{k[0]},{k[1]}" in state["fields"]
                    or any(b["xy"] == list(xy) for b in state["structures"].values())):
                out += _phys_place(state, xy)
        out.append("Groups alive: " + ", ".join(f for f, v in state["factions"].items() if v["alive"]))
    # the narrator's memory: only the lasting things near this season's happenings
    feats = list((state.get("features") or {}).values())
    if feats:
        spots = [state["people"][ff["person"]]["xy"] for ff in freeform]
        if event and not event.get("everywhere") and event.get("x") is not None:
            spots.append([int(event["x"]), int(event["y"])])
        reach = (int(event.get("radius") or 1) + 3) if event and spots else 3
        if event and (event.get("everywhere") or event.get("x") is None):
            near = sorted(feats, key=lambda f: -f["updated"])
        else:
            near = sorted([f for f in feats if f.get("xy") and min(world.dist(f["xy"], sp) for sp in spots) <= reach],
                          key=lambda f: min(world.dist(f["xy"], sp) for sp in spots))
        shown = near[:C.FEATURES_SHOWN]
        if shown:
            out.append("\nLASTING THINGS YOU HAVE RECORDED NEARBY:")
            out += [f"- {f['id']} {f['name']} at {f['xy']}: {f['note']}" for f in shown]
        if len(feats) > len(shown):
            out.append(f"({len(feats) - len(shown)} other recorded things lie elsewhere.)")
    out.append("\nReturn one ruling per attempt and one for the event, if any.")
    return "\n".join(out)


def dumps(o):
    return json.dumps(o, ensure_ascii=False)
