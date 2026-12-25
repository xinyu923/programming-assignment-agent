"""Offline unit tests: no network and no Docker required."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from tutor_agent.code_parser import extract_python_code
from tutor_agent.config import PROJECT_ROOT
from tutor_agent.generator import build_prompt
from tutor_agent.schemas import load_task, validate_task
from tutor_agent.test_runner import build_test_script, evaluate_function, values_equal
from tutor_agent.baseline import run_baseline
from tutor_agent.logger import save_experiment_result
from tutor_agent.sandbox import execute_python

TASK = PROJECT_ROOT / "data/dev/smoke_task.json"


def execution(result, status="success"):
    return {"status": status, "stdout": json.dumps(result), "stderr": "",
            "execution_time": 0.1, "returncode": 0}


class TestParserAndSchema(unittest.TestCase):
    def test_plain_and_fenced(self):
        code = "def f(x):\n    return x"
        fence = chr(96) * 3
        self.assertEqual(extract_python_code(code), code)
        self.assertEqual(extract_python_code("说明\n" + fence + "python\n" + code + "\n" + fence), code)

    def test_preserve_bad_indentation(self):
        self.assertEqual(extract_python_code("  def f():\n    pass"), "  def f():\n    pass")

    def test_empty(self):
        with self.assertRaises(ValueError):
            extract_python_code("")

    def test_invalid_task(self):
        task = load_task(TASK)
        task["test_cases"] = []
        with self.assertRaises(ValueError):
            validate_task(task)

    def test_no_expected_or_reference_in_prompt(self):
        task = load_task(TASK)
        task["canonical_solution"] = "REFERENCE_SENTINEL_XYZ"
        task["test_cases"][0]["expected"] = "EXPECTED_SENTINEL_XYZ"
        prompt = build_prompt(task)
        self.assertNotIn("REFERENCE_SENTINEL_XYZ", prompt)
        self.assertNotIn("EXPECTED_SENTINEL_XYZ", prompt)


class TestEvaluator(unittest.TestCase):
    def test_expected_never_in_script(self):
        script = build_test_script("def f(x): return x", "f",
                                   {"test_id": "T", "args": [3], "expected": "SECRET_EXPECTED_XYZ"})
        self.assertNotIn("SECRET_EXPECTED_XYZ", script)

    def test_strict_nested_types(self):
        self.assertFalse(values_equal([True], [1]))
        self.assertFalse(values_equal({"x": 1}, {"x": 1.0}))
        self.assertTrue(values_equal({"x": [1]}, {"x": [1]}))

    @patch("tutor_agent.test_runner.execute_python")
    def test_pass_and_wrong_answer(self, run):
        run.side_effect = [execution({"status": "executed", "actual": 2}),
                           execution({"status": "executed", "actual": 0})]
        cases = [{"test_id": "T1", "args": [1], "expected": 2},
                 {"test_id": "T2", "args": [4], "expected": 5}]
        result = evaluate_function("def f(x): return x+1", "f", cases)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(result["pass_rate"], 0.5)
        self.assertEqual(result["details"][1]["status"], "wrong_answer")

    @patch("tutor_agent.test_runner.execute_python")
    def test_syntax_and_runtime_are_valid_failures(self, run):
        cases = [{"test_id": "T", "args": [1], "expected": 2}]
        for status in ("syntax_error", "runtime_error", "missing_function", "invalid_output"):
            run.return_value = execution({"status": status, "error_type": "ExampleError"})
            result = evaluate_function("bad", "f", cases)
            self.assertEqual(result["status"], "success")
            self.assertEqual(result["passed"], 0)
            self.assertEqual(result["details"][0]["status"], status)

    @patch("tutor_agent.test_runner.execute_python")
    def test_candidate_timeout_versus_infra(self, run):
        cases = [{"test_id": "T", "args": [1], "expected": 2}]
        run.return_value = execution({}, status="timeout")
        self.assertEqual(evaluate_function("bad", "f", cases)["pass_rate"], 0)
        run.return_value = execution({}, status="docker_unavailable")
        self.assertIsNone(evaluate_function("bad", "f", cases)["pass_rate"])

    @patch("tutor_agent.test_runner.execute_python")
    def test_invalid_protocol(self, run):
        run.return_value = execution("not an object")
        result = evaluate_function("bad", "f", [{"test_id": "T", "args": [], "expected": 1}])
        self.assertIsNone(result["pass_rate"])
        self.assertEqual(result["details"][0]["status"], "harness_error")


class TestSandboxStatus(unittest.TestCase):
    @patch("tutor_agent.sandbox._capture_limited")
    @patch("tutor_agent.sandbox.docker_command")
    def test_oom_from_inspect(self, docker, capture):
        docker.side_effect = [
            Mock(returncode=0, stdout="id", stderr=""),
            Mock(returncode=0, stdout=json.dumps({"OOMKilled": True, "ExitCode": 137,
                 "Error": "", "Status": "exited"}), stderr=""),
            Mock(returncode=0, stdout="", stderr=""),
        ]
        capture.return_value = (None, 137, "", "")
        self.assertEqual(execute_python("pass")["status"], "oom")
        self.assertEqual(docker.call_args_list[-1].args[0][:2], ["rm", "-f"])

    @patch("tutor_agent.sandbox._capture_limited")
    @patch("tutor_agent.sandbox.docker_command")
    def test_exit_125_is_candidate_failure_when_inspect_confirms(self, docker, capture):
        docker.side_effect = [
            Mock(returncode=0, stdout="id", stderr=""),
            Mock(returncode=0, stdout=json.dumps({"OOMKilled": False, "ExitCode": 125,
                 "Error": "", "Status": "exited"}), stderr=""),
            Mock(returncode=0, stdout="", stderr=""),
        ]
        capture.return_value = (None, 125, "", "")
        self.assertEqual(execute_python("pass")["status"], "runtime_error")

    @patch("tutor_agent.sandbox._capture_limited")
    @patch("tutor_agent.sandbox.docker_command")
    def test_cleanup_failure_is_infrastructure(self, docker, capture):
        docker.side_effect = [
            Mock(returncode=0, stdout="id", stderr=""),
            Mock(returncode=1, stdout="", stderr="unable to remove"),
        ]
        capture.return_value = ("timeout", None, "", "")
        self.assertEqual(execute_python("pass")["status"], "infrastructure_error")


class TestBaseline(unittest.TestCase):
    @patch("tutor_agent.baseline.save_experiment_result", return_value=Path("demo.jsonl"))
    @patch("tutor_agent.baseline.evaluate_function")
    @patch("tutor_agent.baseline.generate_code")
    def test_valid_failure_not_retry(self, generate, evaluate, save):
        generate.return_value = {"content": "def f(): pass", "response_status": "completed"}
        evaluate.return_value = {"status": "success", "passed": 0, "total": 5,
                                 "pass_rate": 0.0, "details": [{"status": "syntax_error"}] * 5,
                                 "execution": {"execution_time": 0.1}}
        record = run_baseline(load_task(TASK))["record"]
        self.assertEqual(record["pass_at_1"], 0)
        self.assertTrue(record["valid_evaluation"])
        generate.assert_called_once()
        evaluate.assert_called_once()

    @patch("tutor_agent.baseline.save_experiment_result", return_value=Path("demo.jsonl"))
    @patch("tutor_agent.baseline.evaluate_function")
    @patch("tutor_agent.baseline.generate_code")
    def test_infrastructure_has_null_score(self, generate, evaluate, save):
        generate.return_value = {"content": "def f(): pass", "response_status": "completed"}
        evaluate.return_value = {"status": "infrastructure_error", "passed": None, "total": 5,
                                 "pass_rate": None, "details": [{"status": "docker_unavailable"}],
                                 "execution": {"execution_time": 0.1}}
        record = run_baseline(load_task(TASK))["record"]
        self.assertIsNone(record["pass_at_1"])
        self.assertFalse(record["valid_evaluation"])

    @patch("tutor_agent.baseline.save_experiment_result", return_value=Path("demo.jsonl"))
    @patch("tutor_agent.baseline.evaluate_function")
    @patch("tutor_agent.baseline.generate_code")
    def test_empty_model_response_counted_as_candidate_failure(self, generate, evaluate, save):
        generate.return_value = {"content": "", "response_status": "completed"}
        record = run_baseline(load_task(TASK))["record"]
        self.assertEqual(record["pass_at_1"], 0)
        evaluate.assert_not_called()

    @patch("tutor_agent.baseline.save_experiment_result", return_value=Path("demo.jsonl"))
    @patch("tutor_agent.baseline.generate_code", side_effect=RuntimeError("API failed"))
    def test_api_failure_not_scored(self, generate, save):
        record = run_baseline(load_task(TASK))["record"]
        self.assertIsNone(record["pass_at_1"])
        self.assertFalse(record["valid_evaluation"])

    def test_logger_appends(self):
        with tempfile.TemporaryDirectory() as folder:
            path = save_experiment_result({"task_id": "X"}, log_dir=folder)
            save_experiment_result({"task_id": "X"}, log_dir=folder)
            first, second = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertNotEqual(first["run_id"], second["run_id"])


if __name__ == "__main__":
    unittest.main()