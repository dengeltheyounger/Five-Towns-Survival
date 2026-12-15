"""Per-agent journals: append-only and hash-chained, so any later edit is detectable.

Agents never touch files at all (they run with no tools). Each agent's reply is the only
thing written to its own journal; nothing written by one agent can reach another's.
Each entry stores the hash of the previous entry; `verify` recomputes the chain and also
cross-checks every entry against the raw model reply cached for that turn.
"""
import hashlib
import json
import os
import stat

GENESIS = "0" * 64


def _digest(entry_without_hash):
    blob = json.dumps(entry_without_hash, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def _path(run_dir, key):
    return os.path.join(run_dir, "journals", f"{key}.jsonl")


def entries(run_dir, key):
    path = _path(run_dir, key)
    if not os.path.exists(path):
        return []
    with open(path) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def head(run_dir, key):
    es = entries(run_dir, key)
    return es[-1]["hash"] if es else GENESIS


def append(run_dir, key, turn, body):
    """Append one entry for `turn`. Skips if that turn is already recorded (safe on resume)."""
    os.makedirs(os.path.join(run_dir, "journals"), exist_ok=True)
    es = entries(run_dir, key)
    if es and es[-1]["turn"] >= turn:
        return es[-1]["hash"]
    entry = {"turn": turn, "prev": es[-1]["hash"] if es else GENESIS, "body": body}
    entry["hash"] = _digest(entry)
    path = _path(run_dir, key)
    if os.path.exists(path):
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    with open(path, "a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)   # read-only between appends
    return entry["hash"]


def verify(run_dir):
    """Returns a list of problems (empty if every journal is intact)."""
    problems = []
    jdir = os.path.join(run_dir, "journals")
    if not os.path.isdir(jdir):
        return problems
    for fname in sorted(os.listdir(jdir)):
        key = fname[:-6]
        prev = GENESIS
        for i, e in enumerate(entries(run_dir, key)):
            claimed = e.get("hash")
            check = {k: v for k, v in e.items() if k != "hash"}
            if e.get("prev") != prev:
                problems.append(f"{key} entry {i} (turn {e.get('turn')}): chain broken")
            if _digest(check) != claimed:
                problems.append(f"{key} entry {i} (turn {e.get('turn')}): contents altered")
            prev = claimed
            # cross-check against the raw model reply for that turn
            raw = os.path.join(run_dir, "raw", f"turn_{e['turn']:04d}", f"{key}.json")
            if os.path.exists(raw):
                with open(raw) as fh:
                    out = json.load(fh)["output"]
                if out != e["body"].get("reply"):
                    problems.append(f"{key} turn {e['turn']}: differs from the raw model reply")
    return problems
