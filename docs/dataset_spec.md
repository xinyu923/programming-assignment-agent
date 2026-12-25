# 数据集构建预备规范

## 题型范围

同步、独立、单函数 Python 3.11 任务；允许必要的标准库和辅助函数。输入输出采用 JSON 原生类型；仅返回值评测，暂排除文件、网络、外部库、交互输入、多文件、跨调用状态、原地修改结果、不明确的浮点容差、元组和集合类型等题目。

## 记录字段

- task_id（整个数据集唯一）、title、description、function_name、function_signature、requirements。
- canonical_solution（参考代码，不能进入生成 prompt）。
- test_cases：test_id（题内唯一）、args（位置参数列表）、kwargs（关键字参数字典）、expected、category、visibility（feedback/hidden）。
- difficulty、knowledge_tags、error_type_expected（潜在错误标签，实际失败类型从实验日志标注）。
- source；正式题另记录 source_id、source_revision、source_license 和改动记录，保留来源映射。

## 质量检查与拆分

先筛选候选题，再补正常和边界用例，最后用参考解经过同一评测器逐题全通过。建议开发集 10–15 题、正式测试集至少 50 题，排除重复/近重复，保持知识点难度覆盖。正式集冻结后禁止用于调整提示词或参数。

## 后续反馈实验

为每题保留反馈用测试和隐藏测试。所有条件的初始代码尽量共享同一个生成结果；各条件使用同样评价测试。迭代时仅允许相应反馈信息；尤其隐藏测试结果不得进入修复 prompt 或决定是否继续修复。可用反馈测试进行停止判断，最终使用隐藏集报告功能正确性。正式指标口径和具体测试数量在数据集设计阶段冻结。数据集筛选与测试增强需避免根据正式模型实际失败反复修改测试集。
