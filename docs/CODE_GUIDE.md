# 源码导航与注释约定

阅读器使用同源 HTTP 接口。改一条学习流程时，先找到对应的页面交互和接口，再核对材料版本、账号边界以及回归用例。

## 沿一条操作定位代码

| 读者操作 | 浏览器 | 服务端与测试 |
| --- | --- | --- |
| 搜材料、获取正文 | [discovery.js](../backend/app/static/assets/discovery.js) 负责本地优先与扩展搜索；[catalog.js](../backend/app/static/assets/catalog.js) 展示公共外刊 | 外刊经 [editions.py](../backend/app/api/editions.py) 发现与获取，长书走[书库服务](../library/reader/service.py)。分别用[刊源导入测试](../backend/tests/test_periodical_import.py)和[书库匹配测试](../library/tests/test_discovery.py)复核。 |
| 划词、查义、回原段 | [wordbook.js](../backend/app/static/assets/wordbook.js) 保留版本、选区与原句；[insights.js](../backend/app/static/assets/insights.js) 负责语境提问 | [选区词典接口](../backend/app/api/lexicon.py)和[语境依据](../backend/app/api/context_ai.py)分别解决词条与段落定位。[查看回归用例](../backend/tests/test_context_ai.py) |
| 今日复习 | [review.js](../backend/app/static/assets/review.js) 保存待确认的评分；词条旁的下次日期由生词本显示 | [reviews.py](../backend/app/api/reviews.py) 按账号、事件和排期版本处理反馈，按浏览器时区计算下一次本地午夜并以 UTC 保存。[跨自然日测试](../backend/tests/test_review_schedule.py) |
| 原句结构与读音 | [句法显示](../backend/app/static/assets/sentence-analysis.js)按层展示标注；[朗读控制](../backend/app/static/assets/read-aloud.js)管理声音、句序、播放与中断 | [原句核对](../backend/app/api/sentence_reading.py)、[字符位置校验](../backend/app/services/sentence_map.py)和[站点语音](../backend/app/api/speech.py)。[句法测试](../backend/tests/test_sentence_map.py) · [浏览器朗读测试](../backend/tests-js/read-aloud.test.cjs) |
| 多端续读、离线与日志 | [bookmarks.js](../backend/app/static/assets/bookmarks.js)处理位置冲突，[offline.js](../backend/app/static/assets/offline.js)管理已保存材料，[reader-visits.js](../backend/app/static/assets/reader-visits.js)报告阅读活动 | [账号书签](../backend/app/api/bookmarks.py)、[阅读日历](../backend/app/api/activity.py)和[行为记录](../backend/app/services/visit_log.py)。[书签恢复测试](../backend/tests/test_last_visit.py) · [监控测试](../backend/tests/test_activity_monitor.py) |

## 按目录维护

- **根目录和部署。** `run.ps1` 是桌面启动器，`admin.ps1` 是主机账号管理入口。`deploy/reader.ps1` 管理长期运行的服务；`compose.yaml` 定义容器和数据卷，`deploy/Caddyfile` 提供网关，`Dockerfile` 安装应用与语音引擎。`deploy/transfer.py` 管公共与私人备份，迁移前先核对目标环境和校验清单。
- **后端。** `backend/app/main.py` 注册路由与静态入口，`core/` 提供配置、身份和会话，`models/`、`schemas/` 分别定义存储与接口结构，`api/`、`services/`、`agent/` 承担请求、业务处理和模型调用。`backend/app/data/` 是随仓分发的公共种子，`backend/data/` 是本机运行目录。
- **阅读界面。** `backend/app/static/` 下的三个 HTML 文档分别用于读者、主机账号管理和监控。交互逻辑与样式位于 `assets/`，头像模块和预设图片位于 `assets/account/`。普通账号与监控端各有登录边界。
- **数据库演进与提示词。** `backend/alembic/versions/` 保留已有迁移链。变更表结构时增加迁移并验证旧版升级。`backend/prompts/` 保存任务提示，涉及模型结果结构时一并检查服务端校验与失败反馈。
- **长书库。** `library/reader/` 提供 CLI、HTTP 接口、下载、版本和分段入库，`library/database/` 保存 PostgreSQL 建表定义，`library/vendor/` 保存迁入的解析逻辑，`library/tests/` 复核匹配与获取。原始长书文件与数据库使用不同存储位置。
- **共用词典和指标。** `packages/reading-metrics/` 含阅读难度、词频和检索逻辑，`reader_lexicon/` 提供多语词典；`data/` 中的压缩索引由 `tools/` 生成，来源、引用与许可证在同层的 `licenses/`。
- **验证与协作。** `backend/tests/` 和 `backend/tests-js/` 分别检验服务端与客户端。`.github/workflows/` 定义主分支检查与通知，模板和测试在 `.github/scripts/`。`backend/scripts/` 是开发和运维工具，`demo/` 是示例正文，`docs/` 同时保留现行指南和历史阶段报告。当前验收以根 README、热点部署指南和可运行代码为准。

## 注释写在哪里

| 文件类型 | 项目约定 |
| --- | --- |
| Python 业务模块 | 模块文档字符串说明该文件承担的职责。遇到非显然的单位、时区、失败条件或写入顺序，在具体函数旁说明，例如复习日期的本地午夜与 UTC 转换、原句选区的左闭右开区间。 |
| JavaScript、CSS 与 HTML | 跨模块事件、离线队列、经重试仍须保留的状态和设备差异应在实现附近说明。样式按页面或组件组织，页面标题、控件标签与可访问名称说明界面用途。 |
| 启动脚本和配置 | PowerShell 入口使用帮助摘要说明启动对象，脚本保留参数、默认值和错误返回。Shell 的解释器声明放在首行，配置文件使用本格式支持的注释。可复制的启动和恢复操作集中写在部署指南。 |
| 测试和数据库迁移 | 测试名、输入、操作和断言共同说明验收条件；并发、时区或历史数据的特殊设置另作说明。迁移用版本标识、前序关系及升级操作描述演进。 |
| 数据、依赖、图片和第三方材料 | JSON/JSONL 保持可解析，数据和压缩词典通过来源、版本、许可和清单追踪；图片凭路径和使用位置识别。保留第三方许可证、原始数据与引用文件的原文。 |

提交前先复核与改动最接近的测试，再按根 README 的命令复核主分支检查。涉及热点、媒体和模型调用的修改还要在对应运行环境实际操作，记录模拟设备或服务依赖。
