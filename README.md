# 外刊阅读助手

书库负责找到一本书、保存原件，并按版本和段落提供正文。学习后端将选定的阅读材料存成文章，支持生词、笔记、阅读进度和 AI 辅助学习。

| 目录 | 负责的功能 | 本机入口 |
| --- | --- | --- |
| [library/](library/README.md) | Gutenberg 采集、PostgreSQL 书库、章节与段落分页 | PowerShell 命令行或 `http://127.0.0.1:8765` |
| [backend/](backend/README.md) | FastAPI 学习服务、SQLite 文章库与段落索引 | 阅读工作台 `http://127.0.0.1:8000/`，接口文档 `/docs` |
| [demo/](demo/) | 四篇可离线导入的英文教学文章 | 从学习后端运行 `python -m scripts.seed_demo_articles` |
| [docs/](docs/) | 接口设计、演示讲稿、实现与交付报告 | [课堂演示](docs/DEMO_SCRIPT.md) |

## 浏览器验收

两个服务默认使用本机端口 8765 和 8000。在书库已配置的电脑上，从仓库根目录在两个 PowerShell 窗口分别运行以下命令，然后打开 http://127.0.0.1:8000/ 。

```powershell
# 窗口一（本地 PostgreSQL 集群）
.\library\start-db.ps1
.\library\reader.ps1 serve
```

```powershell
# 窗口二
.\backend\scripts\windows_run.ps1
```

- 在书架中找 `War and Peace`，选择章节、调整字号和行距；关闭后重新打开可回到保存的段落。
- 在找外刊中搜索 `solar energy`，可以从 Europe PMC 收录的 PLOS ONE 文章中获取全文。重复获取同一版本会保留同一文章。查找外刊和获取较罕见词的词典释义需要互联网。
- 在原文中选中一个单词，查看释义、词频及上下文。收藏后可在生词本更改掌握度、删除或跳回这次出现的位置。
- 在学习日历查看当天读过的材料并继续阅读。书架支持按 1–5 级难度筛选。文章按当前版本评分，长书从全书不同位置取样，使用句长和长词比例估算；字数样本不足时显示未评级。

## 第一次运行

在仓库根目录打开 PowerShell。只体验学习功能时，按[学习后端说明](backend/README.md)建立 Python 环境、导入示例并启动服务即可。普通文章导入与阅读可离线使用，调用 DeepSeek 时才需要在 `backend/.env` 配置密钥。

需要查书时，另外按[书库安装说明](library/README.md)配置 PostgreSQL，在 `library` 下运行 `.\reader.ps1 init`。原开发机的书库曾有 501 本；新克隆只包含代码、建表脚本和教学示例。可以恢复单独交接的数据库备份、原文与目录快照，也可以运行 `.\reader.ps1 get 2600` 获取单本，或用 `.\reader.ps1 seed --limit 500` 从来源重新采集。

## 从书库节选一页到学习工作台

在不同终端分别启动 `.\library\reader.ps1 serve` 和 `.\backend\scripts\windows_run.ps1`。以下示例假定书库中已有《战争与和平》（编号 2600）。从指定章取最多三个正文块，把节选作为一篇文章保存到学习后端，同一节选可以按来源链接定位。

```powershell
$bookId = 2600
$section = 38
$offset = 0
$libraryUrl = 'http://127.0.0.1:8765'
$learningUrl = 'http://127.0.0.1:8000/api/v1'
$toc = Invoke-RestMethod "$libraryUrl/books/$bookId/contents"
$pageUrl = "$libraryUrl/books/$bookId/read?section=$section&offset=$offset&limit=3&version=$($toc.version_id)"
$page = Invoke-RestMethod $pageUrl
if (-not $page.blocks.Count) { throw '该位置没有正文，请从目录中选择有效的章节和偏移。' }
$payload = @{
    title = "$($toc.book.title) · 章节 $section · 起始段 $offset"
    content = $page.blocks.body -join "`n`n"
    author = $toc.book.authors -join ', '
    source_name = 'Project Gutenberg'
    source_url = $pageUrl
    source_type = 'web'
} | ConvertTo-Json
$article = Invoke-RestMethod "$learningUrl/articles" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($payload))
Invoke-RestMethod "$learningUrl/articles/$($article.id)/content"
```

完整书籍保存在书库中，学习后端保存本次选取的正文、句子和学习记录。版本号、章节编号与段落偏移一同保存在来源链接里。改变端口或迁移机器后，访问原链接需要使用对应的书库地址和同一份书库数据。
