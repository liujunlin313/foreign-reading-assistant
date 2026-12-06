"""装配不同粒度的阅读分析提示，校验模型返回的学习材料。"""

import json
import hashlib
import asyncio
from typing import Any
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.entities import AIAnalysis, Article, ArticleVersion
from app.services.sentence_map import SentenceMap, numbered_words, annotated

class WordResult(BaseModel):
    term: str
    phonetic: str | None = None
    part_of_speech: str | None = None
    contextual_meaning: str
    collocations: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    antonyms: list[str] = Field(default_factory=list)
    less_common_sense: str | None = None
    original_meaning: str
    example: str | None = None
    exam_relevance: list[str] = Field(default_factory=list)
    study_advice: str
    uncertainties: list[str] = Field(default_factory=list)

class SentenceResult(BaseModel):
    sentence: str
    main_structure: str
    subject: str | None = None
    predicate: str | None = None
    object: str | None = None
    predicative: str | None = None
    clauses: list[dict[str, Any]] = Field(default_factory=list)
    non_finite_structures: list[str] = Field(default_factory=list)
    parentheticals: list[str] = Field(default_factory=list)
    modifier_relations: list[str] = Field(default_factory=list)
    grammar_points: list[str] = Field(default_factory=list)
    layered_translation: list[str] = Field(default_factory=list)
    natural_translation: str
    ambiguities: list[str] = Field(default_factory=list)

class ParagraphResult(BaseModel):
    main_idea: str
    core_claim: str
    logic: list[str] = Field(default_factory=list)
    key_expressions: list[str] = Field(default_factory=list)
    argumentative_role: str
    chinese_summary: str

class ArticleResult(BaseModel):
    theme: str
    core_view: str
    argument_structure: list[str] = Field(default_factory=list)
    important_information: list[str] = Field(default_factory=list)
    key_terms: list[str] = Field(default_factory=list)
    chinese_summary: str
    learning_difficulty: int = Field(ge=1, le=5)

def _load_prompt(filename: str, fallback: str) -> str:
    from pathlib import Path
    prompt_path = Path(__file__).resolve().parents[2] / "prompts" / filename
    try:
        return prompt_path.read_text(encoding="utf-8")
    except OSError:
        return fallback


PROMPTS = {
    "sentence_map": _load_prompt("sentence_map.md", "Annotate the exact sentence using the numbered words; explain in Chinese."),
    "word": _load_prompt("word_explainer.md", "Explain the target word using its exact sentence and context."),
    "sentence": _load_prompt("sentence_analyzer.md", "Parse the exact supplied sentence and explain its structure."),
    "paragraph": _load_prompt("paragraph_analyzer.md", "Analyze the paragraph's main idea, logic and discourse role."),
    "article": _load_prompt("article_summarizer.md", "Summarize the supplied article excerpts without inventing facts."),
}
MODELS = {"word": WordResult, "sentence": SentenceResult, "sentence_map": SentenceMap, "paragraph": ParagraphResult, "article": ArticleResult}


def chunk_paragraphs(paragraphs, max_chars: int = 4500) -> list[str]:
    """Group whole paragraphs in order; split oversized paragraphs at sentence boundaries."""
    import re
    chunks, current = [], ""
    for paragraph in paragraphs:
        paragraph = (paragraph or "").strip()
        if not paragraph:
            continue
        pieces = re.split(r"(?<=[.!?])\s+", paragraph) if len(paragraph) > max_chars else [paragraph]
        for piece in pieces:
            if not piece:
                continue
            parts = [piece[i:i + max_chars] for i in range(0, len(piece), max_chars)] if len(piece) > max_chars else [piece]
            for part in parts:
                candidate = (current + "\\n\\n" + part) if current else part
                if len(candidate) > max_chars and current:
                    chunks.append(current)
                    current = part
                else:
                    current = candidate
    if current:
        chunks.append(current)
    return chunks

from app.core.identity import current_user_id


