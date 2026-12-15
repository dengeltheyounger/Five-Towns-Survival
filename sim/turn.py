"""One full turn: ask the models, resolve, log. Every model reply is cached on disk the moment
it arrives, so a paused turn can be resumed without paying for those calls again."""
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor

from . import config as C
from . import engine as E
from . import llm
from . import prompts as P
from . import world

ENCOUNTER_ROUNDS = 2


class Brain:
    """Real models, with a per-turn cache folder."""

    def __init__(self, cache_dir):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def ask(self, key, system, prompt, schema, model):
        path = os.path.join(self.cache_dir, f"{key}.json")
        if os.path.exists(path):
            with open(path) as fh:
                rec = json.load(fh)
            if rec.get("prompt") == prompt:
                return rec["output"]
        res = llm.call(system, prompt, schema, model, label=key)
        with open(path, "w") as fh:
            json.dump({"key": key, "model": res["model"], "prompt": prompt, "output": res["output"],
                       "usage": res["usage"], "cost_usd": res["cost_usd"]}, fh, ensure_ascii=False, indent=1)
        return res["output"]

    def town(self, state, fid, prompt):
        return self.ask(f"town_{fid}", P.TOWN_SYSTEM, prompt, P.TOWN_SCHEMA, C.AGENT_MODEL)

    def encounter(self, state, fid, rnd, prompt):
        return self.ask(f"encounter_{rnd}_{fid}", P.TOWN_SYSTEM, prompt, P.ENCOUNTER_SCHEMA, C.AGENT_MODEL)

    def event(self, state, prompt):
        return self.ask("event", P.EVENT_SYSTEM, prompt, P.EVENT_SCHEMA, C.NARRATOR_MODEL)

    def narrate(self, state, prompt):
        return self.ask("narrator", P.NARRATOR_SYSTEM, prompt, P.NARRATOR_SCHEMA, C.NARRATOR_MODEL)


class OfflineBrain(Brain):
    """No tokens: simple scripted behaviour, for testing the engine."""

    def ask(self, *a, **k):
        raise RuntimeError("offline")

    def town(self, state, fid, prompt):
        rng = random.Random(f"{state['seed']}-{state['turn']}-{fid}")
        orders, names = [], []
        season = E.season_of(state["turn"])
        for p in E.alive_people(state, fid):
            if p["name"] is None:
                names.append({"id": p["id"], "name": f"N{p['id']}"})
            if not E.can_act(p):
                continue
            s = E.own_settlement_here(state, p)
            home = state["settlements"].get(p["home"])
            acts = []
            if not s and home and not home.get("abandoned"):
                acts.append({"verb": "move", "x": home["xy"][0], "y": home["xy"][1]})
            r = rng.random()
            if season != "winter" and r < 0.35:
                acts.append({"verb": "farm"})
            elif r < 0.6:
                acts.append({"verb": "gather", "item": "food"})
            elif r < 0.68:
                acts.append({"verb": "fish"})
            elif r < 0.78:
                acts.append({"verb": "hunt"})
            else:
                acts.append({"verb": "gather", "item": "wood"})
            if s and s["stores"]["wood"] >= 6 and rng.random() < 0.3:
                acts.append({"verb": "build", "kind": rng.choice(["dwelling", "storage"]), "name": "hut"})
            elif rng.random() < 0.05:
                acts.append({"verb": "other", "text": "piles stones into a small heap"})
            elif rng.random() < 0.08:
                acts.append({"verb": "craft", "item": rng.choice(["bucket", "waterskin"])})
            elif rng.random() < 0.1:
                acts.append({"verb": "gather", "item": "water"})
            elif rng.random() < 0.1:
                acts.append({"verb": "gather", "item": "waste"})
            elif rng.random() < 0.1 and p["inv"].get("waste"):
                acts.append({"verb": "dump", "item": "waste", "x": p["xy"][0] + rng.choice([-1, 1]), "y": p["xy"][1]})
            elif rng.random() < 0.05:
                acts.append({"verb": "build", "kind": "well", "name": "well"})
            else:
                acts.append({"verb": "gather", "item": "food"})
            say = [{"to": "all", "words": "hello"}] if rng.random() < 0.1 else []
            orders.append({"person": p["id"], "actions": acts[:2], "say": say})
        for s in state["settlements"].values():
            if s["faction"] == fid and not s["name"]:
                names.append({"id": s["id"], "name": f"Town{fid}"})
        return {"thoughts": "(offline)", "names": names, "orders": orders, "notes": f"turn {state['turn']}"}

    def encounter(self, state, fid, rnd, prompt):
        return {"replies": []}

    def event(self, state, prompt):
        rng = random.Random(f"{state['seed']}-{state['turn']}-event")
        sky = world.roll_sky(rng)
        return {"act": bool(sky), "kind": "sky", "description": sky or "", "everywhere": True}

    def narrate(self, state, prompt):
        return {"rulings": []}


