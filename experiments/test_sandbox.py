
from tutor_agent.sandbox import execute_python


# 测试一：正常执行
normal_code = """
print("Hello from Docker sandbox!")
print(1 + 2)
"""

result = execute_python(normal_code)

print("===== 正常执行测试 =====")
print(result)


# 测试二：无限循环
infinite_loop_code = """
while True:
    pass
"""

result = execute_python(
    infinite_loop_code,
    timeout_seconds=3,
)

print("\n===== 超时测试 =====")
print(result)
