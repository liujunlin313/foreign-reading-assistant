# LinguaFlow MVP Refined V3.1 修改与验收报告

## 本轮修改基线

- 基础工程：`LinguaFlow_MVP_Refined_v2.zip`
- 界面参考：`LinguaFlow_MVP_Refined.zip`
- 未重建项目；保留原有 SQLite 数据库、文章库、阅读进度、句子切分、FTS5、Agent 与 DeepSeek 接入代码。
- 未打包任何 API Key 或本机 `.env`。

## 已完成修改

### 1. 移除阅读笔记功能

- 阅读器弹窗中删除笔记输入框、保存笔记按钮及笔记状态区域。
- 删除前端 `saveCurrentNote` 和读取笔记逻辑。
- 删除 `/articles/{article_id}/notes` 读写 API。
- 保留 `KnowledgeNote` 数据模型定义，避免为了移除界面功能而对已有数据库做破坏性迁移；该功能不再从本界面调用。

### 2. 增加 Word / PDF 文档导入

文章导入区保留标题 + 正文粘贴导入，并新增文件上传入口：

- `.docx`：提取 Word 段落文本。
- `.pdf`：提取 PDF 文本层。
- `.txt` / `.text`：读取 UTF-8 文本。
- 上传后使用文件名（去掉扩展名）作为默认文章标题。
- 文本继续经过原有 `import_article` 流程，生成 Article、ArticleVersion、Paragraph、Sentence，并更新现有全文索引机制。
- 单文件限制 20 MB。
- 扫描版 PDF 若没有文字层，提示先 OCR；不伪称已支持 OCR。
- 新增依赖：`python-docx`、`pypdf`。

### 3. 智能体问答与回答阅读

保留并检查 V2 原有交互：

- 选择文章后，问答请求携带当前文章上下文。
- Agent 回答显示在问答区域。
- 点击回答可放大阅读。
- 放大阅读支持字号调整、字号下拉选择和文字颜色切换。
- 文章阅读器原有字号与颜色控制也予以保留。

### 4. 关于“掌握度 0/5”

在本次 V2 的实际前端文件中，没有发现“掌握度 0/5”文本，也没有对应的生词本页面组件。因此没有可删除的可见控件；已确认前端静态文件及 API 中不包含该显示文案。底层词汇掌握度数据/Agent 工具定义未删除，以免误删与界面展示无关的业务能力。

## 修改文件

- `backend/app/static/index.html`
- `backend/app/api/routes.py`
- `backend/requirements.txt`
- `backend/tests/test_v2_reader_features.py`
- `backend/tests/test_article_import.py`
- `docs/DELIVERY_REPORT_V3.1.md`

## 验收结果

在当前执行环境运行：

```bash
python -m compileall -q app
python -m pytest -q
```

结果：

- Python 编译检查：通过
- 自动化测试：27 passed
- DOCX 上传、正文提取、文章入库、段落/句子生成：测试通过
- PDF 上传、文字提取、文章入库：测试通过
- 阅读进度保存与恢复：原有测试通过
- 生词入库及原句关联：原有测试通过
- 阅读笔记 API：确认已移除（404）
- 前端残留检查：未发现 `saveNoteBtn`、`noteInput`、`saveCurrentNote`、`本篇阅读笔记`、`保存笔记` 或 `掌握度 0/5`。

## 尚未在本轮证明的事项

- 未配置用户真实 DeepSeek Key，因此没有声称真实模型问答已联调成功。
- 本轮测试覆盖文档提取和导入 API；仍建议在 Windows 浏览器实际选择 Word/PDF 文件并验证操作体验。
- PDF 扫描件 OCR 不在本轮范围内。
