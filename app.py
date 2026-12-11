import json
import re
from collections.abc import Iterable
from decimal import Decimal
from html import escape
from pathlib import Path
from time import monotonic
from typing import TypedDict
from uuid import uuid4

import streamlit as st
from streamlit.components.v1 import html as component_html
from streamlit.runtime.scriptrunner import get_script_run_ctx

from core.agents.deepseek import run_deepseek_turn
from core.agents.deepseek_key import load_api_key
from core.agents.requirement import slot_label
from core.graph import GRAPH_BACKEND, conversation_turn, make_state, run_graph, stream_answer
from core.mock_data import ARCHITECTURE_ROWS, DEFAULT_STORE_ID, QUICK_QUESTIONS, STORE_LABELS
from core.models import BOMItem, DemoError, UserQuery
from core.rag import tokenize
from core.router import CONFIDENCE_THRESHOLD, ExplainedRoute, route_diagnostics
from core.state import ConversationTurn, GraphState
from core.tools import quote_for_store
from core.tools.tool_calc_quote import QUOTE_MODE_LABELS, normalize_quote_mode
from core.tools.trace import ToolEvent, tool_events

_CSS = """
<style>
.stApp {
    --ink: #181c26; --blue: #4265f5; --muted: #666e7e; --line: #e5e7eb;
    --sidebar-width: 318px; --chat-width: 940px; --canvas: #fff; --sidebar: #f7f8fa;
    --card: #fff; --shadow: 0 1px 2px rgba(0, 0, 0, .04);
    --font: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
    background: var(--canvas); color: var(--ink); font-family: var(--font);
}
.stApp :is(h1, h2, h3, p, label, summary, button, input, textarea) {font-family: var(--font);}
.stApp :is(h1, h2, h3, p, label) {color: var(--ink);}
.stApp h1 {font-size: clamp(1.45rem, 2.45vw, 1.95rem); font-weight: 700; padding: 0;}
.stApp h2 {font-size: 1.15rem; padding: 0;}
.stApp h3 {font-size: .98rem; padding: 0;}
.stApp [data-testid="stCaptionContainer"] p {color: var(--muted);}
[data-testid="stHeader"] {visibility: hidden; height: 0;}
[data-testid="stMainBlockContainer"] {
    width: 100%; max-width: none; box-sizing: border-box;
    padding: 80px 28px 214px calc(var(--sidebar-width) + 28px);
}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap: 0;}
.st-key-demo_header {
    position: fixed; z-index: 30; inset: 0 0 auto var(--sidebar-width); height: 60px;
    width: calc(100% - var(--sidebar-width));
}
.st-key-demo_header iframe {width: 100%; display: block; border: 0;}
.st-key-demo_controls {
    position: fixed; z-index: 10; inset: 0 auto 0 0; width: var(--sidebar-width); overflow-y: auto;
    box-sizing: border-box; gap: 11px; padding: 20px; background: var(--sidebar);
    border-right: 1px solid #eef0f3;
}
.st-key-demo_controls > [data-testid="stElementContainer"]:last-child {margin-top: auto;}
.demo-brand {
    display: flex; align-items: center; gap: 10px; margin: 2px 3px 13px;
    color: var(--blue); font-size: 1.43rem; font-weight: 730; letter-spacing: -.03em;
}
.demo-brand-mark {
    display: inline-grid; place-items: center; width: 31px; height: 28px;
    border-radius: 10px 10px 10px 4px; background: var(--blue);
    color: #fff; font-size: 12px; font-weight: 700; letter-spacing: 0;
}
.st-key-demo_controls .controls-footer {font-size: .73rem; color: var(--muted); padding: 10px 3px 0; line-height: 1.65;}
.st-key-demo_controls .controls-footer span {display: block;}
.st-key-demo_workspace {width: 100%; max-width: var(--chat-width); margin-inline: auto; gap: 14px;}
.demo-welcome {text-align: center; margin: min(15vh, 138px) 0 18px; padding: 0 8px;}
.demo-welcome h1 {margin: 12px 0 8px;}
.demo-welcome p {margin: 0; color: var(--muted);}
.demo-turn-user {display: flex; justify-content: flex-end;}
.demo-latest-turn {scroll-margin-top: 76px;}
.demo-turn-user p {
    max-width: min(78%, 42rem); margin: 0; padding: 11px 16px; border-radius: 17px 17px 5px 17px;
    background: #edf2ff; white-space: pre-wrap; overflow-wrap: anywhere;
}
.demo-assistant {display: flex; gap: 9px; align-items: center; font-size: .91rem;}
.demo-assistant .demo-brand-mark {width: 27px; height: 24px; font-size: 10px; border-radius: 8px 8px 8px 3px;}
[class*="st-key-demo_answer"] p {line-height: 1.7;}
.st-key-demo_composer {
    position: fixed; z-index: 20; inset: auto 0 0 var(--sidebar-width);
    width: calc(100% - var(--sidebar-width)); box-sizing: border-box;
    align-items: center; padding: 14px 26px 9px; pointer-events: none;
    background: linear-gradient(to bottom, rgba(255, 255, 255, 0), #fff 20%);
}
.st-key-demo_composer > [data-testid="stLayoutWrapper"], .st-key-demo_composer > [data-testid="stElementContainer"] {
    width: 100%; max-width: var(--chat-width); min-width: 0;
}
.st-key-composer_card {
    position: relative;
    width: 100%; max-width: var(--chat-width); margin-inline: auto; pointer-events: auto;
    min-width: 0; background: #fff; border: 1px solid #dedfe4; border-radius: 24px;
    box-shadow: 0 3px 12px rgba(28, 33, 50, .075); padding: 12px 14px 9px; gap: 3px;
}
.st-key-composer_card:focus-within {border-color: #c8d4f1;}
.st-key-composer_card :is(.st-key-query_text, [data-testid="stChatInput"]),
.st-key-composer_card [data-testid="stChatInput"] > div:has([data-testid="stChatInputTextArea"]) {
    position: static; min-height: 76px; border: 0; outline: 0; box-shadow: none; background: #fff;
}
.st-key-composer_card :is([data-testid="stChatInput"], [data-baseweb="textarea"],
                         [data-baseweb="base-input"]) {background: #fff; border: 0; box-shadow: none;}
.st-key-composer_card textarea {
    box-sizing: border-box; resize: none; height: 76px !important; max-height: 76px !important;
    padding: 6px 5px !important; overflow-y: auto; font-size: 1rem; line-height: 1.5; background: #fff;
}
.st-key-composer_card textarea::placeholder {color: #777f90; opacity: 1;}
.st-key-composer_card div:has(> button[data-testid="stChatInputSubmitButton"]) {
    position: absolute; z-index: 3; inset: auto 14px 9px auto; width: 40px; height: 40px;
    border-radius: 50%;
}
.st-key-composer_card button[data-testid="stChatInputSubmitButton"] {
    width: 40px; min-height: 40px; padding: 0; border: 0; border-radius: 50%; background: var(--blue); color: #fff;
}
.st-key-composer_card button[data-testid="stChatInputSubmitButton"] > * {transform: rotate(-90deg);}
.st-key-composer_card button[data-testid="stChatInputSubmitButton"]:disabled {background: #a9b8ff;}
.st-key-composer_tools {
    display: flex; align-items: center; gap: 6px; min-height: 36px; flex-wrap: nowrap;
    width: 100%; max-width: 100%; min-width: 0;
    padding-right: 52px; overflow-x: auto; overflow-y: hidden;
    scrollbar-width: none; -ms-overflow-style: none;
}
.st-key-composer_tools::-webkit-scrollbar {display: none;}
.st-key-composer_tools > [data-testid="stElementContainer"],
.st-key-composer_tools > [data-testid="stLayoutWrapper"] {
    width: auto !important; flex: 0 0 auto !important;
}
.st-key-composer_tools [data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"] {width: auto;}
.st-key-composer_tools .stButton button,
.st-key-composer_tools button[kind="tertiary"] {
    min-height: 30px; height: 30px; padding: 0 11px; border: 1px solid #e5e7eb;
    border-radius: 999px; background: #f7f8fa; color: #4b5563; white-space: nowrap;
    font-size: .78rem; line-height: 1; justify-content: center;
}
.st-key-composer_tools button[kind="tertiary"] p {font-size: .78rem; color: inherit; white-space: nowrap;}
.st-key-composer_tools button[kind="tertiary"]:hover {
    background: #eef2fb; color: var(--blue); border-color: #d5dfff;
}
.st-key-composer_tools .st-key-quick_active button {background: #e5edff; color: var(--blue); border-color: #d5dfff;}
.st-key-composer_tools .st-key-quick_active button p {color: var(--blue); font-weight: 600;}
.demo-thinking {color: var(--muted); font-size: .78rem;}
.demo-composer-scene {
    display: inline-block; flex: 0 0 auto; color: #3254d3; border: 1px solid #d5dfff; border-radius: 999px;
    background: #f0f4ff; padding: 5px 10px; font-size: .78rem; white-space: nowrap;
}
.demo-composer-note {text-align: center; font-size: .71rem; color: var(--muted); margin-top: 3px;}
.stApp :is(button[kind="secondary"], [data-baseweb="select"] > div, .stTextArea [data-baseweb="textarea"]) {
    background: var(--card); border-color: var(--line); border-radius: 8px;
}
.stApp .st-key-demo_controls button[kind="secondary"] {
    min-height: 44px; border-radius: 999px; background: #fff; box-shadow: 0 1px 4px rgba(29, 41, 66, .08);
}
.st-key-demo_controls button[kind="tertiary"] {
    min-height: 38px; padding: 6px 9px; border: 0; border-radius: 10px;
    text-align: left; justify-content: flex-start;
}
.st-key-demo_controls button[kind="tertiary"]:hover {background: #edf0f6;}
.demo-history-head {
    display: flex; align-items: center; justify-content: space-between;
    margin: 8px 5px 1px; color: var(--muted); font-size: .76rem; font-weight: 650;
}
.demo-history-head span:last-child {font-weight: 500; font-variant-numeric: tabular-nums;}
.st-key-demo_history {
    display: flex; flex-direction: column; gap: 2px; min-height: 42px;
    max-height: calc(100dvh - 400px); overflow-y: auto; padding-right: 2px;
}
.st-key-demo_history button[kind="tertiary"] {min-height: 36px; padding: 7px 10px;}
.st-key-demo_history button[kind="tertiary"] p {
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
    font-size: .86rem; color: #3d4452;
}
.st-key-demo_history .st-key-history_active button {background: #e5edff;}
.st-key-demo_history .st-key-history_active button p {color: var(--blue); font-weight: 600;}
.stApp button[kind="secondary"]:hover {border-color: #93c5fd; color: var(--blue);}
.stApp :is(button, summary, [tabindex]):focus-visible {outline: 2px solid var(--blue); outline-offset: -2px;}
.st-key-demo_workspace [data-baseweb="tab-list"] {overflow-x: auto; overflow-y: hidden; gap: 0; white-space: nowrap;}
.st-key-demo_workspace button[data-baseweb="tab"] {flex: 0 0 auto; padding: 10px 16px; border-bottom: 2px solid transparent;}
.st-key-demo_workspace button[data-baseweb="tab"] p {color: var(--muted); font-size: .89rem;}
.st-key-demo_workspace button[data-baseweb="tab"][aria-selected="true"] {border-bottom-color: var(--blue);}
.st-key-demo_workspace button[data-baseweb="tab"][aria-selected="true"] p {color: var(--ink); font-weight: 700;}
.st-key-demo_workspace [data-baseweb="tab-highlight"] {display: none;}
.st-key-demo_workspace [data-baseweb="tab-border"] {background: var(--line);}
.st-key-demo_workspace [role="tabpanel"] {
    max-height: min(62dvh, 620px); min-width: 0;
    overflow: auto; padding-top: 12px; scrollbar-gutter: stable;
}
.demo-card, .demo-metric {
    background: var(--card); border: 1px solid var(--line); border-radius: 8px;
    box-shadow: var(--shadow); padding: 13px 16px; min-width: 0;
}
.demo-card :last-child {margin-bottom: 0;}
.demo-subtle {font-size: .79rem; line-height: 1.5; color: var(--muted) !important;}
.demo-pre, .demo-summary, .demo-parent {overflow-wrap: anywhere; white-space: pre-wrap;}
.demo-pre {background: #f3f4f6; border-radius: 8px; padding: 12px; overflow-x: auto; white-space: pre;}
.demo-summary {margin: 0; font-size: .85rem;}
.demo-parent {font-size: .85rem; margin: 8px 0 0;}
.demo-pill {
    display: inline-block; border-radius: 999px; padding: 2px 8px; font-size: 12px; line-height: 1.35;
    background: #f3f4f6; color: #4b5563; white-space: nowrap;
}
.demo-pill.hit {background: #dcfce7; color: #166534;}
.demo-pill.rule {background: #dbeafe; color: #1e40af;}
.demo-pill.vector {background: #e0e7ff; color: #3730a3;}
.demo-pill.classifier {background: #fef3c7; color: #92400e;}
.demo-pill.llm_fallback, .demo-pill.missing {background: #fee2e2; color: #991b1b;}
.demo-empty {background: #f3f4f6; color: #4b5563;}
.demo-empty p {margin: 4px 0 0;}
.demo-timeline, .demo-docs {display: grid; gap: 10px;}
.demo-timeline {position: relative; padding-left: 18px;}
.demo-timeline::before {content: ""; position: absolute; left: 5px; top: 15px; bottom: 17px; border-left: 2px solid var(--line);}
.demo-timeline details {position: relative;}
.demo-timeline details::before {
    content: ""; position: absolute; left: -18px; top: 16px; width: 10px; height: 10px;
    background: var(--blue); border: 2px solid #eff6ff; border-radius: 50%;
}
.demo-timeline summary {
    display: flex; align-items: center; gap: 8px; list-style: none; cursor: pointer; line-height: 1.3; flex-wrap: wrap;
}
.demo-timeline summary::-webkit-details-marker {display: none;}
.demo-timeline summary::before {content: "›"; font-size: 1.2rem; line-height: 1;}
.demo-timeline details[open] summary::before {content: "⌄";}
.demo-timeline .elapsed {margin-left: auto; color: var(--muted); white-space: nowrap; font-size: .8rem;}
.demo-trace-body {display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 10px;}
.demo-trace-body h3 {font-size: .83rem; margin: 0 0 4px;}
.demo-layer-grid {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px;}
.demo-layer-grid article {padding: 12px;}
.demo-layer-head {display: flex; align-items: center; flex-wrap: wrap; justify-content: space-between; gap: 6px;}
.demo-candidates {margin: 8px 0 0; padding: 0; list-style: none;}
.demo-candidates li + li {border-top: 1px solid var(--line); padding-top: 7px; margin-top: 7px;}
.demo-candidates .demo-subtle, .demo-layer-preview {margin: 3px 0 0;}
.demo-candidates code, .demo-route-result code {font-size: .8rem; overflow-wrap: anywhere;}
.demo-route-result dl {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 9px 0;}
.demo-route-result dt {font-size: .76rem; color: var(--muted);}
.demo-route-result dd {margin: 2px 0 0; font-size: .9rem; font-weight: 600;}
.demo-requirement-grid {display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 10px;}
.demo-slots {display: flex; flex-wrap: wrap; gap: 7px; margin-top: 8px;}
.demo-docs article :is(h3, p) {margin: 0 0 6px;}
.demo-docs details {margin-top: 6px;}
.demo-docs mark {background: #fef3c7; color: #713f12; padding-inline: 1px; border-radius: 2px;}
.demo-table-wrap {overflow: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--card);}
.demo-table-wrap.board-table, .demo-diagram {max-height: 406px;}
.demo-table {border-collapse: collapse; width: 100%; font-size: .83rem;}
.demo-table th, .demo-table td {
    padding: 8px 10px; height: 40px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: middle;
}
.demo-table th {position: sticky; top: 0; z-index: 1; background: #f3f4f6; white-space: nowrap;}
.demo-table tbody tr:nth-child(even) {background: #fafafa;}
.demo-table tbody tr:last-child td {border-bottom: 0;}
.demo-table td {white-space: pre-line; overflow-wrap: anywhere;}
.demo-table td.number {white-space: nowrap; font-variant-numeric: tabular-nums;}
.board-table th {background: var(--ink); color: #fff;}
.board-table :is(th, td) {padding-inline: 7px;}
.board-table td:is(:nth-child(1), :nth-child(6)) {white-space: nowrap;}
.board-table td:nth-child(7) {min-width: 106px;}
.architecture-table td:nth-child(2) {color: var(--blue);}
.demo-diagram {background: #fff; border: 1px solid var(--line); border-radius: 8px; overflow: auto; padding: 8px;}
.demo-diagram svg {display: block; width: 100%; height: auto; margin-inline: auto;}
.demo-metric-row {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px;}
.demo-metric strong {display: block; font-variant-numeric: tabular-nums; font-size: 1.18rem; margin-top: 2px;}
.demo-metric.total {border-color: #bfdbfe;}
.demo-metric.total strong {font-size: 1.5rem; color: var(--blue);}
@media (max-width: 1023px) {
    [data-testid="stMainBlockContainer"] {padding: 70px 16px 196px;}
    .st-key-demo_header, .st-key-demo_composer {left: 0; width: 100%;}
    .st-key-demo_controls {
        position: static; width: 100%; margin-bottom: 19px; border: 1px solid var(--line); border-radius: 12px; padding: 12px;
    }
    .st-key-demo_history {max-height: none;}
    .demo-brand {margin-bottom: 2px; font-size: 1.12rem;}
    .demo-welcome {margin-top: 1.4rem;}
    .st-key-demo_composer {padding-inline: 14px;}
    .st-key-composer_card div:has(> button[data-testid="stChatInputSubmitButton"]) {
        box-shadow: 0 0 0 5px #fff;
    }
    .st-key-demo_workspace [role="tabpanel"] {max-height: 70dvh;}
    .demo-layer-grid {grid-template-columns: repeat(2, minmax(0, 1fr));}
    .st-key-quote_layout [data-testid="stHorizontalBlock"] {flex-wrap: wrap;}
    .st-key-quote_layout [data-testid="stColumn"] {flex: 0 0 100%; min-width: 0;}
}
@media (max-width: 580px) {
    .demo-trace-body, .demo-requirement-grid {grid-template-columns: 1fr;}
    .demo-turn-user p {max-width: 91%;}
    .demo-metric {padding: 9px 7px;}
    .demo-metric strong, .demo-metric.total strong {font-size: .97rem;}
    .st-key-demo_workspace button[data-baseweb="tab"] {padding: 9px 12px;}
}
</style>
"""

