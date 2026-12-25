"""One container per test case. Expected values stay on the host."""
import json
from tutor_agent.schemas import is_json_value, validate_test_cases
from tutor_agent.sandbox import execute_python, SANDBOX_IMAGE

INFRA_STATUSES = {"docker_unavailable", "infrastructure_error", "harness_error"}
CANDIDATE_ERRORS = {"syntax_error", "runtime_error", "missing_function", "invalid_output"}
SANDBOX_FAILURES = {"runtime_error", "timeout", "oom", "output_limit"}


def values_equal(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(
            values_equal(a, b) for a, b in zip(actual, expected))
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(
            values_equal(actual[k], expected[k]) for k in actual)
    return actual == expected


def build_test_script(code, function_name, case):
    # Only the current test input is serialized. No expected/reference solution.
    payload = {"code": code, "function_name": function_name,
               "args": case["args"], "kwargs": case.get("kwargs", {})}
    payload_json = json.dumps(payload, ensure_ascii=True, allow_nan=False)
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
        return all(type(k) is str and valid_json(v) for k, v in value.items())
    return False


try:
    compiled = compile(payload["code"], "<generated_code>", "exec")
except SyntaxError as exc:
    result = {{
        "status": "syntax_error",
        "error_type": type(exc).__name__,
        "error_message": exc.msg,
        "line_number": exc.lineno,
    }}
else:
    try:
        namespace = {{}}
        with redirect_stdout(sys.stderr):
            exec(compiled, namespace)
            function = namespace.get(payload["function_name"])
            if not callable(function):
                result = {{"status": "missing_function",
                           "error_message": "目标函数不存在或不可调用"}}
            else:
                actual = function(*payload["args"], **payload["kwargs"])
                if not valid_json(actual):
                    result = {{"status": "invalid_output",
                               "error_message": "返回值不属于支持的 JSON 类型"}}
                else:
                    result = {{"status": "executed", "actual": actual}}
    except BaseException as exc:
        frames = [f for f in traceback.extract_tb(exc.__traceback__)
                  if f.filename == "<generated_code>"]
        result = {{
            "status": "runtime_error",
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "line_number": frames[-1].lineno if frames else None,
        }}

print(json.dumps(result, ensure_ascii=True, allow_nan=False))
'''


def evaluate_function(code: str, function_name: str, test_cases: list[dict],
                      timeout_seconds=10, image=SANDBOX_IMAGE, max_output_bytes=65536):
    validate_test_cases(test_cases)
    details = []
    total_time = 0.0
    for case in test_cases:
        expected = case["expected"]
        execution = execute_python(
            build_test_script(code, function_name, case),
            timeout_seconds=timeout_seconds, image=image, max_output_bytes=max_output_bytes)
        total_time += execution.get("execution_time") or 0.0
        item = {
            "test_id": case["test_id"],
            "category": case.get("category"), "visibility": case.get("visibility", "hidden"),
            "args": case["args"], "kwargs": case.get("kwargs", {}),
            "passed": False, "status": execution["status"],
            "actual": None, "expected": expected,
            "error_type": None, "error_message": None, "line_number": None,
            "execution": execution,
        }
        if execution["status"] == "success":
            try:
                returned = json.loads(execution["stdout"])
                if not isinstance(returned, dict):
                    raise ValueError("返回结果必须为 JSON 对象")
                status = returned["status"]
                if status == "executed":
                    actual = returned["actual"]
                    if not is_json_value(actual):
                        raise ValueError("无效的实际输出")
                    passed = values_equal(actual, expected)
                    item.update(actual=actual, passed=passed,
                                status="passed" if passed else "wrong_answer")
                elif status in CANDIDATE_ERRORS:
                    item.update(status=status, error_type=returned.get("error_type"),
                                error_message=returned.get("error_message"),
                                line_number=returned.get("line_number"))
                else:
                    raise ValueError("未知的容器返回状态")
            except (ValueError, KeyError, TypeError, RecursionError) as exc:
                # Ambiguous protocol failure: do not silently score it as wrong.
                item.update(status="harness_error", error_message=str(exc), passed=None)
        elif execution["status"] in SANDBOX_FAILURES:
            item["error_message"] = execution.get("stderr")
        elif execution["status"] in INFRA_STATUSES:
            item.update(passed=None, error_message=execution.get("stderr"))
        else:
            item.update(status="harness_error", passed=None, error_message="未知沙箱状态")
        details.append(item)
        # A broken infrastructure invalidates the whole task; avoid more bad calls.
        if item["status"] in INFRA_STATUSES:
            break
    valid = len(details) == len(test_cases) and not any(
        item["status"] in INFRA_STATUSES for item in details)
    observed_passed = sum(item["passed"] is True for item in details)
    return {
        "status": "success" if valid else "infrastructure_error",
        "passed": observed_passed if valid else None,
        "observed_passed": observed_passed,
        "total": len(test_cases),
        "pass_rate": observed_passed / len(test_cases) if valid else None,
        "details": details,
        "execution": {"execution_time": total_time},
    }
