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

书库节选的导入命令见[仓库使用说明](../README.md)。示例文章、演示步骤和接口历史资料见[教学文章](../demo/)、[演示讲稿](../docs/DEMO_SCRIPT.md)与[交付报告](../docs/)。
