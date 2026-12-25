"""在受限 Docker 容器中执行小型、函数级 Python 代码。"""
import json
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

SANDBOX_IMAGE = "python:3.11-slim"
MEMORY = "256m"
CPU = "1"
PIDS = "64"


def docker_command(args, timeout=10):
    # 统一封装 Docker CLI 调用：不抛出非零退出码异常，由上层根据返回值判定错误类型。
    return subprocess.run(
        ["docker", *args], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )


def _capture_limited(command, timeout_seconds, max_output_bytes):
    """并发读取 stdout/stderr，并为每个输出流设置独立的字节上限。"""
    buffers = [bytearray(), bytearray()]
    exceeded = threading.Event()
    read_error = threading.Event()
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + timeout_seconds

    def drain(pipe, target):
        try:
            # 两个管道必须同时排空，避免子进程因某一侧管道写满而阻塞。
            while chunk := pipe.read1(8192):
                remaining = max_output_bytes - len(target)
                target.extend(chunk[:max(0, remaining)])
                if len(chunk) > remaining:
                    # 输出超限只记录状态；主线程随后负责终止 Docker CLI。
                    exceeded.set()
        except (OSError, ValueError):
            # 管道异常属于宿主机/Docker 调度层问题，而不是被测代码运行错误。
            read_error.set()

    threads = [threading.Thread(target=drain, args=(pipe, target), daemon=True)
               for pipe, target in zip((process.stdout, process.stderr), buffers)]
    for thread in threads:
        thread.start()
    state = None
    try:
        while process.poll() is None:
            if exceeded.is_set():
                # 防止无限输出耗尽宿主机资源，优先于普通超时判定。
                state = "output_limit"
                break
            if time.monotonic() >= deadline:
                # 这里只终止 Docker CLI；容器本身会在 finally 中统一强制删除。
                state = "timeout"
                break
            time.sleep(0.02)
    finally:
        if process.poll() is None:
            # Docker CLI 退出后，调用方仍会执行 docker rm -f 清理容器。
            process.kill()  # This stops the Docker CLI; caller also removes container.
        process.wait(timeout=5)
        for thread in threads:
            thread.join(timeout=5)
        # After the CLI exits the pipes should be at EOF.
        if any(t.is_alive() for t in threads) or read_error.is_set():
            # 线程未能收尾或读取失败，说明输出采集基础设施异常。
            state = "infrastructure_error"
        else:
            process.stdout.close()
            process.stderr.close()
    if exceeded.is_set() and state is None:
        state = "output_limit"
    return state, process.returncode, *(b.decode("utf-8", errors="replace") for b in buffers)


def execute_python(code: str, timeout_seconds: int = 10,
                   image: str = SANDBOX_IMAGE, max_output_bytes: int = 65536) -> dict:
    # 整体流程：写入临时代码 -> 创建受限容器 -> 启动并采集输出 -> inspect 判定结果 -> 清理容器。
    start = time.perf_counter()
    name = "tutor-test-" + uuid.uuid4().hex[:12]
    # 默认按基础设施错误初始化，只有完成对应阶段的可靠判定后才覆盖 status。
    result = {
        "status": "infrastructure_error", "returncode": None,
        "stdout": "", "stderr": "", "oom": None,
        "cleanup_error": None, "container_name": name,
        "execution_time": None,
    }
    created = False
    create_uncertain = False
    with tempfile.TemporaryDirectory() as temp_dir:
        # 容器仅以只读方式挂载该目录，被测代码不能修改宿主机文件。
        folder = Path(temp_dir).resolve()
        (folder / "solution.py").write_text(code, encoding="utf-8")
        try:
            # 先标记“创建结果不确定”：即使 docker create 在返回前中断，也要尝试 rm。
            create_uncertain = True
            create = docker_command([
                "create", "--name", name, "--pull=never", "--network=none",
                f"--memory={MEMORY}", f"--memory-swap={MEMORY}", f"--cpus={CPU}",
                f"--pids-limit={PIDS}", "--read-only", "--cap-drop=ALL",
                "--security-opt=no-new-privileges", "--user=65534:65534",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
                "--log-driver=none",
                "--mount", f"type=bind,source={folder},target=/workspace,readonly",
                "--workdir", "/workspace", image,
                "python", "-I", "-B", "-u", "/workspace/solution.py",
            ])
            create_uncertain = False
            if create.returncode != 0:
                # 容器未创建成功，保留 Docker 的 stderr；此时不把被测代码判为运行错误。
                result["stderr"] = create.stderr
            else:
                created = True
                # attach 过程负责采集输出，并先处理输出超限和执行超时。
                state, cli_exit, stdout, stderr = _capture_limited(
                    ["docker", "start", "-a", name], timeout_seconds, max_output_bytes
                )
                result.update(stdout=stdout, stderr=stderr)
                if state is not None:
                    # 采集阶段已经给出明确结果：output_limit、timeout 或 infrastructure_error。
                    result["status"] = state
                else:
                    # 采集正常结束后，以容器自身状态为准，区分 OOM、异常退出和用户代码报错。
                    inspect = docker_command(["inspect", "--format", "{{json .State}}", name])
                    if inspect.returncode != 0:
                        # 无法读取容器状态，无法可靠判断用户代码结果，按基础设施问题处理。
                        result["stderr"] += "\n" + inspect.stderr
                    else:
                        info = json.loads(inspect.stdout)
                        result["oom"] = bool(info["OOMKilled"])
                        result["returncode"] = info["ExitCode"]
                        if info["OOMKilled"]:
                            # OOM 是容器资源限制触发，不归类为普通 runtime_error。
                            result["status"] = "oom"
                        elif info.get("Error") or info.get("Status") != "exited":
                            # 容器未正常退出或 Docker 记录了错误，同样属于执行基础设施异常。
                            result["stderr"] += "\n" + str(info.get("Error") or "Container did not exit normally")
                        elif cli_exit != 0 and info["ExitCode"] == 0:
                            # 容器内程序成功，但 Docker attach 失败，不能误判为用户代码失败。
                            result["stderr"] += "\nDocker attach failed."
                        else:
                            # 只有容器正常退出且 attach 正常时，才依据退出码判定成功或运行时错误。
                            result["status"] = "success" if info["ExitCode"] == 0 else "runtime_error"
        except FileNotFoundError:
            # 宿主机找不到 Docker 可执行文件，与容器内代码无关。
            result.update(status="docker_unavailable", stderr="Docker command was not found.")
            create_uncertain = False
        except (subprocess.TimeoutExpired, OSError, ValueError, KeyError) as exc:
            # Docker 调用超时、系统调用失败或返回数据格式异常，统一归为基础设施错误。
            result.update(status="infrastructure_error", stderr=f"{type(exc).__name__}: {exc}")
        finally:
            if created or create_uncertain:
                # 无论执行成功、失败还是中断，都尝试删除容器，避免残留影响后续任务。
                try:
                    cleanup = docker_command(["rm", "-f", name], timeout=10)
                    if cleanup.returncode != 0:
                        result["cleanup_error"] = cleanup.stderr or f"docker rm failed ({cleanup.returncode})"
                except (OSError, subprocess.TimeoutExpired) as exc:
                    result["cleanup_error"] = str(exc)
                if result["cleanup_error"]:
                    # 清理失败意味着资源状态不可确认，最终结果必须升级为基础设施错误。
                    result["status"] = "infrastructure_error"
            result["execution_time"] = time.perf_counter() - start
    return result
