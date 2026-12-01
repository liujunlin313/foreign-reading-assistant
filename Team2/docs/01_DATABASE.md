# 附件 01：数据库模型与迁移说明

## 16 张核心表

| 表 | 用途 |
|---|---|
| users | 用户主体 |
| user_preferences | 学习目标与偏好 |
| articles | 文章元数据、来源、版权和当前版本 |
| article_versions | 不可变正文版本 |
| paragraphs | 稳定段落 ID、段落顺序、全文偏移 |
| sentences | 稳定句子 ID、句内偏移 |
| vocabularies | 用户词条、掌握度与复习状态 |
| vocabulary_sources | 一个词条在多篇文章中的语境来源 |
| review_records | 每次复习的历史记录 |
| reading_progress | 阅读/精读双进度 |
| annotations | 绑定文章版本与字符区间的批注 |
| ai_analyses | 模型、提示词版本、输入和结构化结果 |
| knowledge_notes | 用户可编辑结构笔记 |
| agent_tasks | Agent 原始请求、计划、状态和最终结果 |
| agent_steps | 每一步工具输入、输出、状态和耗时 |
| study_records | 阅读、查词、复习等行为流水 |

## 设计决策
- UUID 字符串作为主键，便于前后端传输和未来迁移。
- SQLite JSON 列用于存放结构化偏好、分析结果和任务计划。
- `ArticleVersion` 保存固定版本；批注、检索、AI 结果均绑定版本。
- `Paragraph.char_start/char_end` 为标准化全文中的 Unicode 字符偏移。
- `Vocabulary` 以 `(user_id, normalized_term)` 唯一；不同语境由 `vocabulary_sources` 保留。
- 阅读进度与精读进度分开。
- 16 张表由 SQLAlchemy metadata 创建，Alembic revision `0001_initial` 作为初始迁移；后续每次变更必须新建显式 migration，不能改写已应用迁移。

## FTS5
`paragraph_fts` 是 SQLite 虚拟表，不计入 16 张业务实体表。迁移创建插入、更新、删除触发器；查询结果通过 paragraph_id 回查业务表。FTS5 是否可用取决于当前 SQLite 编译选项，部署时需运行健康检查。
