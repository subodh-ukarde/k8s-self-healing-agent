# Kubernetes self-healing AI agent

Two related implementations of an agent that watches Kubernetes pods, explains failures with an LLM, alerts on Slack/Teams, and applies guarded self-healing actions (restart, scale, retry).

- `ai-agents/` — the full agent: multi-namespace detection, AI root cause analysis (Azure OpenAI or AWS Bedrock), Slack/Teams alerts, Streamlit dashboard, self-healing. See `ai-agents/README.md`.
- `k8s-heal-agent/` — a compact rewrite driven by a Claude skill (`skills/pod-triage/SKILL.md`), with a rate-limited healer, Slack Block Kit alerts and tests. See `k8s-heal-agent/README.md`.

## Configuration

No credentials are stored in this repository. Supply them via environment variables or a `.env` file (gitignored), or reference Azure Key Vault / AWS Secrets Manager (`@keyvault:<name>`, `@awssecret:<name>:<key>`). For Kubernetes, copy `ai-agents/k8s/secret.yaml.example` to `ai-agents/k8s/secret.yaml` and fill it in.
