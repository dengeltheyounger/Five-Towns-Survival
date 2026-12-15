"""Calls Claude through the local `claude` CLI (uses your subscription, not an API key).

Every call runs in an empty sandbox folder with no tools, no MCP servers, no settings,
no slash commands and our own system prompt, so nothing from your machine leaks in.
"""
import json
import os
import subprocess
import time

from . import config as C

SANDBOX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".agent_sandbox")

LIMIT_HINTS = ("usage limit", "rate limit", "limit reached", "quota", "overloaded", "429", "credit")


class Paused(Exception):
    """Raised when calls stop working (usually the subscription limit). The turn is not committed."""


def call(system, prompt, schema, model, label=""):
    os.makedirs(SANDBOX, exist_ok=True)
    cmd = ["claude", "-p", "--model", model, "--system-prompt", system,
           "--tools", "", "--strict-mcp-config", "--setting-sources", "",
           "--disable-slash-commands", "--no-session-persistence",
           "--disallowedTools", "WebFetch", "WebSearch", "Agent", "Bash", "Read", "Write", "Edit",
           "--output-format", "json", "--json-schema", json.dumps(schema)]
    last = ""
    for attempt in range(3):
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                               cwd=SANDBOX, timeout=C.AGENT_TIMEOUT)
        except subprocess.TimeoutExpired:
            last = "timed out"
            continue
        out = r.stdout.strip()
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            last = (out or r.stderr)[-500:]
            if any(h in last.lower() for h in LIMIT_HINTS):
                raise Paused(f"{label}: {last}")
            time.sleep(5 * (attempt + 1))
            continue
        if data.get("is_error") or data.get("subtype") != "success":
            last = str(data.get("result") or data.get("subtype") or data)[-500:]
            if any(h in last.lower() for h in LIMIT_HINTS):
                raise Paused(f"{label}: {last}")
            time.sleep(5 * (attempt + 1))
            continue
        result = data.get("structured_output")
        if result is None:
            try:
                result = json.loads(data.get("result") or "")
            except json.JSONDecodeError:
                last = "no structured output"
                continue
        return {"output": result, "usage": data.get("usage", {}), "cost_usd": data.get("total_cost_usd"),
                "model": next(iter(data.get("modelUsage", {}) or {}), model)}
    raise Paused(f"{label}: failed 3 times: {last}")
