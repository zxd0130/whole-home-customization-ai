import math
from collections import Counter
from functools import lru_cache

from pydantic import computed_field

from core.agents.requirement import parse_requirement
from core.mock_data import INTENT_LIBRARY, RULE_KEYWORDS
from core.models import Intent, RouteCandidate, RouteLayer, RouteResult
from core.rag import tokenize

CONFIDENCE_THRESHOLD = 0.75


class ExplainedCandidate(RouteCandidate):
    reason: str

    @computed_field
    @property
    def score(self) -> float:
        return self.confidence


class ExplainedRoute(RouteResult):
    candidates: list[ExplainedCandidate]

    @computed_field
    @property
    def reason(self) -> str:
        reason = self.candidates[0].reason
        if self.route_layer == "llm_fallback":
            return f"前三层均未达到 {CONFIDENCE_THRESHOLD:.0%} 的分发阈值。{reason}"
        return reason


@lru_cache(maxsize=1)
def _vector_library() -> dict[Intent, list[tuple[str, Counter[str]]]]:
    return {intent: [(sample, Counter(tokenize(sample))) for sample in samples]
            for intent, samples in INTENT_LIBRARY.items()}


def _cosine(left: Counter[str], right: Counter[str]) -> float:
    dot = sum(count * right[token] for token, count in left.items())
    if not dot:
        return 0.0
    norms = math.sqrt(sum(value ** 2 for value in left.values()) * sum(value ** 2 for value in right.values()))
    return min(1.0, dot / norms)


def _rule(text: str) -> list[ExplainedCandidate]:
    candidates = []
    for position, (intent, keywords) in enumerate(RULE_KEYWORDS):
        hits = [keyword for keyword in keywords if keyword in text]
        if hits:
            evidence = "、".join(f"「{keyword}」" for keyword in hits)
            if intent == "clarify":
                reason = f"命中拦截词{evidence}，优先确认当前需求。"
            else:
                reason = f"命中关键词{evidence}，规则优先级第 {position + 1} 位。"
            candidates.append(ExplainedCandidate(intent=intent, confidence=0.99 - 0.06 * position, reason=reason))
    return candidates


def _vector(text: str) -> list[ExplainedCandidate]:
    words = Counter(tokenize(text))
    candidates = []
    for intent, samples in _vector_library().items():
        sample, score = max(((sample, _cosine(words, counts)) for sample, counts in samples),
                            key=lambda match: match[1])
        reason = f"最相近样例为「{sample}」，词频余弦相似度 {score:.1%}。" if score else "与该意图的样例没有共同词。"
        candidates.append(ExplainedCandidate(intent=intent, confidence=score, reason=reason))
    return sorted(candidates, key=lambda candidate: -candidate.score)[:3]


def _classifier(text: str) -> list[ExplainedCandidate]:
    requirement = parse_requirement(text)
    dimensions = (requirement.width_mm, requirement.height_mm, requirement.depth_mm)
    dimensions_found = sum(dimension is not None for dimension in dimensions)
    scores = [
        float(requirement.space_type is not None),
        dimensions_found / len(dimensions),
        float(requirement.style is not None),
        float(requirement.budget_min is not None),
    ]
    completeness = sum(scores) / len(scores)
    space = requirement.space_type or "未识别"
    style = requirement.style or "未识别"
    budget = "已识别" if requirement.budget_min is not None else "未识别"
    reason = f"按槽位完整度评分。空间 {space}，尺寸 {dimensions_found}/3，风格 {style}，预算 {budget}。"
    return [ExplainedCandidate(intent="design_consult", confidence=round(completeness * 0.96, 3), reason=reason)]


def _llm_fallback(text: str) -> list[ExplainedCandidate]:
    confidence = 0.50 if text.strip() else 0.0
    reason = "意图待确认时，按本地规则生成追问。" if text.strip() else "输入为空，先询问希望办理的事项。"
    return [ExplainedCandidate(intent="clarify", confidence=confidence, reason=reason)]


_LAYERS = (
    ("rule", _rule),
    ("vector", _vector),
    ("classifier", _classifier),
    ("llm_fallback", _llm_fallback),
)


def route_query(text: str) -> ExplainedRoute:
    for layer, evaluate in _LAYERS:
        candidates = evaluate(text)
        if candidates and (candidates[0].score >= CONFIDENCE_THRESHOLD or layer == "llm_fallback"):
            selected = candidates[0]
            return ExplainedRoute(intent=selected.intent, confidence=selected.score,
                                  route_layer=layer, candidates=candidates)
    raise AssertionError("路由缺少兜底层")


def route_from_context(intent: Intent, reason: str) -> ExplainedRoute:
    candidate = ExplainedCandidate(intent=intent, confidence=0.90, reason=reason)
    return ExplainedRoute(intent=intent, confidence=candidate.score, route_layer="rule", candidates=[candidate])


def route_diagnostics(text: str, route: RouteResult | None = None) -> list[tuple[RouteLayer, list[ExplainedCandidate]]]:
    return [(layer, route.candidates if isinstance(route, ExplainedRoute) and route.route_layer == layer else evaluate(text))
            for layer, evaluate in _LAYERS]
