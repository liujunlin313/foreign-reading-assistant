# 知阅 LinguaFlow · 外刊学习助手

知阅把找书、读原文、查词和复习连成一条路径。桌面可以并排看书架、正文和知阅助手，手机使用同一套账号和阅读位置。公共外刊和长书按版本引用，每条生词记录都能关联到收藏时的原文。

## 在 Windows 上运行

需要 PowerShell、使用 Linux 容器的 Docker Desktop，以及能够下载镜像和依赖的首次构建环境。从本仓库根目录运行：

~~~powershell
.\run.ps1
~~~

脚本会准备数据库和公共外刊、启动服务并打开浏览器。桌面模式下，最后一个阅读页面关闭并经过空闲宽限期后，服务会自动停止。仅在本机使用时可运行 `.\run.ps1 -LocalOnly`。手机和电脑演示时建议使用常驻模式：

~~~powershell
.\deploy\reader.ps1 start
~~~

电脑打开 <http://127.0.0.1:8780/>。手机连入同一 Wi-Fi 或热点，使用启动时生成的 `.reader-local/join.html` 扫码。手机登录与断网刷新使用受信任的 HTTPS。演示结束执行 `.\deploy\reader.ps1 stop`，再次启动可继续读取已保存的数据。故障诊断、证书和公共资料包迁移见[部署说明](docs/HOTSPOT.md)。

## 一次完整的使用流程

部署者可在电脑上打开 [阅读活动监控](http://127.0.0.1:8780/monitor/admin/activity)，用独立的监控账号查看阅读时段、翻页、划词和 AI 问答用量。首次配置和日志保留规则见[部署说明](docs/HOTSPOT.md#阅读活动监控)。

1. 注册或登录。从左侧按书名、作者、语种、主题或难度找材料。已有书库可搜索「红与黑」。本地无匹配时，应用会尝试其他在线来源。新安装已带 57 篇公共外刊，覆盖 11 种语种；长书需另行采集或恢复公共书库备份。
2. 打开正文后，点「朗读」从当前可见段落读到页末，或划选一个词，在词卡点「朗读本句」。英语可以组合选择英音、美音与男声、女声，切换后从当前句开头重读。本浏览器记住该账号的选择。沉浸模式下从「阅读工具」打开控件。长书按章、按段分页，英语考试标签是阅读难度估计。
3. 登录后划词或向助手问词义，即可在生词本查看释义和原句。询问代词指向会保留在对话里。查同一个词满 3、5、10 次，其他材料中的这个词也会出现三档浅色底纹。读到 5 个新位置且没有再查词时减淡一档，累计 15 个时隐藏。离线划词联网后同步。
4. 在知阅助手结合原文提问，点回答中的证据回到原文。使用 AI 时在本机的 `.reader-local/deepseek-api-key.txt` 第一行填写自己的 DeepSeek API Key，再重新启动。离线词典和已导入材料可独立工作。
5. 在生词本或「今日复习」打开到期卡片。按时点「记住」时，复习日依次是第 1、2、3、7、15、30 天，最后一次完成后自动移出。「忘记」从头排，「模糊」退一阶段，均在下一个本地自然日再看。也可以用词条右侧的 × 直接移除。在学习日历查看当天读过的材料，同一账号跨设备可回到同一版正文的同一段。

在英文材料中划词，点词卡里的「解析本句」，即可对照中文译文查看原句主干。点原文中带下划线的连接词，或点面板里的结构名称，可分别查看并列项、从句及其修饰对象。也可从知阅助手的「分析长难句」选择当前段落的一句。关闭面板即可继续阅读。

## 技术栈与数据

| 组件 | 职责 |
| --- | --- |
| [书库与命令行](library/README.md) | Python、PostgreSQL 和本地文件保存书目、版本、章节、正文块与下载原件。Docker 部署通过站点网关提供阅读接口。 |
| [学习后端](backend/README.md) | FastAPI、SQLAlchemy、SQLite、Alembic 处理公共文章、账号与个人学习数据。MinIO 可存储自定义头像。 |
| [阅读界面](backend/app/static/) | HTML、CSS、JavaScript、Service Worker 实现响应式阅读、选区和已保存内容的离线重开。 |
| [共享语言处理](packages/reading-metrics/) | 离线词典、词形、词频及难度估算。 |
| [部署](docs/HOTSPOT.md) | Docker Compose 编排，Caddy 同源代理 HTTP/HTTPS，局域网分享页提供二维码。 |

开发文档见[技术设计与复核方法](docs/TECHNICAL_HANDOFF.md)。准备演示时可使用[操作脚本](docs/DEMO_SCRIPT.md)。

## 第三方资源与许可证

- 书库使用 Project Gutenberg 目录及电子书，保留原件和来源链接。再分发时按每本书的版权声明和适用地区核对。[Project Gutenberg 使用条款](https://www.gutenberg.org/policy/permission.html)
- 外刊支持 Debian News、Global Voices，以及经 Europe PMC 发现的 PLOS 和 eLife 文章。公共归档校验来源、作者与许可。Debian 种子保留 MIT (Expat) 声明。开放论文按出版记录显示 CC BY 或 CC0，Global Voices 文章按原文署名和许可处理。[公共书架的数据与许可说明](docs/public-catalog.md)
- 随仓分发的离线词典索引来自 Princeton WordNet、Chinese Open Wordnet、Japanese Wordnet，原许可与引用随数据提供。英语练习词频由本地书库统计。[词典许可与来源](packages/reading-metrics/reader_lexicon/licenses/README.md) · [词频生成方法](packages/reading-metrics/reader_lexicon/licenses/English-frequency.md)
- 英语朗读优先使用设备上能确认口音和音色的本地语音，其余情况由阅读站 Docker 镜像内的 eSpeak NG 在 CPU 上生成 WAV，通过局域网播放。四种英语组合随镜像提供，无需 GPU、模型下载或 TTS API Key。手机离线且没有匹配的设备语音时，需要重新连上阅读站。包内许可见 `/usr/share/doc/espeak-ng/copyright`。[eSpeak NG 项目与许可证](https://github.com/espeak-ng/espeak-ng)
- FastAPI、SQLAlchemy 采用 MIT，PostgreSQL 使用 PostgreSQL License，SQLite 属于公有领域，Caddy 使用 Apache-2.0，可选 MinIO 服务使用 AGPL-3.0。Python 依赖及其版本列于[学习后端依赖](backend/requirements.txt)和[书库依赖](library/requirements.txt)。通用搜索套件迁入的段落拆分逻辑位于[书库解析器](library/vendor/searchkit_parsers.py)。

## AI 工具使用声明

开发过程中使用 OpenAI Codex 辅助检查既有代码、实现功能、编写和运行回归测试、复现浏览器问题及整理技术文档。团队提出阅读流程、数据分工和界面修改要求，根据实际界面和运行结果反馈调整。应用运行时另行调用 DeepSeek，对用户选择的原文片段进行解释，并将回答引用映射到服务端提供的正文版本和段落。接入密钥由运行者本机保管。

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
