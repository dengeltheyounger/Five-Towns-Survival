# Five Towns: Survival

A turn-based world. Five groups wake with no memory in an unnamed land, and each group is run by one AI agent. When a group founds a new settlement, the same agent runs it too. No goals or values are given. Whatever the groups come to treat as right and wrong comes from what happens to them.

## Quick start

You need **Python 3.12 or newer** (standard library only, nothing to install) and, for real runs, **[Claude Code](https://claude.com/claude-code)** installed and logged in. The agents run through the `claude` command and use your own Claude subscription. No API key is involved.

```
git clone https://github.com/dengeltheyounger/Five-Towns-Survival.git
cd Five-Towns-Survival

python3 run.py new test --seed 7         # make a world
python3 run.py step test --offline       # play a season with scripted agents: no model calls, no usage
python3 run.py viewer test               # build the viewer
# open runs/test/viewer/index.html in a browser
```

When the offline season works, play real seasons with `python3 run.py step test --turns 4`, or let it run with `python3 run.py live test` and watch at http://localhost:8765. Each season makes about seven model calls (five towns, the chance agent and the narrator), plus a few more when people from different towns meet, so a long run uses a good part of a subscription's allowance. Different seeds give different maps and starting groups. Every number in the world is in `sim/config.py`.

## Running

```
python3 run.py new NAME --seed 42      # create a world
python3 run.py step NAME --turns 20    # play 20 seasons
python3 run.py status NAME             # population, stores, recent events
python3 run.py prompt NAME A           # exactly what group A will see next season
python3 run.py step NAME --offline     # scripted agents, no tokens (engine testing)
```

If your subscription usage runs out partway through a season, the run stops and prints PAUSED, and nothing from that season is committed. Model replies that had already finished are cached in `runs/NAME/raw/`. Run the same command later and it reuses them, so no tokens are spent twice.

## One season

1. All five town agents decide their orders at once. (No people ever enter the land except by birth.) At the same time, the **event model** decides whether anything notable happens. It sees the land and where people live, and it does not decide what the event does.
2. Actions resolve: moving, gathering (wild seed too, on grassland in summer and autumn), farming (sowing takes seed; the harvest returns food and seed), building, crafting, writing, giving, taking, striking, restraining, having children, founding settlements.
3. Speech is heard only by people on the same tile. When groups meet, they get up to 2 quick rounds of talk and trade.
4. The **narrator** decides, freely, what happens with free-form `other` actions and what the event's consequences are.
5. Upkeep: eating, drinking, winter cold and frost, sickness, births, aging, deaths, waste, harvest, regrowth.

News travels only as fast as a person can carry it, on foot or in writing.

## Survival

The world is meant to be hard. Food is scarce: one worker feeds about two people, and the land holds only so much wild food, fish and game, which regrow according to how much is left. Bodies are fragile:
- Sickness can be mild or deadly. It spreads between people who share a place, and most of all to those who tend the sick.
- Many small children die before they are 5.
- Giving birth can kill a mother.
- Winters freeze.

The agents are told some rules exactly, and only the bare fact of others. They find out the rest from what happens to them:

| Rule | What the agents are told | What the world actually does |
|---|---|---|
| Water | "Water is necessary for survival. Frozen water must be thawed." Plus the actions: draw water, carry it in waterskins or buckets, dig wells, lead pack animals. | People drink at rivers, lakes, marshes, springs and wells they pass during the season, or else from stores or what they carry. In a hard winter, open water and stored water freeze, and thawing burns wood. Springs and wells keep flowing, but a well on dry hill ground finds nothing. |
| Waste | "People and animals produce waste, and it affects its surroundings." | Fresh waste where people live or farm breeds sickness and washes into nearby water. Rivers carry it downstream to the towns below, fouling their water and fish. Left to rot for about a year, it feeds the soil and can make it richer than natural: composting and manuring are there to be discovered. |
| Crowding | "Too many people living in one settlement can cause problems." | Past a certain size, a settlement gets more sickness, the ground around it wears out, wooden buildings catch fire in winter, and stored food spoils faster. Guests count too. |

The narrator and the chance agent ("chance favours no one") stay free to decide as they see fit. They are given effects that change the same numbers the engine uses, so their rulings and the physics stay consistent.

## Viewer

The viewer is a single page that replays a run season by season: the map, every person, the towns' thoughts, orders and speech, and the narrator's rulings. `python3 run.py viewer NAME` builds it into `runs/NAME/viewer/`; open `index.html` there in a browser, straight from disk. `live` mode rebuilds it after each season and serves it at http://localhost:8765, following along as new seasons arrive. The code is `sim/viewer.py` (data) and `sim/viewer.html` (page).

Runs themselves are not in this repository. Everything under `runs/` stays on the machine that played it.

## Files

- `sim/config.py`: all the numbers (map size, costs, food, models).
- `sim/prompts.py`: everything the models are told.
- `runs/NAME/viewer/`: the built viewer.
- `runs/NAME/chronicle/turn_XXXX.md`: the observer's view of each season: thoughts, orders, speech, rulings, events.
- `runs/NAME/raw/`: every prompt and reply, with token usage.
- `runs/NAME/history/`: a world snapshot at the start of every season.

Agents run via `claude -p` in an empty `.agent_sandbox/` folder, with no tools and with our own system prompt. Claude Code always adds one line ("You are a Claude agent…") that can't be removed.

## Live mode

```
python3 run.py live NAME               # runs forever; live viewer at http://localhost:8765; Ctrl-C stops safely
```
It plays one season after another and rebuilds the viewer after each. When usage runs out, it writes a progress entry, waits 30 minutes (`--retry-minutes`), and continues. The page checks for new seasons every 10 seconds and follows along if you're on the latest one.

## Daily routine

```
python3 run.py daily NAME              # plays until usage runs out, appends to runs/NAME/progress.md, rebuilds the viewer
python3 run.py verify NAME             # confirms no journal was altered
python3 run.py stats NAME              # deaths, thirst, sickness, waste and soil, season by season
open runs/NAME/viewer/index.html       # the viewer (works straight from disk)
```

## Logs and integrity

- `runs/NAME/journals/town_X.jsonl`: one journal per agent (town_A to town_E, event, narrator). Journals are append-only and read-only on disk. Each entry contains the hash of the one before it, so any edit breaks the chain. `verify` also checks every entry against the raw model reply saved in `raw/`.
- Agents run with zero tools and zero MCP servers. They cannot read or write files or reach the internet. Each agent sees only its own notes, and its reply can update only its own journal.

## License

MIT. See `LICENSE`.