_BANNER = """
<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<style>
    * {box-sizing: border-box;}
    html, body {margin: 0; width: 100%; height: 60px; overflow: hidden;}
    .banner {
        display: flex; align-items: center; justify-content: space-between; gap: 16px; height: 60px;
        padding: 0 27px; background: #fff; color: #181c26;
        font: 14px/1.35 -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
    }
    .label {font-weight: 600;}
    .meta {display: flex; align-items: center; gap: 12px; white-space: nowrap; color: #666e7e; font-size: 12px;}
    .scene {color: #3457d5; background: #eef3ff; border-radius: 999px; padding: 4px 9px;}
    time {min-width: 8ch; font-variant-numeric: tabular-nums;}
    @media (max-width: 720px) {
        .banner {padding-inline: 14px; gap: 8px; font-size: 13px;}
        .meta {gap: 7px;}
    }
    @media (max-width: 440px) {
        .meta {font-size: 11px;}
        .label {font-size: 12px;}
    }
</style>
<header class="banner">
    <div class="label">全屋定制 AI 中台</div>
    <div class="meta"><span class="scene">__TITLE__</span><time id="clock" aria-label="当前时间"></time></div>
</header>
<script>
    const time = document.getElementById("clock");
    const display = new Intl.DateTimeFormat("zh-CN", {
        hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
    });
    function updateClock() {
        const now = new Date();
        time.dateTime = now.toISOString();
        time.textContent = display.format(now);
    }
    updateClock();
    setInterval(updateClock, 1000);
</script>
</html>
"""

