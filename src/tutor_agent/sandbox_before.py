"""通过受限 Docker 容器执行待测 Python 代码。"""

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
    """在隔离的 Docker 容器中执行 Python 代码，并返回执行结果摘要。

    执行链路为：准备临时脚本 -> 组装安全限制 -> docker run 执行 ->
    按退出码判定结果；超时路径会额外尝试强制删除容器。
    """

    container_name = f"tutor-test-{uuid.uuid4().hex[:12]}"

    with tempfile.TemporaryDirectory() as temp_dir:
        # 先把待执行代码落盘，随后以只读 bind mount 的方式提供给容器。
        temp_path = Path(temp_dir)
        code_path = temp_path / "solution.py"

        code_path.write_text(code, encoding="utf-8")

        command = [
            "docker", "run",
            "--rm",
            "--pull=never",
            "--name", container_name,

            # 禁止网络访问，避免被测代码访问外部服务。
            "--network", "none",

            # 限制内存、交换内存、CPU 和进程数，降低资源耗尽风险。
            "--memory=256m",
            "--memory-swap=256m",
            "--cpus=1",
            "--pids-limit=64",

            # 使用只读根文件系统、删除 Linux capabilities、禁止提权并以非 root 用户运行。
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",

            # 仅提供受限的 /tmp 临时可写空间，且禁止执行文件和设置 suid。
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",

            # 将临时代码目录以只读方式挂载到容器内的 /workspace。
            "--mount",
            f"type=bind,source={temp_path.resolve()},target=/workspace,readonly",

            "--workdir", "/workspace",

            # 指定工作目录，并禁止 Python 写入 .pyc 文件。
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

            # 退出码 0 表示用户代码正常结束。
            if result.returncode == 0:
                status = "success"
            elif result.returncode in (125, 126, 127):
                # 125 通常表示 Docker run 本身失败；126/127 表示命令不可执行或不存在，
                # 这些都属于容器/运行环境问题，而不是用户代码的运行时错误。
                status = "infrastructure_error"
            else:
                # 其他非零退出码来自容器内 Python 进程，判定为用户代码运行时错误。
                status = "runtime_error"

            return {
                "status": status,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "execution_time": elapsed,
            }

        except subprocess.TimeoutExpired:
            # 执行超时：尝试强制删除容器，清理命令自身最多等待 10 秒。
            try:
                cleanup = subprocess.run(
                    ["docker", "rm", "-f", container_name],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )

            except subprocess.TimeoutExpired:
                # 清理命令也超时，容器状态无法确认，升级为基础设施错误。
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
            # 宿主机找不到 Docker 可执行文件，与容器内代码无关。
            return {
                "status": "docker_unavailable",
                "returncode": None,
                "stdout": "",
                "stderr": "Docker command was not found.",
                "execution_time": None,
            }
