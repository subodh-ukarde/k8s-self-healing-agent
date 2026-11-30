"""Thin kubectl wrapper. The runner is injectable so tests never touch a cluster."""
import json
import subprocess

from . import config


def run(args, timeout=30):
    cmd = ["kubectl"] + (["--context", config.KUBE_CONTEXT] if config.KUBE_CONTEXT else []) + args
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or f"kubectl exited {p.returncode}")
    return p.stdout


class Kube:
    def __init__(self, runner=run):
        self.runner = runner

    def pods(self, namespace):
        return json.loads(self.runner(["get", "pods", "-n", namespace, "-o", "json"]))["items"]

    def describe_events(self, namespace, pod):
        try:
            return self.runner(["get", "events", "-n", namespace, "--field-selector",
                                f"involvedObject.name={pod}", "-o", "custom-columns=REASON:.reason,MSG:.message",
                                "--no-headers"])[-3000:]
        except Exception as e:
            return f"(events unavailable: {e})"

    def logs(self, namespace, pod, previous=False):
        args = ["logs", pod, "-n", namespace, "--tail=80"] + (["--previous"] if previous else [])
        try:
            return self.runner(args)[-4000:]
        except Exception as e:
            return f"(logs unavailable: {e})"

    def owner(self, pod):
        """Return (kind, name) of the controller that owns the pod, or None."""
        for ref in pod["metadata"].get("ownerReferences", []):
            if not ref.get("controller"):
                continue
            kind, name = ref["kind"], ref["name"]
            if kind == "ReplicaSet" and "-" in name:
                return "deployment", name.rsplit("-", 1)[0]
            if kind in ("StatefulSet", "DaemonSet"):
                return kind.lower(), name
        return None

    def replicas(self, namespace, kind, name):
        out = self.runner(["get", f"{kind}/{name}", "-n", namespace, "-o", "jsonpath={.spec.replicas}"])
        return int(out or 1)

    def restart(self, namespace, kind, name):
        return self.runner(["rollout", "restart", f"{kind}/{name}", "-n", namespace])

    def delete_pod(self, namespace, pod):
        return self.runner(["delete", "pod", pod, "-n", namespace])

    def scale(self, namespace, kind, name, replicas):
        return self.runner(["scale", f"{kind}/{name}", "-n", namespace, f"--replicas={replicas}"])
