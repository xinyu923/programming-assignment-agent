"""Extract one Python candidate without repairing its syntax."""
import re

CODE_BLOCK_PATTERN = re.compile(r"```([a-zA-Z0-9_+-]*)[ \t]*\r?\n(.*?)```", re.DOTALL)


def extract_python_code(content: str) -> str:
    if not isinstance(content, str):
        raise TypeError("模型返回内容必须是字符串")
    if not content.strip():
        raise ValueError("模型返回内容为空")
    blocks = CODE_BLOCK_PATTERN.findall(content)
    if blocks:
        python_blocks = [code for lang, code in blocks if lang.lower() in ("python", "py")]
        candidates = python_blocks or [code for lang, code in blocks if not lang]
        if len(candidates) != 1:
            raise ValueError("无法唯一确定 Python 代码块")
        code = candidates[0]
    else:
        code = content
    # Keep indentation, including accidental leading spaces.
    code = code.strip("\r\n").removeprefix("\ufeff")
    if not code.strip():
        raise ValueError("没有提取到 Python 代码")
    return code