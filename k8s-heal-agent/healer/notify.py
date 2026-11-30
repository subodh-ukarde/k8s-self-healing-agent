"""Slack incoming-webhook alert built with Block Kit: coloured bar, header, facts grid,
evidence code block, numbered fix steps and a one-line self-healing banner."""
import json
import re
import time
import urllib.request

from . import config

# category -> (emoji, bar colour, plain-English label)
CATEGORY = {
    "Image": ("🖼️", "#E8912D", "Image problem"),
    "OOM": ("💥", "#D93F3F", "Out of memory"),
    "Config": ("⚙️", "#E8C12D", "Configuration problem"),
    "Auth": ("🔐", "#8E44AD", "Authentication problem"),
    "Dependency": ("🔌", "#2D7FE8", "Dependency unreachable"),
    "Other": ("❓", "#7F8C8D", "Unclassified failure"),
}

# healing status -> (emoji, headline)
ACTION = {
    "done": ("✅", "Auto-healed"),
    "dry-run": ("🧪", "Dry run: no change made"),
    "none": ("🛠️", "Needs a human: no automatic action"),
    "blocked": ("🚫", "Action blocked by a safety limit"),
    "error": ("❌", "Auto-heal failed"),
}


def esc(text):
    """Slack mrkdwn only needs these three characters escaped."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def clip(text, n):
    text = str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


def _step(text):
    """Escape a fix step and wrap the kubectl command inside it in backticks."""
    m = re.search(r"kubectl[^()]*?(?=\s*(\(|$))", text)
    if not m:
        return esc(text)
    return esc(text[: m.start()]) + "`" + esc(m.group(0).strip()) + "`" + esc(text[m.end():])


def build_message(failure, analysis, action_result):
    cat = analysis.get("category", "Other")
    emoji, colour, label = CATEGORY.get(cat, CATEGORY["Other"])
    a_emoji, a_head = ACTION.get(action_result["status"], ("ℹ️", action_result["status"]))
    ns, pod = failure["namespace"], failure["pod"]
    conf = int(round(float(analysis.get("confidence", 0)) * 100))
    steps = analysis.get("fix_steps", [])[:6]
    steps_text = "\n".join(f"*{i}.* {_step(s)}" for i, s in enumerate(steps, 1)) or "_No steps available_"

    blocks = [
        {"type": "header", "text": {"type": "plain_text", "emoji": True,
                                    "text": clip(f"{emoji}  {label}: {pod}", 150)}},
        {"type": "section", "fields": [
            {"type": "mrkdwn", "text": f"*Namespace*\n`{esc(ns)}`"},
            {"type": "mrkdwn", "text": f"*Status*\n`{esc(failure['reason'])}`"},
            {"type": "mrkdwn", "text": f"*Category*\n{emoji} {cat}"},
            {"type": "mrkdwn", "text": f"*Restarts*\n{failure.get('restarts', 0)}"},
        ]},
        {"type": "divider"},
        {"type": "section", "text": {"type": "mrkdwn",
                                     "text": clip(f"*🔎 What went wrong*\n{esc(analysis.get('root_cause', 'n/a'))}", 2900)}},
    ]
    if analysis.get("evidence"):
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": clip(
            f"*📎 Evidence*\n```{esc(analysis['evidence']).replace('```', chr(39) * 3)}```", 2900)}})
    blocks += [
        {"type": "section", "text": {"type": "mrkdwn", "text": clip(f"*🧭 How to fix it*\n{steps_text}", 2900)}},
        {"type": "divider"},
        {"type": "section", "text": {"type": "mrkdwn", "text": clip(
            f"{a_emoji} *{a_head}*\n{esc(action_result['detail'])}", 2900)}},
    ]
    dash = getattr(config, "DASHBOARD_URL", "")
    if dash:
        blocks.append({"type": "actions", "elements": [{"type": "button", "url": dash,
                       "text": {"type": "plain_text", "text": "Open dashboard", "emoji": True}}]})
    source = "Claude" if analysis.get("source") == "claude" else "keyword fallback"
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text":
        f"Analysed by {source} · confidence {conf}% · <!date^{int(time.time())}^{{date_short_pretty}} {{time}}|now>"}]})

    return {
        "text": f"{emoji} {ns}/{pod}: {failure['reason']} ({cat}). Root cause: {analysis.get('root_cause', 'n/a')}",
        "attachments": [{"color": colour, "blocks": blocks}],
    }


def send_slack(payload, opener=urllib.request.urlopen):
    if not config.SLACK_WEBHOOK_URL:
        return {"status": "skipped", "detail": "SLACK_WEBHOOK_URL not set"}
    req = urllib.request.Request(config.SLACK_WEBHOOK_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with opener(req, timeout=10) as r:
            return {"status": "sent", "detail": str(r.status)}
    except Exception as e:
        return {"status": "error", "detail": str(e)}
