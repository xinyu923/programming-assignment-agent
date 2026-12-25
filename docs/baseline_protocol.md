# Baseline V2 评测协议

## 目的

建立单次初始代码生成和独立函数测试的可复用流程。当前记录属于工程验证，不能作为正式论文实验结果。

## 无反馈条件

一次初始生成，轮次为 0；测试结果不回传给模型，不触发修复。API SDK 自动重试关闭。服务失败的运行保留为无效记录；未来批量实验须事先制定补跑规则，不得因代码错误重新生成。

## 数据流

题目 JSON 校验 → 生成提示词 → LLM 一次响应 → 代码提取 → evaluate_function（逐用例构造脚本、沙箱执行、宿主比较）→ JSONL。没有单独的执行预检查。每个用例在新的容器中编译、加载并调用函数。容器只收到代码、函数名及当前 args/kwargs。期望值和整套测试数据留在宿主评测侧。普通打印重定向到 stderr；容器约定在 stdout 返回一个 JSON 对象。

## 状态

- Docker 沙箱：success / runtime_error / timeout / oom / output_limit / docker_unavailable / infrastructure_error。OOM 以 inspect 的 OOMKilled 确认；超时和输出截断时可能无法确认 OOM。
- 容器脚本协议：executed（有 actual）/ syntax_error / runtime_error / missing_function / invalid_output。
- 单测试结果：passed / wrong_answer，或上述错误状态；无效协议记 harness_error，需排查。
- test_status=success 代表测试评测有有效结果；不表示全部通过。valid_evaluation=False 时，pass_at_1、pass_rate、passed_tests 均为 null，暂不计入性能统计。
- valid_evaluation=True 时，pass_at_1 是 0/1；pass_rate=通过数/全部用例数。模型返回无可用代码也记为有效失败，尚未执行用例。API 故障和基础设施故障不直接视为模型失败。
- pipeline_status=completed 表示得到有效评分，包含正确与错误代码；error 代表无有效评分。
- sandbox_wall_time 为各用例沙箱耗时之和，test_execution_time 包含构造、比较等评测开销，end_to_end_time 为模型生成至准备写日志（不包括 manifest 和日志 I/O）的墙钟时间。

## 配置和复现

配置文件固定模型请求名、温度、reasoning effort、Token 上限、API 超时/重试及沙箱配置。清单记录 Git commit/dirty、配置与题目 SHA256、Docker 版本及镜像 ID/digest、运行命令和依赖版本。每次运行的 manifest_id 与日志关联。模型服务别名不保证底层权重永远不变，正式实验应集中运行并记录日期及服务端返回名。

## 限制

容器减少宿主机访问风险，期望值不进入容器；但候选代码与返回协议驱动共享进程，恶意代码仍可能干扰协议。当前研究范围是一般 LLM 函数代码，遇到可疑输出需审查，不能宣称生产级安全。评测仅支持 JSON 原生类型、有限浮点数的严格比较，数据集不要纳入需要其他比较规则的题目，或在冻结数据集前明确扩展协议。
