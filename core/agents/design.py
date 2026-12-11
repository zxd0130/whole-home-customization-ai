from core.mock_data import SPACE_LAYOUTS, STYLE_PALETTES
from core.models import SpaceRequirement
from core.state import GraphState


def build_design(requirement: SpaceRequirement) -> str:
    style = requirement.style or "待确认风格"
    palette = STYLE_PALETTES.get(style, "先按暖白柜门和低饱和木色柜体比较现场色板")
    layout = SPACE_LAYOUTS.get(requirement.space_type or "", "先确定主要收纳物，再安排使用频率较高的区域。")
    needs = f"指定需求为{'、'.join(requirement.needs)}。" if requirement.needs else ""
    budget = ""
    if requirement.budget_min is not None and requirement.budget_max is not None:
        budget = f" 按 ¥{requirement.budget_min:,}–{requirement.budget_max:,} 的预算比较配置。"
    return f"{style}建议采用{palette}。{layout}{needs}{budget}"


def design_node(state: GraphState) -> GraphState:
    requirement = state.get("requirement")
    return {"design_spec": build_design(requirement)} if requirement else {}
