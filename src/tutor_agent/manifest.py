"""Save the experiment context once, before calling the model."""
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from tutor_agent.config import PROJECT_ROOT
from tutor_agent.generator import PROMPT_VERSION
from tutor_agent.sandbox import docker_command, MEMORY, CPU, PIDS


def _git(*args):
    try:
        r = subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=10)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def create_manifest(config, task_path, config_path):
    # Resolve and use the local image ID, rather than trusting a mutable tag.
    image = docker_command(["image", "inspect", config["sandbox_image"]])
    if image.returncode != 0:
        raise RuntimeError("Docker 镜像不可用：" + image.stderr)
    image_data = json.loads(image.stdout)[0]
    docker_version = docker_command(["version", "--format", "{{.Server.Version}}"])
    if docker_version.returncode != 0:
        raise RuntimeError("Docker 服务不可用：" + docker_version.stderr)
    status = _git("status", "--porcelain")
    commit = _git("rev-parse", "HEAD")
    dirty = None if status is None else bool(status)
    if config["experiment_stage"] == "formal" and (not commit or dirty is not False):
        raise RuntimeError("正式实验要求 Git 工作区干净且有有效 commit")
    manifest = {
        "manifest_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit, "git_dirty": dirty,
        "command": [sys.executable, *sys.argv],
        "config_path": str(Path(config_path).resolve()),
        "config_sha256": _sha256(config_path),
        "task_path": str(Path(task_path).resolve()),
        "task_sha256": _sha256(task_path),
        "configuration": config,
        "prompt_version": PROMPT_VERSION,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "dependencies": {p: _version(p) for p in ("openai", "python-dotenv")},
        "docker_server_version": docker_version.stdout.strip(),
        "sandbox_image_id": image_data["Id"],
        "sandbox_image_digests": image_data.get("RepoDigests", []),
        "sandbox_limits": {"memory": MEMORY, "memory_swap": MEMORY, "cpus": CPU,
                           "pids": PIDS, "network": "none",
                           "timeout_seconds": config["timeout_seconds"],
                           "max_output_bytes_per_stream": config["max_output_bytes"]},
        "evaluation_version": "function-json-v2",
    }
    directory = PROJECT_ROOT / "results" / (
        "raw_logs" if config["experiment_stage"] == "formal" else "smoke_tests")
    path = directory / "manifests" / (manifest["manifest_id"] + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False),
                    encoding="utf-8")
    return manifest, path
