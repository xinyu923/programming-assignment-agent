
"""Run one JSON task using an explicit config and a linked manifest."""
import argparse
from pathlib import Path

from tutor_agent.baseline import run_baseline
from tutor_agent.config import PROJECT_ROOT, load_config
from tutor_agent.manifest import create_manifest
from tutor_agent.schemas import load_task


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", type=Path, default=PROJECT_ROOT / "data/dev/smoke_task.json")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "configs/baseline.json")
    args = parser.parse_args()

    config = load_config(args.config)
    task = load_task(args.task)
    if config["experiment_stage"] == "formal":
        raise ValueError("单题入口仅用于开发；正式批量入口待数据集冻结后实现")
    manifest, path = create_manifest(config, args.task, args.config)
    print("运行清单:", path)
    result = run_baseline(task, config, manifest=manifest)
    record = result["record"]
    print("\n===== Baseline V2 =====")
    print("任务:", record["task_id"], "流程:", record["pipeline_status"])
    print("评测有效:", record["valid_evaluation"], "状态:", record["test_status"])
    for item in record["test_details"]:
        print(item["test_id"], item["status"], item["actual"], item["expected"])
    print("测试通过数:", record["passed_tests"], "/", record["total_tests"])
    print("通过率:", record["pass_rate"], "pass_at_1:", record["pass_at_1"])
    print("Token:", record["input_tokens"], record["output_tokens"])
    print("端到端耗时:", record["end_to_end_time"])
    print("日志:", result["log_path"])
    return 0 if record["valid_evaluation"] else 1


if __name__ == "__main__":
    raise SystemExit(main())