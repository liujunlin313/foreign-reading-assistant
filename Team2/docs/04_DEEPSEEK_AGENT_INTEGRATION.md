# LinguaFlow DeepSeek Agent 集成说明

## 已接入的真实工具

- `search_articles`：查询当前用户已入库文章。
- `get_article_content`：读取文章版本、段落及定位。
- `evaluate_difficulty`：计算并持久化可解释的启发式难度分。
- `explain_word`：调用 DeepSeek 进行语境词汇分析。
- `analyze_sentence`：调用 DeepSeek 进行句法分析。
- `analyze_paragraph`：调用 DeepSeek 进行段落逻辑分析。
- `add_vocabulary`：验证文章/版本/句子关系后保存词汇来源（需用户确认）。
- `get_vocabulary`：查询生词。
- `search_knowledge`：优先使用 SQLite FTS5，返回原文段落证据。
- `save_reading_progress`：验证文章版本和段落后保存进度。
- `get_due_reviews`：读取到期复习条目。
- `summarize_article`、`extract_outline`：读取真实文章正文后调用模型分析。

只有已注入真实处理器的工具会暴露给 DeepSeek；尚未实现的工具不会出现在工具 Schema 中。网页爬虫和 TXT 导入仍需在安全采集模块完成后接入。

## 配置

在 `backend/.env` 中配置：

```env
DEEPSEEK_API_KEY=你的密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_TIMEOUT=60
DEEPSEEK_MAX_TOOL_ROUNDS=6
```

不要把密钥放入前端或提交 Git。

## 启动

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # Windows 可手动复制
# 编辑 .env 填入 DEEPSEEK_API_KEY
alembic upgrade head
uvicorn app.main:app --reload
```

访问 `http://127.0.0.1:8000/docs`。

## API

- `POST /api/v1/agent/tasks` 创建并运行 Agent 任务。
- `GET /api/v1/agent/tasks/{task_id}` 查询任务。
- `GET /api/v1/agent/tasks/{task_id}/steps` 查询工具执行轨迹。
- `POST /api/v1/agent/tasks/{task_id}/confirm` 恢复等待确认的写入任务。请求体 `{"approved": true}` 或 `false`。

任务状态 `needs_input` 表示存在待确认副作用。确认后执行器才会执行写入，并从保存的对话状态继续调用模型。

## 当前边界

- Agent 任务在 API 请求生命周期内同步执行，当前适合本地课堂演示；长任务应升级到后台任务队列。
- `crawl_article`、`import_article`、SRS 提交、词频等尚未实现的工具会 fail closed。
- 目前单用户模式使用 `DEFAULT_USER_ID`，不是多租户认证系统。
- 词汇/句子/段落 AI 输出采用 JSON 解析校验，但仍需用真实 API Key 做供应商集成测试和提示词评测。
