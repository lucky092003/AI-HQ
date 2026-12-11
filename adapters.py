"""Local coding adapters. Read-only Codex and Claude analysis by default."""
import os
import shutil
import subprocess
from pathlib import Path

def run_adapter(model, prompt, *, workspace=None):
    provider = model.split(":", 1)[0]
    root = workspace or os.environ.get("AI_HQ_WORKSPACE")
    if not root or not Path(root).is_dir():
        raise RuntimeError("Set AI_HQ_WORKSPACE to a local project directory")
    executable = shutil.which(os.getenv(f"AI_HQ_{provider.upper()}_EXECUTABLE", provider))
    launcher = [executable] if executable else []
    if provider == "codex" and os.name == "nt" and (not executable or Path(executable).suffix.lower() in {".cmd", ".bat"}):
        node = shutil.which("node.exe")
        script = Path(executable).with_name("node_modules") / "@openai" / "codex" / "bin" / "codex.js" if executable else None
        if node and script and script.is_file():
            launcher = [node, str(script)]
    if not executable:
        raise RuntimeError(f"Install and authenticate {provider} CLI first")
    if Path(launcher[0]).suffix.lower() in (".cmd", ".bat", ".ps1"):
        raise RuntimeError("Configure a native executable or launch the CLI via a trusted local wrapper; batch launch is disabled")
    if provider == "codex":
        args = [*launcher, "exec", "--sandbox", "read-only", "-"]
    elif provider == "claude":
        args = [*launcher, "-p", "--tools", "", "--permission-mode", "default"]
    else:
        raise ValueError("Unsupported adapter")
    result = subprocess.run(args, input=prompt, text=True, encoding="utf-8", errors="replace",
                            cwd=root, capture_output=True, timeout=300, shell=False)
    if result.returncode:
        raise RuntimeError(f"{provider} exited with status {result.returncode}: {result.stderr[-2000:]}")
    return result.stdout[:100000]
