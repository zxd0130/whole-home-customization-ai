import re
from decimal import Decimal

from core.mock_data import NEED_TERMS, SPACE_ALIASES, STYLE_TERMS
from core.models import SpaceRequirement
from core.state import GraphState

_LENGTH = r"(\d+(?:\.\d+)?)\s*(毫米|厘米|米|mm|cm|m(?!m))?"
_DIMENSIONS = re.compile(rf"{_LENGTH}\s*[×xX*]\s*{_LENGTH}\s*[×xX*]\s*{_LENGTH}", re.I)
_AMOUNT = r"(\d+(?:\.\d+)?)\s*(万|千|[wWkK])?"
_BUDGET = re.compile(rf"(?:预算|预算约)\s*[：:约￥¥ ]*{_AMOUNT}(?:\s*[-–—~～到至]\s*[￥¥ ]*{_AMOUNT})?")
_LENGTH_UNITS = {"毫米": 1, "mm": 1, "厘米": 10, "cm": 10, "米": 1000, "m": 1000}
_BUDGET_UNITS = {"万": 10000, "w": 10000, "千": 1000, "k": 1000}
_NUMERALS = dict(zip("零一二三四五六七八九", range(10)))
_NUMERALS.update({"两": 2, "十": 10})
_SLOT_NAMES = {
    "space_type": "柜体类型",
    "width_mm": "宽度",
    "height_mm": "高度",
    "depth_mm": "深度",
    "style": "风格",
    "budget_min": "预算",
}
_CABINET_SLOTS = ("space_type", "width_mm", "height_mm", "depth_mm")


def slot_label(slot: str) -> str:
    return _SLOT_NAMES[slot]


def missing_cabinet_slots(requirement: SpaceRequirement) -> list[str]:
    return [slot for slot in _CABINET_SLOTS if getattr(requirement, slot) is None]


def _millimetres(number: str, unit: str | None) -> int | None:
    length = round(Decimal(number) * _LENGTH_UNITS.get((unit or "").lower(), 1))
    return length if length > 0 else None


def _amount(number: str, unit: str | None) -> int:
    return round(Decimal(number) * _BUDGET_UNITS.get((unit or "").lower(), 1))


def _count(value: str) -> int:
    if value.isdecimal():
        return int(value)
    if len(value) == 1:
        return _NUMERALS[value]
    tens, _, ones = value.partition("十")
    return _NUMERALS.get(tens, 1) * 10 + _NUMERALS.get(ones, 0)


def _explicit_count(text: str, label: str, classifier: str) -> int | None:
    if re.search(rf"(?:不要|没有|无){label}", text):
        return 0
    numeral = r"(\d+|[一二三四五六七八九]十[一二三四五六七八九]?|十[一二三四五六七八九]?|[零一二两三四五六七八九])"
    match = re.search(rf"{numeral}\s*(?:{classifier})?\s*{label}", text)
    if match is None:
        match = re.search(rf"{label}(?:数量)?\s*[:：]\s*{numeral}", text)
    return _count(match[1]) if match else None


def parse_requirement(text: str, defaults: SpaceRequirement | None = None) -> SpaceRequirement:
    space_type = next((space for space, aliases in SPACE_ALIASES.items()
                       if any(alias in text for alias in aliases)), None)
    if defaults and space_type and defaults.space_type != space_type:
        defaults = None
    values = defaults.model_dump(exclude={"missing_slots"}) if defaults else {}
    if space_type:
        values["space_type"] = space_type

    dimensions = _DIMENSIONS.search(text)
    if dimensions:
        for index, slot in enumerate(_CABINET_SLOTS[1:]):
            number, unit = dimensions.groups()[index * 2:index * 2 + 2]
            values[slot] = _millimetres(number, unit or dimensions[6])
    for slot, label in zip(_CABINET_SLOTS[1:], ("宽", "高", "深")):
        match = re.search(rf"{label}(?:度)?\s*[:：为]?\s*{_LENGTH}", text, re.I)
        if match:
            values[slot] = _millimetres(match[1], match[2])
    if dimensions is None:
        shorthand = re.search(r"(\d+(?:\.\d+)?)\s*(米|m|厘米|cm|毫米|mm)\s*(?:的)?\s*(?:主卧)?(?:衣柜|橱柜|地柜|电视柜)", text, re.I)
        if shorthand and not re.search(r"宽(?:度)?\s*[:：为]?\s*\d", text):
            values["width_mm"] = _millimetres(shorthand[1], shorthand[2])

    for slot, label, classifier in (("doors", "门(?:板)?", "扇|块|个"), ("drawers", "抽屉", "个|组|只")):
        count = _explicit_count(text, label, classifier)
        if count is not None:
            values[slot] = count
    style = next((style for style in STYLE_TERMS if style in text), None)
    if style:
        values["style"] = style
    budget = _BUDGET.search(text)
    if budget:
        low, low_unit, high, high_unit = budget.groups()
        first = _amount(low, low_unit or high_unit)
        last = _amount(high, high_unit or low_unit) if high is not None else first
        values["budget_min"], values["budget_max"] = sorted((first, last))
    values["needs"] = list(dict.fromkeys([*values.get("needs", []), *(term for term in NEED_TERMS if term in text)]))

    requirement = SpaceRequirement(**values)
    return requirement.model_copy(update={"missing_slots": [
        slot for slot in _SLOT_NAMES if getattr(requirement, slot) is None
    ]})


def requirement_node(state: GraphState) -> GraphState:
    return {"requirement": parse_requirement(state.get("user_input", ""), state.get("requirement"))}
