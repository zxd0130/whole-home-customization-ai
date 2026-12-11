import json
import logging
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Callable, TypedDict

from pydantic import BaseModel, TypeAdapter, ValidationError

from core.mock_data import DEFAULT_STORE_ID
from core.models import BOMItem as BaseBOMItem
from core.models import CutListResult, DemoError, RetrievedDoc, SpaceRequirement
from core.tools.tool_calc_quote import QuoteInput, QuoteModeCode, StoreQuoteResult, normalize_quote_mode, tool_calc_quote
from core.tools.tool_generate_bom import BOMItem, tool_generate_bom
from core.tools.tool_generate_cutlist import tool_generate_cutlist
from core.tools.tool_lookup_knowledge import tool_lookup_knowledge
from core.tools.trace import ToolEvent, TracedCutList, TracedList

_logger = logging.getLogger("demo.tools")


class KnowledgeInput(BaseModel):
    query: str
    doc_ids: tuple[str, ...] | None = None


class CutListInput(BaseModel):
    requirement: SpaceRequirement


class BOMInput(BaseModel):
    cutlist: CutListResult
    store_id: str = DEFAULT_STORE_ID


class FunctionCall(TypedDict):
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: type[BaseModel]
    output_schema: TypeAdapter[Any]
    handler: Callable[..., Any]

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.input_schema.model_json_schema(),
            "returns": self.output_schema.json_schema(),
        }


REGISTRY: dict[str, Tool] = {
    tool.name: tool for tool in (
        Tool("tool_lookup_knowledge", "检索知识章节及引用", KnowledgeInput,
             TypeAdapter(list[RetrievedDoc]), tool_lookup_knowledge),
        Tool("tool_generate_cutlist", "根据柜体需求拆单并排版", CutListInput,
             TypeAdapter(TracedCutList), tool_generate_cutlist),
        Tool("tool_generate_bom", "根据板件汇总用板面积及配件", BOMInput,
             TypeAdapter(list[BOMItem]), tool_generate_bom),
        Tool("tool_calc_quote", "按指定门店和口径计算含税报价", QuoteInput,
             TypeAdapter(StoreQuoteResult), tool_calc_quote),
    )
}


def _record(event: ToolEvent, trace: list[ToolEvent] | None) -> None:
    if trace is not None:
        trace.append(event)
    level = logging.ERROR if event["status"] == "error" else logging.INFO
    _logger.log(level, "%s", json.dumps(event, ensure_ascii=False))


def invoke_tool(call: FunctionCall, trace: list[ToolEvent] | None = None) -> Any:
    name = call["name"]
    event: ToolEvent = {"event": "tool.call", "tool": name, "level": "info", "status": "ok"}
    try:
        tool = REGISTRY.get(name)
        if tool is None:
            raise DemoError(f"未注册的工具：{name}")
        arguments = tool.input_schema.model_validate(call["arguments"])
        typed_arguments = {name: getattr(arguments, name) for name in tool.input_schema.model_fields}
        result = tool.output_schema.validate_python(tool.handler(**typed_arguments))
    except Exception as error:
        event.update(level="error", status="error", error_type=type(error).__name__)
        _record(event, trace)
        if isinstance(error, ValidationError):
            raise DemoError(f"{name} 参数或返回值不符合工具契约：{error}") from error
        raise

    if isinstance(result, list):
        event["result_count"] = len(result)
        if isinstance(arguments, BOMInput):
            event["store_id"] = arguments.store_id
        result = TracedList(result, event)
    elif isinstance(result, (TracedCutList, StoreQuoteResult)):
        if isinstance(result, StoreQuoteResult):
            event.update(store_id=result.store_id, quote_mode=normalize_quote_mode(result.quote_mode),
                         result_count=len(result.items))
        else:
            event.update(board_count=result.board_count, result_count=len(result.panels))
        result = result.model_copy(update={"tool_trace": [event]})
    _record(event, trace)
    return result


def quote_for_store(bom: list[BaseBOMItem], mode: QuoteModeCode, store_id: str, session_id: str,
                    trace: list[ToolEvent] | None = None) -> StoreQuoteResult:
    request = QuoteInput(bom=bom, quote_mode=mode, store_id=store_id, idempotency_key="")
    payload = f"preview\n{session_id}\n{request.model_dump_json(exclude={'idempotency_key'})}"
    request.idempotency_key = sha256(payload.encode("utf-8")).hexdigest()
    return invoke_tool({"name": "tool_calc_quote", "arguments": request.model_dump()}, trace=trace)
