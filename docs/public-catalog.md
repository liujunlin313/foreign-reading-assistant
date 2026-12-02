# 公共外刊书架

在后端工作目录运行下列命令。应用、采集进程和管理命令使用同一个 DATABASE_URL。运行迁移后即可离线加载随仓库提供的正文。每个账户的上传、收藏主题、生词、原句、书签和阅读历史独立保存。

```sh
python -m alembic upgrade head
python -m scripts.public_catalog seed
python -m scripts.public_catalog status
python -m scripts.public_catalog worker --interval-hours 24 --poll-seconds 60 --limit 3
```

worker 根据 SQLite 中的下次执行时间工作。每个刊源及语种有独立的任务、租约和重试时间。每轮发现近期正文，并轮流复查已有文章。短暂断线后按指数退避，最长六小时。已提交的文章可立即阅读，进程重启会接手到期任务。首次部署只要执行 seed 就能使用书架。定时更新需访问 Debian、Debian Chronicles、Salsa 或 Europe PMC 的公开 HTTPS 端点。以下命令把法语任务提前，再运行一轮。

```sh
python -m scripts.public_catalog retry --provider debian-news --language fr
python -m scripts.public_catalog run-once --provider debian-news --language fr --limit 3
```

## 阅读与引用

打开首页的“公共外刊书架”，按语种、来源、主题、基础难度或标题筛选。导语取自首段足够长的正文。主题按系列和标题线索归类，例如 DebConf 归入社区与活动，LTS 归入长期支持，小版本号归入维护与更新。个人上传的旧文章保持原有访问权限。公共文章每次正文或署名变化都会创建新版本；过去收藏的段落和句子仍能用原版本定位。官方同篇新闻编号把现有 Debian 译本关联起来。

| 请求 | 用途 |
| --- | --- |
| GET /api/v1/catalog | 筛选参数 q、language、provider、topic、difficulty、limit、offset；返回目录、导语和筛选项 |
| GET /api/v1/catalog/{article_id}/versions | 查看公共文章的版本与内容校验值 |
| GET /api/v1/articles/{article_id}/content?version={id} | 按指定版本读取有序段落、句子、署名和许可 |
| GET /api/v1/articles/{article_id}/translations | 返回已收录的官方关联译本 |
| GET /api/v1/catalog/status | 查看各刊源的完成时间、重试和错误 |
| PUT /api/v1/shelf/article/{article_id} | 登录后保存私人收藏及主题，沿用阅读器既有接口 |

## 迁移与来源

```sh
python -m scripts.public_catalog export public-versions.jsonl
python -m scripts.public_catalog import public-versions.jsonl
```

导出的 UTF-8 JSONL 每行是一个带出处的公共版本，包括来源、原始文章编号、语种、作者、许可、发表/抓取时间、正文、稳定文章/版本编号及 SHA-256。迁移在一个事务中校验，重复导入可跳过已有版本；相同版本编号与现有内容冲突时回滚。迁移同版本程序时重建出的段落与句子编号一致。个人学习记录另随私有数据库备份。

随仓库的 [离线种子](../backend/app/data/catalog-seed.jsonl) 包含 55 个 Debian News 官方语言版本，每种语言 5 个不同公告。不同语种可包含同一公告的官方翻译。另含 PLOS Biology、PLOS Climate 开放全文各一篇。项目提取新闻正文并将表、列表和段落转为纯文本；科学文章提取 JATS 正文段落，保留原文链接以查阅图表和补充材料。每行记录公布版本的语言、作者、日期、许可、网址与正文校验值。

- Debian 官方新内容采用网站公布的 MIT (Expat) 许可选项。版权归 Software in the Public Interest, Inc. 和其他署名贡献者。较早的译本通过官方新闻目录在指定归档修订中发现，并从 Debian Chronicles 对应语言的文章页面读取。[许可说明](https://www.debian.org/license) · [随附完整许可](../backend/app/static/assets/debian-news-license.txt)
- PLOS 来源通过 Europe PMC 的出版方全文 XML 验证 PMCID、期刊 DOI 和文章许可。每条材料附相应 CC BY 或 CC0 授权链接及作者。[Europe PMC 开发文档](https://europepmc.org/RestfulWebService)

如需重新从线上构建当时可用的种子，运行 python -m scripts.build_catalog_seed --cache PATH --output app/data/catalog-seed.jsonl。请将缓存放在仓库外；在线目录会随出版方更新。
