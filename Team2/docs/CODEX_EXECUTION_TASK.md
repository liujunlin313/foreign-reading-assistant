# Codex 工程执行任务书｜LinguaFlow 数据库、基础业务层与 DeepSeek 第一轮真实联调

## 0. 你的角色与执行原则

你正在一个已有代码仓库中工作。请直接检查、修改、运行和验证工程，不要只给建议、伪代码或新建一套与现有项目平行的演示工程。

**工程目录**：`linguaflow_technical_attachments/backend`

**技术基线**：
- Python 3.11 或 3.12（如果当前环境使用其他版本，先检查依赖兼容性并说明）
- FastAPI + Pydantic v2
- SQLAlchemy 2.x
- Alembic
- SQLite + FTS5
- DeepSeek Chat Completions / Function Calling
- Pytest + HTTPX

**安全要求**：
1. 绝不在终端输出、日志、测试报告、提交或对话中打印 `DEEPSEEK_API_KEY`。
2. 不要读取、复制、上传或回显用户 `.env` 的完整内容；只允许在进程内部读取密钥。
3. 不要修改真实用户数据库或执行破坏性迁移。测试使用临时 SQLite 数据库。
4. 未执行的功能不得标记为完成；Mock 测试不能代替真实 API 测试。
5. 工具执行只能走白名单 Registry + Pydantic 参数校验 + Executor；模型不能直接操作数据库。
6. 写入生词、笔记等副作用工具必须经过用户确认；拒绝确认不能写入。
7. 外部网页采集仍保持 fail-closed。没有完成 DNS/IP 校验、重定向逐跳校验、私网地址阻断、超时、大小限制和速率限制前，不得开放任意 URL 抓取。
8. 不要为“让测试通过”而删掉断言、跳过测试或返回硬编码成功。

## 1. 第一步：建立基线并给出审计清单

先执行并记录：
- `python --version`
- `python -m pip --version`
- `python -m pytest -q`
- `alembic history`
- `alembic current`（若数据库尚未初始化，说明并继续使用临时库验证）
- 检查 `app/models/entities.py` 中的实际表名数量、外键、唯一约束、检查约束和索引。
- 检查 `app/api/routes.py`、`app/api/contract_routes.py`、`app/api/agent_routes.py` 所有路由，标注真实实现、占位、未实现。
- 检查 `app/agent/definitions.py`、`tools.py`、`service_stubs.py`、`orchestrator.py` 的工具白名单和实际处理器。

先输出一张审计表：模块、现状、问题、拟修改、测试证据。审计后继续实施，不要停下来等待确认，除非发现数据损坏风险、必须由用户选择的产品行为或 API Key 不存在。

## 2. 数据库与迁移必须完成的验收

### 2.1 模型
核对并验证 16 张核心表（以现有模型定义和原始项目设计为准），至少覆盖：
- User
- Article
- ArticleVersion
- Paragraph
- Sentence
- Vocabulary
- VocabularySource
- ReviewRecord
- ReadingProgress
- Annotation
- AIAnalysis
- KnowledgeNote
- AgentTask
- AgentStep
- 以及模型文件中其余核心实体

不要根据本清单猜表名；以 ORM 实际定义为准，并在结果中列出真实表名。

### 2.2 Alembic
- 使用全新临时 SQLite 文件执行 `alembic upgrade head`。
- 再执行一次 `alembic upgrade head`，确认重复执行幂等。
- 执行 `alembic current` 并确认 revision。
- 验证外键约束实际启用。
- 验证 FTS5 虚拟表、INSERT/UPDATE/DELETE 触发器。
- 创建文章与段落后可按正文词检索；修改段落后旧内容不再命中、新内容可命中；删除段落后索引同步删除。
- 检查 FTS 查询按当前用户过滤，避免跨用户泄露。若当前 FTS 查询先查全局索引，必须先通过 article_id 关联当前用户进行过滤，不能只在结果返回前做不充分校验。
- 任何 schema 变更都新增 Alembic revision，不要在已有已应用迁移中静默修改历史版本。

