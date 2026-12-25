
import json
import math

from tutor_agent.sandbox import execute_python


# 当前支持的 JSON 数据类型
def is_json_value(value):
    if type(value) in (str, int, bool, type(None)):
        return True

    if type(value) is float:
        return math.isfinite(value)

    if type(value) is list:
        return all(is_json_value(item) for item in value)

    if type(value) is dict:
        return all(
            type(key) is str and is_json_value(item)
            for key, item in value.items()
        )

    return False


# 宿主机中的严格比较函数
def values_equal(actual, expected):
    if type(actual) is not type(expected):
        return False

    if isinstance(actual, list):
        return (
            len(actual) == len(expected)
            and all(
                values_equal(a, b)
                for a, b in zip(actual, expected)
            )
        )

    if isinstance(actual, dict):
        return (
            actual.keys() == expected.keys()
            and all(
                values_equal(actual[key], expected[key])
                for key in actual
            )
        )

    return actual == expected


def build_test_script(code, function_name, case):
    """
    构造单个测试的容器执行脚本。

    注意：payload 不包含 expected。
    """

    payload = {
        "code": code,
        "function_name": function_name,
        "args": case.get("args", []),
        "kwargs": case.get("kwargs", {}),
    }

    payload_json = json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
    )

    return f'''
import json
import math
import sys
import traceback
from contextlib import redirect_stdout

payload = json.loads({payload_json!r})


def valid_json(value):
    if type(value) in (str, int, bool, type(None)):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is list:
        return all(valid_json(x) for x in value)
    if type(value) is dict:
        return all(
            type(k) is str and valid_json(v)
            for k, v in value.items()
        )
    return False


# 阶段一：编译检查
try:
    compiled = compile(
        payload["code"],
        "<generated_code>",
        "exec",
    )

except SyntaxError as exc:
    result = {{
        "status": "syntax_error",
        "error_type": type(exc).__name__,
        "error_message": exc.msg,
        "line_number": exc.lineno,
    }}

else:
    # 阶段二：加载并执行函数
    try:
        namespace = {{}}

        # 将普通 print 输出重定向到 stderr
        with redirect_stdout(sys.stderr):
            exec(compiled, namespace)

            function = namespace.get(
                payload["function_name"]
            )

            if not callable(function):
                result = {{
                    "status": "missing_function",
                    "error_message": "目标函数不存在",
                }}

            else:
                actual = function(
                    *payload["args"],
                    **payload["kwargs"],
                )

                if not valid_json(actual):
                    result = {{
                        "status": "invalid_output",
                        "error_message": "返回值超出支持的类型范围",
                    }}

                else:
                    result = {{
                        "status": "executed",
                        "actual": actual,
                    }}

    except BaseException as exc:
        frames = traceback.extract_tb(exc.__traceback__)

        candidate_frames = [
            frame for frame in frames
            if frame.filename == "<generated_code>"
        ]

        result = {{
            "status": "runtime_error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "line_number": (
                candidate_frames[-1].lineno
                if candidate_frames else None
            ),
        }}

print(json.dumps(result, ensure_ascii=True, allow_nan=False))
'''


def evaluate_function(
    code: str,
    function_name: str,
    test_cases: list[dict],
    timeout_seconds: int = 10,
) -> dict:

    if not test_cases:
        raise ValueError("测试用例不能为空")

    # 在任何代码执行前检查测试数据
    for case in test_cases:
        if not isinstance(case.get("args", []), list):
            raise ValueError("args 必须为列表")

        if not isinstance(case.get("kwargs", {}), dict):
            raise ValueError("kwargs 必须为字典")

        if "expected" not in case:
            raise ValueError("测试缺少 expected")

        if not all(
            is_json_value(value)
            for value in (
                case.get("args", []),
                case.get("kwargs", {}),
                case["expected"],
            )
        ):
            raise ValueError("测试包含不支持的数据类型")

    details = []
    total_time = 0.0
    infra_failed = False

    # 每个测试用例独立执行
    for index, case in enumerate(test_cases):

        expected = case["expected"]

        script = build_test_script(
            code,
            function_name,
            case,
        )

        execution = execute_python(
            script,
            timeout_seconds=timeout_seconds,
        )

        elapsed = execution.get("execution_time")
        total_time += elapsed or 0.0

        item = {
            "test_id": case.get("test_id", f"T{index + 1}"),
            "passed": False,
            "status": execution["status"],
            "actual": None,
            "expected": expected,
            "error_type": None,
            "error_message": None,
            "line_number": None,
            "execution": execution,
        }

        if execution["status"] == "success":
            try:
                returned = json.loads(execution["stdout"])

                if not isinstance(returned, dict):
                    raise ValueError("返回结果必须为 JSON 对象")

                result_status = returned["status"]

                if result_status == "executed":
                    actual = returned["actual"]

                    if not is_json_value(actual):
                        raise ValueError("无效的实际输出")

                    passed = values_equal(actual, expected)

                    item.update({
                        "actual": actual,
                        "passed": passed,
                        "status": (
                            "passed" if passed
                            else "wrong_answer"
                        ),
                    })

                elif result_status in (
                    "syntax_error",
                    "runtime_error",
                    "invalid_output",
                    "missing_function",
                ):
                    item.update({
                        "status": result_status,
                        "error_type": returned.get("error_type"),
                        "error_message": returned.get("error_message"),
                        "line_number": returned.get("line_number"),
                    })

                else:
                    raise ValueError("未知的执行结果状态")

            except (ValueError, KeyError, TypeError) as exc:
                item["status"] = "harness_error"
                item["error_message"] = str(exc)
                infra_failed = True

        elif execution["status"] in (
            "docker_unavailable",
            "infrastructure_error",
        ):
            item["error_message"] = execution.get("stderr")
            infra_failed = True

        else:
            item["error_message"] = execution.get("stderr")

        details.append(item)

    passed = sum(item["passed"] for item in details)
    total = len(test_cases)

    return {
        "status": (
            "infrastructure_error" if infra_failed
            else "success"
        ),
        "passed": passed,
        "total": total,
        "pass_rate": (
            None if infra_failed else passed / total
        ),
        "details": details,
        "execution": {
            "execution_time": total_time,
        },
    }
