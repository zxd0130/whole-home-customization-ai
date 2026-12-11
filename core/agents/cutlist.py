from core.models import DemoError
from core.state import GraphState
from core.tools import invoke_tool


def cutlist_node(state: GraphState) -> GraphState:
    requirement = state.get("requirement")
    if requirement is None:
        raise DemoError("拆单缺少柜体需求")
    cutlist = invoke_tool({"name": "tool_generate_cutlist", "arguments": {"requirement": requirement}})
    return {"cutlist": cutlist}
