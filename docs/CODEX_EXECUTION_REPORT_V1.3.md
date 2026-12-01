# LinguaFlow V1.3 执行报告

执行日期：2026-11-29（Asia/Shanghai）  
工程：`linguaflow_technical_attachments/backend`

## 环境与基线

- Windows PowerShell：5.1.22621.1778
- Python：3.13.7
- 虚拟环境：`backend/.venv`
- 编译：`python -m compileall app` 通过
- Pytest：`python -m pytest -q`，9 passed，1 Starlette/httpx 弃用警告
- DeepSeek 配置检查：`backend/.env` 不存在；`api_key_configured=False`

## DeepSeek 与 Agent 联调

实际执行 `python scripts/live_deepseek_check.py`，输出 `SKIP/NOT CONFIGURED: set DEEPSEEK_API_KEY in backend/.env`，退出码 1。未发送 HTTP 请求，故 HTTP 状态、模型耗时、Function Calling、Agent task_id、工具步骤及确认闭环均为**未执行**，不能报告为成功。没有输出或读取展示密钥。

代码检查确认 `DeepSeekClient` 使用配置的模型、非流式 `/chat/completions`、工具列表时发送 `tool_choice=auto`，对 HTTP 错误仅记录状态码并避免回显供应商 body。环境配置由 `pydantic-settings` 的 `.env` 加载；本次没有 Key 可供核验账户模型权限。

## 文章、Sentence 与来源关联

- `POST /articles` 当前创建 Article、ArticleVersion、Paragraph，并计算文章/段落哈希及段落字符偏移。
- 当前没有 Sentence 分句创建逻辑，版本 `sentence_count` 保持默认值；Sentence 表与 Paragraph 的 FK 关系已定义，但导入流程未填充句子。
- `VocabularySource` 可记录 article/version/sentence/context。Agent service 校验文章归属、版本归属及可选句子所属版本；普通 `/vocabulary` API 当前未完整校验上述归属，需修复。
- 上一轮冒烟文章 ID：`a02754a6-7c83-4c17-bcf6-dedcbefa8d19`。本轮未对现有数据库做清理或破坏性操作。

## contract_routes.py 占位盘点

已发现 45 个仍调用 `pending()` 并返回 HTTP 501 的操作：用户偏好 2；文章更新/删除/难度评估/归档/版本 5；爬虫任务 2；阅读与进度 6；批注 4；生词详情/更新/删除/来源/复习 5；AI 摘要/大纲/分析读取 3；Agent steps/respond/confirm/cancel 4；搜索 5；学习看板/日历/复习/统计 5；知识笔记及问答 4。爬虫 fail-closed 目前符合 SSRF 边界。

## AIAnalysis 与异常路径审查

上一轮已将三个 AI 分析路由接入 DeepSeek 并持久化 `AIAnalysis`。本轮无法通过真实模型验证响应格式或数据库写入。当前发现关联字段只直接接受请求中的 ID，尚未统一验证 ID 属于当前用户/对应文章版本；应在开放这些路由前补充归属检查。`DeepSeekClient` 对非 JSON HTTP 响应的 JSON 解码异常尚未归一化为 `DeepSeekError`。

## 修改文件

本轮未改动应用代码。未配置 API Key 时，真实模型请求和 Agent E2E 属于阻塞项，不能用 Mock 结果替代。

## 未通过/未执行与下一步

1. 在本机 `backend/.env` 配置账户可用的 `DEEPSEEK_API_KEY` 和模型 ID（不要发送给对话），之后运行 `scripts/check_env.py` 与 `scripts/live_deepseek_check.py`。
2. 为真实 Function Calling 准备可重复的临时数据库文章，并加独立 live 测试标记；记录 task_id 和 AgentStep。
3. 修复确认恢复的幂等性与失败状态处理，再分别执行批准/拒绝数据库验证。
4. 为文章导入补充 Sentence 分句和相对段落偏移；为普通 Vocabulary API 加文章/版本/句子归属及用户隔离检查。
5. 对 AIAnalysis 路由校验关联对象归属，规范化 DeepSeek 无效 JSON/HTTP 异常。
6. 按产品优先级实现或明确延期上述 45 个 501 契约接口；禁止将占位接口标记为完成。

结论：Windows 离线工程基线可复现，V1.3 核心目标“真实 DeepSeek 调用 Python 工具并完成数据库学习任务”因本机未配置 Key 而未达成。
