import re

from core.agents.requirement import parse_requirement
from core.mock_data import BOARD_GUIDES, QA_TERMS, SPACE_ALIASES, SPECIFIC_BOARDS
from core.models import Intent, RetrievedDoc, SpaceRequirement
from core.state import ConversationTurn, GraphState, KnowledgeContext

_WHY = re.compile(r"^(?:那)?(?:为什么|为啥)(?:推荐(?:这个|这种|它)?|这么选|这样选|这么说)?$|^(?:依据是什么|有啥依据|原因呢)$")
_FOLLOW_UP = re.compile(r"^(?:有(?:什么|啥)区别|具体一点|再讲讲|展开说说|那(?:这个|这种|它)呢)$")
_QUESTION_WORDS = re.compile(r"[？?]|怎么|如何|哪种|选什么|了解|适合|推荐|好不好|能不能|可以吗|行吗|区别|对比|"
                             r"(?:耐潮|防潮|结实|承重|贵)吗$|(?:是什么|怎么样|多少|多大|多久|呢|吗)$")
_HARDWARE_SPECS = re.compile(r"承重多少|载重多少|能承重|能承受|几公斤|几千克|多少公斤|多少[ ]*kg|寿命|能用多久", re.I)
_BOARD_SELECTION = re.compile(r"(?:什么|哪种|哪类)(?:板|材料)|怎么选(?:板材|材料)|(?:板材|材料)(?:怎么选|选哪种|推荐)")


def knowledge_topic(text: str) -> str | None:
    normalized = text.lower()
    return next((topic for topic, terms in QA_TERMS.items() if any(term in normalized for term in terms)), None)


def asks_about_knowledge(text: str) -> bool:
    return knowledge_topic(text) is not None and bool(_QUESTION_WORDS.search(text.strip(" 。！!")))


def _is_explanation(text: str) -> bool:
    return bool(_WHY.fullmatch(text.strip(" 。？?！!")))


def _names_space_as_follow_up(text: str) -> bool:
    subject = text.strip(" 。？?！!").removeprefix("那么").removeprefix("那").removesuffix("呢").strip(" ，,")
    return subject in SPACE_ALIASES or any(subject in aliases for aliases in SPACE_ALIASES.values())


def follow_up_intent(text: str, previous: ConversationTurn | None) -> Intent | None:
    if not previous or not text.strip():
        return None
    if previous.intent == "material_qa" and previous.knowledge and previous.knowledge.topic:
        if _names_space_as_follow_up(text) or _is_explanation(text) or _FOLLOW_UP.fullmatch(text.strip(" 。？?！!")):
            return "material_qa"
    if previous.intent in {"quote_request", "cutlist_request", "design_consult"}:
        supplied = parse_requirement(text)
        has_dimensions = any((supplied.width_mm, supplied.height_mm, supplied.depth_mm))
        has_quote_mode = previous.intent == "quote_request" and ("投影" in text or "展开" in text)
        has_design_slot = previous.intent == "design_consult" and bool(supplied.style or supplied.budget_min is not None)
        if has_dimensions or has_quote_mode or has_design_slot:
            return previous.intent
    return None


def make_knowledge_context(text: str, requirement: SpaceRequirement,
                           previous: ConversationTurn | None) -> KnowledgeContext:
    prior = previous.knowledge if previous else None
    stated_topic = knowledge_topic(text)
    inherited = prior is not None and (
        _is_explanation(text) or _names_space_as_follow_up(text) or _FOLLOW_UP.fullmatch(text.strip(" 。？?！!"))
    )
    topic = stated_topic or (prior.topic if prior and inherited else None)
    space = requirement.space_type
    old_space = previous.requirement.space_type if previous and previous.requirement else None
    if prior and previous and previous.documents and _is_explanation(text) and space == old_space and not stated_topic:
        return prior.model_copy(update={"reuse_evidence": True})

    wants_recommendation = bool(_BOARD_SELECTION.search(text)) or bool(prior and prior.guide and inherited and not stated_topic)
    guide = space if topic == "板材选型" and space in BOARD_GUIDES and wants_recommendation else None
    query_text = text
    if prior and inherited and not stated_topic and not prior.guide:
        query_text = prior.query
        if old_space and space and old_space != space:
            aliases = (old_space, *SPACE_ALIASES.get(old_space, ()))
            matched = next((alias for alias in aliases if alias in query_text), None)
            if matched:
                query_text = query_text.replace(matched, space, 1)
    if guide and any(board in query_text for board in SPECIFIC_BOARDS):
        guide = None
    if guide:
        query_text = BOARD_GUIDES[guide]["keywords"]
    elif space and space not in query_text:
        query_text = f"{space} {query_text}"
    return KnowledgeContext(query=query_text, topic=topic, guide=guide)


def _reference(doc: RetrievedDoc) -> str:
    return f"【{doc.doc_id} · {doc.title}】"


def _offline_answer(state: GraphState) -> str:
    context = state.get("knowledge")
    docs = state.get("retrieved_docs", [])
    if not context or not context.topic or not docs:
        return ("现有知识库没有找到足够的资料来回答这个问题。"
                "\n\n你想了解哪种板材、工艺或五金？如果有具体型号，也可以一并告诉我。")

    guide = BOARD_GUIDES.get(context.guide or "")
    indexed = {doc.doc_id: doc for doc in docs}
    if guide and all(doc_id in indexed for doc_id in guide["doc_ids"]):
        sources = "、".join(_reference(indexed[doc_id]) for doc_id in guide["doc_ids"])
        heading = "为什么这样选" if context.reuse_evidence else "选型理由"
        return (f"**结论**\n\n{guide['recommendation']}\n\n"
                f"**{heading}**\n\n{guide['reason']}\n\n**引用** {sources}")

    lead = docs[0]
    parent_parts = lead.parent_text.split("\n\n", 2)
    overview = parent_parts[1] if len(parent_parts) > 1 else lead.matching_paragraph
    if context.topic == "五金选型" and _HARDWARE_SPECS.search(state.get("user_input", "")):
        conclusion = f"现有资料给出了选型原则，具体数值要以该型号的规格表为准。{overview}"
        next_step = "\n\n你看到的是哪个品牌和型号？"
    else:
        conclusion = overview
        next_step = ""
    reasons = "\n".join(f"- {doc.matching_paragraph} {_reference(doc)}" for doc in docs[:2])
    heading = "上一轮回答的依据" if context.reuse_evidence else "选型依据"
    return f"**结论**\n\n{conclusion} {_reference(lead)}\n\n**{heading}**\n\n{reasons}{next_step}"


def qa_node(state: GraphState) -> GraphState:
    return {"final_answer": _offline_answer(state), "answer_backend": "local"}
