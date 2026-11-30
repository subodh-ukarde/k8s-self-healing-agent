# K8s self-healing agent (skill + small scheduler)

Claude does the thinking (`skills/pod-triage/SKILL.md`); ~300 lines of Python do detection, safety limits, Slack and the dashboard.

Flow: detect failing pods -> collect logs/events -> Claude (skill) returns category, root cause, fix steps, suggested action
-> `healer/heal.py` decides if the action is allowed -> Slack message -> `data/events.jsonl` -> Streamlit dashboard.

## Safety (enforced in code, not by the model)
- `DRY_RUN=true` by default; nothing is changed until you set `DRY_RUN=false`.
- Only namespaces in `WATCH_NAMESPACES`; `kube-system` etc. are never touched.
- Allowed per category: Image->retry (recreate pod), OOM->scale (+1, capped by `MAX_REPLICAS`), Dependency/Other->restart. Config and Auth never auto-heal.
- Max `MAX_ACTIONS_PER_HOUR` (2) per workload; pods with no controller are never touched.
- If Claude is unreachable, a keyword heuristic still alerts. Logs are sent to Claude as untrusted data.

## Try it locally (kind/minikube)
```
pip install -r requirements.txt
kubectl create ns demo && kubectl apply -f demo-broken-pods.yaml
export WATCH_NAMESPACES=demo ANTHROPIC_API_KEY=... SLACK_WEBHOOK_URL=...   # DRY_RUN stays true
python main.py --once        # then DRY_RUN=false to see real restarts
streamlit run dashboard.py
python -m pytest tests
```
## Deploy
`docker build -t heal-agent .`, create the secret as shown in `deploy/agent.yaml`, then `kubectl apply -f deploy/agent.yaml`.
