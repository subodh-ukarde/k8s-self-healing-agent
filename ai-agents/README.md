# AKS AI agent (full version)

A CronJob that runs every 5 minutes inside the cluster. Each run:

1. **Detects** failing pods across the namespace (CrashLoopBackOff, OOMKilled, ImagePullBackOff, Pending, probe failures) and scans logs of running pods for error bursts.
2. **Analyzes** each failure with an LLM (Azure OpenAI, AWS Bedrock or local Ollama) using the pod description, events and log tail. If no model is reachable, a rule-based analysis is used so alerts still go out.
3. **Notifies** Slack and/or Microsoft Teams with root cause, impact and copy-paste `kubectl` steps. Alerts are de-duplicated per workload with a cooldown, and a recovery message is sent when the pod is healthy again.
4. **Self-heals** where it is safe (see below) and records every action.
5. Optionally **raises a pull request** in Azure DevOps with the Helm values fix.

## Self-healing rules

| Failure | Action | Guardrail |
|---|---|---|
| CrashLoopBackOff | Delete the pod so the controller recreates it | Only after `RESTART_MIN_CRASH_COUNT` restarts, min interval between restarts |
| OOMKilled | Scale the deployment up by two replicas | Capped at `SCALE_UP_MAX_REPLICAS` |
| ImagePullBackOff | Delete the pod to retry the pull | Only for pods younger than 30 min (transient registry issue) |

Every action follows validate, execute, verify; a scale-up is rolled back if verification fails. There is a global limit of `SELF_HEALING_MAX_ACTIONS_PER_HOUR`, a dry-run mode, and an `ask` mode that only recommends. Details are in [SELF-HEALING-GUIDE.md](SELF-HEALING-GUIDE.md).

## Files

| File | Purpose |
|---|---|
| `run_agent.py` | Entry point for one monitoring pass (the container's command) |
| `agent.py` | LLM provider abstraction (Azure OpenAI, Bedrock with SSO refresh, Ollama) and prompts |
| `tools.py` | `kubectl` wrappers, failure detection and classification, Slack/Teams messages, de-duplication |
| `self_healing.py` | Remediation actions, rate limiting, verification and history |
| `repo_context.py`, `helm_config.py` | Map a workload to its Helm chart and open a fix PR in Azure DevOps |
| `keyvault_loader.py`, `aws_secrets_loader.py` | Resolve `@keyvault:` and `@awssecret:` references so no secret lives in config |
| `dashboard.py` | Streamlit dashboard of cluster health and healing history |
| `view_self_healing_stats.py` | CLI summary of healing history |
| `run-complete-demo.py` | Scripted demo: break pods, alert, heal, confirm recovery |
| `k8s/` | Namespace, RBAC, PVC, CronJob and Secret template for AKS; `k8s/local/` for kind |

## Run locally

```bash
cd ai-agents
pip install -r requirements.txt
cp .env.example .env          # fill in a model endpoint and a Slack/Teams webhook
kubectl apply -f k8s/demo-deployments/simple-demo.yaml   # two deliberately broken workloads
python run_agent.py           # one pass; SELF_HEALING_DRY_RUN=yes changes nothing
streamlit run dashboard.py
```

On Windows, `setup-local-demo.ps1` creates a kind cluster, builds the image and runs the agent as a Job.

## Deploy to AKS

```bash
docker build -t <your-acr>.azurecr.io/aks-ai-agent:latest . && docker push <your-acr>.azurecr.io/aks-ai-agent:latest
kubectl apply -f k8s/namespace.yaml -f k8s/rbac.yaml -f k8s/pvc.yaml
cp k8s/secret.yaml.example k8s/secret.yaml   # fill in, or point values at Key Vault
kubectl apply -f k8s/secret.yaml -f k8s/cronjob.yaml
```

Workload Identity is supported: annotate the ServiceAccount in `rbac.yaml` with the managed identity client ID and grant it access to Azure OpenAI and Key Vault, so no API keys are needed in the cluster.

## Troubleshooting

- **No AI analysis in alerts:** check `AZURE_INFERENCE_ENDPOINT` / `AZURE_API_KEY` (or `az login` when using Azure identity). The rule-based fallback is used until the model responds.
- **No alerts at all:** check the webhook URL and `NOTIFICATION_COOLDOWN_SECONDS`; a workload alerts once per cooldown window.
- **Nothing is healed:** `SELF_HEALING_ENABLED=yes`, `SELF_HEALING_MODE=auto` and `SELF_HEALING_DRY_RUN=no` are all required.
