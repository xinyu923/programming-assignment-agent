
import json
import uuid

from datetime import datetime, timezone
from pathlib import Path


# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 原始实验日志目录
LOG_DIR = PROJECT_ROOT / "results" / "raw_logs"


def save_experiment_result(
    record: dict,
    filename: str = "single_task_baseline.jsonl",
) -> Path:
    """
    将一条实验记录追加保存到 JSONL 文件。

    参数：
        record: 实验结果字典
        filename: 日志文件名

    返回：
        日志文件的完整路径
    """

    if not isinstance(record, dict):
        raise TypeError("record 必须是字典")

    # 创建日志目录
    LOG_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # 补充实验唯一编号
    record = record.copy()

    record.setdefault(
        "run_id",
        str(uuid.uuid4()),
    )

    # 记录 UTC 时间
    record.setdefault(
        "timestamp",
        datetime.now(timezone.utc).isoformat(),
    )

    # 日志文件路径
    log_path = LOG_DIR / filename

    # 追加写入一行 JSON
    with log_path.open(
        "a",
        encoding="utf-8",
    ) as file:
        file.write(
            json.dumps(
                record,
                ensure_ascii=False,
            )
        )
        file.write("\n")

        file.flush()

    return log_path
