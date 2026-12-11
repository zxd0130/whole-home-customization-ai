from collections.abc import Callable, Iterator, Sequence
from time import perf_counter, sleep

from core.agents.cutlist import cutlist_node
from core.agents.design import design_node
from core.agents.qa import asks_about_knowledge, follow_up_intent, make_knowledge_context, qa_node
from core.agents.quote import bom_quote_node
from core.agents.requirement import missing_cabinet_slots, parse_requirement, requirement_node, slot_label
from core.mock_data import BOARD_GUIDES, CLARIFY_QUESTIONS, SCENES
from core.models import DemoError, SpaceRequirement, TraceItem, UserQuery
from core.router import CONFIDENCE_THRESHOLD, ExplainedRoute, route_from_context, route_query
from core.state import ConversationTurn, GraphState
from core.tools import invoke_tool

try:
    from langgraph.graph import END, START, StateGraph
except ImportError:
    StateGraph = None

Node = Callable[[GraphState], GraphState]
GRAPH_BACKEND = "LangGraph" if StateGraph is not None else "纯函数状态机"


def make_state(query: UserQuery, scenario_id: str = "", history: Sequence[ConversationTurn] = ()) -> GraphState:
    if scenario_id and scenario_id not in SCENES:
        raise DemoError(f"未知演示场景：{scenario_id}")
    scene = SpaceRequirement.model_validate(SCENES[scenario_id]["defaults"]) if scenario_id else None
    previous = next((turn for turn in reversed(history)
                     if turn.session_id == query.session_id and getattr(turn, "mode", "system") == "system"), None)
    if previous and previous.scenario_id != scenario_id:
        previous = None
    return GraphState(
        user_input=query.text, session_id=query.session_id, scenario_id=scenario_id, previous_turn=previous,
        route=None, requirement=scene, knowledge=None, retrieved_docs=[], design_spec="", cutlist=None,
        bom=[], quote=None, quote_mode=None, trace=[], final_answer="",
    )


def conversation_turn(state: GraphState) -> ConversationTurn:
    route = state.get("route")
    return ConversationTurn(
        session_id=state.get("session_id", ""), scenario_id=state.get("scenario_id", ""),
        question=state.get("user_input", ""), answer=state.get("final_answer", ""),
        intent=route.intent if route else "clarify", requirement=state.get("requirement"),
        knowledge=state.get("knowledge"), documents=list(state.get("retrieved_docs", [])),
        quote_mode=state.get("quote_mode"),
    ).model_copy(deep=True)


def route_node(state: GraphState) -> GraphState:
    text = state.get("user_input", "")
    previous = state.get("previous_turn")
    route = route_query(text)
    if route.route_layer == "llm_fallback":
        if asks_about_knowledge(text):
            route = route_from_context("material_qa", "问题包含定制知识主题，进入知识问答。")
        else:
            intent = follow_up_intent(text, previous)
            if intent:
                route = route_from_context(intent, "结合上一轮的主题或待补信息，识别为同一会话的继续提问。")

    seed = state.get("requirement")
    if previous and route.intent != "clarify" and previous.requirement:
        seed = previous.requirement
    update: GraphState = {"route": route, "requirement": seed}
    if route.intent == "material_qa":
        requirement = parse_requirement(text, seed)
        update["requirement"] = requirement if requirement.space_type else None
        update["knowledge"] = make_knowledge_context(text, requirement, previous)
    if route.intent == "quote_request":
        explicit_space = parse_requirement(text).space_type
        old_space = previous.requirement.space_type if previous and previous.requirement else None
        if "展开" in text:
            update["quote_mode"] = "展开面积"
        elif "投影" in text:
            update["quote_mode"] = "投影面积"
        elif previous and previous.quote_mode and explicit_space in (None, old_space):
            update["quote_mode"] = previous.quote_mode
        else:
            update["quote_mode"] = "投影面积"
    return update


def rag_node(state: GraphState) -> GraphState:
    knowledge = state.get("knowledge")
    if knowledge:
        if not knowledge.topic:
            return {"retrieved_docs": []}
        previous = state.get("previous_turn")
        if knowledge.reuse_evidence and previous:
            return {"retrieved_docs": previous.documents}
        guide = BOARD_GUIDES.get(knowledge.guide or "")
        arguments = {"query": knowledge.query, "doc_ids": guide["doc_ids"] if guide else None}
        return {"retrieved_docs": invoke_tool({"name": "tool_lookup_knowledge", "arguments": arguments})}

    text = state.get("user_input", "")
    requirement = state.get("requirement")
    if requirement:
        context = " ".join(part for part in (requirement.space_type, requirement.style, *requirement.needs) if part)
        text = f"{text} {context}"
    return {"retrieved_docs": invoke_tool({"name": "tool_lookup_knowledge", "arguments": {"query": text}})}


