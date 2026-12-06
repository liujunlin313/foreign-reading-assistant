"""声明助手可调用工具的入参模型，供工具注册和参数校验共用。"""

from pydantic import BaseModel, Field
from app.agent.tools import Tool, ToolRegistry

class SearchArticlesArgs(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    category: str | None = None
    difficulty_min: int | None = Field(default=None, ge=1, le=5)
    difficulty_max: int | None = Field(default=None, ge=1, le=5)
    limit: int = Field(default=5, ge=1, le=20)
class GetArticleArgs(BaseModel):
    article_id: str
class EvaluateDifficultyArgs(BaseModel):
    article_id: str
class CrawlArticleArgs(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
class ImportArticleArgs(BaseModel):
    title: str
    content: str = Field(min_length=1)
    source_name: str | None = None
class ClassifyArticleArgs(BaseModel):
    article_id: str
class ExplainWordArgs(BaseModel):
    term: str = Field(min_length=1, max_length=200)
    context: str = Field(min_length=1, max_length=16000)
    sentence: str | None = Field(default=None, max_length=8000)
    target_exam: str | None = None
class AnalyzeSentenceArgs(BaseModel):
    sentence: str = Field(min_length=1)
    context: str | None = None
class AnalyzeParagraphArgs(BaseModel):
    paragraph: str = Field(min_length=1)
    previous_context: str | None = None
    next_context: str | None = None
class AddVocabularyArgs(BaseModel):
    term: str
    context_text: str
    article_id: str
    version_id: str
    sentence_id: str | None = None
    contextual_meaning: str | None = None
class TermArgs(BaseModel):
    term: str
class VocabularyIdArgs(BaseModel):
    vocabulary_id: str
class MasteryArgs(BaseModel):
    vocabulary_id: str
    mastery_level: int = Field(ge=0, le=5)
class ReviewArgs(BaseModel):
    vocabulary_id: str
    rating: int = Field(ge=0, le=5)
class SearchKnowledgeArgs(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=8, ge=1, le=20)
class SaveProgressArgs(BaseModel):
    article_id: str
    version_id: str
    paragraph_id: str | None = None
    reading_percent: float = Field(ge=0, le=100)
    analysis_percent: float = Field(ge=0, le=100)
class GetDueReviewsArgs(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
class SaveNoteArgs(BaseModel):
    title: str
    article_id: str | None = None
    note_type: str = "general"
    content: dict
class TaskIdArgs(BaseModel):
    task_id: str
class ReplanArgs(BaseModel):
    task_id: str
    new_constraints: dict
class RecommendationArgs(BaseModel):
    article_id: str
    reason: str

def _missing(name):
    def handler(**kwargs):
        raise RuntimeError(f"工具 {name} 尚未接入业务 Service")
    return handler

def build_registry(services: dict) -> ToolRegistry:
    """Tool schemas are generated from Pydantic; all handlers are dependency-injected."""
    specs = [
        Tool("search_articles", "在用户文章库中检索真实文章候选；不得虚构结果。", SearchArticlesArgs, services.get("search_articles", _missing("search_articles"))),
        Tool("crawl_article", "采集用户明确提供且通过 SSRF/来源策略校验的公开网页文章。", CrawlArticleArgs, services.get("crawl_article", _missing("crawl_article"))),
        Tool("import_article", "将用户提供的文章文本导入文章库并返回持久化文章 ID。", ImportArticleArgs, services.get("import_article", _missing("import_article")), side_effect=True),
        Tool("get_article_content", "按文章 ID 读取已持久化正文及稳定段落定位。", GetArticleArgs, services.get("get_article_content", _missing("get_article_content"))),
        Tool("evaluate_difficulty", "读取文章并计算可解释的难度指标。", EvaluateDifficultyArgs, services.get("evaluate_difficulty", _missing("evaluate_difficulty"))),
        Tool("classify_article", "为文章生成或更新主题分类建议。", ClassifyArticleArgs, services.get("classify_article", _missing("classify_article"))),
        Tool("explain_word", "结合真实原句（sentence）和上下文（context）解释目标词；尽量提供原句，不替代权威词典。", ExplainWordArgs, services.get("explain_word", _missing("explain_word"))),
        Tool("analyze_sentence", "对给定真实句子进行结构化句法分析。", AnalyzeSentenceArgs, services.get("analyze_sentence", _missing("analyze_sentence"))),
        Tool("analyze_paragraph", "分析段落主旨、逻辑关系和篇章作用。", AnalyzeParagraphArgs, services.get("analyze_paragraph", _missing("analyze_paragraph"))),
        Tool("summarize_article", "基于指定文章正文生成摘要。", GetArticleArgs, services.get("summarize_article", _missing("summarize_article"))),
        Tool("extract_outline", "从指定文章提取可编辑的结构化大纲。", GetArticleArgs, services.get("extract_outline", _missing("extract_outline"))),
        Tool("get_vocabulary", "查询当前用户生词条目。", TermArgs, services.get("get_vocabulary", _missing("get_vocabulary"))),
        Tool("add_vocabulary", "将词汇及其原文语境来源写入当前用户生词本。", AddVocabularyArgs, services.get("add_vocabulary", _missing("add_vocabulary")), side_effect=True, requires_confirmation=True),
        Tool("update_mastery", "更新用户词汇掌握度。", MasteryArgs, services.get("update_mastery", _missing("update_mastery")), side_effect=True, requires_confirmation=True),
        Tool("get_due_reviews", "获取当前用户到期的生词复习任务。", GetDueReviewsArgs, services.get("get_due_reviews", _missing("get_due_reviews"))),
        Tool("submit_review", "提交用户对某个词条的复习反馈并更新 SRS。", ReviewArgs, services.get("submit_review", _missing("submit_review")), side_effect=True, requires_confirmation=True),
        Tool("save_reading_progress", "保存文章阅读与精读进度。", SaveProgressArgs, services.get("save_reading_progress", _missing("save_reading_progress")), side_effect=True),
        Tool("search_knowledge", "在个人知识库中检索段落证据并返回可回溯定位。", SearchKnowledgeArgs, services.get("search_knowledge", _missing("search_knowledge"))),
        Tool("get_term_frequency", "统计词条在个人文章库中的精确出现频次。", TermArgs, services.get("get_term_frequency", _missing("get_term_frequency"))),
        Tool("get_related_articles", "根据主题或概念查找相关已保存文章。", SearchKnowledgeArgs, services.get("get_related_articles", _missing("get_related_articles"))),
        Tool("answer_from_knowledge", "检索个人知识库证据并生成带引用的回答。", SearchKnowledgeArgs, services.get("answer_from_knowledge", _missing("answer_from_knowledge"))),
        Tool("save_knowledge_note", "保存用户确认的结构化知识笔记。", SaveNoteArgs, services.get("save_knowledge_note", _missing("save_knowledge_note")), side_effect=True, requires_confirmation=True),
        Tool("get_task_status", "查询 Agent 任务当前状态。", TaskIdArgs, services.get("get_task_status", _missing("get_task_status"))),
        Tool("get_task_history", "查询 Agent 任务的工具执行历史。", TaskIdArgs, services.get("get_task_history", _missing("get_task_history"))),
        Tool("replan_task", "依据用户新增约束重新规划尚未完成的任务。", ReplanArgs, services.get("replan_task", _missing("replan_task"))),
        Tool("validate_task_result", "核验任务输出是否有对应的持久化或检索证据。", TaskIdArgs, services.get("validate_task_result", _missing("validate_task_result"))),
        Tool("recommend_article", "向用户推荐已存在的文章，不得生成虚构文章。", RecommendationArgs, services.get("recommend_article", _missing("recommend_article"))),
        Tool("suggest_vocabulary", "从真实文章上下文中提出待学习词汇建议，不执行写入。", GetArticleArgs, services.get("suggest_vocabulary", _missing("suggest_vocabulary"))),
    ]
    registry = ToolRegistry()
    for spec in specs:
        # Advertise only tools backed by a real injected handler. Unimplemented tools stay hidden.
        if spec.name in services:
            registry.register(spec)
    return registry
