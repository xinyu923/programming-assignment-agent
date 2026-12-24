
import json

from tutor_agent.sandbox import execute_python


def evaluate_function(
    code: str,
    function_name: str,
    test_cases: list[dict],
) -> dict:
    """
    在 Docker 沙箱中执行模型生成的函数，
    并使用独立测试用例评价其正确性。
    """

    # 将测试数据序列化，供沙箱内的测试程序读取
    payload = {
        "code": code,
        "function_name": function_name,
        "test_cases": test_cases,
    }

    payload_json = json.dumps(
        payload,
        ensure_ascii=False,
    )

    # 生成测试执行程序
    test_script = f'''
import json as _json

payload = _json.loads({payload_json!r})

results = []

try:
    namespace = {{}}

    exec(
        compile(
            payload["code"],
            "<generated_code>",
            "exec"
        ),
        namespace
    )

    function = namespace.get(payload["function_name"])

    if not callable(function):
        raise TypeError(
            "目标函数不存在或不可调用"
        )

    for index, case in enumerate(
        payload["test_cases"]
    ):
        try:
            actual = function(
                *case.get("args", []),
                **case.get("kwargs", {{}})
            )

            expected = case["expected"]

            passed = (
                type(actual) is type(expected)
                and actual == expected
            )

            results.append({{
                "test_id": case.get(
                    "test_id",
                    f"T{{index + 1}}"
                ),
                "passed": passed,
                "actual": repr(actual),
                "expected": repr(expected),
                "error": None
            }})

        except Exception as exc:
            results.append({{
                "test_id": case.get(
                    "test_id",
                    f"T{{index + 1}}"
                ),
                "passed": False,
                "actual": None,
                "expected": repr(case.get("expected")),
                "error": str(exc)
            }})

except Exception as exc:
    results.append({{
        "test_id": "SETUP",
        "passed": False,
        "actual": None,
        "expected": None,
        "error": str(exc)
    }})

print("__TEST_RESULT__" + _json.dumps(results))
'''

    # 交给 Docker 沙箱执行
    execution = execute_python(test_script)

    # 沙箱本身无法正常运行时，返回执行错误
    if execution["status"] != "success":
        return {
            "status": execution["status"],
            "passed": 0,
            "total": len(test_cases),
            "pass_rate": 0.0,
            "details": [],
            "execution": execution,
        }

    # 从标准输出中提取测试结果
    marker = "__TEST_RESULT__"

    result_line = next(
        (
            line[len(marker):]
            for line in execution["stdout"].splitlines()
            if line.startswith(marker)
        ),
        None,
    )

    if result_line is None:
        return {
            "status": "test_harness_error",
            "passed": 0,
            "total": len(test_cases),
            "pass_rate": 0.0,
            "details": [],
            "execution": execution,
        }

    details = json.loads(result_line)

    passed = sum(
        1 for item in details
        if item["passed"]
    )

    total = len(test_cases)

    return {
        "status": "success",
        "passed": passed,
        "total": total,
        "pass_rate": passed / total if total else 0.0,
        "details": details,
        "execution": execution,
    }
