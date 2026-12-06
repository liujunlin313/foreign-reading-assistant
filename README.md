# 知阅 LinguaFlow · 外刊学习助手

知阅是一套可以部署在笔记本上的外刊阅读站。电脑开着 Docker，接入同一 Wi-Fi 或热点的读者就可以用手机或电脑浏览器看同一个公共书架。每个账号有自己的阅读位置、生词和复习记录。读者在外刊里遇到 *LTS*，可以当场看释义，把词和原句一起存下，第二天从「今日复习」回到那句话。

## 启动和验收

### 在 Windows 电脑启动

准备 PowerShell 和启用了 Linux 容器的 Docker Desktop。首次构建需要联网下载镜像和依赖。在仓库根目录运行下面的命令，适合多台设备共同验收。

~~~powershell
.\deploy\reader.ps1 start
~~~

| 设备或用途 | 操作 | 成功标志 |
| --- | --- | --- |
| 部署电脑 | 浏览器打开 <http://127.0.0.1:8780/> | 显示公共书架，能打开一篇外刊 |
| 同热点的手机或另一台电脑 | 将设备接入同一个热点，在部署电脑上打开脚本生成的 `.reader-local/join.html`，扫「在线阅读」码或输入页面所列地址 | 对方能从自己的浏览器读到同一篇公共文章 |
| 登录、跨端续读和离线阅读 | 在移动设备安装并信任这台部署电脑导出的根证书，再使用分享页的 HTTPS 地址。两端登录同一账号 | 电脑保存位置后，手机打开同一材料可续读到原段。先保存离线的材料，可在断网后重开 |
| 检查或结束服务 | `.\deploy\reader.ps1 status` 查看状态，`.\deploy\reader.ps1 stop` 停止服务 | 账号和正文持久化在 Docker 数据卷，重启后可继续使用 |

个人在本机阅读可以直接运行 `.\run.ps1`。它会打开浏览器，并在最后一个阅读页面关闭、心跳超过空闲宽限后停服。热点或网卡地址改变后，以本次启动生成的二维码为准。部署说明涵盖 Android 和 iOS 的证书信任步骤、热点隔离、防火墙以及连接诊断。[热点与 Docker 部署指南](docs/HOTSPOT.md)

### 数据和可选服务

