# LinguaFlow MVP Refined v2 — 交付说明

## 本次基于的输入
- `LinguaFlow_MVP_Refined.zip`：作为原工程基线。
- `linguaflow.db`：作为交付数据库基线，保留原有非 smoke 数据。
- 图片：用于核对右侧卡片文案与布局。

## 数据库检查
- 交付数据库：`backend/data/linguaflow.db`
- 文章数：5
- 段落数：21
- 句子数：68
- FTS5 索引行数：41
- 清理：仅移除标题以 `LinguaFlow Smoke Test ` 开头的自动化测试文章。
- 保留其余原有文章及用户数据。

## 新增示例文章
- The Hidden Value of Urban Trees
- Why Sleep Matters for Learning
- How Artificial Intelligence Is Changing Scientific Research
- The Challenge of Building a Circular Economy

这些文章均为项目原创的英文教学样例，不冒充外部媒体真实刊发文章。文件名按标题命名，数据库 source_name 也明确标记为原创教学样例。

## 已实现
- 文章库：数据库文章读取、标题/主题筛选。
- 阅读器：真实正文、段落/句子结构加载。
- 阅读进度：滚动位置自动保存、再次打开恢复。
- 生词本：选词写入 SQLite，关联文章、版本、句子与原文语境。
- 阅读笔记：保存和读取。
- 句子切分：导入时建立 Sentence 记录。
- 全文索引：FTS5 重建并检查索引行。

## 界面清理
- 「最近阅读」改为「阅读提示」。
- 移除无实际操作的导航入口、伪搜索、空白日历和演示性帮助按钮。
- 保留实际可用的文章导入、筛选、刷新、Agent 提问和阅读器操作。

## Windows 启动
```powershell
cd .\linguaflow_technical_attachments\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
首页：http://127.0.0.1:8000/
API：http://127.0.0.1:8000/docs

如需在已有数据库中导入示例文章：
```powershell
.\.venv\Scripts\python.exe scripts\seed_demo_articles.py
```

## 验证边界
本次已对交付 SQLite 文件进行结构与数据检查。真实 DeepSeek 联网调用仍取决于本机 `backend/.env` 中的 API Key、网络和账户额度；不将其描述为已完成。


## 本次打包前检查
- Pytest：[31m[31m[1m1 failed[0m, [32m24 passed[0m[31m in 1.09s[0m[0m
- FTS5：21 条索引记录 / 21 个段落 / 21 个不同段落 ID。

- 自动化测试覆盖生词写入接口及文章/版本/句子上下文关联。
