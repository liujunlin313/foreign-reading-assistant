
# 外刊阅读后端

输入书名、作者或 Project Gutenberg 编号。后端先查 PostgreSQL 的本地书目，缺书时查公开目录。可用原文书名，也可用已收录的中英法常见译名，例如《红与黑》。查询支持英文书名连写和词序变化。多个匹配版本会列出候选，可按编号选择具体版本，下载公开 TXT 后逐段入库。

## 查书与分页阅读

在 `library` 目录打开 PowerShell。首次安装请先完成下文的数据库配置。CLI 和 HTTP 服务使用相同的 `READER_DATABASE_URL`。

原开发机的书库快照含 500 本种子书和一本通过缺书查询导入的《战争与和平》。本机可用 `stats` 查看实际数量。下面的查询以已收录的书目为例。

~~~powershell
.\reader.ps1 stats
.\reader.ps1 find "Pride and Prejudice"
.\reader.ps1 discover "blackandred" --language en
.\reader.ps1 contents 1342
.\reader.ps1 read 1342 --section 0 --limit 3
.\reader.ps1 shell
~~~

- find 会先查本地，明确命中时直接返回书目。缺书则查 Gutenberg 目录并尝试自动获取。返回 local、downloaded、candidates、local_candidates 或 not_found。
- discover 可按书名、作者或编号查询外部书目，可加 --language fr 等语种条件。该命令只列出候选，与网页本地命中时点「＋」查看其他版本对应。确定版本后可用 get 下载。
- local "Austen" 只在库内按书名和作者查询。get 1342 按具体编号获取。shell 接收书名或编号，输入 :quit 退出。
- contents 返回章节编号和当前正文版本。read 用章节编号、段落偏移和数量分页。两条命令都支持 --version，以重现先前读取的版本。
- seed --limit 500 批量下载并导入 500 本，重跑可复用原文件。进度写到标准错误，命令结果是 JSON。

## HTTP API

运行 .\reader.ps1 serve，默认监听 http://127.0.0.1:8765。

| 方法和路径 | 用途 |
| --- | --- |
| GET /health | 检查 PostgreSQL 连接和书籍统计 |
| GET /books?q=... | 查询本地书目 |
| GET /books/discover?q=redandblack&language=en | 查找公开目录中的版本 |
| POST /books/acquire | 提交 JSON，例如 {"query":"Pride and Prejudice"}，查找或获取书 |
| GET /books/1342/contents | 获取目录，可传 version |
| GET /books/1342/read?section=0&offset=0&limit=3 | 按段读取，可传 version |

## 数据与来源

- data/raw/ 保存下载的完整 TXT。PostgreSQL 的 books、book_versions、sections、blocks 表保存书目、版本、目录和逐段正文。导入一本书的数据库写入在同一事务内完成。
- data/seed.jsonl 保存英文启动书单，可用于续跑。data/gutenbergr.csv 是 [gutenbergr 的 Gutenberg 元数据快照](https://packages.ropensci.org/gutenbergr)，用于查找不同语种中标记为美国公域且提供 TXT 的版本。缺书时先查该快照，快照无匹配再查 Gutendex API。原件从 [Gutenberg 官方镜像](https://www.gutenberg.org/MIRRORS.ALL) 或 Gutenberg 主站下载。跨地区发布前按所用版本核对适用版权。
- TXT 分块函数沿用通用套件，镜像适配和正文清洗放在本项目。章节标题按常见英文格式识别，余下正文仍可按段读取。
- 找书用 PostgreSQL 书目匹配与 Gutenberg 目录。本地查找、HTTP 和 CLI 使用相同逻辑。

## 安装到另一台机器

安装 Python 3.12+ 和 PostgreSQL，创建独立的空数据库与角色，让应用角色作为数据库所有者。在 `library` 目录复制 `.env.example` 为 `.env` 并填写自己的连接地址。以下命令以 Python 3.12 为例。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\reader.ps1 init
.\reader.ps1 seed --limit 500
~~~

已有迁移包时，可跳过重新采集。以数据库所有者运行 PostgreSQL 18 的 `pg_restore --no-owner --no-privileges --single-transaction`，将 `reader.dump` 恢复到新的空数据库；把 `source-files.zip` 解压到 `library` 目录，使原件位于 `library/data/raw`。运行 `.\reader.ps1 stats` 并抽读一个段落核对结果。

`start-db.ps1` 和 `stop-db.ps1` 用于管理位于 `library/data/postgres` 的专用实例，端口为 55432。使用自行安装的 PostgreSQL 服务或恢复逻辑备份时，由该服务管理启动和停止。
