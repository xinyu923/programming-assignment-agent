
from tutor_agent.baseline import run_baseline


# ==========================================
# 1. 定义一道 Python 编程题
# ==========================================

task = {
    "task_id": "smoke_even_sum_001",

    "title": "计算整数列表中所有偶数的和",

    "description": (
        "给定一个整数列表，返回其中所有偶数的总和。"
    ),

    "function_name": "sum_even_numbers",

    "function_signature": (
        "def sum_even_numbers(numbers: list[int]) -> int:"
    ),

    "requirements": [
        "只计算偶数。",
        "负偶数也需要计算。",
        "0 视为偶数。",
        "如果列表为空，返回 0。",
        "函数名称和参数必须与题目要求一致。",
    ],

    # 测试用例由评测模块使用，不会发送给模型
    "test_cases": [
        {
            "test_id": "T1",
            "args": [[1, 2, 3, 4]],
            "expected": 6,
        },
        {
            "test_id": "T2",
            "args": [[-2, -3, 4]],
            "expected": 2,
        },
        {
            "test_id": "T3",
            "args": [[0, 1, 2]],
            "expected": 2,
        },
        {
            "test_id": "T4",
            "args": [[]],
            "expected": 0,
        },
        {
            "test_id": "T5",
            "args": [[1, 3, 5]],
            "expected": 0,
        },
    ],
}


# ==========================================
# 2. 运行单题无反馈 Baseline
# ==========================================

if __name__ == "__main__":

    print("=" * 60)
    print("开始运行单题无反馈 Baseline")
    print("=" * 60)

    result = run_baseline(task)

    record = result["record"]

    print("\n" + "=" * 60)
    print("本次实验总结")
    print("=" * 60)

    print("题目编号:", record["task_id"])
    print("实验条件:", record["condition"])
    print("流程状态:", record["pipeline_status"])
    print("执行状态:", record["execution_status"])
    print("测试状态:", record["test_status"])

    if record["pass_rate"] is not None:
        print(
            f"测试通过率：{record['pass_rate']:.2%}"
        )

    print(
        "是否通过全部测试:",
        record["passed_all_tests"],
    )

    print(
        "端到端耗时:",
        f"{record['end_to_end_time']:.3f} 秒",
    )

    print("实验日志:", result["log_path"])

    print("=" * 60)

    # 流程异常时返回非零退出码
    if record["pipeline_status"] != "completed":
        raise SystemExit(1)
