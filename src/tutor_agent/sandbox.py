
import subprocess
import tempfile
import time
import uuid

from pathlib import Path

SANDBOX_IMAGE = "python:3.11-slim"

def execute_python(
    code: str,
    timeout_seconds: int = 10,
) -> dict:
    """
    在 Docker 容器中执行 Python 代码。

    参数：
        code: 待执行的 Python 源代码
        timeout_seconds: 最大执行时间

    返回：
        包含执行状态、退出码、标准输出、
        错误输出和运行时间的字典。
    """

    container_name = f"tutor-test-{uuid.uuid4().hex[:12]}"

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        code_path = temp_path / "solution.py"

        # 将待执行代码写入临时目录
        code_path.write_text(code, encoding="utf-8")

        command = [
            "docker", "run",
            "--rm",
            "--pull=never",
            "--name", container_name,

            # 隔离网络
            "--network", "none",

            # 资源限制
            "--memory=256m",
            "--memory-swap=256m",
            "--cpus=1",
            "--pids-limit=64",

            # 限制容器权限
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",

            # 提供有限的临时可写空间
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",

            # 将代码目录以只读方式挂载进容器
            "--mount",
            f"type=bind,source={temp_path.resolve()},target=/workspace,readonly",

            "--workdir", "/workspace",

            # 指定运行环境
            "--env", "PYTHONDONTWRITEBYTECODE=1",

            SANDBOX_IMAGE,
            "python", "-I", "-B", "/workspace/solution.py",
        ]

        start_time = time.perf_counter()

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
                check=False,
            )

            elapsed = time.perf_counter() - start_time

            if result.returncode == 0:
                status = "success"
            elif result.returncode in (125, 126, 127):
                status = "infrastructure_error"
            else:
                status = "runtime_error"

            return {
                "status": status,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "execution_time": elapsed,
            }

        except subprocess.TimeoutExpired:
            # 超时:尝试清理容器，清理命令本身设置 10s 有界等待
            try:
                cleanup = subprocess.run(
                    ["docker", "rm", "-f", container_name],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
            
            except subprocess.TimeoutExpired:
                # 清理命令也超时
                return {
                    "status": "infrastructure_error",
                    "returncode": None,
                    "stdout": "",
                    "stderr": "Container cleanup timed out.",
                    "execution_time": time.perf_counter() - start_time,
                }
            

            elapsed = time.perf_counter() - start_time

            return {
                "status": "timeout",
                "returncode": None,
                "stdout": "",
                "stderr": "Execution timed out.",
                "execution_time": elapsed,
            }

        except FileNotFoundError:
            return {
                "status": "docker_unavailable",
                "returncode": None,
                "stdout": "",
                "stderr": "Docker command was not found.",
                "execution_time": None,
            }
