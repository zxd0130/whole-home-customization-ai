import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import cast

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from core.models import DemoError, RetrievedDoc, SpaceRequirement, TraceItem
from core.router import ExplainedRoute
from core.state import ConversationTurn, GraphState, KnowledgeContext
from core.tools.tool_calc_quote import StoreQuoteResult
from core.tools.tool_generate_bom import BOMItem
from core.tools.trace import ToolEvent, TracedCutList, TracedList, tool_events


class SavedSystemResult(BaseModel):
    user_input: str = ""
    session_id: str = ""
    scenario_id: str = ""
    route: ExplainedRoute | None = None
    requirement: SpaceRequirement | None = None
    retrieved_docs: list[RetrievedDoc] = Field(default_factory=list)
    knowledge: KnowledgeContext | None = None
    design_spec: str = ""
    cutlist: TracedCutList | None = None
    bom: list[BOMItem] = Field(default_factory=list)
    quote: StoreQuoteResult | None = None
    trace: list[TraceItem] = Field(default_factory=list)
    final_answer: str = ""
    retrieval_event: ToolEvent | None = None
    bom_event: ToolEvent | None = None

    @classmethod
    def capture(cls, state: GraphState) -> "SavedSystemResult":
        return cls.model_validate({
            **state,
            "retrieval_event": next(iter(tool_events(state.get("retrieved_docs"))), None),
            "bom_event": next(iter(tool_events(state.get("bom"))), None),
        })

    def restore(self) -> GraphState:
        result = cast(GraphState, {name: getattr(self, name) for name in type(self).model_fields
                                  if name not in {"retrieval_event", "bom_event"}})
        if self.retrieval_event:
            result["retrieved_docs"] = TracedList(self.retrieved_docs, self.retrieval_event)
        if self.bom_event:
            result["bom"] = TracedList(self.bom, self.bom_event)
        return result


class SavedConversation(BaseModel):
    session_id: str
    scenario_id: str = ""
    turns: list[ConversationTurn] = Field(min_length=1)
    system_result: SavedSystemResult | None = None

    @property
    def title(self) -> str:
        first = " ".join(self.turns[0].question.split())
        return (first if len(first) <= 28 else f"{first[:28]}…") or "未命名会话"


_history_adapter = TypeAdapter(list[SavedConversation])
_history_lock = Lock()


def _history_path() -> Path:
    configured = os.environ.get("WHOLE_HOME_HISTORY_FILE")
    if configured:
        return Path(configured)
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "WholeHomeDemo" / "history.json"


def read_history() -> list[SavedConversation]:
    try:
        return _history_adapter.validate_json(_history_path().read_bytes())
    except FileNotFoundError:
        return []
    except (OSError, ValidationError) as error:
        raise DemoError("无法读取本机会话历史。") from error


def write_conversation(chat: SavedConversation) -> list[SavedConversation]:
    path = _history_path()
    try:
        with _history_lock:
            chats = [chat, *(record for record in read_history() if record.session_id != chat.session_id)]
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                pending = Path(temp.name)
                temp.write(_history_adapter.dump_json(chats))
            try:
                pending.replace(path)
            finally:
                pending.unlink(missing_ok=True)
    except OSError as error:
        raise DemoError("无法将会话写入本机，会话仍保留在当前页面。") from error
    return chats
