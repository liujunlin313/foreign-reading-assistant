# 知阅 LinguaFlow — 课堂演示 MVP

面向外刊阅读和英语学习的智能体：DeepSeek 理解需求，Python 工具访问真实 SQLite 文章库并执行分析，最后返回结果。

## Windows 运行（优先复用现有 .venv）

1. 解压本压缩包到一个短路径，例如 `D:\\LinguaFlow-MVP`。
2. **最省时间的做法：** 从你原来的 LinguaFlow 项目中，将 `backend\\.venv` 复制到新包的 `backend\\.venv`，并将原来的 `backend\\.env` 复制到新包的 `backend\\.env`。这样不用重新安装依赖，也保留你自己的 DeepSeek 配置。若原环境不可复用，再在 backend 目录执行：
   ```powershell
   py -3.11 -m venv .venv
   .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
   ```
   Python 3.11/3.12 优先；也可使用项目原来验证通过的 Python 版本。
3. 复制 `backend\\.env.example` 为 `backend\\.env`，只在本机填写：
   ```env
   DEEPSEEK_API_KEY=你的真实密钥
   DEEPSEEK_BASE_URL=https://api.deepseek.com
   DEEPSEEK_MODEL=deepseek-chat
   ```
   不要把 `.env` 发给别人或提交 Git。
4. PowerShell 进入 `backend`：
   ```powershell
   cd D:\\LinguaFlow-MVP\\linguaflow_technical_attachments\\backend
   .\\.venv\\Scripts\\python.exe -m pytest -q
   .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
5. 浏览器打开：
   - 智能体演示页面：`http://127.0.0.1:8000/`
   - API 文档：`http://127.0.0.1:8000/docs`
   - 后端健康：`http://127.0.0.1:8000/api/v1/system/health`
   - AI 配置：`http://127.0.0.1:8000/api/v1/system/ai-health`

首次启动会自动创建本地 SQLite 数据库和 FTS5 索引。数据库目录为 `backend/data/`。

## 课堂演示

1. 在页面左侧导入 `demo/why_sleep_matters.txt` 的内容。
2. 让 Agent 总结该文章，观察真实工具执行步骤。
3. 提出新约束：改成 CET-6 难度并解释三个词。
4. 查询文章库中不存在的主题，观察 Agent 是否诚实说明无结果。

详细讲稿见 `docs/DEMO_SCRIPT.md`；3–4页报告见 `docs/PROJECT_REPORT.md`。

## 本包包含

- `backend/app/`：FastAPI、SQLite、DeepSeek Agent、Python 工具和分析服务。
- `backend/alembic/`：现有 Alembic 迁移。
- `backend/tests/`：原有测试和本次交付测试。
- `demo/`：原创演示文章。
- `docs/`：项目报告和课堂演示脚本。

## 验证状态与边界

在本次交付制作环境执行 `python -m pytest -q`：**19 passed**。原有13项测试保留，本次增加6项测试。已检查应用启动、首页与健康路由、长文分块，以及模拟模型驱动的 Agent → Python 工具 → 最终答复流程。

真实 DeepSeek API 是否可用取决于你本机 `.env` 中的密钥、网络和账户额度。本交付包不包含 API Key，也不声称替你完成了本机实时联网测试。启动后先查看 `/api/v1/system/ai-health`，确认 `configured: true`，再做真实 Agent 演示。

## 安全与范围

- 不包含 `.env`、API Key 或旧 `.venv`。
- 不包含上传压缩包中的临时 smoke-test 数据库；首次启动会创建干净数据库。
- 网页爬虫接口仍保持关闭（501），本次不演示任意 URL 抓取。
- 本版默认本地单用户，适合课堂原型，不是多用户生产部署。

## 本次界面与消息修订

- 每个 Agent 任务由前端只创建一条助手消息；答案正文与任务状态、任务 ID、实际工具执行记录由 API 合并返回，避免拆成多条消息。
- 回答区域使用安全的轻量 Markdown 渲染，支持标题、粗体、斜体、列表、引用、表格、分隔线和代码块。
- 点击回答卡片可打开居中阅读窗口，支持字号选择/增减、文字颜色切换，支持点击遮罩或 Esc 关闭。
- 首页改为浅薄荷绿与白色卡片的阅读工作台布局，适配窄屏；导航与提示文案改为阅读场景表达。


## 本次完善内容（MVP Refined v2）

- 文章列表支持标题关键词与主题筛选。
- 阅读器从 SQLite 加载真实正文；打开文章时恢复上次滚动位置，并自动保存阅读进度。
- 阅读器支持选中词语后写入生词本，保存文章、版本、原句及语境关联。
- 阅读笔记支持写入与再次读取。
- 文章内容接口返回 Paragraph 下的 Sentence 记录。
- 首页右侧「最近阅读」改为「阅读提示」；移除无动作的导航、伪搜索、帮助按钮和空白日历卡片。
- `backend/data/linguaflow.db` 已包含四篇原创教学示例文章及 FTS5 索引。示例不是外部媒体真实刊发内容，避免误标来源。

详细说明见 `docs/SAMPLE_ARTICLES.md`。


## V3.1 文档导入补充

文章导入支持粘贴正文，以及上传 `.docx`、文本型 `.pdf`、`.txt` 文件。文件最大 20 MB。扫描版 PDF 需先 OCR。安装依赖后按原 Windows 启动步骤运行；上传文件会进入与手动粘贴相同的文章入库流程。详细修改和测试记录见 `docs/DELIVERY_REPORT_V3.1.md`。
