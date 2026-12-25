"""Live Docker checks using fixed trusted examples; no LLM API calls."""
from tutor_agent.sandbox import execute_python
from tutor_agent.schemas import load_task
from tutor_agent.config import PROJECT_ROOT, load_config
from tutor_agent.test_runner import evaluate_function


def main():
    cfg = load_config()
    opts = dict(image=cfg["sandbox_image"], max_output_bytes=cfg["max_output_bytes"])
    for name, code, expected, limit in [
        ("normal", "print(3)", "success", 10),
        ("timeout", "while True: pass", "timeout", 3),
        ("output_limit", "while True: print('x' * 8192)", "output_limit", 10),
        ("exit_125", "raise SystemExit(125)", "runtime_error", 10),
    ]:
        result = execute_python(code, timeout_seconds=limit, **opts)
        print(name, result["status"], result["returncode"],
              "oom=", result["oom"], "cleanup=", result["cleanup_error"])
        assert result["status"] == expected, result["stderr"][:300]
        assert result["cleanup_error"] is None
    task = load_task(PROJECT_ROOT / "data/dev/smoke_task.json")
    result = evaluate_function(task["canonical_solution"], task["function_name"],
                               task["test_cases"], **opts)
    print("reference tests", result["passed"], "/", result["total"])
    assert result["status"] == "success" and result["pass_rate"] == 1
    print("Live Docker checks passed.")


if __name__ == "__main__":
    main()
