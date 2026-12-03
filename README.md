# Kubernetes self-healing AI agent

[![CI](https://github.com/ukardesubodh-hash/k8s-self-healing-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/ukardesubodh-hash/k8s-self-healing-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue) ![Kubernetes](https://img.shields.io/badge/kubernetes-AKS%20%7C%20kind-326ce5) ![License](https://img.shields.io/badge/license-MIT-green)

An AIOps agent that watches Kubernetes workloads, explains failures with an LLM, alerts the on-call channel with the fix, and applies **guarded** self-healing actions (restart, scale, retry) without waking anyone up.

## Why I built this

Most pod incidents on a platform team are the same handful of failures: a crash loop after a bad config, an OOM kill, an image tag that doesn't exist. Each one costs an engineer 10 to 30 minutes of `kubectl describe`, `kubectl logs` and searching before the fix is obvious. This agent does that first pass automatically, posts the root cause and exact commands to Slack or Teams within one polling cycle, and fixes the safe cases itself under strict limits.

## Architecture

```mermaid
flowchart LR
    subgraph Cluster["AKS / any Kubernetes cluster"]
        W[Workloads] -->|status, events, logs| D[Detect<br/>failing pods]
    end
    D --> E[Collect evidence<br/>describe + events + log tail]
    E --> A{LLM analysis<br/>Azure OpenAI / Bedrock / Claude}
    A -->|model down| F[Rule-based<br/>fallback]
    A --> P[Policy engine<br/>allow-list, rate limit,<br/>dry-run, namespace scope]
    F --> P
    P -->|allowed| H[Heal<br/>restart / scale / retry]
    H --> V[Verify<br/>and roll back]
    P --> N[Slack / Teams alert<br/>root cause + kubectl fix]
    V --> N
    N --> L[(Event history)] --> UI[Streamlit dashboard]
    S[(Key Vault /<br/>Secrets Manager)] -.->|credentials| A
```

The model only **recommends**. Every action is decided by code: an allow-list per failure category, per-workload and per-hour rate limits, namespace scoping and dry-run by default. Pod logs are passed to the model as untrusted data.

## Two implementations

| | [`ai-agents/`](ai-agents/) | [`k8s-heal-agent/`](k8s-heal-agent/) |
|---|---|---|
| Purpose | Full agent built for AKS | Compact rewrite, about 300 lines of Python |
| AI | Azure OpenAI, AWS Bedrock or Ollama | Claude, driven by a skill file ([`pod-triage`](k8s-heal-agent/skills/pod-triage/SKILL.md)) |
| Runs as | CronJob every 5 minutes | Long-running Deployment |
| Alerts | Slack and Teams, de-duplicated, recovery notices | Slack Block Kit |
| Extras | Key Vault / Secrets Manager, Workload Identity, Azure DevOps fix PRs, Streamlit dashboard | Unit tests, least-privilege RBAC, Streamlit dashboard |

## What it handles

| Failure | Diagnosis | Automatic action |
|---|---|---|
| CrashLoopBackOff | Root cause from logs and events (missing env var, bad config, dependency down) | Restart, after a minimum crash count |
| OOMKilled | Memory pressure vs. limits | Scale out, capped at a max replica count |
| ImagePullBackOff | Bad tag vs. transient registry error | Retry only for new pods |
| Config / auth errors | Root cause and fix steps | **Never** auto-healed, alert only |

## Quick start (kind or minikube, 5 minutes)

```bash
cd k8s-heal-agent
pip install -r requirements.txt
kubectl create ns demo && kubectl apply -f demo-broken-pods.yaml
export WATCH_NAMESPACES=demo ANTHROPIC_API_KEY=... SLACK_WEBHOOK_URL=...   # DRY_RUN=true by default
python main.py --once
streamlit run dashboard.py
python -m pytest tests
```

For the AKS version see [`ai-agents/README.md`](ai-agents/README.md).

## Tech stack

Python, Kubernetes (AKS, kind), Docker, Azure OpenAI, AWS Bedrock, Anthropic Claude, Azure Key Vault, AWS Secrets Manager, Workload Identity, Slack and Teams webhooks, Azure DevOps API, Streamlit, pytest, GitHub Actions.

## Configuration and security

No credentials are stored in this repository. Supply them through environment variables or a `.env` file (gitignored), or reference Azure Key Vault / AWS Secrets Manager (`@keyvault:<name>`, `@awssecret:<name>:<key>`). For Kubernetes, copy `ai-agents/k8s/secret.yaml.example` to `ai-agents/k8s/secret.yaml` and fill it in, or use Workload Identity.

## License

[MIT](LICENSE)
