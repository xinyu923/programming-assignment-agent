
import json

from tutor_agent.logger import save_experiment_result


# 模拟一次单题 Baseline 的实验结果
record = {
    "task_id": "python_001",
    "condition": "no_feedback",
    "model": "deepseek-flash",

    "generated_code": (
        "def sum_even_numbers(numbers):\n"
        "    return sum(n for n in numbers if n % 2 == 0)"
    ),

    "execution_status": "success",

    "passed_tests": 5,
    "total_tests": 5,
    "pass_rate": 1.0,

    "input_tokens": 139,
    "output_tokens": 30,

    "generation_time": 1.25,
    "sandbox_wall_time": 4.04,
}


# 保存记录
log_path = save_experiment_result(record)

print("实验记录保存成功！")
print("文件路径:", log_path)


# 重新读取，验证 JSONL 是否有效
with log_path.open(
    "r",
    encoding="utf-8",
) as file:
    lines = file.readlines()

last_record = json.loads(lines[-1])

print("\n===== 读取到的实验记录 =====")
print(json.dumps(
    last_record,
    ensure_ascii=False,
    indent=4,
))
