"""Local coding adapters. Read-only Codex and Claude analysis by default."""
import os
import shutil
import subprocess
from pathlib import Path

def run_adapter(model, prompt):
    provider = model.split(":", 1)[0]
    root = os.environ.get("AI_HQ_WORKSPACE")
    if not root or not Path(root).is_dir():
        raise RuntimeError("Set AI_HQ_WORKSPACE to a local project directory")
    executable = shutil.which(provider)
    if not executable:
        raise RuntimeError(f"Install and authenticate {provider} CLI first")
    if Path(executable).suffix.lower() in (".cmd", ".bat"):
        raise RuntimeError("Configure a native executable or launch the CLI via a trusted local wrapper; batch launch is disabled")
    if provider == "codex":
        args = [executable, "exec", "--sandbox", "read-only", "-"]
    elif provider == "claude":
        args = [executable, "-p", "--tools", "", "--permission-mode", "default"]
    else:
        raise ValueError("Unsupported adapter")
    result = subprocess.run(args, input=prompt, text=True, encoding="utf-8", errors="replace",
                            cwd=root, capture_output=True, timeout=300, shell=False)
    if result.returncode:
        raise RuntimeError(f"{provider} exited with status {result.returncode}: {result.stderr[-2000:]}")
    return result.stdout[:100000]
