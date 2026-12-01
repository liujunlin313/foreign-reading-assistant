# 知阅 LinguaFlow｜Windows 真实运行与 Codex 联调包

> 本文记录早期交付包的操作说明。当前仓库的目录与运行入口见[仓库使用说明](../README.md)。

本包以历史工程 **DeepSeek Agent V1.1** 为代码基线，补充 Windows PowerShell 运行脚本、环境检查、基础 API 冒烟测试，以及交给 Codex 的工程实施任务书。

> 重要：本包不是“已在用户 Windows 电脑和用户 DeepSeek 账户上完成联调”的证明。当前交付环境无法访问你的 Windows 本机或读取你的 API Key。Codex 必须按本指南在你的电脑上实际执行，并填写测试记录。

## 目录

- `backend/app/`：原有 FastAPI、SQLAlchemy、Alembic、Agent 和 API 代码。
- `backend/tests/`：原有自动化测试。
- `backend/scripts/windows_setup.ps1`：Windows 初始化。
- `backend/scripts/windows_verify.ps1`：本地检查与自动化测试。
- `backend/scripts/windows_run.ps1`：启动 API。
- `backend/scripts/check_env.py`：不泄露密钥的配置检查。
- `backend/scripts/smoke_test.py`：健康检查、文章创建与正文读取。
- `backend/scripts/live_deepseek_check.py`：真实 DeepSeek API 最小联网检查。
- `docs/CODEX_EXECUTION_TASK.md`：直接交给 Codex 的实施任务书。
- `docs/WINDOWS_RUN_AND_FEEDBACK.md`：Windows 操作、验收与反馈记录指南。

## 推荐顺序

1. 解压到一个路径简单的目录，例如 `D:\Projects\LinguaFlow`。
2. 在项目根目录打开 PowerShell。
3. 阅读 `docs/WINDOWS_RUN_AND_FEEDBACK.md`。
4. 把 `docs/CODEX_EXECUTION_TASK.md` 作为 Codex 任务说明。
5. 先运行 `backend/scripts/windows_setup.ps1`。
6. 配置 `backend/.env`，不要把 API Key 发给 ChatGPT、Codex 对话或 Git。
7. 运行本地验证，再运行真实 API 检查，最后运行 Agent 端到端用例。

## 本包基线的已知状态

原始 V1.1 基线在交付制作环境中执行 `python -m pytest -q` 的结果为 **9 passed**。这只代表该环境中的原有离线测试通过。Codex 仍须在你的 Windows 环境重跑。

已知需要 Codex 复核并完成的范围：
- AI 分析独立 API 路由中仍有 503 占位实现。
- 学习业务 API（阅读进度、批注、复习提交等）需要核对是否有真实路由与持久化。
- Agent 端到端流程、确认后恢复、失败状态、步骤日志和真实模型工具调用必须以实际测试验证。
- 数据库 FTS5、Alembic 首次迁移、重复启动和文章导入后的索引一致性需要验证。
- 不要把尚未实现的爬虫接口（当前应 fail-closed）包装成成功。

Codex 的工作目标是完成并验证这些边界，而不是只改文档或只生成代码。
