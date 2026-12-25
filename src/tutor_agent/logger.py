"""Append one JSON value per line; keep smoke and formal results separate."""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from tutor_agent.config import PROJECT_ROOT

LOG_DIR = PROJECT_ROOT / "results" / "smoke_tests"


def save_experiment_result(record: dict, filename="logger_demo.jsonl", log_dir=None):
    if not isinstance(record, dict):
        raise TypeError("record 必须是字典")
    if Path(filename).name != filename or filename in (".", ".."):
        raise ValueError("filename 只能是文件名")
    directory = Path(log_dir) if log_dir else LOG_DIR
    directory.mkdir(parents=True, exist_ok=True)
    record = record.copy()
    record.setdefault("run_id", str(uuid.uuid4()))
    record.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
    path = directory / filename
    # Serialize before opening, so invalid JSON cannot leave a half-written line.
    line = json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n"
    with path.open("a", encoding="utf-8") as file:
        file.write(line)
        file.flush()
    return path
