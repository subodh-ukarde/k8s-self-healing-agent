"""Guarded self-healing. Claude only suggests; this module decides and enforces limits."""
import time

from . import config


def _workload_key(failure):
    owner = failure.get("owner")
    return f"{failure['namespace']}/{owner[0]}/{owner[1]}" if owner else None


def decide(failure, analysis, state, now=None):
    """Return (action, reason). action is restart|scale|retry|none."""
    now = now or time.time()
    action = analysis.get("suggested_action", "none")
    if action == "none":
        return "none", "no action suggested"
    if failure["namespace"] in config.NEVER_TOUCH or failure["namespace"] not in config.NAMESPACES:
        return "none", "namespace not allowlisted"
    if action not in config.ALLOWED_ACTIONS.get(analysis["category"], set()):
        return "none", f"{action} not allowed for {analysis['category']} issues"
    key = _workload_key(failure)
    if key is None:
        return "none", "pod has no controller, refusing to touch it"
    recent = [t for t in state["actions"].get(key, []) if now - t < 3600]
    if len(recent) >= config.MAX_ACTIONS_PER_WORKLOAD_PER_HOUR:
        return "none", f"rate limit: {len(recent)} actions on {key} in the last hour"
    return action, "ok"


def execute(kube, failure, action, state, now=None):
    """Run (or dry-run) the action. Returns {status, detail}."""
    now = now or time.time()
    ns, pod = failure["namespace"], failure["pod"]
    kind, name = failure["owner"]
    key = _workload_key(failure)
    if action == "scale":
        current = kube.replicas(ns, kind, name)
        if current >= config.MAX_REPLICAS:
            return {"status": "blocked", "detail": f"already at MAX_REPLICAS={config.MAX_REPLICAS}"}
        target = current + 1
        desc = f"scale {kind}/{name} {current}->{target}"
    elif action == "restart":
        desc = f"rollout restart {kind}/{name}"
    else:
        desc = f"delete pod {pod} so it is recreated (retry)"
    if config.DRY_RUN:
        return {"status": "dry-run", "detail": f"would {desc}"}
    if action == "scale":
        kube.scale(ns, kind, name, target)
    elif action == "restart":
        kube.restart(ns, kind, name)
    else:
        kube.delete_pod(ns, pod)
    state["actions"].setdefault(key, []).append(now)
    return {"status": "done", "detail": desc}
