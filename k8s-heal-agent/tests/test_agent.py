import json
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["WATCH_NAMESPACES"] = "demo"
os.environ["DRY_RUN"] = "false"

import pytest  # noqa: E402

from healer import config, heal, state as st  # noqa: E402
from healer.analyze import analyze, parse_reply  # noqa: E402
from healer.detect import classify_pod  # noqa: E402
from healer.kube import Kube  # noqa: E402
import main  # noqa: E402


def pod(name, waiting=None, last=None, restarts=0, phase="Running", ns="demo"):
    cs = {"restartCount": restarts, "state": {}, "lastState": {}}
    if waiting:
        cs["state"] = {"waiting": {"reason": waiting}}
    if last:
        cs["lastState"] = {"terminated": {"reason": last}}
    return {"metadata": {"name": name, "namespace": ns, "creationTimestamp": "2026-01-01T00:00:00Z",
                         "ownerReferences": [{"kind": "ReplicaSet", "name": "web-5d8f", "controller": True}]},
            "status": {"phase": phase, "containerStatuses": [cs]}}


class FakeKube(Kube):
    def __init__(self, pods):
        self._pods, self.calls = pods, []
        super().__init__(runner=self._run)

    def _run(self, args, timeout=30):
        self.calls.append(args)
        if args[0] == "get" and args[1] == "pods":
            return json.dumps({"items": self._pods})
        if args[0] == "get" and "jsonpath" in args[-1]:
            return "2"
        return "ok"


def reply(category, action):
    body = json.dumps({"category": category, "root_cause": "x", "evidence": "e", "fix_steps": ["a"],
                       "suggested_action": action, "confidence": 0.9})
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **k: SimpleNamespace(
        content=[SimpleNamespace(text=body)])))


@pytest.mark.parametrize("p,cat", [
    (pod("a", waiting="ImagePullBackOff"), "Image"),
    (pod("a", waiting="CrashLoopBackOff", last="OOMKilled"), "OOM"),
    (pod("a", waiting="CreateContainerConfigError"), "Config"),
    (pod("a", waiting="CrashLoopBackOff"), "Other"),
])
def test_classify(p, cat):
    assert classify_pod(p)["category"] == cat


def test_healthy_pod_ignored():
    assert classify_pod(pod("ok")) is None


def test_parse_reply_tolerates_prose_and_bad_values():
    r = parse_reply('Sure! {"category": "Nope", "suggested_action": "nuke", "root_cause": "r"}')
    assert r["category"] == "Other" and r["suggested_action"] == "none"


def _fresh():
    return {"notified": {}, "actions": {}}


def _failure(cat="Dependency"):
    return {"pod": "web-1", "namespace": "demo", "reason": "r", "category": cat, "restarts": 5,
            "owner": ("deployment", "web")}


def test_config_and_auth_never_heal():
    for cat in ("Config", "Auth"):
        a = {"category": cat, "suggested_action": "restart"}
        assert heal.decide(_failure(cat), a, _fresh())[0] == "none"


def test_claude_cannot_pick_disallowed_action():
    a = {"category": "Dependency", "suggested_action": "scale"}
    assert heal.decide(_failure(), a, _fresh())[0] == "none"


def test_namespace_allowlist_and_kube_system():
    f = _failure()
    f["namespace"] = "kube-system"
    assert heal.decide(f, {"category": "Dependency", "suggested_action": "restart"}, _fresh())[0] == "none"


def test_rate_limit():
    s = {"notified": {}, "actions": {"demo/deployment/web": [1000.0, 1100.0]}}
    a = {"category": "Dependency", "suggested_action": "restart"}
    assert heal.decide(_failure(), a, s, now=1200.0)[0] == "none"
    assert heal.decide(_failure(), a, s, now=1000.0 + 3700)[0] == "restart"


def test_no_controller_refused():
    f = _failure()
    f["owner"] = None
    assert heal.decide(f, {"category": "Dependency", "suggested_action": "restart"}, _fresh())[0] == "none"


def test_dry_run_changes_nothing(monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", True)
    k = FakeKube([])
    r = heal.execute(k, _failure(), "restart", _fresh())
    assert r["status"] == "dry-run" and not k.calls


def test_scale_respects_max(monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", False)
    monkeypatch.setattr(config, "MAX_REPLICAS", 2)  # fake cluster reports 2 replicas
    r = heal.execute(FakeKube([]), _failure("OOM"), "scale", _fresh())
    assert r["status"] == "blocked"


def test_end_to_end_restart_and_slack_and_cooldown(monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", False)
    k = FakeKube([pod("web-1", waiting="CrashLoopBackOff", restarts=5), pod("fine")])
    sent = []
    out = main.run_once(kube=k, client=reply("Dependency", "restart"), sender=lambda m: sent.append(m) or {"status": "sent"}, now=5000.0)
    assert out[0]["action"]["status"] == "done"
    assert ["rollout", "restart", "deployment/web", "-n", "demo"] in k.calls
    assert "Root cause" in sent[0]["text"] and len(sent) == 1
    # second pass inside cooldown: no duplicate alert, no second action
    assert main.run_once(kube=k, client=reply("Dependency", "restart"), sender=lambda m: sent.append(m), now=5100.0) == []
    assert len(sent) == 1
    kinds = [e["kind"] for e in st.read_events()]
    assert "incident" in kinds


def test_claude_failure_falls_back_not_crash():
    class Boom:
        messages = SimpleNamespace(create=lambda **k: (_ for _ in ()).throw(RuntimeError("down")))
    f = _failure()
    r = analyze(f, {"logs": "connection refused", "events": "", "pod": "p", "namespace": "demo",
                    "reason": "x", "restarts": 1}, Boom())
    assert r["source"] == "fallback"
