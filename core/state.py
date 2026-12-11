from typing import Literal, TypedDict

from pydantic import BaseModel, Field

from core.models import (BOMItem, CutListResult, Intent, QuoteMode, QuoteResult, RetrievedDoc,
                         RouteResult, SpaceRequirement, TraceItem)


class KnowledgeContext(BaseModel):
    query: str
    topic: str | None = None
    guide: str | None = None
    reuse_evidence: bool = False


class ConversationTurn(BaseModel):
    session_id: str
    question: str
    answer: str
    scenario_id: str = ""
    mode: Literal["system", "deepseek"] = "system"
    intent: Intent | None = None
    requirement: SpaceRequirement | None = None
    knowledge: KnowledgeContext | None = None
    documents: list[RetrievedDoc] = Field(default_factory=list)
    quote_mode: QuoteMode | None = None
    answer_note: str = ""


class GraphState(TypedDict, total=False):
    user_input: str
    session_id: str
    scenario_id: str
    previous_turn: ConversationTurn | None
    route: RouteResult | None
    requirement: SpaceRequirement | None
    retrieved_docs: list[RetrievedDoc]
    knowledge: KnowledgeContext | None
    design_spec: str
    cutlist: CutListResult | None
    bom: list[BOMItem]
    quote: QuoteResult | None
    quote_mode: QuoteMode | None
    trace: list[TraceItem]
    final_answer: str
    answer_backend: Literal["local"] | None
