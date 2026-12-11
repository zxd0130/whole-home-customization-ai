from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Intent = Literal["design_consult", "material_qa", "cutlist_request", "quote_request", "clarify"]
RouteLayer = Literal["rule", "vector", "classifier", "llm_fallback"]
QuoteMode = Literal["投影面积", "展开面积"]
GrainDirection = Literal["length", "width", "none"]


class DemoError(ValueError):
    """A demo input or operation cannot produce a usable result."""


class UserQuery(BaseModel):
    session_id: str
    text: str


class RouteCandidate(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0, le=1)


class RouteResult(BaseModel):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    route_layer: RouteLayer
    candidates: list[RouteCandidate]


class SpaceRequirement(BaseModel):
    space_type: str | None = None
    width_mm: int | None = Field(default=None, gt=0)
    height_mm: int | None = Field(default=None, gt=0)
    depth_mm: int | None = Field(default=None, gt=0)
    doors: int = Field(default=0, ge=0)
    drawers: int = Field(default=0, ge=0)
    style: str | None = None
    budget_min: int | None = Field(default=None, ge=0)
    budget_max: int | None = Field(default=None, ge=0)
    needs: list[str] = Field(default_factory=list)
    missing_slots: list[str] = Field(default_factory=list)


class PanelPart(BaseModel):
    name: str
    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0)
    thickness_mm: int = Field(gt=0)
    edge_banding: list[str]
    grain_direction: GrainDirection
    material: str


class CutListResult(BaseModel):
    panels: list[PanelPart]
    board_count: int = Field(ge=0)
    utilization: float = Field(ge=0, le=100)
    svg: str


class BOMItem(BaseModel):
    category: str
    name: str
    spec: str
    qty: Decimal = Field(ge=0)
    unit: str
    unit_price: Decimal = Field(ge=0)
    total_price: Decimal = Field(ge=0)


class QuoteResult(BaseModel):
    items: list[BOMItem]
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    quote_mode: QuoteMode


class TraceItem(BaseModel):
    node: str
    input_summary: str
    output_summary: str
    latency_ms: float = Field(ge=0)
    route_layer: RouteLayer


class RetrievedDoc(BaseModel):
    doc_id: str
    title: str
    parent_text: str
    matching_paragraph: str
    bm25_score: float
    keyword_coverage: float
