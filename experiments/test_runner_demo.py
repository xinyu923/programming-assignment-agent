
from tutor_agent.test_runner import evaluate_function


generated_code = """
def sum_even_numbers(numbers: list[int]) -> int:
    return sum(n for n in numbers if n % 2 == 0)
"""


test_cases = [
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
]


result = evaluate_function(
    code=generated_code,
    function_name="sum_even_numbers",
    test_cases=test_cases,
)

print("===== 单元测试结果 =====")
print("状态:", result["status"])
print("通过数量:", result["passed"])
print("测试总数:", result["total"])
print("通过率:", result["pass_rate"])

print("\n===== 详细结果 =====")

for item in result["details"]:
    print(item)
