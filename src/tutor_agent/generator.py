
import os
import time

from dotenv import load_dotenv
from openai import OpenAI


# 加载项目根目录下的 .env 文件
load_dotenv()

DEFAULT_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com"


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


def generate_code(
    task: dict,
    max_output_tokens: int = 1024,
) -> dict:
    """
    调用 DeepSeek 模型生成代码。

    返回：
        content: 模型原始文本
        response_id: API 响应编号
        model: API 返回的模型名称
        input_tokens: 输入 Token 数
        output_tokens: 输出 Token 数
        generation_time: 模型请求耗时
    """

    api_key = os.getenv("DEEPSEEK_API_KEY")

    if not api_key:
        raise RuntimeError(
            "未检测到 DEEPSEEK_API_KEY，请检查项目根目录下的 .env 文件。"
        )

    model = os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL)
    base_url = os.getenv("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL)

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=60.0,
    )

    prompt = build_prompt(task)

    start_time = time.perf_counter()

    try:
        response = client.responses.create(
            model=model,
            instructions=(
                "你是一名 Python 代码生成助手。"
                "请严格按照题目要求实现函数。"
                "只输出 Python 源代码，不要输出解释、"
                "Markdown 代码块或测试代码。"
            ),
            input=prompt,
            max_output_tokens=max_output_tokens,
            reasoning={"effort": "none"},
            stream=False,
        )

    except Exception as exc:
        raise RuntimeError(
            f"DeepSeek API 调用失败：{type(exc).__name__}: {exc}"
        ) from exc

    generation_time = time.perf_counter() - start_time

    usage = response.usage

    input_tokens = (
        usage.input_tokens if usage is not None else 0
    )

    output_tokens = (
        usage.output_tokens if usage is not None else 0
    )

    content = response.output_text or ""

    if not content.strip():
        raise RuntimeError("模型调用成功，但没有返回有效文本。")

    return {
        "content": content,
        "response_id": response.id,
        "model": response.model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "generation_time": generation_time,
    }
