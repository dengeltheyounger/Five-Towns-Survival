# Five Towns: notes for Claude Code sessions

This is a research experiment. Five groups, each directed by one AI agent, wake with no memory in an unnamed land and build whatever society they can. No goals or values are given, except that the people want to live and want their people to go on after them: the world's physics is the only teacher. A world often runs for days, so each session picks up a run that is already going. The README explains the rules of the world. These notes cover how to look after a run.

In a fresh clone there is no run yet (`runs/` does not exist). To build and run one, follow "With an AI agent" in the README. The routine below applies once a world exists.

If a `CLAUDE.local.md` exists, it holds the owner's private notes on the current world and their decisions. Read it too, and keep anything personal or machine-specific there, never here.

## Running a world
- `python3 run.py new NAME --seed N` creates a world. `python3 run.py step NAME --offline` plays a season with scripted agents and no model calls, which is the way to test engine changes. `python3 run.py live NAME` plays season after season, rebuilds the viewer after each and serves it at http://localhost:8765. When usage runs out, it waits and retries every 30 minutes.
- To keep a run going after the session ends, start it detached: `setsid nohup python3 -u run.py live NAME --no-open >> runs/NAME/live.log 2>&1 < /dev/null &`. The log is appended to, so it keeps its history. `live` resumes from the last saved season.
- To check it is running: `ps -eo pid,cmd | grep "python3 -u run.py live" | grep -v grep`. (`pgrep -af` matches its own command line, so it always looks running.)
- To stop it, stop the whole process group: `kill -TERM -<pid>`. An interrupt can be ignored while model calls are running. Saves are atomic, so an unfinished season is simply discarded.
- To apply a code change to a running world: the process loads the code once, so wait for the log to print the next "Season N" line (the previous season is saved by then), stop it, and start it again. Nothing is lost or replayed. `engine.normalize` brings older saves up to date when they load. If the change alters the chance agent's prompt, restart at a season where `world.roll_chance` says chance stirs: in a quiet season no new call replaces the reply already saved in `raw/` for that season, and `verify` reports a mismatch.

## Each session
1. Check that the run is still going.
2. `python3 run.py verify NAME` must report "All journals intact". Report any problem, and don't try to fix it.
3. `python3 run.py audit NAME` lists narrator rulings that handed out goods, and towns trying their luck with free-form actions. Report what it flags.
4. `python3 run.py stats NAME` gives the numbers for checking the physics: deaths by cause, children dying before 5, thirst, hunger, cold and sickness each season, fires, water sources and stores, waste, foul water, enriched soil, and the chance agent's recent acts. Compare them with what the rules are meant to do, and report anything that looks wrong rather than fixing it.
5. Summarize what happened since the last summary, using `runs/NAME/progress.md` and the chronicle.

## Changing the world's rules
- Ask the owner before changing any prompt, mechanic or number, and ask whether they want the change applied to the running world or a fresh start.
- Some physics is deliberately hidden. The agents are told that water is necessary and frozen water must be thawed, that waste affects its surroundings, and that crowding can cause problems, but not what the effects are or at what numbers. They are told nothing at all about the cost of children between close relatives, or about predators, and of herds only that animals need food and water, as people do. Keep it that way unless the owner says otherwise: finding the effects out is the experiment.
- The narrator decides freely, and so does the chance agent in the seasons the dice wake it (the dice choose only whether, where and in what part of nature). Whenever something new becomes a number in the engine, give the narrator an effect that changes that number, so its rulings and the physics stay consistent.
- Test changes offline and with direct checks on a copy of the state in memory before applying them. Never test against a live world's files.
- Known limits of the method: one mind directs each town (there are no separate wills inside a town), every mind runs on the same model with its trained values, and writing is available from day one.

## Never
- Edit anything under `runs/`: state, journals, chronicle, raw replies, history or logs. They are the experiment's record.
- Change prompts, mechanics or config mid-run without the owner's go-ahead.
- Add rules, limits, filters or steering of any kind for the agents, narrator or event model. Whatever the agents come to treat as right and wrong should come from consequences alone, not from values we impose.
- Commit personal information: email addresses, home paths, private links, or anything from `CLAUDE.local.md`.
