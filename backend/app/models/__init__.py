"""汇集学习库的数据模型，供服务导入并注册到 SQLAlchemy 元数据。"""

from .entities import (
    User, UserPreference, Article, ArticleVersion, Paragraph, Sentence,
    Vocabulary, VocabularySource, ReviewRecord, ReadingProgress, Annotation,
    AIAnalysis, KnowledgeNote, AgentTask, AgentStep, StudyRecord,
)
from .base import Base
from .catalog import PublicArticle, PublicRevision, CatalogJob
