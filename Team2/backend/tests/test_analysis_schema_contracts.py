import json
import pytest
from app.services.analysis import AnalysisService, WordResult, ParagraphResult

class FakeDeepSeek:
    model = "fake-deepseek"
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
    async def chat(self, messages):
        self.calls.append(messages)
        return {"choices": [{"message": {"content": json.dumps(self.responses.pop(0), ensure_ascii=False)}}]}

@pytest.mark.asyncio
async def test_word_explanation_accepts_exact_schema(db):
    payload = {
        "term": "reshaping", "phonetic": None, "part_of_speech": "verb",
        "contextual_meaning": "正在改变……的形态和结构",
        "collocations": ["reshape scientific research"], "synonyms": ["transform"],
        "antonyms": [], "less_common_sense": None,
        "original_meaning": "重新塑造或改变形态", "example": None,
        "exam_relevance": ["学术英语"],
        "study_advice": "与 change 对比记忆，注意进行时强调过程。", "uncertainties": []
    }
    client = FakeDeepSeek([payload])
    result = await AnalysisService(db, client).explain_word(
        "reshaping", "Artificial intelligence is reshaping scientific research.",
        "Artificial intelligence is reshaping scientific research.")
    assert result["result"]["contextual_meaning"] == payload["contextual_meaning"]
    assert result["result"]["original_meaning"] == payload["original_meaning"]
    assert result["result"]["study_advice"] == payload["study_advice"]
    assert len(client.calls) == 1

@pytest.mark.asyncio
async def test_paragraph_analysis_repairs_schema_mismatch_once(db):
    invalid = {
        "main_idea": "The paragraph discusses research.",
        "summary": "Wrong field names.", "key_points": [],
        "logic_relations": [], "paragraph_role": "Introduction",
        "related_terms": [], "learning_suggestions": []
    }
    valid = {
        "main_idea": "AI is changing scientific research.",
        "core_claim": "AI tools assist research but do not replace verification.",
        "logic": ["AI changes research", "Researchers use language models", "Human verification remains necessary"],
        "key_expressions": ["generate hypotheses", "human verification", "reproducible evidence"],
        "argumentative_role": "The paragraph introduces AI's role and qualifies it with a reliability condition.",
        "chinese_summary": "人工智能正在改变科研方式，但研究可靠性仍依赖人工核验和可复现证据。"
    }
    client = FakeDeepSeek([invalid, valid])
    result = await AnalysisService(db, client).analyze_paragraph(
        "Artificial intelligence is reshaping scientific research. Researchers use large language models to summarize papers and generate hypotheses. Reliable research still depends on human verification and reproducible evidence.")
    assert result["result"]["core_claim"] == valid["core_claim"]
    assert len(client.calls) == 2
    assert "core_claim" in client.calls[1][-1]["content"]
    assert "argumentative_role" in client.calls[1][-1]["content"]

def test_prompt_schema_fields_are_present():
    assert {"contextual_meaning", "original_meaning", "study_advice"} <= set(WordResult.model_fields)
    assert {"main_idea", "core_claim", "logic", "key_expressions",
            "argumentative_role", "chinese_summary"} <= set(ParagraphResult.model_fields)
