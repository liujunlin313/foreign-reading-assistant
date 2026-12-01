# 示例外刊数据说明

[demo/](../demo/) 下的四篇英文文章是为 LinguaFlow 编写的原创教学示例。每篇文章单独保存为 UTF-8 TXT，文件名直接使用标题，正文按空行分段。

从仓库首次运行时，示例导入命令会将文章写入本机的 `backend/data/linguaflow.db`，并为每篇文章建立以下记录。
- Article 与 ArticleVersion
- Paragraph
- Sentence（句子级字符偏移）
- SQLite FTS5 段落索引

在仓库根目录启动 PowerShell，执行以下命令即可首次导入或再次导入。
```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.seed_demo_articles
```
该脚本按标题幂等导入，不会覆盖已有同名文章或删除用户数据。
