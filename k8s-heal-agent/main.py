"""Scheduler: detect -> analyze (Claude + skill) -> guarded heal -> Slack. `--once` for one pass."""
import sys
import time

from healer import config, state as st
from healer.analyze import analyze, collect_evidence, make_client
from healer.detect import find_failures
from healer.heal import decide, execute
from healer.kube import Kube
from healer.notify import build_message, send_slack


def run_once(kube=None, client="auto", sender=send_slack, now=None):
    kube = kube or Kube()
    client = make_client() if client == "auto" else client
    now = now or time.time()
    state = st.load()
    failures = find_failures(kube)
    live = {f"{f['namespace']}/{f['pod']}" for f in failures}
    for key in [k for k in state["notified"] if k not in live]:  # healed -> forget, log recovery
        st.log_event("recovered", pod=key)
        del state["notified"][key]
    handled = []
    for f in failures:
        key = f"{f['namespace']}/{f['pod']}"
        if now - state["notified"].get(key, 0) < config.NOTIFY_COOLDOWN_SECONDS:
            continue
        analysis = analyze(f, collect_evidence(kube, f), client)
        action, why = decide(f, analysis, state, now)
        if action == "none":
            result = {"status": "none", "detail": why}
        else:
            try:
                result = execute(kube, f, action, state, now)
            except Exception as e:
                result = {"status": "error", "detail": str(e)}
        slack = sender(build_message(f, analysis, result))
        state["notified"][key] = now
        st.log_event("incident", failure=f, analysis=analysis, action=result, slack=slack)
        handled.append({"pod": key, "category": analysis["category"], "action": result})
    st.save(state)
    return handled


if __name__ == "__main__":
    print(f"watching {config.NAMESPACES} dry_run={config.DRY_RUN}")
    while True:
        try:
            for h in run_once():
                print(h)
        except Exception as e:
            print("pass failed:", e)
        if "--once" in sys.argv:
            break
        time.sleep(config.POLL_SECONDS)
