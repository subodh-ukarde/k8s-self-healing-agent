"""Tiny JSON state + append-only event log (the dashboard reads the log)."""
import json
import os
import time

from . import config


def _path(name):
    os.makedirs(config.DATA_DIR, exist_ok=True)
    return os.path.join(config.DATA_DIR, name)


def load():
    try:
        return json.load(open(_path("state.json")))
    except Exception:
        return {"notified": {}, "actions": {}}


def save(state):
    tmp = _path("state.json.tmp")
    json.dump(state, open(tmp, "w"))
    os.replace(tmp, _path("state.json"))


def log_event(kind, **fields):
    with open(_path("events.jsonl"), "a") as f:
        f.write(json.dumps({"ts": time.time(), "kind": kind, **fields}) + "\n")


def read_events(limit=500):
    try:
        lines = open(_path("events.jsonl")).read().splitlines()[-limit:]
        return [json.loads(l) for l in lines]
    except FileNotFoundError:
        return []
