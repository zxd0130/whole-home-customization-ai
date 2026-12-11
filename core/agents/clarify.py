from core.agents.requirement import missing_cabinet_slots, slot_label
from core.state import GraphState


def clarify_node(state: GraphState) -> GraphState:
    complaint = state.get("final_answer")
    requirement = state.get("requirement")
    route = state.get("route")
    if complaint:
        return {"final_answer": f"需要补充信息。{complaint}。"}
    if requirement and route and route.intent in {"cutlist_request", "quote_request"}:
        missing = "、".join(slot_label(slot) for slot in missing_cabinet_slots(requirement))
        return {"final_answer": f"请补充{missing}。可以回复“主卧衣柜，宽 3000、高 2400、深 600 mm，5 扇门、2 个抽屉，生成报价”。"}
    if requirement and route and route.intent == "design_consult":
        return {"final_answer": "请补充柜体类型，例如主卧衣柜、厨房地柜或客厅电视柜。"}
    return {"final_answer": "请说明要做方案、咨询板材、生成拆单还是估算报价。拆单和报价需要柜体类型及宽、高、深。"}
