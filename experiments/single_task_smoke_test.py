import os

from dotenv import load_dotenv
from openai import OpenAI


# 1. 加载项目根目录下的 .env 文件
load_dotenv()

api_key = os.getenv("DEEPSEEK_API_KEY")

if not api_key:
    raise RuntimeError(
        "未检测到 DEEPSEEK_API_KEY，请检查项目根目录下的 .env 文件。"
    )


# 2. 创建 DeepSeek API 客户端
client = OpenAI(
    api_key=api_key,
    base_url="https://api.deepseek.com",
    timeout=60.0,
)


# 3. 准备一道测试题
task = """
请实现下面这个 Python 函数：

函数名称：sum_even_numbers

函数签名：
def sum_even_numbers(numbers: list[int]) -> int:

题目描述：
给定一个整数列表，返回其中所有偶数的总和。

要求：
1. 只计算偶数。
2. 负偶数也需要计算。
3. 0 视为偶数。
4. 如果列表为空，返回 0。
5. 函数名称和参数必须与题目要求一致。
"""


# 4. 调用 DeepSeek 模型生成代码
response = client.responses.create(
    model="deepseek-flash",
    instructions=(
        "你是一名 Python 代码生成助手。"
        "请严格按照题目要求生成代码。"
        "只输出 Python 源代码，不要添加 Markdown 代码块标记，"
        "不要输出解释或测试代码。"
    ),
    input=task,
    max_output_tokens=512,
    reasoning={"effort": "none"},
)


# 5. 输出模型调用信息和生成结果
print("=" * 50)
print("API 调用成功")
print("=" * 50)

print("Response ID:", response.id)
print("模型名称:", response.model)

print("\n模型生成的 Python 代码：")
print("-" * 50)
print(response.output_text)
print("-" * 50)

print("\nToken 使用情况：")
print(response.usage)