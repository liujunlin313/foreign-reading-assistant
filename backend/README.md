# 知阅 LinguaFlow 学习后端

FastAPI 提供文章导入、阅读进度、生词本、学习笔记和智能体接口。SQLite 保存文章版本、段落、句子及其 FTS5 全文索引。根目录的 `demo/` 提供四篇原创教学材料。

## 在 Windows 启动

从仓库根目录进入 `backend`。以下命令使用本机已安装的 Python 3.13，创建独立环境并安装当前锁定的版本。

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed_demo_articles
.\scripts\windows_run.ps1
```

复制示例配置适用于首次安装；已有 `.env` 时跳过该行。默认 SQLite 文件是 `backend/data/linguaflow.db`，由本机创建。示例导入可以重复执行。打开 [阅读工作台](http://127.0.0.1:8000/) 或 [API 文档](http://127.0.0.1:8000/docs)。

## 运行与验证

在 `backend` 目录运行 `.\.venv\Scripts\python.exe -m pytest -q` 执行自动化测试。`GET /api/v1/system/health` 用于检查服务，`GET /api/v1/system/ai-health` 用于检查 AI 配置。实际调用 DeepSeek 前，在本机 `.env` 填写 `DEEPSEEK_API_KEY` 并重启服务。

工作台支持粘贴正文、上传 TXT、DOCX 和带文字层的 PDF，上传文件最大 20 MB。导入后可阅读文章、记录进度、收藏生词和添加笔记。扫描 PDF 需要先做 OCR。

书库节选的导入命令见[书库节选导入示例](../docs/TECHNICAL_HANDOFF.md#书库节选导入示例)。示例文章、演示步骤和接口历史资料见[教学文章](../demo/)、[演示讲稿](../docs/DEMO_SCRIPT.md)与[交付报告](../docs/)。

## 获取在线期刊文章

学习服务通过 Europe PMC 检索 PLOS ONE 的开放英文文章，可用英文主题 `solar energy` 体验。`GET /api/v1/periodicals/search?q=solar%20energy` 返回标题、作者、日期和 PMC 编号。向 `POST /api/v1/periodicals/acquire` 提交 `{"id":"PMC13225426"}` 后，使用返回的 `article_id` 打开正文。浏览器获取时传入 `prefer_local: true`，已有文章直接打开。省略该选项时会重新向刊源检查版本。导入会保留出处及可识别的 CC BY 或 CC0 许可，复取相同内容返回已有文章，更新的正文保留为新版本。

在 `GET /api/v1/periodicals/tasks/PMC13225426` 查看导入次数、状态和错误。来源超时或临时中断后可再次获取，也可以调用 `POST /api/v1/periodicals/tasks/PMC13225426/retry`。若直接提交链接，`POST /api/v1/crawler/fetch` 接受 Europe PMC 的 `https://europepmc.org/articles/PMC…` 链接。

## 账号、邮箱与旧学习库

每位读者以独立用户名注册，使用至少 10 个字符的密码。已登录的读者可验证当前密码并绑定邮箱，密码找回使用该已验证邮箱。重置成功会撤销此账号所有设备的会话。书库和内置公开资源可跨账号访问，个人学习材料保存在各自账号下。

如需接管升级前的本机学习数据，在原机 `backend` 目录执行 `.\.venv\Scripts\python.exe -m scripts.claim_local_account`，把终端生成的 15 分钟一次性认领码填在注册表单中。此流程保留原有的用户 ID、文章和生词关系。普通注册创建独立账号。

真实邮箱收件需要在 `backend/.env` 设置 `SMTP_HOST`、`SMTP_FROM`、`SMTP_USERNAME` 和 `SMTP_PASSWORD`。默认 587 端口使用 STARTTLS；可将 `SMTP_SECURITY=ssl`、`SMTP_PORT=465` 用于直接 TLS。注册和账号密码登录可独立使用。验证码 10 分钟内有效，一次性使用，五次错误后失效。外网部署使用 HTTPS 并设置 `COOKIE_SECURE=true`。