_INTENT_LABELS = {
    "design_consult": "设计咨询", "material_qa": "材料问答", "cutlist_request": "拆单",
    "quote_request": "报价", "clarify": "澄清",
}

_LAYER_LABELS = {
    "rule": "规则",
    "vector": "向量",
    "classifier": "分类",
    "llm_fallback": "兜底",
}

_NODE_LABELS = {
    "route_node": "意图路由",
    "requirement_node": "需求解析",
    "rag_node": "知识检索",
    "design_node": "设计方案",
    "qa_node": "知识问答",
    "cutlist_node": "拆单排版",
    "bom_quote_node": "BOM 与报价",
    "clarify_node": "需求澄清",
    "final": "结果汇总",
}


class ConversationRecord(TypedDict):
    id: str
    session_id: str
    title: str
    turns: list[ConversationTurn]
    result: GraphState | None
    scene_id: str


def new_conversation_record() -> ConversationRecord:
    return {
        "id": uuid4().hex,
        "session_id": uuid4().hex,
        "title": "新对话",
        "turns": [],
        "result": None,
        "scene_id": "",
    }


def active_conversation() -> ConversationRecord:
    conversations: list[ConversationRecord] = st.session_state["conversations"]
    active_id = st.session_state["active_conversation_id"]
    for record in conversations:
        if record["id"] == active_id:
            return record
    record = conversations[0]
    st.session_state["active_conversation_id"] = record["id"]
    return record


