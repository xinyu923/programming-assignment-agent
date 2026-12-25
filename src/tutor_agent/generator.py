
"""Generate exactly one candidate; return model metadata with raw output."""
import os
import time

from tutor_agent.config import PROJECT_ROOT, load_config

PROMPT_VERSION = "generation-v1"
SYSTEM_PROMPT = (
    "你是一名 Python 代码生成助手。"
    "请严格按照题目要求实现函数。"
    "只输出 Python 源代码，不要输出解释、"
    "Markdown 代码块或测试代码。"
)


def build_prompt(task: dict) -> str:
    """
    根据题目描述构建模型输入。

    注意：这里只使用题目描述和编程要求，
    不传入参考答案和隐藏测试用例。
    """

    title = task.get("title", "Python 编程题")
    description = task["description"]
    function_signature = task["function_signature"]
    requirements = task.get("requirements", [])

    requirements_text = "\n".join(
        f"{index}. {item}"
        for index, item in enumerate(requirements, start=1)
    )

    prompt = f"""
题目名称：
{title}

题目描述：
{description}

函数签名：
{function_signature}

具体要求：
{requirements_text}

请根据上述要求实现 Python 函数。

要求：
1. 严格遵守给定的函数名称和参数。
2. 只生成 Python 源代码。
3. 不要输出 Markdown 代码块标记。
4. 不要输出解释性文字。
5. 不要生成测试代码。
"""

    return prompt.strip()


def generate_code(task: dict, config=None) -> dict:
    # Lazy imports allow offline evaluation and unit tests without an API client.
    from dotenv import load_dotenv
    from openai import OpenAI

    config = load_config() if config is None else config
    load_dotenv(PROJECT_ROOT / ".env")
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("未检测到 DEEPSEEK_API_KEY")

    prompt = build_prompt(task)
    client = OpenAI(
        api_key=key,
        base_url=config["base_url"],
        timeout=config["api_timeout_seconds"],
        max_retries=config["api_max_retries"],
    )
    start = time.perf_counter()
    with client:
        response = client.responses.create(
            model=config["model"],
            instructions=SYSTEM_PROMPT,
            input=prompt,
            temperature=config["temperature"],
            max_output_tokens=config["max_output_tokens"],
            reasoning={"effort": config["reasoning_effort"]},
            stream=False,
        )
    elapsed = time.perf_counter() - start
    usage = response.usage
    return {
        "content": response.output_text or "",
        "response_id": response.id,
        "model_requested": config["model"],
        "model": response.model,
        "response_status": getattr(response, "status", None),
        "input_tokens": usage.input_tokens if usage else None,
        "output_tokens": usage.output_tokens if usage else None,
        "total_tokens": usage.total_tokens if usage else None,
        "generation_time": elapsed,
        "prompt_version": PROMPT_VERSION,
        "system_prompt": SYSTEM_PROMPT,
        "user_prompt": prompt,
    }