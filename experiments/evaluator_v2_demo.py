
from tutor_agent.test_runner import evaluate_function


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
        "args": [[]],
        "expected": 0,
    },
]

examples = {
    "correct": """
def sum_even_numbers(numbers):
    return sum(n for n in numbers if n % 2 == 0)
""",

    "syntax_error": """
def sum_even_numbers(numbers)
    return 0
""",

    "runtime_error": """
def sum_even_numbers(numbers):
    return 1 / 0
""",

    "wrong_answer": """
def sum_even_numbers(numbers):
    return sum(numbers)
""",

    "boundary_error": """
def sum_even_numbers(numbers):
    if not numbers:
        return -1
    return sum(
        n for n in numbers
        if n % 2 == 0
    )
""",

    "missing_function": """
def another_function(numbers):
    return 0
""",
}


for name, code in examples.items():

    print("\n" + "=" * 50)
    print("测试场景:", name)

    result = evaluate_function(
        code=code,
        function_name="sum_even_numbers",
        test_cases=test_cases,
    )

    print(
        f"通过数量：{result['passed']}/{result['total']}"
    )
    print("评测状态:", result["status"])

    for item in result["details"]:
        print(
            item["test_id"],
            item["status"],
            item["error_type"],
            item["error_message"],
        )