### 2.3 数据库路径
确认 `DATABASE_URL` 相对路径解释清晰且 Windows 可用。建议最终默认采用明确路径，例如 `sqlite:///./data/linguaflow.db`，并在启动前确保目录存在。说明路径相对于哪个工作目录解析。迁移与应用必须使用同一配置和同一数据库文件。

## 3. 基础业务层必须真实可用

逐项检查并实现真实 Service / Repository / API，不允许 endpoint 内堆叠所有业务逻辑。

### 3.1 文章
- 创建文章：保存 Article、ArticleVersion、Paragraph；计算内容哈希、词数、段落数、字符偏移。
- 查询文章列表、文章详情、文章正文。
- 验证 `current_version_id`、文章版本归属和用户隔离。
- 导入相同内容时按项目既定策略处理重复，不可悄悄产生错误关联。
- 文章保存成功后 FTS5 自动可检索。

### 3.2 生词
- 新增/查询生词。
- 生词来源必须关联有效文章版本；如提供 sentence_id，验证句子属于该版本和文章。
- 同一用户的 normalized_term 唯一；重复新增应按合理策略复用词条并新增来源，不得制造重复词条。
- 写入 StudyRecord（如果当前模型设计要求）。
- 不得接受属于其他用户的文章或来源。

### 3.3 阅读进度、批注、复习
- 阅读进度创建/更新/查询；校验百分比、文章版本、段落归属。
- 批注新增/查询；校验 offset 范围、段落与版本归属。
- 复习提交真实更新 mastery/repetition/interval/ease/next_review 等字段并写 ReviewRecord；评分边界遵循 Schema。
- 若模型或原始设计未明确某项 SRS 算法，采用简单、可解释的 SM-2 变体前先在文档注明假设，不要声称是既定产品规则。

### 3.4 AI 分析服务
- 将 DeepSeek 调用封装为服务层。
- 让 `/ai/word-explain`、`/ai/sentence-analyze`、`/ai/paragraph-analyze` 不再返回固定 503。
- 将分析结果、输入文本、模型名、prompt_version、用户和可用的文章定位写入 AIAnalysis。
- 校验模型输出结构；JSON 解析失败时返回明确错误，不得将原始错误文本假装为结构化成功结果。
- API Key 缺失时返回安全、明确的 503；不要泄露 Key。
- AI 失败不应破坏已有文章和学习数据。

## 4. DeepSeek Agent 真实工具体系

### 4.1 工具注册
对外暴露给模型的工具必须同时满足：
- 有真实 handler；
- 有 Pydantic 参数模型；
- 在 Registry 注册；
- 权限和副作用标记正确；
- 有单元测试。

未实现工具不要暴露给模型。工具名、参数名和返回字段保持前后端契约一致。

### 4.2 最低端到端工具链
必须能完成：
1. `search_articles`：搜索 SQLite 中真实文章。
2. `get_article_content`：读取真实正文/段落。
3. `analyze_sentence`：调用真实 DeepSeek，返回句法分析。
4. `add_vocabulary`：产生待确认动作；未确认前数据库不变；确认后保存词条和来源。
5. `get_vocabulary`：确认后读回刚保存的词条。

如当前实现采用不同工具名，保留现有命名并在报告中映射，不要为了符合文字清单盲目重命名。

### 4.3 Agent 生命周期
验证状态至少包括：
- `planning` / `running`
- `needs_input`
- `completed`
- `partial`
- `failed`
- （如支持）`cancelled`

检查并修复：
- 每个工具调用都要有持久化步骤日志，包含输入、输出、状态、耗时、错误分类。
- 模型返回未知工具名、非法 JSON 参数或缺少 tool_call_id 时安全失败。
- 达到最大轮数不能伪装 completed。
- 用户拒绝确认后应将拒绝结果回送模型并继续/结束，不能执行副作用。
- 用户批准确认后从原 conversation 和 pending tool 恢复同一 task，不能新建任务。
- API 请求中途失败，AgentTask 应保留明确 failed 状态和安全错误信息。
- 同一确认请求重复提交时不得重复执行写入（实现幂等或状态防重）。
- 对 DeepSeek 超时、401、402/429、404、5xx 给出可诊断但不泄露密钥的错误。