def play_turn(state, brain):
    """Resolve one turn in place. Returns a record of everything for the chronicle.
    Raises llm.Paused if the models stop answering; the caller must then discard `state`."""
    E.normalize(state)
    t = E.Turn(state)
    living = [fid for fid, f in state["factions"].items() if f["alive"]]
    prompts = {fid: P.town_prompt(state, fid)[0] for fid in living}
    stir = world.roll_chance(state)   # the dice: whether chance stirs this season, where, and in what
    eprompt = P.event_prompt(state, stir) if stir else None

    # 1. everyone decides at once; the event model, if the dice wake it, decides alongside them
    with ThreadPoolExecutor(max_workers=len(living) + 1) as ex:
        futs = {fid: ex.submit(brain.town, state, fid, prompts[fid]) for fid in living}
        efut = ex.submit(brain.event, state, eprompt) if stir else None
        replies = {fid: f.result() for fid, f in futs.items()}
        event = efut.result() if efut else {"act": False, "quiet": "the dice kept chance quiet this season"}
    event_reply = event
    if not (event.get("act") or event.get("happens")) or not (event.get("description") or "").strip():
        event = None

    # readable writings are now 'seen' (they were shown in this turn's prompt)
    for fid in living:
        f = state["factions"][fid]
        f["seen_writings"] = sorted(set(f["seen_writings"]) | set(P.town_prompt(state, fid)[1]))

    for fid in living:
        r = replies[fid]
        E.apply_names(state, t, fid, r.get("names"))
        state["factions"][fid]["notes"] = (r.get("notes") or "")[:C.NOTES_MAX_CHARS]

    # 2. actions
    plans = E.apply_orders(state, t, {fid: replies[fid].get("orders") for fid in living})

    # 3. speech at the end of the actions
    for fid in living:
        for o in replies[fid].get("orders") or []:
            if o.get("say") and o.get("person") in plans:
                E.apply_speech(state, t, fid, o["person"], o["say"])

    # 4. face-to-face exchanges between groups
    encounter_log = []
    for rnd in range(ENCOUNTER_ROUNDS):
        enc = E.encounters(state)
        if not enc:
            break
        transcripts = {}
        for sp in t.spoken:
            transcripts.setdefault(f"{sp['xy'][0]},{sp['xy'][1]}", []).append(sp)
        by_faction = {}
        for key, fids in enc.items():
            for fid in fids:
                by_faction.setdefault(fid, []).append(key)
        eprompts = {fid: P.encounter_prompt(state, fid, keys, transcripts) for fid, keys in by_faction.items()}
        with ThreadPoolExecutor(max_workers=len(eprompts)) as ex:
            futs = {fid: ex.submit(brain.encounter, state, fid, rnd, pr) for fid, pr in eprompts.items()}
            ereplies = {fid: f.result() for fid, f in futs.items()}
        said = 0
        for fid, r in ereplies.items():
            encounter_log.append({"round": rnd, "faction": fid, "reply": r})
            for rep in r.get("replies") or []:
                pid = rep.get("person")
                p = state["people"].get(pid)
                if not p or p["faction"] != fid or not p["alive"] or f"{p['xy'][0]},{p['xy'][1]}" not in by_faction[fid]:
                    continue
                n0 = len(t.spoken)
                E.apply_speech(state, t, fid, pid, rep.get("say"))
                said += len(t.spoken) - n0
                for g in rep.get("give") or []:
                    if E.can_act(p):
                        E.do_give(state, t, p, {"target": g.get("target"), "item": E.OLD_ITEMS.get(g.get("item"), g.get("item")), "qty": g.get("qty", 1)})
        if not said:
            break

    # 5. the narrator rules on free-form attempts and on the event's consequences
    narration = None
    if t.freeform or event:
        narration = brain.narrate(state, P.narrator_prompt(state, t.freeform, event))
        for ruling in narration.get("rulings") or []:
            ref = ruling.get("ref", "")
            E.apply_effects(state, t, ruling.get("effects"), f"ruling {ref}")
            obs = ruling.get("observations") or []
            E.deliver_observations(state, t, obs)
            if ref.startswith("a") and ref[1:].isdigit() and int(ref[1:]) < len(t.freeform):
                actor = state["people"][t.freeform[int(ref[1:])]["person"]]
                if not any(o.get("faction") == actor["faction"] or o.get("everywhere") for o in obs):
                    t.tell(actor["faction"], f"{E.label(actor)} tried: \"{t.freeform[int(ref[1:])]['text']}\" "
                                             f"- {ruling.get('outcome', '')}")
            t.log(f"RULING {ref}: {ruling.get('outcome', '')}")
    elif event is None:
        pass

    # 6. bodies, seasons, births, deaths, harvest, regrowth
    turn_no, season, weather = state["turn"], E.season_of(state["turn"]), state["weather"]["text"]
    E.upkeep(state, t)
    state["history"].append({
        "turn": turn_no,
        "event": event and f"{event.get('kind', '')}: {event['description']}",
        "population": {fid: len(E.alive_people(state, fid)) for fid in state["factions"]},
    })
    E.end_turn(state, t)

    return {"turn": turn_no, "season": season, "weather": weather, "event": event, "event_reply": event_reply,
            "prompts": prompts, "replies": replies, "encounters": encounter_log,
            "narration": narration, "inbox": t.inbox, "chronicle": t.chron, "spoken": t.spoken}
