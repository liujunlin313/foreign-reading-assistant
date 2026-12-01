# 知阅 LinguaFlow｜Windows 真实运行、第一轮联调与反馈记录指南

> 这份 V1.2 联调指南保留了交付时的目录及测试要求。当前仓库的安装、示例数据导入与启动命令见[学习后端运行说明](../backend/README.md)。

版本：V1.2 Windows Codex 联调准备包  
适用系统：Windows 10/11 + PowerShell 5.1 或 PowerShell 7  
目标：让 Codex 在本机完成数据库迁移、后端基础业务运行、DeepSeek 真实 API 检查和 Agent 第一轮端到端联调。

---

## 1. 本轮完成目标与边界

本轮不是前端开发，也不是完整爬虫上线。先把数据库和后端基础业务跑通，建立可复现的真实联调证据。

### 必须完成
- 16 张核心表的 SQLAlchemy 模型和 Alembic 迁移能在全新 SQLite 数据库运行。
- SQLite 外键、FTS5 及段落索引触发器正常。
- FastAPI 能启动，Swagger `/docs` 可访问。
- 文章可创建、列表查询、读取正文，段落可被 FTS5 检索。
- 生词、阅读进度、批注、复习等本轮约定的基础业务有真实数据库读写。
- DeepSeek API Key 仅保存在本机 `backend/.env`。
- 能执行一次真实 DeepSeek API 请求。
- Agent 能调用真实文章检索、正文读取和句子分析工具，并留下可核查步骤日志。
- 对写入类工具完成“待确认—批准/拒绝—验证数据库”的闭环。

### 不得虚报
- `pytest` 全绿不等于真实 DeepSeek 已联通。
- `/system/ai-health` 的 `configured: true` 只表示检测到 Key，不等于联网成功。
- 普通 Chat Completion 成功不等于 Function Calling 成功。
- Function Calling 成功不等于数据库写入和 Agent 任务闭环成功。
- 当前网页采集器如果仍返回 501，应如实标记未实现；本轮以本地文章导入接口准备真实文章数据。

---

## 2. 解压和目录约定

建议解压到短英文路径，避免路径、空格和权限问题：

```text
D:\Projects\LinguaFlow\
└── linguaflow_technical_attachments\
    ├── backend\
    ├── docs\
    └── README_WINDOWS_CODEX.md
```

在 PowerShell 中进入工程根目录：

```powershell
cd D:\Projects\LinguaFlow\linguaflow_technical_attachments
```

**后端命令都在 `backend` 目录执行。** `.env`、相对数据库路径和 Alembic 都必须使用同一工作目录。

---

## 3. 先让 Codex 接手正确的工程

1. 用 Codex 打开 `linguaflow_technical_attachments` 工程目录。
2. 把 `docs/CODEX_EXECUTION_TASK.md` 的完整内容作为任务指令交给 Codex。
3. 明确要求 Codex 直接修改当前仓库并运行命令，不要只输出建议。
4. 允许 Codex 在项目目录创建/修改代码、测试和文档；不要授权它读取或回显 `.env` 内容。
5. 先要求 Codex完成审计，再继续实施；如发现会删除现有数据库的操作，必须先停止并询问你。

可直接对 Codex 说：

> 请完整阅读 `docs/CODEX_EXECUTION_TASK.md` 和 `docs/WINDOWS_RUN_AND_FEEDBACK.md`。在当前仓库直接执行任务，不要只给方案。先审计，随后修复并实现数据库、基础业务 API、DeepSeek 和 Agent 第一轮真实联调。所有命令必须实际执行；测试结果、数据库 revision、Agent task_id 和 steps 写入 `docs/CODEX_EXECUTION_REPORT.md`。严禁输出或读取展示我的 API Key。

---

## 4. Windows 环境初始化

### 4.1 Python

推荐 Python 3.11 或 3.12。PowerShell：

```powershell
py -0p
py -3.12 --version
```

如果没有 3.12，可使用已安装且与依赖兼容的 3.11。不要在没有检查兼容性的情况下盲目切换系统 Python。

