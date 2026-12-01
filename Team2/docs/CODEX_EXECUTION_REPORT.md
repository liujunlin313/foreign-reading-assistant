# LinguaFlow Codex 执行报告

执行日期：2026-11-29  
工程目录：`linguaflow_technical_attachments/backend`

## 环境

- 操作系统：Windows（PowerShell 5.1.22621.1778）
- Python：3.13.7（项目指南推荐 3.11/3.12；本次依赖在 3.13 安装并通过离线测试）
- 虚拟环境：`backend/.venv`
- 数据库默认路径：`backend/data/linguaflow.db`，相对于 backend 工作目录解析
- DeepSeek Key：未配置（`check_env.py` 仅报告 `api_key_configured: False`，未输出密钥）

## 修改内容

- 修复 `scripts/windows_setup.ps1`、`windows_verify.ps1`、`windows_run.ps1` 文件首行非法反斜杠。
- 默认数据库路径统一为 `sqlite:///./data/linguaflow.db`。
- `requirements.txt` 增加 `pytest-asyncio`，使现有异步 Agent 测试可实际执行。
- `/ai/word-explain`、`/ai/sentence-analyze`、`/ai/paragraph-analyze` 接入 DeepSeek 客户端，校验 JSON 输出并持久化 `AIAnalysis`。缺少 Key 时安全返回 503。

## 实际执行证据

### 测试与编译

命令：`python -m compileall app`  
结果：通过。

命令：`python -m pytest -q`  
结果：`9 passed, 1 warning`。警告为 Starlette/httpx 兼容性弃用提示。

### Alembic 与 SQLite

使用临时数据库 `backend/data/linguaflow_migration_check.db`：

- 首次 `alembic upgrade head`：通过，revision `0001_initial`。
- 重复 `alembic upgrade head`：通过，无重复迁移错误。
- `alembic current`：`0001_initial (head)`。
- SQLite schema 检查：23 个普通表、`paragraph_fts` 虚拟表、3 个段落触发器。
- 应用数据库连接启用 `PRAGMA foreign_keys=ON`；独立检查连接未安装应用事件钩子，不能据此替代应用运行时验证。

### FastAPI 与业务冒烟

命令：`python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`  
结果：启动成功，Swagger 地址 `http://127.0.0.1:8000/docs`。

`smoke_test.py` 实际结果：

- health：HTTP 200
- 创建文章：HTTP 201，article_id `a02754a6-7c83-4c17-bcf6-dedcbefa8d19`
- 读取正文：HTTP 200，paragraph_count 1，标题匹配
- smoke_test：PASS

## 未执行或未完成

- 真实 DeepSeek Chat Completion：未执行，原因是本机 `backend/.env` 不存在且未配置 Key。
- DeepSeek Function Calling 和 Agent Live E2E：未执行，不能用 Mock 结果替代。
- Agent 写入确认批准/拒绝的真实数据库闭环：未执行，依赖真实模型任务。
- `contract_routes.py` 中偏好、批注、复习、学习看板等若干接口仍为 501 占位。
- 网页抓取仍 fail-closed 返回 501，符合当前 SSRF 安全边界。
- 文章创建接口目前未自动生成 Sentence 记录；句子级来源需后续补充解析服务和迁移/测试。

## 安全记录

报告未包含 API Key、Authorization header、`.env` 内容或密钥长度/前缀。未删除现有数据库或用户数据。
