"""Find failing pods and attach a first-guess category from kubectl status alone."""
from datetime import datetime, timezone

from . import config

IMAGE = {"ImagePullBackOff", "ErrImagePull", "InvalidImageName", "ErrImageNeverPull"}
CONFIG = {"CreateContainerConfigError", "CreateContainerError", "RunContainerError"}


def _age_seconds(ts):
    t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - t).total_seconds()


def classify_pod(pod):
    """Return a failure dict, or None if the pod looks healthy."""
    meta, status = pod["metadata"], pod.get("status", {})
    reason, category, restarts = None, "Other", 0
    for cs in status.get("containerStatuses", []):
        restarts += cs.get("restartCount", 0)
        waiting = cs.get("state", {}).get("waiting", {}).get("reason")
        last = cs.get("lastState", {}).get("terminated", {}).get("reason")
        cur = cs.get("state", {}).get("terminated", {}).get("reason")
        if waiting in IMAGE:
            reason, category = waiting, "Image"
        elif waiting in CONFIG:
            reason, category = waiting, "Config"
        elif "OOMKilled" in (last, cur):
            reason, category = "OOMKilled", "OOM"
        elif waiting == "CrashLoopBackOff":
            reason = reason or waiting
    if reason is None and status.get("phase") == "Pending":
        if _age_seconds(meta["creationTimestamp"]) > config.PENDING_SECONDS:
            reason, category = "PendingTooLong", "Config"
    if reason is None and status.get("phase") == "Failed":
        reason = "Failed"
    if reason is None and restarts >= config.RESTART_THRESHOLD:
        reason = f"HighRestartCount({restarts})"
    if reason is None:
        return None
    return {"pod": meta["name"], "namespace": meta["namespace"], "reason": reason,
            "category": category, "restarts": restarts}


def refine_with_logs(category, logs):
    """Cheap keyword pass so the fallback still separates Auth/Dependency from Other."""
    low = logs.lower()
    if category not in ("Other",):
        return category
    if any(k in low for k in ("unauthorized", "forbidden", "permission denied", "401", "403", "invalid token")):
        return "Auth"
    if any(k in low for k in ("connection refused", "econnrefused", "no such host", "timed out", "timeout")):
        return "Dependency"
    if any(k in low for k in ("missing", "not found", "undefined", "required env")):
        return "Config"
    return category


def find_failures(kube, namespaces=None):
    out = []
    for ns in namespaces or config.NAMESPACES:
        if ns in config.NEVER_TOUCH:
            continue
        for pod in kube.pods(ns):
            f = classify_pod(pod)
            if f:
                f["owner"] = kube.owner(pod)
                out.append(f)
    return out
