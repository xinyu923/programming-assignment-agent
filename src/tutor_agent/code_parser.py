import re


# 匹配 Markdown 代码块
CODE_BLOCK_PATTERN = re.compile(
    r"```([a-zA-Z0-9_+-]*)[ \t]*\n(.*?)```",
    re.DOTALL,
)


def extract_python_code(content: str) -> str:
    """
    从模型返回的文本中提取 Python 代码。

    支持：
    1. 纯 Python 代码
    2. ```python ... ``` 代码块
    3. ```py ... ``` 代码块
    4. 无语言标记的 Markdown 代码块
    """

    if not isinstance(content, str):
        raise TypeError("模型返回内容必须是字符串")

    content = content.strip()

    if not content:
        raise ValueError("模型返回内容为空")

    # 查找 Markdown 代码块
    blocks = CODE_BLOCK_PATTERN.findall(content)

    if blocks:
        # 优先选择明确标记为 Python 的代码块
        python_blocks = [
            code for language, code in blocks
            if language.lower() in ("python", "py")
        ]

        if python_blocks:
            code = max(python_blocks, key=len)

        else:
            # 没有 Python 标记时，选择最长的代码块
            code = max(
                (block for _, block in blocks),
                key=len,
            )

    else:
        # 没有 Markdown 代码块标记，视为纯代码文本
        code = content

    code = code.strip().lstrip("\ufeff")

    if not code:
        raise ValueError("没有提取到有效的 Python 代码")

    return code