def conversation_title(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= 18 else f"{text[:18]}…"


def promote_conversation(record: ConversationRecord) -> None:
    conversations: list[ConversationRecord] = st.session_state["conversations"]
    if conversations[0] is record:
        return
    conversations.remove(record)
    conversations.insert(0, record)


def start_conversation() -> None:
    conversations: list[ConversationRecord] = st.session_state["conversations"]
    record = next((item for item in conversations if not item["turns"]), None)
    if record is None:
        record = new_conversation_record()
        conversations.insert(0, record)
    else:
        promote_conversation(record)
    st.session_state["active_conversation_id"] = record["id"]
    st.session_state.pop("draft_prompt", None)
    st.session_state["query_text"] = ""


def switch_conversation(conversation_id: str) -> None:
    if conversation_id == st.session_state.get("active_conversation_id"):
        return
    st.session_state["active_conversation_id"] = conversation_id
    st.session_state.pop("draft_prompt", None)
    st.session_state["query_text"] = ""
    st.session_state["scroll_to_latest"] = True


def select_quick_question(prompt: str, scene_id: str) -> None:
    active_conversation()["scene_id"] = scene_id
    st.session_state["query_text"] = prompt
    st.session_state["draft_prompt"] = prompt


def render_placeholder(hint: str) -> None:
    st.html(
        '<aside class="demo-card demo-empty"><strong>该模块数据待接入 · 当前为占位</strong>'
        f'<p class="demo-subtle">{escape(hint)}</p></aside>'
    )


def render_trace(state: GraphState) -> None:
    trace = state.get("trace", [])
    if not trace:
        render_placeholder("生成后可查看节点顺序和耗时。")
        return
    st.markdown(" → ".join(_NODE_LABELS.get(item.node, item.node) for item in trace))
    st.caption(f"{_LAYER_LABELS[trace[0].route_layer]}命中 · {len(trace)} 个节点 · "
               f"节点累计 {sum(item.latency_ms for item in trace):.1f} ms")
    cards = []
    for item in trace:
        label = _NODE_LABELS.get(item.node, item.node)
        opened = " open" if item.node in {"route_node", "clarify_node"} else ""
        cards.append(
            f'<details class="demo-card"{opened}><summary><strong>{escape(label)}</strong>'
            f'<code>{escape(item.node)}</code>'
            f'<span class="demo-pill {item.route_layer}">{item.route_layer}</span>'
            f'<span class="elapsed" title="{item.latency_ms} ms">{item.latency_ms:.1f} ms</span></summary>'
            '<div class="demo-trace-body">'
            f'<section><h3>输入摘要</h3><pre class="demo-summary">{escape(item.input_summary)}</pre></section>'
            f'<section><h3>输出摘要</h3><pre class="demo-summary">{escape(item.output_summary)}</pre></section>'
            '</div></details>'
        )
    st.html('<div class="demo-timeline">' + "".join(cards) + '</div>')


def render_route(state: GraphState) -> None:
    route = state.get("route")
    if route is None:
        render_placeholder("生成后可比较四层的候选与置信度。")
        return
    layers = route_diagnostics(state.get("user_input", ""), route)
    candidates_by_layer = dict(layers)
    reason = route.reason if isinstance(route, ExplainedRoute) else candidates_by_layer[route.route_layer][0].reason
    cards = []
    passed_selected = False
    for layer, candidates in layers:
        selected = layer == route.route_layer
        badge = '<span class="demo-pill hit">命中</span>' if selected else '<span class="demo-pill">未命中</span>'
        preview = '<p class="demo-subtle demo-layer-preview">候选预览</p>' if passed_selected else ""
        candidate_rows = "".join(
            f'<li><strong>{_INTENT_LABELS[candidate.intent]}</strong> · {candidate.score:.1%}'
            f'<br><code>{candidate.intent}</code><p class="demo-subtle">{escape(candidate.reason)}</p></li>'
            for candidate in candidates
        ) or '<li class="demo-subtle">未发现规则关键词。</li>'
        cards.append(
            f'<article class="demo-card"><div class="demo-layer-head"><h3>{_LAYER_LABELS[layer]}</h3>{badge}</div>'
            f'{preview}<ul class="demo-candidates">{candidate_rows}</ul></article>'
        )
        passed_selected = passed_selected or selected
    st.html('<div class="demo-layer-grid">' + "".join(cards) + '</div>')
    st.html(
        '<section class="demo-card demo-route-result"><h3>最终 RouteResult</h3><dl>'
        f'<div><dt>intent</dt><dd>{_INTENT_LABELS[route.intent]}<br><code>{route.intent}</code></dd></div>'
        f'<div><dt>confidence</dt><dd title="{route.confidence}">{route.confidence:.1%}</dd></div>'
        f'<div><dt>route_layer</dt><dd>{_LAYER_LABELS[route.route_layer]} · <code>{route.route_layer}</code></dd></div>'
        f'</dl><p>{escape(reason)}</p></section>'
    )
    st.caption(f"分发阈值 {CONFIDENCE_THRESHOLD:.1%}。命中层之后展示候选预览。")


def render_requirement(state: GraphState) -> None:
    requirement = state.get("requirement")
    if requirement is None:
        render_placeholder("设计、拆单或报价分支会生成需求卡片。")
        return
    fields = escape(json.dumps(requirement.model_dump(mode="json"), ensure_ascii=False, indent=2))
    missing = "".join(
        f'<span class="demo-pill missing" title="{escape(slot_label(slot))}">{escape(slot)}</span>'
        for slot in requirement.missing_slots
    ) or '<span class="demo-subtle">无</span>'
    st.html(
        '<div class="demo-requirement-grid">'
        f'<section class="demo-card"><h3>结构化需求</h3><pre class="demo-pre" tabindex="0">{fields}</pre></section>'
        f'<section class="demo-card"><h3>missing_slots</h3><div class="demo-slots">{missing}</div></section></div>'
    )
    design = state.get("design_spec")
    if design:
        reasons = re.split(r"(?<=[。！？])\s*", design.strip())
        reasons = [reason for reason in reasons if reason]
        rows = "".join(f"<li>{escape(reason)}</li>" for reason in (*reasons[:2], " ".join(reasons[2:])) if reason)
        st.html(f'<section class="demo-card"><h3>推荐理由</h3><ol>{rows}</ol></section>')
    else:
        render_placeholder("推荐理由由设计分支生成。")


def highlight_terms(text: str, terms: tuple[str, ...]) -> str:
    if not terms:
        return escape(text)
    pattern = "|".join(map(re.escape, terms))
    parts = re.split(f"({pattern})", text, flags=re.IGNORECASE)
    return "".join(f"<mark>{escape(part)}</mark>" if index % 2 else escape(part)
                   for index, part in enumerate(parts))


def render_knowledge(state: GraphState) -> None:
    docs = state.get("retrieved_docs", [])
    knowledge = state.get("knowledge")
    if knowledge and knowledge.topic:
        mode = "复用上一轮引用" if knowledge.reuse_evidence else "本轮知识检索"
        st.caption(f"{mode} · {knowledge.topic} · {knowledge.query}")
    if not docs:
        render_placeholder("材料问答和设计分支会在此展示命中的文档。")
    else:
        query = knowledge.query if knowledge else state.get("user_input", "")
        terms = tuple(sorted({term for term in tokenize(query) if len(term) > 1},
                             key=lambda term: (-len(term), term)))
        cards = []
        for doc in docs:
            title = escape(doc.title)
            cards.append(
                f'<article class="demo-card"><h3>{title}</h3>'
                f'<p class="demo-subtle">引用【{escape(doc.doc_id)} · {title}】 · 关键词覆盖率 {doc.keyword_coverage:.1%}</p>'
                f'<p>{highlight_terms(doc.matching_paragraph, terms)}</p>'
                f'<details><summary>所属父块 · {title}</summary>'
                f'<div class="demo-parent">{escape(doc.parent_text)}</div></details></article>'
            )
        st.html('<div class="demo-docs">' + "".join(cards) + '</div>')
    render_tool_trace(tool_events(docs))


def render_tool_trace(events: list[ToolEvent]) -> None:
    if events:
        with st.expander(f"工具调用 trace · {len(events)} 条"):
            st.code("\n".join(json.dumps(event, ensure_ascii=False) for event in events), language="json")


def render_table(headers: tuple[str, ...], rows: Iterable[Iterable[object]], label: str,
                 variant: str = "") -> None:
    def cell(value: object) -> str:
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            return f'<td class="number" title="{escape(str(value))}">{value:,.1f}</td>'
        if isinstance(value, list):
            value = "、".join(map(str, value))
        return f"<td>{escape(str(value))}</td>"

    head = "".join(f'<th scope="col">{escape(header)}</th>' for header in headers)
    body = "".join("<tr>" + "".join(cell(value) for value in row) + "</tr>" for row in rows)
    st.html(
        f'<div class="demo-table-wrap {escape(variant)}" tabindex="0" aria-label="{escape(label)}">'
        f'<table class="demo-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    )


def render_metrics(values: tuple[tuple[str, str, str], ...], emphasize_total: bool = False) -> None:
    cards = []
    for label, display, raw in values:
        variant = " total" if emphasize_total and label == "含税合计" else ""
        cards.append(
            f'<div class="demo-metric{variant}"><span class="demo-subtle">{escape(label)}</span>'
            f'<strong title="{escape(raw)}">{escape(display)}</strong></div>'
        )
    st.html('<div class="demo-metric-row">' + "".join(cards) + '</div>')


def render_bom(items: list[BOMItem]) -> None:
    render_table(
        ("品类", "名称", "规格", "数量", "单位", "单价（元）", "金额（元）", "门店 ID"),
        ((item.category, item.name, item.spec, item.qty, item.unit, item.unit_price, item.total_price,
          getattr(item, "store_id", DEFAULT_STORE_ID)) for item in items),
        "物料与报价明细",
    )


def render_quote(state: GraphState) -> None:
    cutlist = state.get("cutlist")
    if cutlist is None:
        render_placeholder("拆单和报价分支会在此展示板件与排版。")
        return
    with st.container(key="quote_layout"):
        parts, diagram = st.columns((1.4, 1), gap="small")
        with parts:
            st.subheader("板件表")
            render_table(
                ("名称", "宽（mm）", "高（mm）", "厚（mm）", "封边", "纹理", "材料"),
                ((panel.name, panel.width_mm, panel.height_mm, panel.thickness_mm, panel.edge_banding,
                  panel.grain_direction, panel.material) for panel in cutlist.panels),
                "板件尺寸与用料", "board-table",
            )
        with diagram:
            st.subheader("标准板排版")
            st.markdown(f'<div class="demo-diagram" tabindex="0" aria-label="标准板排版图">{cutlist.svg}</div>',
                        unsafe_allow_html=True)
            st.caption("2440 × 1220 mm · 锯缝 4 mm · 可悬停查看板件尺寸")
    render_metrics((
        ("标准板数量", f"{cutlist.board_count:.1f} 张", f"{cutlist.board_count} 张"),
        ("利用率", f"{cutlist.utilization:.1f}%", f"{cutlist.utilization}%"),
        ("板件数", f"{len(cutlist.panels):.1f} 件", f"{len(cutlist.panels)} 件"),
    ))
    bom = state.get("bom", [])
    quote = state.get("quote")
    events = tool_events(cutlist, bom, quote)
    if not bom or quote is None:
        render_placeholder("报价分支会生成 BOM 和报价汇总。")
        render_tool_trace(events)
        return

    st.subheader("原始 BOM")
    render_bom(bom)
    st.subheader("报价汇总")
    default_mode = normalize_quote_mode(quote.quote_mode)
    default_store = getattr(quote, "store_id", DEFAULT_STORE_ID)
    modes = tuple(QUOTE_MODE_LABELS)
    stores = tuple(STORE_LABELS)
    mode_col, store_col = st.columns(2)
    mode = mode_col.radio("报价口径", modes, index=modes.index(default_mode), format_func=QUOTE_MODE_LABELS.__getitem__,
                          horizontal=True, key=f"quote_mode_{default_mode}")
    store_id = store_col.selectbox("报价门店", stores, index=stores.index(default_store),
                                    format_func=STORE_LABELS.__getitem__, key="quote_store_id")
    if (mode, store_id) != (default_mode, default_store):
        try:
            quote = quote_for_store(bom, mode, store_id, state.get("session_id", ""), trace=events)
        except DemoError as error:
            st.error(str(error))
            render_tool_trace(events)
            return
        st.caption("当前金额按所选口径和门店重算，对话中保留生成时的报价。")
    render_bom(quote.items)
    render_metrics((
        ("税前小计", f"¥{quote.subtotal:,.1f}", f"¥{quote.subtotal:,.2f}"),
        ("税额", f"¥{quote.tax:,.1f}", f"¥{quote.tax:,.2f}"),
        ("含税合计", f"¥{quote.total:,.1f}", f"¥{quote.total:,.2f}"),
    ), emphasize_total=True)
    render_tool_trace(events)


def render_architecture() -> None:
    render_table(
        ("当前 mock", "生产替换"),
        ((f"{capability}\n{mock}", replacement) for capability, mock, replacement in ARCHITECTURE_ROWS),
        "架构能力映射", "architecture-table",
    )
    with st.expander("其他"):
        st.caption(f"编排后端 · {GRAPH_BACKEND}")


def render_user_message(question: str, latest: bool) -> None:
    if question:
        marker = " demo-latest-turn" if latest else ""
        st.html(f'<div class="demo-turn-user{marker}"><p>{escape(question)}</p></div>')


def render_assistant_header(direct: bool) -> None:
    st.html(
        '<div class="demo-assistant"><span class="demo-brand-mark" aria-hidden="true">AI</span>'
        f'<strong>{"DeepSeek" if direct else "全屋定制 AI"}</strong></div>'
    )


def render_conversation(history: list[ConversationTurn], pending: bool = False) -> None:
    scroll = st.session_state.pop("scroll_to_latest", False)
    if not history and not pending:
        st.html(
            '<section class="demo-welcome"><span class="demo-brand-mark" aria-hidden="true">AI</span>'
            '<h1>今天想定制什么？</h1><p>问问柜体适合什么板材，或输入尺寸、风格和预算。</p></section>'
        )
        return
    for index, turn in enumerate(history):
        latest = not pending and index == len(history) - 1
        direct = getattr(turn, "mode", "system") == "deepseek"
        render_user_message(turn.question, latest)
        with st.container(key="demo_answer" if latest else f"demo_answer_{index}"):
            render_assistant_header(direct)
            if turn.answer:
                st.markdown(turn.answer if direct else f"**[模拟 SSE]**\n\n{turn.answer}")
            if turn.answer_note and direct:
                st.error(turn.answer_note)
    if scroll:
        component_html(
            '<script>requestAnimationFrame(() => parent.document.querySelector(".demo-latest-turn")'
            '?.scrollIntoView({block:"start"}))</script>',
            height=0, tab_index=-1,
        )


def render_pending_turn(query: UserQuery, history: list[ConversationTurn], direct: bool,
                        scene_id: str) -> tuple[ConversationTurn, GraphState | None]:
    render_user_message(query.text, latest=True)
    with st.container(key="demo_answer"):
        render_assistant_header(direct)
        output = st.empty()
        output.html('<span class="demo-thinking" role="status">正在思考…</span>')
        component_html(
            '<script>requestAnimationFrame(() => parent.document.querySelector(".demo-latest-turn")'
            '?.scrollIntoView({block:"start"}))</script>',
            height=0, tab_index=-1,
        )
        if not direct:
            state = run_graph(make_state(query, scene_id, history))
            turn = conversation_turn(state)
            with output.container():
                st.write_stream(stream_answer(turn.answer))
            return turn, state

        chunks = []
        last_paint = 0.0

        def paint_chunk(chunk: str) -> None:
            nonlocal last_paint
            chunks.append(chunk)
            now = monotonic()
            if now - last_paint >= 0.05 and (text := "".join(chunks).strip()):
                output.markdown(text)
                last_paint = now

        turn = run_deepseek_turn(query, history, on_chunk=paint_chunk)
        if turn.answer:
            output.markdown(turn.answer)
        else:
            output.empty()
        if turn.answer_note:
            st.error(turn.answer_note)
        return turn, None


def main() -> None:
    st.set_page_config(page_title="全屋定制 AI 中台 · 面试演示 Demo", page_icon="🏡", layout="wide")
    st.html(_CSS)
    if "conversations" not in st.session_state:
        first = new_conversation_record()
        st.session_state["conversations"] = [first]
        st.session_state["active_conversation_id"] = first["id"]
    elif not st.session_state.get("active_conversation_id"):
        st.session_state["active_conversation_id"] = st.session_state["conversations"][0]["id"]
    active = active_conversation()
    history: list[ConversationTurn] = active["turns"]
    conversations: list[ConversationRecord] = st.session_state["conversations"]

    key_ready = bool(load_api_key())
    with st.container(key="demo_controls"):
        st.html('<div class="demo-brand"><span class="demo-brand-mark" aria-hidden="true">AI</span>全屋定制 AI</div>')
        st.button("＋ 开启新对话", key="new_conversation", on_click=start_conversation, width="stretch")
        deepseek_enabled = st.toggle(
            "DeepSeek 直接回答", key="enable_deepseek", value=key_ready,
            help="打开时由 DeepSeek 直接对话。关闭时使用本地知识、拆单和报价流程。",
        )
        if not key_ready:
            st.caption("配置 DeepSeek 密钥后即可启用。")
        st.html(f'<div class="demo-history-head"><span>历史会话</span><span>{len(conversations)}</span></div>')
        with st.container(key="demo_history"):
            for record in conversations:
                active_item = record["id"] == st.session_state["active_conversation_id"]
                key = "history_active" if active_item else f"history_{record['id']}"
                with st.container(key=key):
                    st.button(
                        record["title"], key=f"open_{record['id']}", on_click=switch_conversation,
                        args=(record["id"],), type="tertiary", width="stretch",
                    )
        st.html(
            '<div class="controls-footer"><span>5 个快捷问题 · 本地检索与报价</span>'
            '<span>面试演示 Demo · 数据为内置 mock · 架构可替换为生产组件</span></div>'
        )

    with st.container(key="demo_header"):
        component_html(_BANNER.replace("__TITLE__", escape(active["title"])), height=60, tab_index=-1)
    with st.container(key="demo_composer"):
        with st.container(key="composer_card"):
            pending = st.chat_input("描述你的定制需求，例如 3 米主卧衣柜，现代简约，预算 8000-12000", key="query_text")
            current_input = st.session_state.get("draft_prompt", "")
            chip = "DeepSeek · 直接回答" if deepseek_enabled else "本地流程 · 知识 / 拆单 / 报价"
            with st.container(key="composer_tools", horizontal=True, vertical_alignment="center", gap="small"):
                st.html(f'<span class="demo-composer-scene">{chip}</span>')
                for index, (label, prompt, scene_id) in enumerate(QUICK_QUESTIONS):
                    key = "quick_active" if current_input == prompt else f"quick_item_{index}"
                    with st.container(key=key):
                        st.button(label, key=f"quick_{index}", on_click=select_quick_question,
                                  args=(prompt, scene_id), type="tertiary")
        note = "当前消息发给 DeepSeek" if deepseek_enabled else "内置 mock 数据，仅供演示"
        st.html(f'<div class="demo-composer-note">{note}</div>')

    with st.container(key="demo_workspace"):
        question = pending.strip() if isinstance(pending, str) else ""
        render_conversation(history, pending=bool(question))
        if question:
            st.session_state.pop("draft_prompt", None)
            query = UserQuery(session_id=active["session_id"], text=question)
            turn, answer_state = render_pending_turn(query, history, deepseek_enabled, active["scene_id"])
            active["turns"] = [*history, turn]
            if not history:
                active["title"] = conversation_title(question)
            if answer_state is not None:
                active["result"] = answer_state
            promote_conversation(active)
            st.session_state["scroll_to_latest"] = True
            st.rerun()
        if deepseek_enabled:
            return
        state: GraphState = active["result"] or {}
        with st.expander("演示详情" if state else "查看演示详情", expanded=bool(state)):
            trace, route, requirement, knowledge, quote, architecture = st.tabs(
                ("编排追踪", "意图路由", "需求卡片", "知识检索", "拆单与报价", "架构说明"),
                default="编排追踪",
            )
            with trace:
                render_trace(state)
            with route:
                render_route(state)
            with requirement:
                render_requirement(state)
            with knowledge:
                render_knowledge(state)
            with quote:
                render_quote(state)
            with architecture:
                render_architecture()


if __name__ == "__main__":
    if get_script_run_ctx(suppress_warning=True) is None:
        from streamlit.web.cli import main as streamlit_cli

        streamlit_cli.main(args=[
            "run", str(Path(__file__).resolve()),
            "--server.address=127.0.0.1", "--browser.gatherUsageStats=false",
        ], prog_name="streamlit")
    else:
        main()
