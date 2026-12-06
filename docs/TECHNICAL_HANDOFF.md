# 技术设计与复核方法

## 内容和学习记录如何关联

书库下载原件后保存书目及版本，在 PostgreSQL 中按章和正文块读取。浏览器请求当前页所需的段落。公共外刊进入 SQLite 的公共文章与版本表，保留来源、作者、时间和许可。账号收藏引用材料标识，生词来源同时记录正文版本、段落与选区位置。两人收藏同一篇公共材料时，可以共享正文，各自保有私人的学习记录。

从书架输入书名后先查本地结果。应用可利用书名别名、词序和词形进行匹配，再按需要查询在线来源。在线命中与取得可读正文是两个步骤。下载受发布方可用性和材料许可影响。只有可读取的版本才能用于划词与原文定位。

## 阅读、问答和同步

浏览器通过同一站点访问阅读、词典和账号接口。桌面和手机独立登录，阅读位置按材料版本和段落同步。分享链接明确指定位置时优先展示它；普通回访可使用续读卡。手机离线阅读要求先在安全来源保存正文。同一局域网中使用自签发站点证书时，先按部署文档在设备上建立信任。

词卡先解析原文选区，再匹配短语、缩略词或词形。收藏需要账号。复习按词条学习记录安排到期时间。朗读优先使用设备上匹配语种的声音；设备缺少声音或初始化失败时，页面从当前阅读站请求短段音频。Docker 内的 eSpeak NG 可在没有互联网的局域网中合成语音。手机与阅读站断开后，朗读取决于手机本身的语音能力。AI 问答由后端按材料版本取回原文片段，检查模型提供的引用编号。未配置模型密钥时，界面能够提示配置状态。

## 复核步骤

### 活动日志与问答计量

阅读器在实际呈现材料、翻页或展示词卡时报告行为；学习时段在离开、切后台或达到空闲上限时结束。服务端按登录会话确定读者，记录连接来源和浏览器设备。每条客户端事件有独立编号，重试不会复制同一条记录。问答由 Python 后端另行计量，记录用户提交的问题、业务接口实际返回的回答和各次 DeepSeek 调用的耗时及用量。问答接口不向监控日志写入系统提示或密钥。监控账号独立于学习账号，登录后可在时间线查看记录和完整回答。[监控启动与访问](HOTSPOT.md#阅读活动监控)

### 验收场景

| 复核项 | 操作和判据 |
| --- | --- |
| 第一次安装 | 在空环境运行根目录启动脚本。首次建表后，公共书架应可直接打开。恢复完整书库的方法见[部署说明](HOTSPOT.md)。 |
| 资料与阅读 | 本地书库有《红与黑》时，检索中文名、打开第一章，更改字号和行距。随仓种子也应能直接阅读。 |
| 学习记录 | 登录后将词加入生词本，检查掌握度和删除操作；从词条点击回原文；标记阅读后在日历打开同一材料。 |
| 登录与分享 | 在独立浏览器登录同一账号，打开分享的链接，核对材料版本与段落。退出账号后尝试打开私有文章。 |
| AI 证据 | 选一个含指代的句子，提问代词所指，检查引用是否与实际原文一致。 |
| 分屏与离线 | 桌面切换沉浸阅读，手机切换助手和正文；保存一篇材料后关闭网络，刷新并从离线列表重新打开。 |

容器状态使用 `.\deploy\reader.ps1 status` 检查。热点链路可在仓库根目录运行 `python deploy/doctor.py`。后端回归位于 [backend/tests](../backend/tests)，浏览器逻辑回归位于 [backend/tests-js](../backend/tests-js)，书库回归位于 [library/tests](../library/tests)。开发环境的运行说明见[学习后端](../backend/README.md)与[书库](../library/README.md)。

## 演示章节与回归命令

交接包中的 `知阅-功能演示.mp4` 全长 4 分 31 秒，含普通话旁白与真实的英语朗读音轨。

| 时间 | 画面与验收点 |
| --- | --- |
| 00:05 / 00:23 / 00:50 | Docker 部署和热点分享页；书架与学习日历；从 TXT 打开新闻并调整字号、行距。 |
| 01:05 / 01:17 / 01:35 | 在原句上看长难句结构、听英音女声，再划选 CL，按 Tab 填问题并点依据回原文。 |
| 01:59 / 02:08 | 电脑翻页，同一账号在移动浏览器模拟中回到第五章第 31 段。 |
| 02:30 / 02:52 | 从 LTS 词条进入「今日复习」，查看释义、评分，然后在生词本核对下次复习日期。 |
| 03:12 / 03:17 / 03:40 | 监控中核对 AI 耗时与用量；跨端位置冲突与断网恢复；六个账号同屏实录。 |
| 04:05 | 团队如何根据试用发现问题、决定修改，再由 AI 编程助手实现和验证。 |

在部署主机运行 `python deploy/doctor.py` 可以检查热点地址的 HTTP、受信任 HTTPS、公共书架及版本化长书接口。交付录制时四项均通过。移动端画面采用浏览器模拟，实体手机可按热点指南执行同一验收流程。两批各 6 个全新账号的本机并发测试中，72 次翻页的 P95 为 110 毫秒，72 次划词到首个有效词义的 P95 为 219 毫秒。逐次数据和测试环境见交接包中的 `六账号并发验收.json`，这些数字对应本机阅读与词典操作。

从仓库根目录可分别运行下面的回归。Python 命令使用对应子项目已安装依赖的环境；虚拟环境的准备步骤见各自的 README。主分支的检查定义见[测试工作流](../.github/workflows/team-update.yml)。

~~~powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location
Push-Location library
.\.venv\Scripts\python.exe -m unittest discover -s tests
Pop-Location
node --test backend/tests-js/*.test.cjs
python -m unittest discover -s .github/scripts
~~~

## 书库节选导入示例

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

## 工程依赖与许可

FastAPI、SQLAlchemy 采用 MIT，PostgreSQL 使用 PostgreSQL License，SQLite 属于公有领域，Caddy 使用 Apache-2.0，可选 MinIO 服务使用 AGPL-3.0。Python 依赖及其版本列于[学习后端依赖](../backend/requirements.txt)和[书库依赖](../library/requirements.txt)。通用搜索套件迁入的段落拆分逻辑位于[书库解析器](../library/vendor/searchkit_parsers.py)。
