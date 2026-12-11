from hashlib import sha256

from core.agents.design import build_design
from core.mock_data import RULE_KEYWORDS
from core.models import DemoError, QuoteMode
from core.state import GraphState
from core.tools import invoke_tool
from core.tools.tool_calc_quote import QuoteInput


def bom_quote_node(state: GraphState) -> GraphState:
    cutlist = state.get("cutlist")
    if cutlist is None:
        raise DemoError("报价缺少拆单结果")
    text = state.get("user_input", "")
    mode: QuoteMode = state.get("quote_mode") or ("展开面积" if "展开" in text else "投影面积")
    bom = invoke_tool({"name": "tool_generate_bom", "arguments": {"cutlist": cutlist}})
    request = QuoteInput(bom=bom, quote_mode=mode, idempotency_key="")
    payload = state.get("session_id", "") + "\n" + request.model_dump_json(exclude={"idempotency_key"})
    request.idempotency_key = sha256(payload.encode("utf-8")).hexdigest()
    quote = invoke_tool({"name": "tool_calc_quote", "arguments": request.model_dump()})
    update: GraphState = {"bom": bom, "quote": quote}
    requirement = state.get("requirement")
    design_keywords = next(keywords for intent, keywords in RULE_KEYWORDS if intent == "design_consult")
    if requirement and any(keyword in text for keyword in design_keywords):
        update["design_spec"] = build_design(requirement)
    return update