### 4.2 运行初始化脚本

在 `linguaflow_technical_attachments` 目录执行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\backend\scripts\windows_setup.ps1
```

如果需要指定解释器：

```powershell
.\backend\scripts\windows_setup.ps1 -PythonExe py -PythonArgs @('-3.12')
```

脚本会创建 `backend\.venv`、安装依赖、从 `.env.example` 创建 `.env`（若 `.env` 尚不存在），并运行 Alembic 迁移。它不会覆盖已有 `.env`。

### 4.3 配置 DeepSeek Key

打开：

```powershell
notepad .\backend\.env
```

确认以下配置（模型 ID 应以你在 DeepSeek 开放平台账户可用的模型为准；不要照抄一个未经账户验证的模型名）：

```dotenv
APP_NAME=LinguaFlow API
DATABASE_URL=sqlite:///./data/linguaflow.db
DEFAULT_USER_ID=local-user

DEEPSEEK_API_KEY=你的真实API_KEY
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=填写账户当前可用的模型ID
DEEPSEEK_TIMEOUT=60
DEEPSEEK_MAX_TOOL_ROUNDS=6
```

安全注意：
- Key 只写在本机 `backend/.env`。
- 不要把 Key 发给 ChatGPT、Codex 对话、截图或群聊。
- 不要放入 React/Vite 的 `VITE_` 环境变量。
- 不要提交 `.env` 到 Git。
- 反馈只提供“是否配置”，不要提供 Key 的任何字符或前后缀。
- 若怀疑 Key 泄露，立即在 DeepSeek 控制台撤销并重新生成。

如果 `DATABASE_URL` 从历史值改为 `sqlite:///./data/linguaflow.db`，必须让 Codex 确认应用和 Alembic 解析到同一文件，并在迁移前备份现有数据库。

---

## 5. 本地数据库与后端验证

### 5.1 运行静态检查和离线测试

在工程根目录：

```powershell
.\backend\scripts\windows_verify.ps1
```

也可手动执行：

```powershell
cd .\backend
.\.venv\Scripts\Activate.ps1
python --version
python -m compileall app
python -m pytest -q
alembic current
alembic history
```

记录：
- pytest 通过/失败/跳过数量。
- Alembic 当前 revision。
- 是否存在弃用警告。
- 数据库文件路径。
- 是否有测试依赖真实网络（离线测试不应依赖 API Key）。

### 5.2 启动 FastAPI

新开 PowerShell 窗口：

```powershell
cd D:\Projects\LinguaFlow\linguaflow_technical_attachments\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

访问：
- `http://127.0.0.1:8000/docs`
- `http://127.0.0.1:8000/api/v1/system/health`
- `http://127.0.0.1:8000/api/v1/system/ai-health`

也可以在工程根目录执行：

```powershell
.\backend\scripts\windows_run.ps1
```

### 5.3 运行基础业务冒烟测试

保持 API 服务运行，再开一个 PowerShell：

```powershell
cd D:\Projects\LinguaFlow\linguaflow_technical_attachments
.\backend\.venv\Scripts\python.exe .\backend\scripts\smoke_test.py
```

该脚本将调用本机 API，创建一篇标记为联调数据的英文文章，再读取正文。成功结果必须包含：
- Health 返回成功。
- 创建文章 HTTP 201。
- 返回 article_id。
- 读取正文成功，段落数量大于 0。
- 脚本不打印 API Key。

如需清理联调数据，先确认 API/数据库中该条记录确属本次 smoke test；不要清空整个数据库。

---

## 6. DeepSeek 真实 API 联通检查

### 6.1 配置检查

```powershell
cd D:\Projects\LinguaFlow\linguaflow_technical_attachments\backend
.\.venv\Scripts\python.exe .\scripts\check_env.py
```

期望只输出类似：
- `api_key_configured: true`
- `model_configured: true`
- `database_url_configured: true`

不允许打印 Key、Key 长度、Key 前缀或 `.env` 内容。

### 6.2 真实联网请求

```powershell
.\.venv\Scripts\python.exe .\scripts\live_deepseek_check.py
```