def clarify_node(state: GraphState) -> GraphState:
    requirement = parse_requirement(state.get("user_input", ""), state.get("requirement"))
    route = state.get("route")
    complaint = state.get("final_answer")
    missing_slots = missing_cabinet_slots(requirement)
    dimensions = "、".join(slot_label(slot) for slot in missing_slots if slot != "space_type")
    questions = []

    if complaint:
        key = "quote_mode" if state.get("cutlist") else "revise_dimensions"
        questions.append(CLARIFY_QUESTIONS[key])
    elif route and route.intent == "design_consult":
        missing_slots = [slot for slot in missing_slots if slot == "space_type"]
        questions.append(CLARIFY_QUESTIONS["space_type"])
    elif route and route.intent in {"cutlist_request", "quote_request"}:
        if "space_type" in missing_slots:
            questions.append(CLARIFY_QUESTIONS["space_type"])
        if dimensions:
            questions.append(CLARIFY_QUESTIONS["dimensions"].format(dimensions=dimensions))
    else:
        questions.append(CLARIFY_QUESTIONS["intent"])
        if missing_slots:
            details = "、".join(slot_label(slot) for slot in missing_slots)
            if dimensions:
                details += "（尺寸请注明单位）"
            questions.append(CLARIFY_QUESTIONS["optional_details"].format(details=details))

    missing = "、".join(slot_label(slot) for slot in missing_slots) or "无"
    follow_ups = "\n".join(f"- {question}" for question in questions or [CLARIFY_QUESTIONS["revise_dimensions"]])
    sections = [f"**待补槽位** · {missing}", follow_ups]
    if complaint:
        sections.insert(0, complaint)
    return {
        "requirement": requirement.model_copy(update={"missing_slots": missing_slots}),
        "final_answer": "\n\n".join(sections),
    }


def final_node(state: GraphState) -> GraphState:
    if state.get("final_answer"):
        return {"final_answer": state["final_answer"]}

    sections = []
    if state.get("design_spec"):
        sections.append(state["design_spec"])
    for doc in state.get("retrieved_docs", []):
        sections.append(f"**{doc.title}**（{doc.doc_id}）\n\n{doc.matching_paragraph}")
    cutlist = state.get("cutlist")
    if cutlist:
        sections.append(f"拆单得到 {len(cutlist.panels)} 件板件，使用 {cutlist.board_count} 张标准板，利用率 {cutlist.utilization:.1f}%。")
    quote = state.get("quote")
    if quote:
        sections.append(f"按{quote.quote_mode}估算，税前 ¥{quote.subtotal:,.2f}，税额 ¥{quote.tax:,.2f}，"
                        f"含税合计 **¥{quote.total:,.2f}**。")
    if not sections:
        sections.append("知识库中未检索到相关段落。请补充板材、工艺或五金的名称。")
    return {"final_answer": "\n\n".join(sections)}


def _input_summary(node: str, state: GraphState) -> str:
    requirement = state.get("requirement")
    cutlist = state.get("cutlist")
    if node == "cutlist_node" and requirement:
        return f"{requirement.space_type} {requirement.width_mm} × {requirement.height_mm} × {requirement.depth_mm} mm"
    if node == "bom_quote_node" and cutlist:
        return f"{len(cutlist.panels)} 件板件；按请求选择报价口径"
    if node == "design_node":
        return f"结构化需求与 {len(state.get('retrieved_docs', []))} 条知识"
    if node == "rag_node" and (knowledge := state.get("knowledge")):
        return f"复用上一轮引用 · {knowledge.query}" if knowledge.reuse_evidence else knowledge.query
    if node == "qa_node":
        return f"{state.get('user_input', '')} · {len(state.get('retrieved_docs', []))} 条知识证据"
    if node == "clarify_node":
        if state.get("final_answer"):
            return state["final_answer"]
        route = state.get("route")
        if isinstance(route, ExplainedRoute) and route.intent == "clarify":
            return route.reason
        if requirement:
            return "已识别需求，正在确认待补槽位：" + "、".join(map(slot_label, requirement.missing_slots))
    if node == "final":
        path = " → ".join(item.node for item in state.get("trace", []))
        return f"汇总已执行链路：{path}"
    return state.get("user_input", "").strip() or "空输入"


