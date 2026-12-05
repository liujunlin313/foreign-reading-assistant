# 附件 02：前后端 OpenAPI 契约

启动 FastAPI 后访问 `/docs` 或 `/openapi.json` 查看接口定义。本文还收录了早期设计，例如知识笔记和独立学习看板。对应的预留路由目前返回 HTTP 501。验收当前阅读、查词、复习和日历流程时使用[技术设计与复核方法](TECHNICAL_HANDOFF.md)。

## 统一约定
- Base path：`/api/v1`
- JSON 字段采用 snake_case。
- 时间采用 ISO 8601，服务端统一存 UTC。
- ID 使用 UUID 字符串。
- 业务错误通过 HTTP 状态码表达，响应体包含 `success/error/request_id` 的统一包装建议在全量业务路由接入时统一中间件实现。

## 路由基线
| Method | Path | 用途 |
|---|---|---|
| GET | `/system/health` | 服务健康 |
| GET | `/system/ai-health` | DeepSeek 配置状态 |
| GET | `/users/me` | 本地用户 |
| GET | `/articles` | 文章列表 |
| POST | `/articles` | 创建/导入文章 |
| GET | `/articles/{id}/content` | 读取标准化正文 |
| POST | `/crawler/fetch` | 提交 URL 采集（未接入前 fail-closed 返回 501） |
| GET | `/vocabulary` | 生词列表 |
| POST | `/vocabulary` | 加入生词及来源 |
| POST | `/ai/word-explain` | 词汇语境释义（适配器接入前返回 503） |
| POST | `/ai/sentence-analyze` | 长难句分析（适配器接入前返回 503） |
| POST | `/ai/paragraph-analyze` | 段落分析（适配器接入前返回 503） |
| POST | `/agent/tasks` | 自然语言 Agent 任务 |
| POST | `/assistant/ask` | 阅读工作台提问，包含 `message` 和可选的 `passage`。指定英语考试等级找文章会返回可打开的 `materials`，原文讲解会返回 `citations`。 |
| GET | `/agent/tasks/{id}` | 查询任务状态 |

## 请求示例：导入文章
```json
{
  "title": "A study of language models",
  "content": "Language models have changed ...\n\nResearchers have also ...",
  "source_type": "upload",
  "source_name": "User-provided text",
  "category": "science",
  "copyright_status": "user_provided"
}
```

## 响应示例：文章创建
```json
{
  "id": "uuid",
  "title": "A study of language models",
  "author": null,
  "source_url": null,
  "source_type": "upload",
  "category": "science",
  "status": "ready",
  "difficulty_level": null,
  "is_archived": false
}
```

## 请求示例：Agent
```json
{
  "message": "找一篇适合六级水平的人工智能文章，并分析专业词汇",
  "context": {"target_exam": "CET6", "preferred_difficulty": 3}
}
```

## 响应示例：Agent
```json
{
  "task_id": "uuid",
  "status": "completed",
  "message": "已完成文章检索和分析；请查看工具执行记录。"
}
```

## 请求示例：加入生词
```json
{
  "term": "substantial",
  "article_id": "article-uuid",
  "version_id": "version-uuid",
  "sentence_id": "sentence-uuid",
  "context_text": "The study provides substantial evidence.",
  "contextual_meaning": "大量的；实质性的"
}
```

## 前后端联调要求
- 文章正文必须返回 version_id、paragraph_id 和字符偏移。
- 前端不能从 HTML DOM 自行计算永久批注偏移。
- 新文章版本不得静默沿用旧版本批注。
- Agent 任务状态和工具步骤必须可展示。
- API Key 不得出现在任何前端请求或响应中。


## 路由实现状态
当前已实现基础可运行路径：健康检查、本地用户、文章创建/列表/正文读取、生词读取/新增、Agent 任务调用/查询。其余已纳入 OpenAPI 的规划路径由 `contract_routes.py` 声明，尚未连接对应 Service 时返回 HTTP 501。它们是供前后端并行开发的接口契约，不应被误认为业务功能已经完成。每个路由接入 Service 后，应补充集成测试并移除 501 占位实现。