### 4.4 Function Calling
- 按 DeepSeek 当前官方 API 文档核实模型名、工具调用参数格式、返回消息结构。
- 模型 ID 必须由 `.env` 配置，不要在代码中硬编码或假设账户一定有某个模型权限。
- 对 `tool_calls`、`finish_reason`、多工具调用、JSON arguments 做边界测试。
- 不允许只测试普通聊天而声称 Function Calling 已通过。

## 5. API 与测试

实现/修复后至少有：
- `/api/v1/system/health`
- `/api/v1/system/ai-health`（只报告是否配置，不返回密钥）
- 文章创建、列表、正文读取
- 生词新增、列表
- 阅读进度接口
- 批注接口
- 复习提交/到期查询接口（如果纳入本轮）
- Agent 创建任务、查询任务、查询 steps、确认任务
- AI 词汇/句子/段落分析

测试分层：
1. ORM / migration 测试（临时 SQLite）。
2. Service 单元测试。
3. FastAPI TestClient/HTTPX API 测试。
4. Agent Mock Function Calling 测试。
5. Live DeepSeek API 测试（仅当本机 `.env` 有 Key 时运行）。
6. Agent Live E2E 测试（真实模型 + 临时数据库）。

必须提供 `pytest -q` 离线测试与单独 `pytest -m live` 实测。Live 测试未配置 Key 时应明确 skip，而不是伪造 pass。

## 6. 第一轮真实联调场景

准备一篇由测试脚本写入临时数据库的短英文文章：

标题：`LinguaFlow Demo: AI in Research`

正文：
`Artificial intelligence is reshaping scientific research.`
`Researchers use large language models to summarize papers and generate hypotheses.`
`However, reliable research still depends on human verification and reproducible evidence.`

### 场景 A：API 真实连接
调用 DeepSeek Chat Completions，提示模型只回复 `LINGUAFLOW_API_OK`。记录模型 ID、HTTP 状态、耗时、返回内容是否匹配。不得记录密钥。

### 场景 B：真实 Agent 工具调用
向 Agent 提交任务：在文章库中找到该文章，读取正文，选择一句调用 `analyze_sentence`。必须从 `AgentStep` 查到真实 `search_articles`、`get_article_content`、`analyze_sentence` 步骤。分析结果必须引用实际文章句子。

### 场景 C：写入确认
要求 Agent 推荐并保存一个生词。任务应进入 `needs_input`。确认前查询 DB，词条不存在；批准后恢复同一 task，查询 DB 确认词条存在且来源正确。拒绝分支另测，确保 DB 不写入。

### 场景 D：失败和需求变化
- 使用无效模型名或受控模拟 HTTP 429，验证安全错误与任务状态。
- Agent 执行过程中改变目标，验证它会基于用户新输入重新规划；若当前产品没有“追加用户消息/修改任务”API，不得假称已支持，列为未完成并提出最小 API 设计。

## 7. 完成后必须提交的证据

在 `docs/` 写入 `CODEX_EXECUTION_REPORT.md`，至少包含：
- 操作系统、PowerShell 版本、Python 版本、依赖版本。
- 实际数据库文件路径（不含用户隐私路径时可写相对路径）。
- Alembic revision、表清单、FTS5 检索结果。
- `pytest -q` 完整摘要。
- live API 是否执行、HTTP 状态、模型 ID、耗时、响应是否匹配。
- Agent task_id、最终状态、每个 step 的 tool_name/status/duration_ms。
- 确认前后数据库记录变化。
- 每个失败用例、错误代码、根因、修复 commit/文件。
- 尚未完成事项及明确理由。
- 不含 API Key、Authorization header、完整 `.env` 或个人敏感信息。

## 8. 最终输出格式

完成工作后：
1. 列出实际修改文件。
2. 给出每条运行命令及真实终端结果摘要。
3. 明确区分“本机真实执行”“Mock 测试”“静态检查”“未执行”。
4. 列出尚未完成事项。
5. 不得说“全部完成”除非每个验收项均有证据。
6. 保留用户可复现的 Windows 命令。
