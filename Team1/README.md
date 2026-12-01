
# 外刊阅读后端

输入英文书名或 Project Gutenberg 编号。后端先查 PostgreSQL 的书目。有明确候选且尚未收录时，从 Gutenberg 官方镜像下载 TXT，保存原件并自动入库。重名或模糊匹配会列候选，可按编号选择。当前支持公开英文 TXT。

## 在这台电脑上运行

在本项目目录打开 PowerShell。项目的 PostgreSQL 实例监听本机的 55432 端口，数据库和角色的连接配置在 .env。电脑重启后可用 start-db.ps1 启动数据库。stop-db.ps1 可停掉这个实例。

初始数据含 500 本种子书和一本通过缺书查询导入的《战争与和平》。用 stats 查看当前书库数量，后续获取新书会增加记录。

~~~powershell
.\start-db.ps1
.\reader.ps1 stats
.\reader.ps1 find "Pride and Prejudice"
.\reader.ps1 contents 1342
.\reader.ps1 read 1342 --section 0 --limit 3
.\reader.ps1 shell
~~~

- find 会先查本地，明确命中时直接返回书目。缺书则查 Gutenberg 目录并尝试自动获取。返回 local、downloaded、candidates、local_candidates 或 not_found。
- local "Austen" 只在库内按书名和作者查询。get 1342 按具体编号获取。shell 接收书名或编号，输入 :quit 退出。
- contents 返回章节编号和当前正文版本。read 用章节编号、段落偏移和数量分页。两条命令都支持 --version，以重现先前读取的版本。
- seed --limit 500 批量下载并导入 500 本，重跑可复用原文件。进度写到标准错误，命令结果是 JSON。

## HTTP API

运行 .\reader.ps1 serve，默认监听 http://127.0.0.1:8765。

| 方法和路径 | 用途 |
| --- | --- |
| GET /health | 检查 PostgreSQL 连接和书籍统计 |
| GET /books?q=... | 查询本地书目 |
| POST /books/acquire | 提交 JSON，例如 {"query":"Pride and Prejudice"}，查找或获取书 |
| GET /books/1342/contents | 获取目录，可传 version |
| GET /books/1342/read?section=0&offset=0&limit=3 | 按段读取，可传 version |

## 数据与来源

- data/raw/ 保存下载的完整 TXT。PostgreSQL 的 books、book_versions、sections、blocks 表保存书目、版本、目录和逐段正文。导入一本书的数据库写入在同一事务内完成。
- data/seed.jsonl 保存启动书单，可用于续跑。data/gutenbergr.csv 是 [gutenbergr 的 Gutenberg 元数据快照](https://packages.ropensci.org/gutenbergr)，用于找书并筛选在美国标记为公域且有英文 TXT 的版本。缺书时先查该快照，快照无匹配再查 Gutendex API。原件来自 [Gutenberg 官方镜像](https://www.gutenberg.org/MIRRORS.ALL)。跨地区发布前按所用版本核对适用版权。
- TXT 分块函数沿用通用套件，镜像适配和正文清洗放在本项目。章节标题按常见英文格式识别，余下正文仍可按段读取。
- 找书用 PostgreSQL 书目匹配与 Gutenberg 目录。本地查找、HTTP 和 CLI 使用相同逻辑。

## 安装到另一台机器

安装 Python 3.12+ 和 PostgreSQL，创建独立的数据库与角色，复制 .env.example 为 .env 并填写连接地址。随后运行下列命令。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\reader.ps1 init
.\reader.ps1 seed --limit 500
~~~

已有书库迁移时，备份 PostgreSQL 并一同复制 data/raw、data/seed.jsonl 和目录快照。项目的 data/postgres 是这台机器的数据库实例目录，重启命令使用的是这个目录。
