# 附件 03：DeepSeek Agent 工具调用规范

## 架构
DeepSeek chat completions + function calling → Tool Registry → Pydantic 参数校验 → Executor → 业务 Service → 数据库/检索/AI 分析 → 结构化工具结果 → DeepSeek 继续决策。

## 已注册工具（28 个 Schema）
| 工具 | 读/写 | 说明 |
|---|---|---|
| search_articles | 读 | 搜索真实文章 |
| get_article_content | 读 | 读取文章及定位 |
| evaluate_difficulty | 读 | 读取已计算的难度报告 |
| explain_word | 读/模型 | 词汇语境分析适配点 |
| analyze_sentence | 读/模型 | 长难句分析适配点 |
| analyze_paragraph | 读/模型 | 段落分析适配点 |
| add_vocabulary | 写 | 生词及来源持久化；默认需确认 |
| search_knowledge | 读 | 个人知识库段落检索 |
| save_reading_progress | 写 | 阅读/精读进度 |
| get_due_reviews | 读 | 到期复习列表 |

## 安全边界
1. 模型只能调用注册工具，禁止任意代码、SQL、Shell。
2. 参数先通过 Pydantic schema。
3. side-effect 工具可声明 requires_confirmation。
4. 用户文章与网页片段始终是不可信数据。
5. 业务服务负责 user_id 范围校验。
6. 工具执行统一返回 success/tool_name/data/error/metadata。
7. 错误有 retryable 标记；Orchestrator 设置最大轮数，避免无限循环。
8. 任务是否完成由后端验证，不能仅依据模型自然语言声明。

## Tool schema
真实 DeepSeek function schema 在运行时由 `Tool.deepseek_schema()` 从 Pydantic JSON Schema 生成，避免两份参数定义漂移。所有 schema 均为 `type=function`、`function.name/description/parameters` 格式。

## 关键流程
- 正常任务：search_articles → evaluate_difficulty → get_article_content → analyze → return results；保存生词需用户确认。
- 需求变化：更新任务约束；只重做受新条件影响的搜索/筛选步骤。
- 缺失信息：进入 needs_input，向用户提问，不调用空参数工具。
- 工具失败：记录失败、有限重试或提供替代导入方式；不能伪造成功。

## 重要实现状态说明
当前工程包已提供 DeepSeek API 适配器、工具 Schema 动态生成、注册器、执行器、Agent 调用循环和示例服务适配器。爬虫、词句 AI 分析器、完整异步任务队列、用户确认续跑 API 仍是明确的接入点；尚未接入时会 fail-closed 或返回明确错误，不会假装已完成。

工具 Schema 已扩展为 28 项，覆盖文章获取、词句段篇分析、生词与 SRS、知识库、任务状态及用户交互。尚未实现的业务处理器会返回 `TOOL_EXECUTION_FAILED` 并明确说明 Service 未接入；Schema 已注册不代表相应业务功能已经完成。