def _output_summary(node: str, update: GraphState) -> str:
    route, requirement = update.get("route"), update.get("requirement")
    cutlist, quote = update.get("cutlist"), update.get("quote")
    if node == "clarify_node" and update.get("final_answer"):
        return update["final_answer"]
    if node == "qa_node" and update.get("final_answer"):
        return f"本地知识\n{update['final_answer']}"
    if isinstance(route, ExplainedRoute):
        return f"{route.route_layer} · {route.intent} · {route.confidence:.0%}\n{route.reason}"
    if requirement:
        missing = "、".join(slot_label(slot) for slot in requirement.missing_slots)
        return f"{requirement.space_type or '柜体待定'}；缺失 {missing or '无'}"
    if cutlist:
        return f"{len(cutlist.panels)} 件 / {cutlist.board_count} 张 / {cutlist.utilization:.1f}%"
    if quote:
        return f"{len(update.get('bom', []))} 条 BOM；{quote.quote_mode}含税 ¥{quote.total:,.2f}"
    if "retrieved_docs" in update:
        docs = update["retrieved_docs"]
        refs = "、".join(doc.doc_id for doc in docs)
        return f"检索到 {len(docs)} 条知识" + (f"（{refs}）" if refs else "")
    return update.get("final_answer") or update.get("design_spec", "") or node


def _traced(name: str, handler: Node) -> Node:
    def run(state: GraphState) -> GraphState:
        summary = _input_summary(name, state)
        start = perf_counter()
        try:
            update = handler(state)
        except DemoError as error:
            update = {"final_answer": str(error)}
        elapsed_ms = (perf_counter() - start) * 1000
        route = update.get("route") or state.get("route")
        output = _output_summary(name, update)
        trace = TraceItem(
            node=name, input_summary=summary[:160], output_summary=output if name == "clarify_node" else output[:180],
            latency_ms=round(elapsed_ms, 3), route_layer=route.route_layer if route else "llm_fallback",
        )
        return {**update, "trace": [*state.get("trace", []), trace]}
    return run


def _after_route(state: GraphState) -> str:
    route = state.get("route")
    if route is None or route.confidence < CONFIDENCE_THRESHOLD or route.intent == "clarify":
        return "clarify_node"
    if route.intent == "material_qa":
        return "rag_node"
    return "requirement_node"


def _after_requirement(state: GraphState) -> str:
    route, requirement = state.get("route"), state.get("requirement")
    if not route or not requirement:
        return "clarify_node"
    if route.intent == "design_consult":
        return "rag_node" if requirement.space_type else "clarify_node"
    return "clarify_node" if missing_cabinet_slots(requirement) else "cutlist_node"


def _after_rag(state: GraphState) -> str:
    route = state.get("route")
    return "design_node" if route and route.intent == "design_consult" else "qa_node"


def _after_cutlist(state: GraphState) -> str:
    if not state.get("cutlist"):
        return "clarify_node"
    route = state.get("route")
    return "bom_quote_node" if route and route.intent == "quote_request" else "final"


def _after_quote(state: GraphState) -> str:
    return "final" if state.get("quote") else "clarify_node"


_NODES = {
    name: _traced(name, handler) for name, handler in (
        ("route_node", route_node), ("requirement_node", requirement_node), ("rag_node", rag_node),
        ("design_node", design_node), ("qa_node", qa_node), ("cutlist_node", cutlist_node), ("bom_quote_node", bom_quote_node),
        ("clarify_node", clarify_node), ("final", final_node),
    )
}
_CONDITIONALS = {
    "route_node": (_after_route, ("requirement_node", "rag_node", "clarify_node")),
    "requirement_node": (_after_requirement, ("rag_node", "cutlist_node", "clarify_node")),
    "rag_node": (_after_rag, ("design_node", "qa_node")),
    "cutlist_node": (_after_cutlist, ("bom_quote_node", "clarify_node", "final")),
    "bom_quote_node": (_after_quote, ("final", "clarify_node")),
}


def _compile_graph() -> Callable[[GraphState], GraphState] | None:
    if StateGraph is None:
        return None
    builder = StateGraph(GraphState)
    for name, handler in _NODES.items():
        builder.add_node(name, handler)
    builder.add_edge(START, "route_node")
    for name, (choose, destinations) in _CONDITIONALS.items():
        builder.add_conditional_edges(name, choose, list(destinations))
    builder.add_edge("design_node", "final")
    builder.add_edge("qa_node", "final")
    builder.add_edge("clarify_node", "final")
    builder.add_edge("final", END)
    return builder.compile().invoke


_LANGGRAPH_INVOKE = _compile_graph()


def run_state_machine(state: GraphState) -> GraphState:
    current = dict(state)
    node = "route_node"
    while node != "final":
        current.update(_NODES[node](current))
        conditional = _CONDITIONALS.get(node)
        node = conditional[0](current) if conditional else "final"
    current.update(_NODES["final"](current))
    return current


def run_graph(state: GraphState) -> GraphState:
    if _LANGGRAPH_INVOKE is None:
        return run_state_machine(state)
    return _LANGGRAPH_INVOKE(state)


def stream_answer(answer: str, delay_s: float = 0.012) -> Iterator[str]:
    yield "**[模拟 SSE]**\n\n"
    for start in range(0, len(answer), 18):
        if delay_s > 0:
            sleep(delay_s)
        yield answer[start:start + 18]