- **初次安装即可阅读。** 镜像内含 11 种语言的 57 篇公共外刊。想重现演示里的长书库，可从交接包的「公共书库」向新部署的空长书库恢复。备份包含 502 本长书，原件和导入数据附有校验值。恢复命令和幂等规则见[公共资料迁移](docs/HOTSPOT.md#迁移长书和公共外刊)。
- **AI 精读使用部署者的 DeepSeek API Key。** 在本机 `.reader-local/deepseek-api-key.txt` 第一行填写密钥，重新启动阅读站。已导入正文、本地词典、自然日复习、学习日历和 Docker 站点朗读均可独立使用。
- **监控使用独立账号。** 部署者可运行 `python deploy/configure_monitor.py` 设置凭据，重启后在本机查看阅读、翻页、划词、模型问答与用量。读者界面说明记录范围，公共资料备份仅携带可分享内容。[访问监控与日志保留](docs/HOTSPOT.md#阅读活动监控)

## 用一个词验收阅读和复习

| 操作 | 可观察的结果 |
| --- | --- |
| 获取一篇材料 | 从公共书架按书名、语种、主题或难度搜索。本地无匹配时尝试在线候选，也可从「导入」选择自己的 TXT、PDF 或 Word 文档。英文难度以四级、六级、专四、专八等参考标签展示，帮助读者选材。 |
| 阅读和续读 | 打开正文，调整字号与行距，切换沉浸阅读。学习日历按天列出读过的材料。同一账号跨设备按版本与段落恢复位置，换行和页高可随设备变化。 |
| 从词回到句子 | 划选英文缩写 *LTS*，查看中文释义、英文全称和原句。普通词义查询可进入生词本。「结合原文解释」支持 Tab 填入问题，回答中的依据可跳回原段。 |
| 完成一次复习 | 在生词本展开词条的「查看原句」，点「复习今天的生词」。先回想，再点「查看释义并评分」和「记住」。回到生词本，第一次成功评分的词条旁会显示下一个本地自然日的复习日期。掌握度可手动调整，右侧的 × 可移除词条。 |
| 精读与朗读 | 选中英文句子查看中文译文，在原句上逐层看主干、让步从句或并列结构。词卡的「朗读本句」按完整句子播放；英语支持英音、美音和男女声。 |

按时连续选「记住」时，复习落在第 1、2、3、7、15、30 天。选「忘记」从头排，「模糊」退一阶段，最后一次达标后移出生词本。词条保留最初的原句，因此复习仍然围绕实际读过的材料。

## 针对阅读中的三个问题做的设计

| 读者遇到的问题 | 实现选择 | 怎样检验 |
| --- | --- | --- |
| 同一个词换本书又不认识，大面积高亮还会打断阅读 | 生词归属于读者，原句归属于材料版本。累计查 3、5、10 次分档加深浅色底纹；后来读到 5 个不同位置且未重查时减淡一档，到 15 个位置时取消提示。 | 换另一篇包含该词的材料仍可提示；反复滚过同一段只算一个位置。 |
| 词典给出字面释义，读者仍不确定缩写或代词在此处指什么 | 问题连同选区和附近段落提交。回答保留原文依据，指代问题与要记的词义分开处理。 | 成片中的 *CL* 示例既解释了上下文线索，也指出所给段落没有明写全称。点第一条依据会回到相同版本的引用段。 |
| 手机屏幕变窄，同一页的位置发生变化 | 记录材料版本、章和段落；跨端写入检查书签版本，遇到冲突由读者选择。公共正文可共享，个人进度和词条按账号保存。 | 电脑翻到第五章第 31 段，手机恢复同段。另用六个独立账号同时读同书和不同书，核对各自书签和生词。 |

## 工程结构与数据边界

| 目录 | 职责与维护入口 |
| --- | --- |
| [backend/app](backend/app/) | FastAPI 学习服务。`api/` 接受请求，其中 `reviews.py` 计算下次复习日期。`schemas/` 定义数据边界，`services/` 处理正文、词义和原文校验，`models/` 映射持久化对象，`core/` 管理会话、数据库和配置，`agent/` 接入助手。 |
| [backend/app/static](backend/app/static/) | 同源桌面及手机阅读界面、独立监控页面。`assets/` 按阅读器、生词、日历、复习、离线和账号功能拆分。 |
| [backend/alembic](backend/alembic/) · [backend/prompts](backend/prompts/) · [backend/scripts](backend/scripts/) | 学习库迁移、分任务的模型提示，以及种子导入、环境检查和运维脚本。SQLite 保存外刊版本、段落索引及私人学习数据。 |
| [library](library/) | Python 长书服务和命令行。PostgreSQL 保存元数据、版本、章节和正文块；原文件独立保存。浏览器请求当前章节或指定页需要的段落。 |
| [packages/reading-metrics](packages/reading-metrics/) | 学习服务与书库共享的词形、词典、词频、标题匹配和难度计算。词典数据保留来源和许可证。 |
| [deploy](deploy/) · [compose.yaml](compose.yaml) | Docker Compose 编排阅读站、采集、数据库与网关。Caddy 提供同源 HTTP/HTTPS 入口，MinIO 可保存自定义头像。还包括备份恢复、热点诊断和二维码生成。 |
| [backend/tests](backend/tests/) · [backend/tests-js](backend/tests-js/) · [library/tests](library/tests/) · [.github](.github/) | Python、浏览器逻辑和书库回归；推送主分支时自动检查。 |
| [demo](demo/) · [docs](docs/) | 可导入的示例材料、复现步骤与设计文档。部署以热点指南为准，接口以运行实例和当前代码为准。 |

维护者可从[源码导航与注释约定](docs/CODE_GUIDE.md)定位各目录、入口、测试和生成资源，从[开发设计与复核方法](docs/TECHNICAL_HANDOFF.md)核对存储、日志与账号边界。学习服务启动后提供交互式 API 文档。[学习后端开发环境](backend/README.md) · [书库与交互式 CLI](library/README.md)

## 验收记录与演示导航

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

从仓库根目录可分别运行下面的回归。Python 命令使用对应子项目已安装依赖的环境；虚拟环境的准备步骤见各自的 README。主分支的检查定义见[测试工作流](.github/workflows/team-update.yml)。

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

## 第三方资源与许可证

- 书库使用 Project Gutenberg 目录及电子书，保留原件和来源链接。再分发时按每本书的版权声明和适用地区核对。[Project Gutenberg 使用条款](https://www.gutenberg.org/policy/permission.html)
- 外刊支持 Debian News、Global Voices，以及经 Europe PMC 发现的 PLOS 和 eLife 文章。公共归档校验来源、作者与许可。Debian 种子保留 MIT (Expat) 声明。开放论文按出版记录显示 CC BY 或 CC0，Global Voices 文章按原文署名和许可处理。[公共书架的数据与许可说明](docs/public-catalog.md)
- 随仓分发的离线词典索引来自 Princeton WordNet、Chinese Open Wordnet、Japanese Wordnet，原许可与引用随数据提供。英语练习词频由本地书库统计。[词典许可与来源](packages/reading-metrics/reader_lexicon/licenses/README.md) · [词频生成方法](packages/reading-metrics/reader_lexicon/licenses/English-frequency.md)
- 英语朗读优先使用设备上能确认口音和音色的本地语音，其余情况由阅读站 Docker 镜像内的 eSpeak NG 在 CPU 上生成 WAV，通过局域网播放。四种英语组合随镜像提供，无需 GPU、模型下载或 TTS API Key。手机离线且没有匹配的设备语音时，需要重新连上阅读站。包内许可见 `/usr/share/doc/espeak-ng/copyright`。[eSpeak NG 项目与许可证](https://github.com/espeak-ng/espeak-ng)
- FastAPI、SQLAlchemy 采用 MIT，PostgreSQL 使用 PostgreSQL License，SQLite 属于公有领域，Caddy 使用 Apache-2.0，可选 MinIO 服务使用 AGPL-3.0。Python 依赖及其版本列于[学习后端依赖](backend/requirements.txt)和[书库依赖](library/requirements.txt)。通用搜索套件迁入的段落拆分逻辑位于[书库解析器](library/vendor/searchkit_parsers.py)。

## AI 工具使用声明

**开发过程。** 团队提出产品构思，决定开发顺序和每轮验收条件，并在自己运行、试读和测试后提出下一次修改。具体代码实现主要由 OpenAI Codex 根据这些要求完成；它也参与编写测试、复现问题、运行检查和整理文档。比如团队试读后发现长标题自带小滚动条，要求桌面和手机都只显示两行、按需展开；又在精读弹窗发现加粗符号直接露出，提出用 Tab 补全选区问题。仓库里可查看这两次修改对应的实现和差异。[标题修改](https://github.com/liujunlin313/foreign-reading-assistant/commit/64f4ab9) · [精读问题补全](https://github.com/liujunlin313/foreign-reading-assistant/commit/81ea6b9)

**产品运行时。** 知阅使用 DeepSeek。模型和开发工具承担的工作不同，读者会在以下位置用到模型。

| 入口 | 模型参与的工作 | 应用自己核对或完成的工作 |
| --- | --- | --- |
| 知阅助手、结合原文提问 | 用中文解释术语、代词、句子和段落，并指出采用的原文依据 | 服务端从指定版本取回附近段落，校验引用编号，将「查看依据」连回原段。模型用量和耗时由服务端记录。 |
| 阅读时划词 | 配置了密钥后，可用局部原句和词典信息补充缺失的中文短释或英文详释 | 先确定选区、短语、缩略词和词形，再查词典。已有双语释义可直接使用；补充失败时仍显示已查到的内容。 |
| 英文长难句解析 | 给出中文译文、句子主干、从句与并列项，并引用对应原文词组 | 服务端核对材料版本、原句和字符区间，能定位的成分才在原句上标出，读者可逐层展开。 |

复习的到期日期由自然日排期规则计算。查词次数、原文接触次数和阅读位置由数据库记录。TTS 优先用匹配的设备语音，Docker 内提供 eSpeak NG。以上功能各有可复现的结果，模型密钥只保存在部署者本机。

<details>
<summary>开发者附录 · 从书库节选一页到学习工作台</summary>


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

</details>