预期模型回复 `LINGUAFLOW_API_OK`。记录 HTTP 状态、模型 ID、耗时和是否匹配。若失败，保留状态码和脱敏错误，不要贴 Authorization header。

错误排查：
| 表现 | 检查 |
|---|---|
| 未配置 Key | `.env` 是否位于 backend 目录，变量名是否准确 |
| HTTP 401 | Key 是否有效、是否复制完整、是否已撤销 |
| HTTP 402 | 账户余额/套餐/计费状态 |
| HTTP 429 | 额度、并发、速率限制 |
| HTTP 404 | 模型 ID、API Base URL 和账户模型权限 |
| 超时/网络错误 | 网络、代理、防火墙、DNS |
| 模型回复不是目标文本 | 模型输出差异；以实际返回记录，不要手动改写成成功 |

不要在报告里记录 Key。

---

## 7. 第一轮 Agent 真实端到端联调

由 Codex 按任务书实现并运行。建议顺序：

### 场景 A：文章检索与句子分析
输入任务：

> 请在我的文章库中搜索标题为 LinguaFlow Demo: AI in Research 的文章。找到后调用工具读取文章正文，并选择其中一句英文调用 analyze_sentence 工具进行长难句分析。请严格使用真实工具返回的数据，不要编造执行结果。

验收：
- 创建 task 成功。
- AgentStep 中有真实的文章搜索步骤。
- 有真实的正文读取步骤。
- 有真实的 `analyze_sentence` 步骤。
- 最终答案对应测试文章中的原句。
- 任务状态为 completed；若达到轮数上限应为 partial，不可伪装成功。

### 场景 B：保存生词的确认闭环
验收：
1. Agent 先提出保存动作，状态变成 `needs_input`。
2. 用户尚未确认时，数据库中没有新增词条或来源。
3. 用户批准后，恢复同一个 task_id。
4. 数据库新增 Vocabulary 和 VocabularySource。
5. `get_vocabulary` 能读回词条。
6. 再测试拒绝确认，确保没有副作用。
7. 重复提交确认不能造成重复写入。

### 场景 C：失败处理
用受控测试模拟模型超时、HTTP 429 或工具参数错误。记录错误分类、task 状态、是否留下 AgentStep。不要用真实无效 Key 做反复请求。

### 场景 D：用户改变需求
检查是否有“向运行中的任务追加用户消息/修改目标”的 API。如果没有，明确标记本轮尚不支持，不要把新建一个任务说成同一 Agent 任务的动态重规划。

---

## 8. 每次联调必须记录的反馈信息

请在 `docs/CODEX_EXECUTION_REPORT.md` 记录。可复制以下模板。

### 8.1 环境信息

| 项目 | 实际值 |
|---|---|
| Windows 版本 | 待填写 |
| PowerShell 版本 | 待填写 |
| Python 版本 | 待填写 |
| 项目目录（可脱敏） | 待填写 |
| 虚拟环境 | 通过/失败 |
| 依赖安装 | 通过/失败 |
| DeepSeek Key 是否配置 | 是/否（不记录 Key） |
| DeepSeek 模型 ID | 待填写（不含密钥） |
| 数据库相对路径 | 待填写 |

### 8.2 数据库与迁移

| 验收项 | 预期 | 实际 | 通过？ | 证据/备注 |
|---|---|---|---|---|
| Alembic 首次迁移 | 成功 | | | |
| 重复 upgrade | 无错误 | | | |
| Alembic revision | 0001 或当前最新 revision | | | |
| 核心表数量/名称 | 与模型定义一致 | | | |
| 外键约束 | 启用 | | | |
| FTS5 建表 | 成功 | | | |
| 新增段落触发索引 | 新内容可检索 | | | |
| 更新段落 | 旧词不命中、新词命中 | | | |
| 删除段落 | 索引同步删除 | | | |

### 8.3 后端基础业务

