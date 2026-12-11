from decimal import Decimal
from threading import Lock
from typing import Literal

from pydantic import BaseModel, Field

from core.mock_data import DEFAULT_STORE_ID, MOCK_TAX_RATE
from core.models import BOMItem as BaseBOMItem
from core.models import DemoError, QuoteMode, QuoteResult
from core.tools.tool_generate_bom import BOMItem, PROJECTION_BASIS, money, price_item, store_prices
from core.tools.trace import ToolEvent

QuoteModeCode = Literal["projection", "expansion"]
AcceptedQuoteMode = QuoteModeCode | QuoteMode
QUOTE_MODE_LABELS: dict[QuoteModeCode, QuoteMode] = {"projection": "投影面积", "expansion": "展开面积"}
_QUOTE_MODE_CODES: dict[AcceptedQuoteMode, QuoteModeCode] = {
    "projection": "projection", "投影面积": "projection",
    "expansion": "expansion", "展开面积": "expansion",
}


def normalize_quote_mode(mode: AcceptedQuoteMode) -> QuoteModeCode:
    return _QUOTE_MODE_CODES[mode]


class QuoteInput(BaseModel):
    bom: list[BOMItem]
    quote_mode: AcceptedQuoteMode
    idempotency_key: str
    store_id: str | None = None


class StoreQuoteResult(QuoteResult):
    items: list[BOMItem]
    quote_mode: AcceptedQuoteMode
    store_id: str
    tool_trace: list[ToolEvent] = Field(default_factory=list)


_quotes: dict[str, tuple[str, StoreQuoteResult]] = {}
_lock = Lock()


def _calculate(bom: list[BOMItem], mode: QuoteModeCode, store_id: str) -> StoreQuoteResult:
    catalog = store_prices(store_id)
    price_keys = {(price["category"], price["name"], price["unit"]): key for key, price in catalog.items()}
    billable = [item for item in bom if item.category != "计价依据"]
    if not billable:
        raise DemoError("报价需要至少一个有效 BOM 项目")
    items: list[BOMItem] = []
    if mode == "projection":
        basis = next((item for item in bom if item.name == PROJECTION_BASIS and item.category == "计价依据"), None)
        if basis is None:
            raise DemoError("BOM 缺少柜体投影面积，无法按投影面积计价")
        items.append(price_item("projection", basis.spec, basis.qty, store_id))
        billable = [item for item in billable if item.category not in {"板材", "门板"}]
    for item in billable:
        price_key = price_keys.get((item.category, item.name, item.unit))
        if price_key is None:
            raise DemoError(f"门店 {store_id} 没有「{item.name}」的单价")
        items.append(price_item(price_key, item.spec, item.qty, store_id))
    subtotal = money(sum((item.total_price for item in items), Decimal(0)))
    tax = money(subtotal * MOCK_TAX_RATE)
    return StoreQuoteResult(items=items, subtotal=subtotal, tax=tax, total=subtotal + tax,
                            quote_mode=mode, store_id=store_id)


def tool_calc_quote(bom: list[BaseBOMItem], quote_mode: AcceptedQuoteMode, idempotency_key: str,
                    store_id: str | None = None) -> StoreQuoteResult:
    if not idempotency_key.strip():
        raise DemoError("报价需要非空幂等键")
    request = QuoteInput(bom=bom, quote_mode=quote_mode, idempotency_key=idempotency_key, store_id=store_id)
    if store_id is None:
        stores = {item.store_id for item in request.bom}
        if len(stores) > 1:
            raise DemoError("BOM 包含多个门店，请明确指定报价门店")
        store_id = next(iter(stores), DEFAULT_STORE_ID)
    mode = normalize_quote_mode(request.quote_mode)
    normalized = request.model_copy(update={"quote_mode": mode, "store_id": store_id})
    fingerprint = normalized.model_dump_json(exclude={"idempotency_key"})
    with _lock:
        previous = _quotes.get(idempotency_key)
        if previous:
            previous_fingerprint, result = previous
            if previous_fingerprint != fingerprint:
                raise DemoError("幂等键已用于不同的报价参数")
        else:
            result = _calculate(request.bom, mode, store_id)
            _quotes[idempotency_key] = (fingerprint, result)
        return result.model_copy(deep=True, update={"quote_mode": quote_mode})
