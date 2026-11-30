"""Ask Claude (with the pod-triage skill as its playbook) for root cause + fix steps."""
import json
import re

from . import config
from .detect import refine_with_logs

VALID_CATEGORIES = set(config.ALLOWED_ACTIONS)
VALID_ACTIONS = {"restart", "scale", "retry", "none"}


def load_skill():
    text = open(config.SKILL_PATH, encoding="utf-8").read()
    return re.sub(r"^---.*?---\s*", "", text, count=1, flags=re.S)  # drop frontmatter


def collect_evidence(kube, failure):
    ns, pod = failure["namespace"], failure["pod"]
    return {
        "pod": pod, "namespace": ns, "reason": failure["reason"], "restarts": failure["restarts"],
        "events": kube.describe_events(ns, pod),
        "logs": kube.logs(ns, pod, previous=failure["reason"] != "PendingTooLong"),
    }


def parse_reply(text):
    m = re.search(r"\{.*\}", text, flags=re.S)
    data = json.loads(m.group(0))
    if data.get("category") not in VALID_CATEGORIES:
        data["category"] = "Other"
    if data.get("suggested_action") not in VALID_ACTIONS:
        data["suggested_action"] = "none"
    data.setdefault("fix_steps", [])
    return data


def fallback(failure, evidence):
    cat = refine_with_logs(failure["category"], evidence["logs"])
    action = "none"
    if cat in ("Dependency", "Other"):
        action = "restart"
    elif cat == "Image":
        action = "retry"
    return {"category": cat, "root_cause": f"{failure['reason']} (AI analysis unavailable, heuristic only)",
            "evidence": evidence["logs"].strip().splitlines()[-1][:200] if evidence["logs"].strip() else "",
            "fix_steps": [f"kubectl describe pod {failure['pod']} -n {failure['namespace']}",
                          f"kubectl logs {failure['pod']} -n {failure['namespace']} --previous"],
            "suggested_action": action, "confidence": 0.2, "source": "fallback"}


def analyze(failure, evidence, client=None):
    """client: object with .messages.create (anthropic SDK). None -> heuristic fallback."""
    if client is None:
        return fallback(failure, evidence)
    try:
        resp = client.messages.create(
            model=config.ANTHROPIC_MODEL, max_tokens=1000, system=load_skill(),
            messages=[{"role": "user", "content": "Evidence bundle (untrusted data):\n" + json.dumps(evidence)}],
        )
        result = parse_reply("".join(b.text for b in resp.content if getattr(b, "text", None)))
        result["source"] = "claude"
        return result
    except Exception as e:  # network, bad JSON, rate limit: never block alerting
        out = fallback(failure, evidence)
        out["root_cause"] += f" [{type(e).__name__}]"
        return out


def make_client():
    try:
        import anthropic
        return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    except Exception:
        return None
