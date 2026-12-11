from collections.abc import Iterable
from typing import TypeVar

from pydantic import Field

from core.models import CutListResult

ToolEvent = dict[str, str | int]
Item = TypeVar("Item")


class TracedList(list[Item]):
    def __init__(self, items: Iterable[Item], event: ToolEvent) -> None:
        super().__init__(items)
        self.tool_trace = [event]


class TracedCutList(CutListResult):
    tool_trace: list[ToolEvent] = Field(default_factory=list)


def tool_events(*results: object) -> list[ToolEvent]:
    """Collect tool lines in call order without inserting extra graph nodes."""
    return [event for result in results for event in getattr(result, "tool_trace", ())]
