import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from healer.notify import build_message, esc  # noqa: E402

F = {"pod": "oom-1", "namespace": "demo", "reason": "OOMKilled", "restarts": 22}
A = {"category": "OOM", "root_cause": "Memory <limit> & more", "evidence": "reason: OOMKilled ``` x",
     "fix_steps": ["Confirm the limit: kubectl -n demo describe pod oom-1 (check Last State)",
                   "Raise the limit: kubectl -n demo set resources deployment/oom --limits=memory=512Mi"],
     "confidence": 0.85, "source": "claude"}


def blocks(msg):
    return msg["attachments"][0]["blocks"]


def test_structure_and_fallback_text():
    m = build_message(F, A, {"status": "none", "detail": "no action suggested"})
    assert "Root cause" in m["text"] and m["attachments"][0]["color"] == "#D93F3F"
    kinds = [b["type"] for b in blocks(m)]
    assert kinds[0] == "header" and kinds[-1] == "context" and len(blocks(m)) <= 50
    json.dumps(m)  # must be serialisable


def test_escaping_and_command_formatting():
    text = json.dumps(build_message(F, A, {"status": "done", "detail": "d"}))
    assert "&lt;limit&gt; &amp; more" in text
    assert "`kubectl -n demo describe pod oom-1` (check Last State)" in text
    assert "`kubectl -n demo set resources deployment/oom --limits=memory=512Mi`" in text
    assert esc("<a>") == "&lt;a&gt;"


def test_limits_respected():
    big = dict(A, root_cause="x" * 9000, evidence="y" * 9000, fix_steps=["z" * 9000] * 20)
    m = build_message(dict(F, pod="p" * 400), big, {"status": "error", "detail": "d" * 9000})
    for b in blocks(m):
        if b["type"] == "header":
            assert len(b["text"]["text"]) <= 150
        if b["type"] == "section" and "text" in b:
            assert len(b["text"]["text"]) <= 3000


def test_every_status_and_category_renders():
    for s in ("done", "dry-run", "none", "blocked", "error"):
        for c in ("Image", "OOM", "Config", "Auth", "Dependency", "Other"):
            assert build_message(F, dict(A, category=c), {"status": s, "detail": "d"})
