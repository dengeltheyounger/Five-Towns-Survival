# Five Towns: Survival

A turn-based world. Five groups wake with no memory in an unnamed land, and each group is run by one AI agent. When a group founds a new settlement, the same agent runs it too. No goals or values are given, except that the people want to live and want their people to go on after them. Whatever the groups come to treat as right and wrong comes from what happens to them.

## Quick start

You need **Python 3.12 or newer** (standard library only, nothing to install) and, for real runs, **[Claude Code](https://claude.com/claude-code)** installed and logged in. The agents run through the `claude` command and use your own Claude subscription. No API key is involved. Another model can be used instead (see [Files](#files)).

```
git clone https://github.com/dengeltheyounger/Five-Towns-Survival.git
cd Five-Towns-Survival

python3 run.py new test --seed 7         # make a world
python3 run.py step test --offline       # play a season with scripted agents: no model calls, no usage
python3 run.py viewer test               # build the viewer
# open runs/test/viewer/index.html in a browser
```

When the offline season works, play real seasons with `python3 run.py step test --turns 4`, or let it run with `python3 run.py live test` and watch at http://localhost:8765. Each season makes five to seven model calls (the five towns; the chance agent, in the seasons the dice wake it; and the narrator, when there is something to rule on), plus a few more when people from different towns meet, so a long run uses a good part of a subscription's allowance. The seed determines the map, the starting groups and every roll of the dice in the engine. It does not determine what the models reply, so two runs from the same seed soon go different ways. Most of the world's numbers are in `sim/config.py`. A few, such as the chances of miscarriage and of dying of old age, are written into `sim/engine.py`.

## With an AI agent

You can point an AI coding agent at this repository and ask it to build and run a world. There is nothing to compile or install. The steps for the agent:

1. Check `python3 --version` (3.12 or newer). For real runs, check `claude --version`. Without the `claude` command, only offline runs work, unless the agent connects another model in `sim/llm.py` (see [Files](#files)).
2. `python3 run.py new NAME --seed N` creates a world, and `python3 run.py step NAME --offline` checks that the engine works.
3. `python3 run.py step NAME --turns 1` plays one real season, to check that the model calls work.
4. `live` never returns, so for a long run, start it detached: `setsid nohup python3 -u run.py live NAME --no-open >> runs/NAME/live.log 2>&1 < /dev/null &`. It serves the viewer at http://localhost:8765 (change it with `--port`). Its progress is in `runs/NAME/live.log`. If the log says it is waiting 30 minutes right away, read the error above it: usually a usage limit, but it can be a login problem.
5. To stop it, find its process id with `ps -eo pid,cmd | grep "python3 -u run.py live" | grep -v grep`, then `kill -TERM -<pid>`. On macOS, which has no `setsid`, start it without `setsid` and stop it with `kill -TERM <pid>`.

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

1. All five town agents decide their orders at once. (No people ever enter the land except by birth.) At the same time, chance may stir. The dice decide whether it does (about half the seasons, `CHANCE_STIRS`), where, and in what part of nature (`CHANCE_DOMAINS`). When it stirs, the **event model** decides what happens there, if anything. It sees the land and where people live, and it does not decide what the event does.
2. Actions resolve: moving, gathering (wild seed too, on grassland in summer and autumn), farming (sowing takes seed; the harvest returns food and seed), building, crafting, writing, giving, taking, striking, restraining, founding settlements. Lying together doesn't use up an action: it happens after them, where the two end up.
3. Speech is heard only by people on the same tile. When groups meet, they get up to 2 quick rounds of talk and trade.
4. The **narrator** decides, freely, what happens with free-form `other` actions and what the event's consequences are.
5. Upkeep: eating, drinking, winter cold and frost, sickness, births, aging, deaths, waste, harvest, regrowth.

News travels only as fast as a person can carry it, on foot or in writing.

## Survival

The world is meant to be hard. Food is scarce: one worker feeds about two people, and the land holds only so much wild food, fish and game, which regrow according to how much is left. Forests can be cut down and game and fish hunted or fished out, but everything comes back in time if it is left alone: even stripped land recovers slowly, and cleared forest left unworked grows back into forest after some years. Bodies are fragile:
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
| Livestock and grazing | "Animals need food and water, as people do." A pen "shelters animals", people can "tend" the herds, and grass can be gathered. Tiles show how much grass is left, and which wild animals live there. | Grass is its own resource, apart from people's wild food. It grows most in spring, less in summer and autumn, and not at all in winter, when part of it withers and snow hides more. Cropped short, it regrows slowly. Rich soil grows more. Animals graze first, then browse people's wild food (wasteful for grazers, natural for goats and pigs), then eat cut grass and food from the stores. Herded animals graze up to 2 tiles out and stay out of fields. Herders bring most strays back, but fewer when they have too many animals to watch, in forest, hills or marsh, when the animals go hungry or thirsty, or when predators scatter them. One person herds about 15 sheep, and more with dogs. Penned animals with no herder stay shut in and must be fed. The rest roam as their kind does: into crops, off to go feral, and into the jaws of predators. A hungry herd stops breeding and loses about half its shortfall. Each kind (cattle, horses, sheep, goats, pigs, deer, fowl, dogs) suits some land better than other land, and differs in how much it eats, breeds, wanders and carries. Wild-caught animals arrive wild: they stray, escape and breed poorly, and each generation born in captivity is tamer, more so for some kinds than others (deer barely). Dung falls on the pasture, and at home where animals are kept. Catching animals is left to the narrator; what it catches comes out of the tile's game. |
| Predators | Nothing. | Wolves, bears and big cats live on the land, most in forest and hills. They follow their prey: where people hunt out the game, fewer predators remain, but those left go hungry and turn on herds and people. Herders, dogs and pens protect animals. A person alone, a child, in forest or in winter is attacked most often, and a hafted edge lessens the harm. |
| Nursing | Nothing (they are told a baby lives on its mother's milk until 2). | A woman nursing a baby seldom conceives: a tenth of the usual chance in the baby's first year, about a third in its second. This spaces births the way breastfeeding does in life. |
| Kinship | Nothing. | Children of close relatives are more likely to die young, and for life take more harm from sickness and cold. The cost grows with how closely the parents are related: steep for siblings or parent and child, slight for cousins. |

The narrator and the chance agent ("chance favours no one") stay free to decide as they see fit. They are given effects that change the same numbers the engine uses, so their rulings and the physics stay consistent.

## Viewer

The viewer is a single page that replays a run season by season: the map, every person, the towns' thoughts, orders and speech, and the narrator's rulings. `python3 run.py viewer NAME` builds it into `runs/NAME/viewer/`; open `index.html` there in a browser, straight from disk. `live` mode rebuilds it after each season and serves it at http://localhost:8765, following along as new seasons arrive. The code is `sim/viewer.py` (data) and `sim/viewer.html` (page).

Runs themselves are not in this repository. Everything under `runs/` stays on the machine that played it.

## Files

- `sim/config.py`: most of the numbers (map size, costs, food, models).
- `sim/prompts.py`: everything the models are told.
- `runs/NAME/viewer/`: the built viewer.
- `runs/NAME/chronicle/turn_XXXX.md`: the observer's view of each season: thoughts, orders, speech, rulings, events.
- `runs/NAME/raw/`: every prompt and reply, with token usage.
- `runs/NAME/history/`: a world snapshot at the start of every season.

Agents run via `claude -p` in an empty `.agent_sandbox/` folder, with no tools and with our own system prompt. Claude Code always adds one line ("You are a Claude agent…") that can't be removed.

The agents can be any model, Claude or not. `sim/llm.py` is the only file that calls one: to use another, replace its `call` function, which takes a system prompt, a prompt and a JSON schema, and returns a dict with the reply, matching the schema, under `output`, plus `usage`, `cost_usd` and `model` for the records. Our own runs used `claude-sonnet-5-5` through Claude Code 2.1.347.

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
# open runs/NAME/viewer/index.html in a browser (works straight from disk)
```

## Logs and integrity

- `runs/NAME/journals/town_X.jsonl`: one journal per agent (town_A to town_E, event, narrator). Journals are append-only and read-only on disk. Each entry contains the hash of the one before it, so any edit breaks the chain. `verify` also checks every entry against the raw model reply saved in `raw/`.
- Agents run with zero tools and zero MCP servers. They cannot read or write files or reach the internet. Each agent sees only its own notes, and its reply can update only its own journal.

## License

MIT. See `LICENSE`.
