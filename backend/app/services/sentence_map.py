"""Ground model-supplied grammar labels in an unmodified Unicode sentence."""
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, ValidationInfo, model_validator


def chinese(text: str) -> str:
    if not re.search(r"[\u3400-\u9fff]", text):
        raise ValueError("译文和讲解须使用中文")
    return text


Chinese = Annotated[str, Field(min_length=1, max_length=2500), AfterValidator(chinese)]
TOKEN = re.compile(r"\w+(?:['’\-]\w+)*|[^\w\s]")
CORE = {"主语", "谓语", "宾语", "表语", "补语", "形式主语"}
Role = Literal["主语", "谓语", "宾语", "表语", "补语", "形式主语", "连接词", "并列项", "从句",
               "引导词", "关联对象", "修饰语", "中心词"]


class Fragment(BaseModel):
    role: Role
    first: int = Field(ge=1)
    last: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=6000)


class Layer(BaseModel):
    kind: Literal["并列", "从句", "修饰"]
    title: Chinese
    explanation: Chinese
    spans: list[Fragment] = Field(min_length=2, max_length=24)


class SentenceMap(BaseModel):
    translation: Chinese
    backbone: Chinese
    skeleton: list[Fragment] = Field(min_length=1, max_length=16)
    layers: list[Layer] = Field(default_factory=list, max_length=24)
    ambiguities: list[Chinese] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def verify_anchors(self, info: ValidationInfo):
        ctx = info.context or {}
        if ctx.get("sentence") and not ctx.get("allow_partial"):
            result = annotated(ctx["sentence"], self)
            if result["unplaced"]:
                raise ValueError("核对这些标注的逐字引文、词号与并列或修饰关系：" + "、".join(result["unplaced"]))
        return self


def numbered_words(sentence):
    return " ".join(f"{i}:{match[0]}" for i,match in enumerate(TOKEN.finditer(sentence),1))


def locate(fragment, sentence, tokens):
    """将模型的词序号映射为原句码点区间；有多个可能位置时返回 None。"""
    quote = fragment.quote.strip()
    if 1 <= fragment.first <= fragment.last <= len(tokens):
        start, end = tokens[fragment.first-1].start(), tokens[fragment.last-1].end()
        if sentence[start:end] == quote:
            return {"role":fragment.role, "start":start, "end":end}
    # A unique whole-token quotation can repair a miscount. Never guess which "and".
    candidates = [m.start() for m in tokens if sentence.startswith(quote,m.start())]
    ends = {m.end() for m in tokens}
    candidates = [i for i in candidates if i+len(quote) in ends]
    if len(candidates) == 1:
        return {"role":fragment.role, "start":candidates[0], "end":candidates[0]+len(quote)}
    return None


def disjoint(spans):
    ordered = sorted(spans, key=lambda s:s["start"])
    return all(a["end"] <= b["start"] for a,b in zip(ordered,ordered[1:]))


def valid_layer(kind, spans):
    def role(name):
        return [s for s in spans if s["role"] == name]
    if kind == "并列":
        members = sorted(role("并列项"),key=lambda s:s["start"])
        links = role("连接词")
        return (len(members)>=2 and len(members)+len(links)==len(spans) and disjoint(spans)
                and any(a["end"] <= link["start"] < b["start"]
                        for a,b in zip(members,members[1:]) for link in links))
    if kind == "从句":
        bodies, targets, markers = role("从句"), role("关联对象"), role("引导词")
        return (len(bodies)==len(targets)==1 and 2+len(markers)==len(spans)
                and disjoint(bodies+targets) and disjoint(markers)
                and all(bodies[0]["start"]<=m["start"]<m["end"]<=bodies[0]["end"] for m in markers))
    roles = {s["role"] for s in spans}
    return roles in ({"修饰语","关联对象"},{"修饰语","中心词"}) and disjoint(spans)


def annotated(sentence, analysis):
    tokens = list(TOKEN.finditer(sentence))
    missing, layers = [], []
    # A model can include an introductory clause alongside correctly anchored core roles.
    skeleton = [locate(f, sentence, tokens) for f in analysis.skeleton if f.role in CORE]
    if not skeleton or not all(skeleton) or not disjoint(skeleton):
        missing.append("主干")
        skeleton = []
    for layer in analysis.layers:
        spans = [locate(f,sentence,tokens) for f in layer.spans]
        if not all(spans) or not valid_layer(layer.kind,spans):
            missing.append(layer.title)
            continue
        if (layer.kind == "从句" and ("定语" in layer.title or "关系从句" in layer.title)
                and not any(s["role"] == "引导词" for s in spans)):
            # A verified relative clause can start with an explicit relative pronoun.
            body = next(s for s in spans if s["role"] == "从句")
            marker = re.match(r"(?:who|whom|whose|which)\b", sentence[body["start"]:body["end"]], re.I)
            if marker:
                spans.append({"role":"引导词", "start":body["start"], "end":body["start"] + marker.end()})
        layers.append({"kind":layer.kind, "title":layer.title, "explanation":layer.explanation, "spans":spans})
    return {"sentence":sentence, "translation":analysis.translation, "backbone":analysis.backbone,
            "skeleton":skeleton, "layers":layers, "ambiguities":analysis.ambiguities, "unplaced":missing}
