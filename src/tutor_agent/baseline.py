
import time

from tutor_agent.generator import generate_code
from tutor_agent.code_parser import extract_python_code
from tutor_agent.sandbox import execute_python
from tutor_agent.test_runner import evaluate_function
from tutor_agent.logger import save_experiment_result


def run_baseline(
    task: dict,
    log_filename: str = "single_task_smoke_runs.jsonl",
) -> dict:
    """
    运行一次单题无反馈 Baseline。

    流程：
        模型生成
        -> 代码提取
        -> Docker 执行
        -> 单元测试
        -> 保存实验日志

    注意：
        本函数不会把执行错误或测试结果反馈给模型。
    """

    start_time = time.perf_counter()

    task_id = task["task_id"]

    # 初始化实验记录
    record = {
        "experiment_stage": "engineering_smoke_test",
        "task_id": task_id,
        "condition": "no_feedback",

        "model": None,
        "response_id": None,

        "generation_status": "not_started",
        "code_extraction_status": "not_started",
        "execution_status": "not_started",
        "test_status": "not_started",
        "pipeline_status": "running",

        "raw_model_output": None,
        "generated_code": None,

        "input_tokens": 0,
        "output_tokens": 0,
        "generation_time": None,

        "sandbox_wall_time": None,
        "test_execution_time": None,

        "passed_tests": None,
        "total_tests": len(task.get("test_cases", [])),
        "pass_rate": None,

        "passed_all_tests": None,
        "pass_at_1": None,

        "execution_result": None,
        "test_details": [],

        "error_stage": None,
        "error_type": None,
        "error_message": None,
    }

    # 当前执行阶段，用于定位异常
    current_stage = "generation"

    try:
        # ----------------------------------
        # 1. 调用模型生成代码
        # ----------------------------------

        print("\n[1/5] 正在调用 DeepSeek 生成代码...")

        generation = generate_code(task)

        record.update({
            "generation_status": "success",
            "model": generation["model"],
            "response_id": generation["response_id"],
            "raw_model_output": generation["content"],
            "input_tokens": generation["input_tokens"],
            "output_tokens": generation["output_tokens"],
            "generation_time": generation["generation_time"],
        })

        print("模型生成成功。")
        print(
            f"Token 使用量：输入 {generation['input_tokens']}，"
            f"输出 {generation['output_tokens']}"
        )

        # ----------------------------------
        # 2. 提取 Python 代码
        # ----------------------------------

        current_stage = "code_extraction"

        print("\n[2/5] 正在提取 Python 代码...")

        code = extract_python_code(
            generation["content"]
        )

        record.update({
            "code_extraction_status": "success",
            "generated_code": code,
        })

        print("代码提取成功。")
        print("-" * 50)
        print(code)
        print("-" * 50)

        # ----------------------------------
        # 3. Docker 沙箱执行
        # ----------------------------------

        current_stage = "sandbox_execution"

        print("\n[3/5] 正在 Docker 沙箱中执行代码...")

        execution = execute_python(
            code,
            timeout_seconds=10,
        )

        record.update({
            "execution_status": execution["status"],
            "sandbox_wall_time": execution["execution_time"],
            "execution_result": execution,
        })

        print("沙箱执行状态:", execution["status"])

        if execution["stdout"]:
            print("标准输出:")
            print(execution["stdout"])

        if execution["stderr"]:
            print("错误输出:")
            print(execution["stderr"])

        # ----------------------------------
        # 4. 单元测试
        # ----------------------------------

        if execution["status"] == "success":

            current_stage = "unit_testing"

            print("\n[4/5] 正在执行单元测试...")

            test_result = evaluate_function(
                code=code,
                function_name=task["function_name"],
                test_cases=task["test_cases"],
            )

            test_execution = test_result.get("execution") or {}

            record.update({
                "test_status": test_result["status"],
                "passed_tests": test_result["passed"],
                "total_tests": test_result["total"],
                "pass_rate": test_result["pass_rate"],
                "test_details": test_result["details"],
                "test_execution_time": test_execution.get(
                    "execution_time"
                ),
            })

            print(
                f"测试通过数量：{test_result['passed']}"
                f"/{test_result['total']}"
            )

            print(
                f"测试通过率：{test_result['pass_rate']:.2%}"
            )

            for item in test_result["details"]:
                print(item)

            # 所有测试都通过，才判定题目通过
            passed_all = (
                test_result["status"] == "success"
                and test_result["total"] > 0
                and test_result["passed"] == test_result["total"]
            )

            record["passed_all_tests"] = passed_all
            record["pass_at_1"] = 1 if passed_all else 0

        else:
            # 程序执行失败，不再进入测试环节
            record["test_status"] = "not_run_execution_failed"
            record["passed_all_tests"] = False
            record["pass_at_1"] = 0

            print("\n程序执行失败，跳过单元测试。")

        record["pipeline_status"] = "completed"

    except Exception as exc:

        # 发生异常时，保存出错阶段和异常信息
        record.update({
            "pipeline_status": "error",
            "error_stage": current_stage,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        })

        if current_stage == "generation":
            record["generation_status"] = "error"

        elif current_stage == "code_extraction":
            record["code_extraction_status"] = "error"

        elif current_stage == "sandbox_execution":
            record["execution_status"] = "error"

        elif current_stage == "unit_testing":
            record["test_status"] = "error"

        print(
            f"\n实验流程发生异常：{current_stage}"
        )
        print(f"{type(exc).__name__}: {exc}")

    # ----------------------------------
    # 5. 保存实验记录
    # ----------------------------------

    record["end_to_end_time"] = (
        time.perf_counter() - start_time
    )

    print("\n[5/5] 正在保存实验记录...")

    log_path = save_experiment_result(
        record,
        filename=log_filename,
    )

    print("实验记录保存成功:")
    print(log_path)

    return {
        "record": record,
        "log_path": str(log_path),
    }
