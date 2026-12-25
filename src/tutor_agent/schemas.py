"""Validate the JSON task contract before a paid model request."""
import ast
import json
import keyword
import math
from pathlib import Path


def is_json_value(value):
    if type(value) in (str, int, bool, type(None)):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is list:
        return all(is_json_value(x) for x in value)
    if type(value) is dict:
        return all(type(k) is str and is_json_value(v) for k, v in value.items())
    return False


def validate_test_cases(cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError("test_cases 必须为非空列表")
    seen = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("测试用例必须为对象")
        test_id = case.get("test_id")
        if not isinstance(test_id, str) or not test_id.strip() or test_id in seen:
            raise ValueError("test_id 必须非空且唯一")
        seen.add(test_id)
        if case.get("visibility", "hidden") not in ("feedback", "hidden"):
            raise ValueError(f"{test_id}: visibility 必须为 feedback 或 hidden")
        if not isinstance(case.get("args"), list):
            raise ValueError(f"{test_id}: args 必须为列表")
        if not isinstance(case.get("kwargs", {}), dict):
            raise ValueError(f"{test_id}: kwargs 必须为字典")
        if "expected" not in case or not all(is_json_value(v) for v in
                (case["args"], case.get("kwargs", {}), case["expected"])):
            raise ValueError(f"{test_id}: 输入或期望输出不符合 JSON 类型约束")


def validate_task(task):
    if not isinstance(task, dict):
        raise ValueError("题目必须为 JSON 对象")
    for key in ("task_id", "title", "description", "function_name",
                "function_signature", "canonical_solution", "source", "difficulty"):
        if not isinstance(task.get(key), str) or not task[key].strip():
            raise ValueError(f"{key} 必须为非空字符串")
    name = task["function_name"]
    if not name.isidentifier() or keyword.iskeyword(name):
        raise ValueError("function_name 必须为 Python 标识符")
    try:
        tree = ast.parse(task["function_signature"] + "\n    pass")
    except SyntaxError as exc:
        raise ValueError("function_signature 不是有效的函数签名") from exc
    if (len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef)
            or tree.body[0].name != name or tree.body[0].decorator_list):
        raise ValueError("function_signature 必须定义指定的同步函数")
    if task["difficulty"] not in ("easy", "medium", "hard"):
        raise ValueError("difficulty 必须为 easy / medium / hard")
    for key in ("requirements", "knowledge_tags", "error_type_expected"):
        if not isinstance(task.get(key), list) or not all(
                isinstance(v, str) and v.strip() for v in task[key]):
            raise ValueError(f"{key} 必须为字符串列表")
    validate_test_cases(task.get("test_cases"))
    return task


def load_task(path):
    return validate_task(json.loads(Path(path).read_text(encoding="utf-8-sig")))
