# 外刊阅读助手

手机热点共享、Docker 部署、公共书库迁移和团队邮件请看[部署与真机使用说明](docs/HOTSPOT.md)。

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

## 注册、跨端续读与移动阅读

打开本机 http://127.0.0.1:8000 注册。同一账号在不同浏览器共享书架、段落书签、生词和复习记录。旧学习库的管理员可以在原机用一次性认领码把原资料交给指定账号。邮箱验证码用于绑定和找回密码，发信账户在学习后端配置。[账号与 SMTP 配置](backend/README.md)

同一 Wi-Fi 下联调时，在项目根目录运行 `.\backend\scripts\windows_run.ps1 -BindAddress 0.0.0.0`，在手机浏览器打开电脑局域网 IP 的 8000 端口。书库服务继续监听本机回环地址。正式使用和手机离线刷新需要 HTTPS，同站点代理到学习后端，并设置 `COOKIE_SECURE=true`。在阅读页先下载要离线阅读的章节或文章。

登录后在“按主题找外刊”选择语种和刊源，可留空主题浏览，再保存正文。打开“适合我的文章”查看个人库近期 24 篇中的候选和排序理由。精读页可从关键词及 AI 引用跳回具体版本和段落。有至少三个重合生词时显示个人难度估计，否则按材料基础难度排序。启用上下文问答时在后端配置 `DEEPSEEK_API_KEY`。

### 可选刊源和语种

| 刊源 | 原文语种 | 在线发现方式 |
| --- | --- | --- |
| Debian News | 英、德、西、法、意、荷、葡、希腊、瑞典、捷克、韩 | 官方翻译目录发现编号，再读取对应语种的公告。关键词搜索覆盖该语种最近 12 则。 |
| Global Voices | 英、西、法、葡、意、德、荷、俄、希腊、阿拉伯、繁体中文、日、印地、孟加拉 | 按所选语言站点检索文章，保留原文链接和署名。 |
| PLOS ONE、PLOS Biology、PLOS Climate | 英 | 经 Europe PMC 按期刊检索，读取开放全文。 |

各语言版独立更新。同一公告可有多个译本，具体发布时间和可下载范围以该语言的出版记录为准。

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
$reader = Get-Credential -Message '输入已注册的阅读账号和密码'
$login = @{ username = $reader.UserName; password = $reader.GetNetworkCredential().Password } | ConvertTo-Json
$null = Invoke-RestMethod "$learningUrl/auth/login" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($login)) -SessionVariable readerSession
$article = Invoke-RestMethod "$learningUrl/articles" -WebSession $readerSession -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($payload))
Invoke-RestMethod "$learningUrl/articles/$($article.id)/content" -WebSession $readerSession
```

完整书籍保存在书库中，学习后端保存本次选取的正文、句子和学习记录。版本号、章节编号与段落偏移一同保存在来源链接里。改变端口或迁移机器后，访问原链接需要使用对应的书库地址和同一份书库数据。
