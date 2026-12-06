# 知阅 LinguaFlow

知阅是一个自托管的多语外刊阅读与学习工具。读者可以找到一篇适合自己水平的外刊，在原句里查词、听读和提问，把生词留到下一次复习。阅读站运行在一台电脑上，同一 Wi-Fi 或热点里的手机和电脑都能访问。

[▶ 在线看演示（4 分 31 秒）](https://liujunlin313.github.io/foreign-reading-assistant/) · [主要功能](#主要功能) · [技术栈](#技术栈) · [快速启动](#快速启动) · [本地语音与词典下载](#本地语音与词典下载) · [DeepSeek 接入](#deepseek-接入) · [演示与开发文档](#演示与开发文档)

![知阅的沉浸阅读界面。正文里三个并列主语分别带有边框，下方显示中文译文和主干分析。](docs/images/sentence-analysis.jpg)

*同一句英文可以分层看：图中选了「主句主语的三项并列」，再点「句首让步状语从句」便能换一个角度读。示例文章出自 Mohammedjud Hassen Ahmed、Shegaw Anagaw Mengiste 与 Mulusew Andualem Asemahagn，正文上的中文标注由知阅生成。* [PLOS ONE 原文](https://europepmc.org/articles/PMC13833119) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

## 项目亮点

- **问完还能回到那句话。** 划选 `CL` 这类有多种含义的缩写，可以先看词卡，再问「它在这里指什么？」。助手结合附近段落作答，每条依据都能点回同一版本的原文。长难句解析还会直接框出从句和并列成分。
- **生词跟着读者跨书走。** 同一个词累计查到 3、5、10 次，之后在其他材料里遇到它时，底色会逐档加深。后来读到 5 个不同位置都没再查，提示减淡一档；到 15 个位置便消失。复习卡保留原句、掌握度和下次复习日期。
- **换块屏幕也能接着读。** 进度记到材料版本、章节和段落。电脑读到第五章第 31 段，换到手机仍能落在这一段。两端同时改了进度时，读者可以选择保留哪个位置。

## 主要功能

| 功能 | 可以做什么 |
| --- | --- |
| 找外刊和长书 | 按标题、作者、语种、主题或难度找材料。本地无结果时尝试在线查找，命中后也能继续找其他版本。《红与黑》支持中文书名、`redandblack` 及 `blackandred` 等写法。外刊来源包括 Debian News、Global Voices 和经 Europe PMC 收录的开放论文，长书来自 Project Gutenberg。 |
| 阅读与听读 | 导入 TXT、DOCX 或带文字层的 PDF，调整字号与行距，切换沉浸或夜间阅读。可按句播放英文，并切换英音、美音、男声和女声。英语材料显示四级、六级、专四、专八等练习难度参考。 |
| 多语精读 | 划选单词、短语和缩写，查看中英文释义与出处。提供英、中、日离线词典，支持日语词形还原、中文简繁匹配。11 种语言的公共书架与离线词典的覆盖范围分别标示。 |
| 生词与复习 | 生词保留原句，支持手动移除和标记掌握度。「今日复习」先让读者回忆，再显示释义和评分。按期连续选择「记住」时，复习安排在第 1、2、3、7、15、30 天。 |
| 多端与学习记录 | 同账号同步书签、生词和学习日历；在受信任的 HTTPS 页面保存材料后，可断网继续读。独立监控台可查看阅读、翻页、划词和 AI 用量，阅读器会向用户说明记录范围。 |

## 技术栈

| 层次 | 采用的技术与职责 |
| --- | --- |
| 浏览器 | HTML、CSS、原生 JavaScript，桌面和移动端共用阅读界面。Service Worker 提供离线阅读，Web Speech API 调用设备语音。 |
| 学习服务 | Python 3.13、FastAPI、SQLAlchemy、Alembic；SQLite 和 FTS5 保存并检索外刊正文，账号、书签、生词和复习记录也在学习库中。 |
| 长书服务 | Python CLI / HTTP 接口与 PostgreSQL 18。原文件写入独立数据卷，数据库按版本、章节和段落存储正文，阅读器按需取一页。 |
| 语言处理 | eSpeak NG 在站点生成语音，WordNet 提供本地词义，Janome 和 OpenCC 处理日语词形与中文简繁。DeepSeek 负责需要语境推理的任务。 |
| 部署与存储 | Docker Compose 管理阅读站、书库、采集进程和数据库；Caddy 提供同源 HTTP/HTTPS 入口，MinIO 用于自定义头像。 |

## 快速启动

**在 Windows 上安装 Docker Desktop，启用 Linux 容器。** 下载本仓库源码并解压，在含 `run.ps1` 的根目录打开 PowerShell。首次构建需要联网获取镜像和依赖。[Docker Desktop 下载](https://docs.docker.com/desktop/setup/install/windows-install/)

```powershell
.\run.ps1
```

浏览器会自动打开。首次安装已带 **57 篇、11 种语言**的公共外刊，可以立刻打开一篇试读。交接包另附 **502 本长书**的公共书库备份，可恢复到新部署的空书库。[公共书库恢复说明](docs/HOTSPOT.md#迁移长书和公共外刊)

**给同热点的手机或同学使用**，在同一目录运行 `.\deploy\reader.ps1 start` 让服务常开。电脑可打开 <http://127.0.0.1:8780/>，手机可扫 `.reader-local/join.html` 里的在线阅读码。登录、跨端续读和离线缓存使用分享页的 HTTPS 地址，首次需要在手机上信任部署电脑导出的根证书。结束共享运行 `.\deploy\reader.ps1 stop`。[热点、证书与连接排查](docs/HOTSPOT.md)

## 本地语音与词典下载

Docker 会安装语音引擎和语言处理依赖，离线词典索引随仓提供。当前验收容器为 Debian 13，已核对 `espeak-ng` 和 `espeak-ng-data` 的安装版本均为 `1.52.0+dfsg-5`。下表中的下载地址可用于独立安装或复现数据。

| 资源 | 项目如何使用 | 下载或复现 |
| --- | --- | --- |
| **eSpeak NG 与语音数据** | 英语先尝试设备上匹配口音和音色的本地声音。找不到时，Docker 用 CPU 合成 WAV，英音男/女使用 `en`、`en+f3`，美音男/女使用 `en-us`、`en-us+f3`。引擎采用规则合成，四种声音随软件包安装，无需另下神经网络权重、GPU 或云端 TTS 密钥。 | [官方发行包（含 Windows 安装程序）](https://github.com/espeak-ng/espeak-ng/releases) · [Debian 引擎](https://packages.debian.org/trixie/espeak-ng) · [Debian 语音数据](https://packages.debian.org/trixie/espeak-ng-data) · [项目安装步骤](Dockerfile) |
| **Princeton WordNet 3.0、Open Multilingual Wordnet 1.4** | 英语词形和释义，以及中文、日语词条。项目已将索引压缩打包，阅读时直接从本机查找。重建时下载右边两个 ZIP，按清单校验 SHA-256。 | [wordnet.zip](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip) · [omw-1.4.zip](https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/omw-1.4.zip) · [校验值](packages/reading-metrics/reader_lexicon/data/manifest.json) · [生成方法与许可](packages/reading-metrics/reader_lexicon/licenses/README.md) |
| **Janome 0.5.0、OpenCC Python 0.1.7** | 日语分词和词形还原、中文简繁转换。两项依赖随阅读指标包安装。 | [Janome 下载](https://pypi.org/project/Janome/0.5.0/#files) · [OpenCC Python 下载](https://pypi.org/project/opencc-python-reimplemented/0.1.7/#files) · [版本约束](packages/reading-metrics/pyproject.toml) |
| **英语练习词频表** | 从 501 部本地 Gutenberg 英文文本统计出 10,000 个词形，结合句长和长词比例估计阅读难度。四、六级等标签用于选材参考。 | [随仓词频表](packages/reading-metrics/reader_lexicon/data/english-frequency.txt.gz) · [统计口径与重建方法](packages/reading-metrics/reader_lexicon/licenses/English-frequency.md) |

想让 Windows 浏览器使用系统语音，可在系统的「语音 → 管理语音」添加英语（英国）或英语（美国）。浏览器能提供的音色因设备而异；知阅可识别 George、Hazel、David、Zira 等声音。[微软语音安装说明](https://support.microsoft.com/en-us/accessibility/windows/narrator/appendix-a-supported-languages-and-voices) · [设备语音匹配规则](backend/app/static/assets/reading-voices.js)

## DeepSeek 接入

模型运行在 DeepSeek 服务端。知阅后端默认用 `deepseek-flash`，通过 `POST https://api.deepseek.com/chat/completions` 发起请求。书架、正文阅读、基础词典、自然日复习和站点英语朗读都能在未配置模型时使用。[DeepSeek 官方 API 文档](https://api-docs.deepseek.com/) · [项目调用代码](backend/app/agent/deepseek.py)

### 配置部署者自己的密钥

1. 从 [DeepSeek 控制台](https://platform.deepseek.com/api_keys) 创建自己的 API Key。
2. Docker 部署首次启动后，用本机文本编辑器打开或新建 `.reader-local/deepseek-api-key.txt`，文件内只放一行密钥并保存。如需指定模型，可在 `.reader-local/app.env` 设置 `DEEPSEEK_MODEL`。直接运行 Python 后端时，在本机 `backend/.env` 设置 `DEEPSEEK_API_KEY`。[空值配置示例](backend/.env.example)
3. 再次运行 `.\deploy\reader.ps1 start` 应用配置。打开 [本机 AI 配置状态](http://127.0.0.1:8780/api/v1/system/ai-health) 可查看 `configured` 和模型名。要验证真实连通性，在已打开的文章中提一个问题并查看原文依据。

凭据由后端读取并加到发往 DeepSeek 的鉴权请求头。`.reader-local/` 和 `backend/.env` 已从 Git 跟踪及 Docker 构建上下文排除；分享源码时使用 Git 归档。[Git 忽略规则](.gitignore) · [Docker 忽略规则](.dockerignore)

### 哪些操作会调用模型

以下路径均以 `/api/v1` 开头。阅读站会按启用的监控配置记录问答、耗时和用量。[监控与日志说明](docs/HOTSPOT.md#阅读活动监控)

| 读者操作 | 站内入口 | 发给 DeepSeek 的内容与结果 |
| --- | --- | --- |
| 在知阅助手或精读弹窗结合原文提问 | `/assistant/ask`、`/insights/explain` | 发送问题、选中文字及带编号的邻近段落，回答引用有效编号后才显示。未配置密钥时仍可查看引用原段。无选文的通用提问可走工具调用；按考试等级找文走本地推荐。[助手分流](backend/app/api/agent_routes.py) · [原文问答](backend/app/api/context_ai.py) |
| 划词后补双语释义 | `/dictionary/selection/bilingual` | 基础查询先查本地词典。需要补释时才发送词形、已有释义和选区两侧各最多 220 个字符；失败时保留已有词卡。[划词实现](backend/app/api/lexicon.py) |
| 解析英文长难句 | `/reading/sentence-analysis` | 发送原句、编号词及邻近语境，取回译文、主干、从句和并列结构。后端校验位置后才在原文画框；已有解析可复用。[句子解析](backend/app/api/sentence_reading.py) |
| 词句讲解、段落分析、文章摘要 | `/ai/word-explain`、`/ai/sentence-analyze`、`/ai/paragraph-analyze`、`/ai/article-summary` | 分析对象随请求变化。摘要会使用所选文章版本的全文，长文按块分析再综合，因此一次摘要可能包含多次模型调用。[分析流程](backend/app/services/analysis.py) |

## 演示与开发文档

演示全长 **4 分 31 秒**，可以在线播放或下载 MP4。可从 **01:05** 看长难句解析和原句朗读，从 **01:35** 看 `CL` 语境问答，从 **02:30** 看「今日复习」怎样显示下次日期，从 **03:40** 看六账号同时阅读。移动端画面为浏览器设备模拟，部署主机另已验证热点地址的 HTTP 与受信任 HTTPS。[在线播放](https://liujunlin313.github.io/foreign-reading-assistant/) · [GitHub 视频发布页与下载](https://github.com/liujunlin313/foreign-reading-assistant/releases/tag/demo-2026-12-06) · [验收与复核步骤](docs/TECHNICAL_HANDOFF.md)

| 想了解什么 | 从这里开始 |
| --- | --- |
| 阅读器、长书服务、接口和测试分别在哪里 | [源码导航](docs/CODE_GUIDE.md) · [学习服务](backend/README.md) · [书库与命令行](library/README.md) |
| 怎么备份、迁移和排查热点连接 | [部署指南](docs/HOTSPOT.md) |
| 内容来源与第三方许可 | [外刊署名与再分发](docs/public-catalog.md) · [Gutenberg 使用条款](https://www.gutenberg.org/policy/permission.html) · [词典许可](packages/reading-metrics/reader_lexicon/licenses/README.md) · [eSpeak NG 许可](https://github.com/espeak-ng/espeak-ng) |

**开发中的 AI 使用。** 团队提出产品构思、安排开发节奏，并在亲自运行、试读、测试后决定每轮改什么。OpenAI Codex 按这些要求实现代码、补充测试并协助排查。读者现在看到的「长标题按需展开」和「在精读弹窗按 Tab 补全问题」，都来自实际试读后的反馈。对应修改可沿提交记录复核。[标题交互](https://github.com/liujunlin313/foreign-reading-assistant/commit/64f4ab9) · [精读弹窗](https://github.com/liujunlin313/foreign-reading-assistant/commit/81ea6b9)
