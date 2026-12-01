# LinguaFlow 阶段1验收报告

## 环境

- 虚拟环境：`backend/.venv`
- Python：`backend/.venv/Scripts/python.exe`
- Python 实际解释器：`C:\Users\30645\Desktop\外刊学习助手\linguaflow_technical_attachments\backend\.venv\Scripts\python.exe`
- pytest：8.4.2
- 前端：当前仓库没有 frontend 工程，本阶段未执行前端检查。

## 修改文件

- `backend/app/services/article_import.py`：正文清洗、段落/句子解析、偏移量、SHA-256、版本导入。
- `backend/app/api/routes.py`：手动导入、TXT 请求体导入、文章搜索接口。
- `backend/app/agent/service_stubs.py`：`search_articles` 支持标题和 FTS 正文检索。
- `backend/tests/test_article_import.py`：阶段1独立 SQLite 测试。

## 已完成

文章写入 `articles`、`article_versions`、`paragraphs`、`sentences`，保留历史版本；正文清洗后计算 SHA-256；同一用户同标题或同 URL 且正文相同判定重复，正文相同但标题/URL不同可作为不同文章；句子和段落保存原文偏移量。现有 SQLite FTS5 触发器用于段落检索，API 返回真实文章和段落；Agent 的 `search_articles` 与 `get_article_content` 使用真实 SQLAlchemy/SQLite 数据。

TXT 接口为 `POST /api/v1/articles/upload`，以 TXT 请求体传入，文件名通过 `filename` 查询参数校验，避免引入当前虚拟环境未安装的 multipart 依赖。

## 测试

执行命令：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app
```

结果：**13 passed, 0 failed**；编译检查通过。测试使用独立内存 SQLite，不污染正式数据库。覆盖正常导入、重复导入、同正文不同文章、空正文、缩写/小数/引号拆句、偏移量、版本保留、FTS 和 Agent 实际读取。未使用 Mock 验证数据库或文章工具；DeepSeek API 未在阶段1调用。

## 数据库与 Agent 闭环

测试中通过 SQL 查询验证文章、版本、段落、句子真实存在，并通过 FTS 查询命中正文，再调用 `build_services(db)["search_articles"]` 和 `get_article_content` 返回真实 ID、标题、段落正文。

## 尚未解决的问题

- TXT 上传目前采用原始 TXT 请求体，不是 multipart/form-data；若要兼容浏览器 multipart，需要在部署环境安装 `python-multipart` 并改回 `UploadFile`。
- 正式数据库未被测试写入；需要在用户指定的备份策略下运行迁移/数据验收。
- FTS 表由现有 `init_db`/Alembic 创建，内存单元测试显式创建 FTS 表以验证检索。

阶段1关键测试已通过，未进入阶段2。