class AnalysisService:
    def __init__(self, db: Session, client, user_id=None):
        self.db, self.client, self.user_id = db, client, user_id or current_user_id()

    @staticmethod
    def _parse_json_object(content: str) -> dict:
        """Accept plain JSON or fenced JSON; reject all other shapes."""
        import re
        if not isinstance(content, str) or not content.strip():
            raise ValueError("模型返回内容为空")
        text = content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.S)
            if not match:
                raise ValueError("模型未返回可解析的 JSON 对象")
            parsed = json.loads(match.group(0))
        if not isinstance(parsed, dict):
            raise ValueError("模型分析结果必须是 JSON 对象")
        return parsed

    async def _run(self, kind: str, payload: dict, *, article_id=None, version_id=None, paragraph_id=None, sentence_id=None):
        model_cls = MODELS[kind]
        raw_input = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        cache_key = hashlib.sha256(f"analysis-v3|{kind}|{self.client.model}|{raw_input}".encode()).hexdigest()
        try:
            cached = self.db.scalar(select(AIAnalysis).where(
                AIAnalysis.user_id == self.user_id,
                AIAnalysis.analysis_type == kind,
                AIAnalysis.input_text == cache_key,
                AIAnalysis.model_name == self.client.model,
                AIAnalysis.prompt_version == "analysis-v3",
                AIAnalysis.status == "success"))
            if cached:
                result = model_cls.model_validate(cached.result_json).model_dump()
                return {"analysis_id": cached.id, "analysis_type": kind, "result": result,
                        "model_name": cached.model_name, "prompt_version": cached.prompt_version, "cached": True}
        except Exception:
            self.db.rollback()

        schema = model_cls.model_json_schema()
        required_fields = schema.get("required", [])
        contract = {
            "required_fields": required_fields,
            "json_schema": schema,
        }
        messages = [
            {"role": "system", "content": (
                PROMPTS[kind]
                + "\n必须严格遵守以下 JSON 输出契约；字段名必须完全一致，不得遗漏必填字段。"
                + "\n只输出一个 JSON object，不要 Markdown、代码围栏或额外解释。"
                + "\n输出契约：" + json.dumps(contract, ensure_ascii=False)
                + "\n只能依据用户提供的原文和上下文；信息不足时明确说明，不能编造。"
            )},
            {"role": "user", "content": raw_input},
        ]

        validation_repair_used = False
        transient_attempts = 0
        while True:
            try:
                response = await self.client.chat(messages)
                choices = response.get("choices") or []
                if not choices:
                    raise ValueError("模型响应缺少 choices")
                message = choices[0].get("message") or {}
                parsed = self._parse_json_object(message.get("content") or "")
                result = model_cls.model_validate(parsed, context={
                    "sentence":payload.get("sentence"), "allow_partial":validation_repair_used
                }).model_dump()
                usage = response.get("usage") or {}
                row = AIAnalysis(
                    user_id=self.user_id, article_id=article_id, version_id=version_id,
                    paragraph_id=paragraph_id, sentence_id=sentence_id,
                    analysis_type=kind, input_text=cache_key,
                    context_text=json.dumps(payload, ensure_ascii=False),
                    model_name=self.client.model, prompt_version="analysis-v3",
                    result_json=result, status="success")
                self.db.add(row)
                self.db.commit()
                self.db.refresh(row)
                return {"analysis_id": row.id, "analysis_type": kind, "result": result,
                        "model_name": self.client.model, "prompt_version": "analysis-v3",
                        "cached": False, "usage": usage}
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                self.db.rollback()
                if validation_repair_used:
                    raise ValueError(
                        f"{kind} 分析输出仍不符合 Schema；必填字段={required_fields}；"
                        f"校验错误={str(exc)[:1200]}"
                    ) from exc
                validation_repair_used = True
                messages.append({"role": "user", "content": (
                    "上一次输出未通过 Pydantic Schema 校验。请重新生成完整 JSON。"
                    "必须逐字使用正确字段名，所有 required_fields 都必须出现。"
                    "不要返回 null 代替必填字符串或数组。"
                    "\nrequired_fields=" + json.dumps(required_fields, ensure_ascii=False)
                    + "\n校验错误=" + str(exc)[:1200]
                    + "\nJSON Schema=" + json.dumps(schema, ensure_ascii=False)
                )})
            except Exception as exc:
                self.db.rollback()
                if not getattr(exc, "retryable", False) or transient_attempts >= 2:
                    raise
                transient_attempts += 1
                await asyncio.sleep(0.2 * (2 ** (transient_attempts - 1)))

    async def explain_word(self, term, sentence, context, target_exam="INTEREST", proficiency_level=3, article_id=None, version_id=None, sentence_id=None):
        return await self._run("word", {"term": term, "sentence": sentence, "context": context, "target_exam": target_exam, "proficiency_level": proficiency_level}, article_id=article_id, version_id=version_id, sentence_id=sentence_id)
    async def map_sentence(self, sentence, context, **source):
        payload = {"sentence":sentence, "context":context, "tokens":numbered_words(sentence)}
        response = await self._run("sentence_map", payload, **source)
        result = annotated(sentence, SentenceMap.model_validate(response["result"]))
        return {**result, "cached":response["cached"]}

    async def analyze_sentence(self, sentence, context=None, article_id=None, sentence_id=None):
        return await self._run("sentence", {"sentence": sentence, "context": context or ""}, article_id=article_id, sentence_id=sentence_id)
    async def analyze_paragraph(self, paragraph, previous_context=None, next_context=None, article_id=None, paragraph_id=None):
        return await self._run("paragraph", {"paragraph": paragraph, "previous_context": previous_context or "", "next_context": next_context or ""}, article_id=article_id, paragraph_id=paragraph_id)
    async def summarize_article(self, article_id, version_id=None):
        article = self.db.get(Article, article_id)
        if not article or article.user_id != self.user_id:
            raise ValueError("Article not found")
        version = self.db.get(ArticleVersion, version_id or article.current_version_id)
        if not version or version.article_id != article.id:
            raise ValueError("Article version not found")
        from app.models.entities import Paragraph
        paragraphs = self.db.scalars(
            select(Paragraph)
            .where(Paragraph.version_id == version.id)
            .order_by(Paragraph.paragraph_index)
        ).all()
        chunks = chunk_paragraphs([p.content for p in paragraphs])
        if not chunks:
            raise ValueError("Article has no readable paragraphs")
        if len(chunks) == 1:
            return await self._run(
                "article",
                {"title": article.title, "excerpts": chunks, "chunk_count": 1, "stage": "full_article"},
                article_id=article.id, version_id=version.id,
            )
        # Long article: analyze each chunk independently, then synthesize the chunk results.
        chunk_results = []
        for index, chunk in enumerate(chunks, start=1):
            result = await self._run(
                "article",
                {"title": article.title, "excerpts": [chunk], "chunk_index": index,
                 "chunk_count": len(chunks), "stage": "chunk_analysis"},
                article_id=article.id, version_id=version.id,
            )
            chunk_results.append({"chunk_index": index, "analysis": result["result"]})
        return await self._run(
            "article",
            {"title": article.title, "stage": "final_synthesis",
             "chunk_count": len(chunks), "chunk_analyses": chunk_results,
             "instruction": "Synthesize all chunk analyses into one coherent article summary. Do not invent facts."},
            article_id=article.id, version_id=version.id,
        )
