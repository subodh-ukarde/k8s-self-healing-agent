"""All settings come from environment variables. Defaults are the safe choice."""
import os


def _list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def _bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


NAMESPACES = _list("WATCH_NAMESPACES", "default")  # explicit allowlist, no wildcard
DRY_RUN = _bool("DRY_RUN", True)  # actions are only logged unless DRY_RUN=false
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "60"))
MAX_ACTIONS_PER_WORKLOAD_PER_HOUR = int(os.getenv("MAX_ACTIONS_PER_HOUR", "2"))
MAX_REPLICAS = int(os.getenv("MAX_REPLICAS", "5"))
RESTART_THRESHOLD = int(os.getenv("RESTART_THRESHOLD", "3"))
PENDING_SECONDS = int(os.getenv("PENDING_SECONDS", "300"))
NOTIFY_COOLDOWN_SECONDS = int(os.getenv("NOTIFY_COOLDOWN_SECONDS", "3600"))
NEVER_TOUCH = {"kube-system", "kube-public", "kube-node-lease"}

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "")  # optional: adds an "Open dashboard" button
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
KUBE_CONTEXT = os.getenv("KUBE_CONTEXT", "")
DATA_DIR = os.getenv("DATA_DIR", "data")
SKILL_PATH = os.getenv(
    "SKILL_PATH",
    os.path.join(os.path.dirname(__file__), "..", "skills", "pod-triage", "SKILL.md"),
)

# What the code allows per category. Claude may only pick from this set.
ALLOWED_ACTIONS = {
    "Image": {"retry"},
    "OOM": {"scale"},
    "Dependency": {"restart"},
    "Other": {"restart"},
    "Config": set(),
    "Auth": set(),
}
