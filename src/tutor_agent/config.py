"""Load explicit experiment parameters; secrets stay in the local .env."""
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_config(path=None):
    path = Path(path) if path else PROJECT_ROOT / "configs" / "baseline.json"
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    if config["condition"] != "no_feedback":
        raise ValueError("当前入口只支持 no_feedback")
    if config["experiment_stage"] not in ("engineering_smoke_test", "development", "formal"):
        raise ValueError("未知实验阶段")
    if config["reasoning_effort"] != "none" or config["api_max_retries"] != 0:
        raise ValueError("当前基线固定关闭思考及 SDK 自动重试")
    for key in ("model", "base_url", "sandbox_image"):
        if not isinstance(config[key], str) or not config[key].strip():
            raise ValueError(f"{key} 不能为空")
    for key in ("max_output_tokens", "api_timeout_seconds", "timeout_seconds", "max_output_bytes"):
        if type(config[key]) is not int or config[key] <= 0:
            raise ValueError(f"{key} 必须为正整数")
    if type(config["temperature"]) not in (int, float) or not 0 <= config["temperature"] <= 2:
        raise ValueError("temperature 范围为 0 到 2")
    return config
