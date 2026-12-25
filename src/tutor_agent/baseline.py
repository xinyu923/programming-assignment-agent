"""Orchestrate one generation, one evaluation, and one persisted record."""
import os
import time
import uuid
from datetime import datetime, timezone
from collections import Counter

from tutor_agent.config import PROJECT_ROOT, load_config
from tutor_agent.schemas import validate_task
from tutor_agent.generator import generate_code, PROMPT_VERSION
from tutor_agent.code_parser import extract_python_code
from tutor_agent.test_runner import evaluate_function
from tutor_agent.logger import save_experiment_result


def run_baseline(task: dict, config=None, manifest=None,
                 log_filename="single_task_v2.jsonl") -> dict:
    """
    运行一次单题无反馈 Baseline。

    流程：
    任务校验 + 正式实验前置校验
    -> 模型生成代码
    -> 提取 Python 代码（单独处理提取失败）
    -> 逐测试用例在 Docker 沙箱评测，统计各用例状态
    -> 填充指标、区分基础设施异常 / 候选错误 / 正常完成
    -> 保存结构化实验日志

    注意：
    本基线为 no_feedback 对照组，不会把执行错误、测试结果反馈给模型用于修复。
    增加了 manifest 版本清单、schema_version、正式实验强校验、输出脱敏、分 case 统计。
    """\

    # 校验任务结构是否符合规范
    validate_task(task)
    # 加载配置，外部传入 config 优先
    config = load_config() if config is None else config
    manifest = manifest or {}

    # ----------------------------------
    # 正式实验强约束：正式批次必须绑定干净代码版本 + 确定沙箱镜像 ID
    # 防止实验时代码未提交、镜像不确定，结果不可复现
    # ----------------------------------
    if config["experiment_stage"] == "formal" and (
            not manifest.get("git_commit") or manifest.get("git_dirty") is not False
            or not manifest.get("sandbox_image_id")):
        raise ValueError("正式运行必须关联有效的干净版本清单")
    start = time.perf_counter()

    # 初始化完整实验记录，包含版本、manifest、多阶段状态、各项指标
    record = {
        "schema_version": 2,
        "run_id": str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "manifest_id": manifest.get("manifest_id"),
        "experiment_stage": config["experiment_stage"],
        "task_id": task["task_id"], "condition": "no_feedback",
        "round": 0, "repair_rounds": 0,
        "model_requested": config["model"], "model": None, "response_id": None,
        "response_status": None, "prompt_version": PROMPT_VERSION,
        "system_prompt": None, "user_prompt": None,
        "generation_status": "not_started", "code_extraction_status": "not_started",
        "execution_status": "not_started", "test_status": "not_started",
        "pipeline_status": "running", "valid_evaluation": False,
        "raw_model_output": None, "generated_code": None,
        "input_tokens": None, "output_tokens": None, "total_tokens": None,
        "generation_time": None, "sandbox_wall_time": None, "test_execution_time": None,
        "passed_tests": None, "total_tests": len(task["test_cases"]),
        "pass_rate": None, "passed_all_tests": None, "pass_at_1": None,
        "test_details": [], "case_status_counts": {},
        "error_stage": None, "error_type": None, "error_message": None,
        "sandbox_image": manifest.get("sandbox_image_id", config["sandbox_image"]),
    }

    # 标记当前阶段，异常捕获时用来定位出错位置
    stage = "generation"
    try:
        print("[1/4] 调用模型生成代码")
        # ----------------------------------
        # 1. 调用大模型生成代码
        # ----------------------------------
        generation = generate_code(task, config)

        # 把模型返回的 meta、token、prompt 信息写入记录
        for key in ("model", "response_id", "response_status", "input_tokens",
                    "output_tokens", "total_tokens", "generation_time",
                    "prompt_version", "system_prompt", "user_prompt"):
            record[key] = generation.get(key)
        record["raw_model_output"] = generation["content"]

        # 模型返回状态校验：非完成/非不完整状态视为异常
        if generation.get("response_status") not in (None, "completed", "incomplete"):
            raise RuntimeError("模型服务未完成响应")
        record["generation_status"] = "success"

        # ----------------------------------
        # 2. 提取 Python 代码块
        # 单独 try：模型返回正常但是没有可用代码，属于可控失败，不算全局异常
        # ----------------------------------
        stage = "code_extraction"
        print("[2/4] 提取 Python 代码")
        try:
            code = extract_python_code(generation["content"])
        except ValueError as exc:
            # 提取失败：模型输出存在，但无法拿到可用代码
            record.update(code_extraction_status="invalid_output",
                          execution_status="not_run", test_status="not_run",
                          pipeline_status="completed", valid_evaluation=True,
                          passed_tests=0, pass_rate=0.0, passed_all_tests=False,
                          pass_at_1=0, error_stage=stage, error_type="invalid_output",
                          error_message=str(exc))
        else:
            # 提取成功，保存代码
            record.update(code_extraction_status="success", generated_code=code)
            print(code)

            # ----------------------------------
            # 3. 单元测试评测：逐测试用例在 Docker 沙箱运行
            # evaluate_function 内部会处理每个 case 的执行、对比结果
            # ----------------------------------
            stage = "unit_testing"
            print("[3/4] 逐测试调用 Docker，宿主机比较结果")
            test_start = time.perf_counter()
            result = evaluate_function(
                code, task["function_name"], task["test_cases"],
                timeout_seconds=config["timeout_seconds"],
                image=record["sandbox_image"], max_output_bytes=config["max_output_bytes"])

            # 统计各个测试用例状态（passed / wrong_answer / runtime_error …）
            counts = dict(Counter(item["status"] for item in result["details"]))
            valid = result["status"] == "success"

            # 判断：所有用例都正常跑完（只有通过 / 答案错误，没有基础设施报错）
            completed_execution = all(item["status"] in ("passed", "wrong_answer")
                                      for item in result["details"])

            # 填充评测结果，区分三类执行状态：
            # infrastructure_error：评测本身沙箱/协议异常
            # success：全部用例正常跑完（可能对或错）
            # candidate_error：部分用例执行异常（语法、运行时等）
            record.update(
                test_status=result["status"],
                execution_status=("infrastructure_error" if not valid else
                                  "success" if completed_execution else "candidate_error"),
                pipeline_status="completed" if valid else "error",
                valid_evaluation=valid,
                passed_tests=result["passed"], pass_rate=result["pass_rate"],
                test_details=result["details"], case_status_counts=counts,
                sandbox_wall_time=result["execution"]["execution_time"],
                test_execution_time=time.perf_counter() - test_start,
            )
            if valid:
                # 评测链路正常：全部用例通过才标记 pass_at_1 
                passed_all = result["passed"] == result["total"]
                record.update(passed_all_tests=passed_all, pass_at_1=int(passed_all))
            else:
                # 评测链路异常（沙箱、协议等），记录错误信息
                record.update(error_stage=stage, error_type="evaluation_unavailable",
                              error_message="查看 test_details 中的基础设施或协议异常")
    except Exception as exc:
        # 全局捕获流程意外异常
        message = str(exc)
        # 脱敏：如果消息里出现 API Key，替换为 [REDACTED]，防止日志泄露密钥
        key = os.getenv("DEEPSEEK_API_KEY")
        if key:
            message = message.replace(key, "[REDACTED]")
        record.update(pipeline_status="error", error_stage=stage,
                      error_type=type(exc).__name__, error_message=message)

        # 根据出错阶段标记对应状态
        if stage == "generation":
            record["generation_status"] = "error"
        elif stage == "code_extraction":
            record["code_extraction_status"] = "error"
        else:
            record["test_status"] = "error"

    # 记录整条链路端到端的总耗时
    record["end_to_end_time"] = time.perf_counter() - start

    # 区分保存目录：正式实验存 raw_logs，冒烟测试存 smoke_tests
    directory = PROJECT_ROOT / "results" / (
        "raw_logs" if config["experiment_stage"] == "formal" else "smoke_tests")

    # ----------------------------------
    # 4. 持久化实验记录
    # ----------------------------------
    print("[4/4] 保存实验记录")
    log_path = save_experiment_result(record, filename=log_filename, log_dir=directory)
    return {"record": record, "log_path": str(log_path)}