| 用例 | 请求/输入 | 预期结果 | 实际结果 | HTTP/状态 | 通过？ |
|---|---|---|---|---|---|
| Health | GET health | 200 | | | |
| 创建文章 | 测试英文文章 | 201 + article_id | | | |
| 读取正文 | article_id | 正文段落一致 | | | |
| 搜索文章 | 标题/关键词 | 命中目标文章 | | | |
| 新增生词 | term + 来源 | 数据持久化 | | | |
| 阅读进度 | article/version/percent | 保存并读回 | | | |
| 批注 | paragraph + offsets | 保存并读回 | | | |
| 复习提交 | vocabulary + rating | 复习记录和下次复习时间 | | | |

### 8.4 DeepSeek 真实 API

| 字段 | 记录 |
|---|---|
| 是否真实联网 | 是/否 |
| 模型 ID | |
| HTTP 状态码 | |
| 请求耗时（ms） | |
| 返回是否含 LINGUAFLOW_API_OK | 是/否 |
| 错误码/脱敏错误 | |
| 发生时间 | |

### 8.5 Agent 端到端

| 字段 | 记录 |
|---|---|
| task_id | |
| 初始用户需求 | |
| 最终状态 | |
| 工具调用顺序 | |
| 每步 tool_name | |
| 每步 status | |
| 每步 duration_ms | |
| 文章 ID | |
| 被分析的原文句子 | |
| 是否产生模型分析结果 | |
| 是否完成结果验证 | |
| 错误与修复 | |

### 8.6 用户确认与数据写入

| 阶段 | 预期 | 实际 | 通过？ |
|---|---|---|---|
| 提交写入任务 | needs_input | | |
| 确认前 DB 查询 | 无新词条 | | |
| 批准确认 | 恢复原 task_id | | |
| 确认后 DB 查询 | Vocabulary + Source 存在 | | |
| 拒绝确认 | DB 不变 | | |
| 重复确认 | 不重复写入 | | |

### 8.7 问题反馈格式

每个问题单独记录：

```text
问题编号：
发生阶段：
操作系统/Python：
执行命令：
实际错误（删除 Key、Authorization、Cookie、个人路径等敏感信息）：
HTTP 状态码/异常类型：
预期结果：
实际结果：
复现步骤：
Codex 判断的根因：
修改文件：
修复后重新执行的命令：
修复后结果：
是否仍未解决：
```

**请不要反馈**：API Key、完整 `.env`、Authorization 请求头、账户密码、Cookie、数据库中的个人隐私内容。

---

## 9. 完成本轮的最终判定

只有以下各项有实际证据，才可以宣布第一轮联调完成：

- [ ] Windows 环境初始化成功
- [ ] 数据库全新迁移成功
- [ ] ORM 关系与约束验证成功
- [ ] FTS5 增删改同步成功
- [ ] 后端启动、Swagger 可用
- [ ] 文章创建、读取、检索成功
- [ ] 生词/阅读进度/批注/复习等本轮选定业务真实持久化
- [ ] DeepSeek 真实 API 请求成功
- [ ] DeepSeek Function Calling 真实返回工具调用
- [ ] Agent 实际执行文章搜索、正文读取、句子分析
- [ ] AgentStep 日志可核查
- [ ] 写入确认批准/拒绝闭环通过
- [ ] `pytest -q` 全部通过
- [ ] `docs/CODEX_EXECUTION_REPORT.md` 已填写

有任意一项未完成，报告中必须列为未完成，不得用截图或预设 JSON 代替真实运行结果。

---

## 10. 你完成后发回给我的内容

请把以下信息发回本对话（不含 API Key）：
1. Codex 生成的 `docs/CODEX_EXECUTION_REPORT.md`。
2. `pytest -q` 的最后结果。
3. Alembic revision 和核心表/FTS5 检查结果。
4. DeepSeek 真实请求的 HTTP 状态、模型 ID、耗时。
5. Agent 的 task_id、最终状态和 steps 工具调用顺序。
6. 未解决错误的脱敏日志。

拿到这些结果后，就可以依据真实运行证据继续修复，而不是猜测问题。下一阶段再接入前端工作台和完整任务变化流程。
