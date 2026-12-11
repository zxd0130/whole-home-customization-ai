from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from html import escape

from core.mock_data import PRICE_TABLE

from core.models import DemoError, GrainDirection, PanelPart, SpaceRequirement
from core.tools.trace import TracedCutList

BOARD_WIDTH = 1220
BOARD_LENGTH = 2440
BOARD_THICKNESS = 18
KERF = 4
DOOR_GAP = 2
DRAWER_PITCH = 150
MAX_BAY_WIDTH = 1100

CARCASS = PRICE_TABLE["carcass"]["name"]
FRONT = PRICE_TABLE["door"]["name"]
TOP_NAME = "顶板"
SIDE_NAME = "侧板"
DOOR_NAME = "门板"
DRAWER_FRONT_NAME = "抽面"


@dataclass
class Placement:
    part: PanelPart
    x: float
    y: float
    width: float
    height: float


@dataclass
class Shelf:
    y: float
    height: float
    used_width: float = 0


@dataclass
class Board:
    material: str
    thickness_mm: int
    grain: GrainDirection
    shelves: list[Shelf] = field(default_factory=list)
    placements: list[Placement] = field(default_factory=list)

    def place(self, part: PanelPart, orientations: list[tuple[float, float]]) -> bool:
        for shelf in self.shelves:
            x = shelf.used_width + KERF
            for width, height in orientations:
                if x + width <= BOARD_WIDTH and height <= shelf.height:
                    self.placements.append(Placement(part, x, shelf.y, width, height))
                    shelf.used_width = x + width
                    return True

        y = self.shelves[-1].y + self.shelves[-1].height + KERF if self.shelves else 0
        for width, height in orientations:
            if width <= BOARD_WIDTH and y + height <= BOARD_LENGTH:
                self.shelves.append(Shelf(y=y, height=height, used_width=width))
                self.placements.append(Placement(part, 0, y, width, height))
                return True
        return False


def calculate_door_width(cabinet_width: int, doors: int, side_thickness: int = BOARD_THICKNESS,
                         door_gap: int = DOOR_GAP) -> float:
    if doors <= 0 or cabinet_width <= 2 * side_thickness + 2 * door_gap:
        raise DemoError("柜宽与门数无法得到有效门板尺寸")
    size = (Decimal(cabinet_width) - 2 * side_thickness - 2 * door_gap) / doors
    return float(size.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _part(name: str, width: float, height: float, edges: list[str],
          grain: GrainDirection = "length", material: str = CARCASS) -> PanelPart:
    if width <= 0 or height <= 0:
        raise DemoError(f"{name}尺寸不足，请检查柜体尺寸或门抽配置")
    return PanelPart(name=name, width_mm=width, height_mm=height, thickness_mm=BOARD_THICKNESS,
                     edge_banding=edges, grain_direction=grain, material=material)


def _cabinet_parts(requirement: SpaceRequirement) -> list[PanelPart]:
    width, height, depth = requirement.width_mm, requirement.height_mm, requirement.depth_mm
    if width is None or height is None or depth is None:
        raise DemoError("拆单需要柜体宽、高、深")
    thickness = BOARD_THICKNESS
    side_height = height - 2 * thickness
    if width <= 2 * thickness or depth <= 2 * thickness or side_height <= 0:
        raise DemoError("柜体尺寸不足以安装 18 mm 板件")

    bay_count = (width + MAX_BAY_WIDTH - 1) // MAX_BAY_WIDTH
    bay_width, remainder = divmod(width, bay_count)
    is_kitchen = requirement.space_type == "厨房地柜"
    parts = [
        _part(SIDE_NAME + "左", depth, side_height, ["前:2mm", "后:1mm"]),
        _part(SIDE_NAME + "右", depth, side_height, ["前:2mm", "后:1mm"]),
    ]
    for index in range(bay_count):
        segment_width = bay_width + (index < remainder)
        suffix = f"-{index + 1}" if bay_count > 1 else ""
        top_name = TOP_NAME + "（台面下）" if is_kitchen else TOP_NAME
        parts.extend([
            _part(top_name + suffix, segment_width, depth, ["前:1mm"], "none"),
            _part("底板" + suffix, segment_width, depth, ["前:1mm"], "none"),
        ])
    for index in range(1, bay_count):
        parts.append(_part(f"中隔板-{index}", depth, side_height, ["前:1mm"]))

    front_edges = ["左:2mm", "右:2mm", "上:2mm", "下:2mm"]
    if requirement.doors:
        door_width = calculate_door_width(width, requirement.doors)
        for index in range(1, requirement.doors + 1):
            parts.append(_part(f"{DOOR_NAME}-{index}", door_width, side_height - 2 * DOOR_GAP, front_edges, "length", FRONT))

    if requirement.drawers:
        if requirement.drawers * DRAWER_PITCH > side_height:
            raise DemoError(f"{requirement.drawers} 个抽屉需要至少 {requirement.drawers * DRAWER_PITCH} mm 柜内净高")
        bay_opening = bay_width - 2 * thickness
        drawer_inner_width = bay_opening - 2 * 13 - 2 * thickness
        drawer_depth = depth - 2 * thickness
        for index in range(1, requirement.drawers + 1):
            parts.extend([
                _part(f"{DRAWER_FRONT_NAME}-{index}", bay_opening - 2 * DOOR_GAP, DRAWER_PITCH, front_edges, "length", FRONT),
                _part(f"抽屉左侧-{index}", drawer_depth, 100, ["上:1mm"], "none"),
                _part(f"抽屉右侧-{index}", drawer_depth, 100, ["上:1mm"], "none"),
                _part(f"抽屉前板-{index}", drawer_inner_width, 100, ["上:1mm"], "none"),
                _part(f"抽屉后板-{index}", drawer_inner_width, 100, ["上:1mm"], "none"),
                _part(f"抽屉底板-{index}", drawer_inner_width, drawer_depth, [], "none"),
            ])
    return parts


def pack_panels(panels: list[PanelPart]) -> list[Board]:
    boards: list[Board] = []
    for part in sorted(panels, key=lambda panel: (-panel.height_mm, -panel.width_mm)):
        orientations = [(part.width_mm, part.height_mm)]
        if part.grain_direction == "none" and part.width_mm != part.height_mm:
            orientations.append((part.height_mm, part.width_mm))
        key = (part.material, part.thickness_mm, part.grain_direction)
        for board in boards:
            if (board.material, board.thickness_mm, board.grain) == key and board.place(part, orientations):
                break
        else:
            board = Board(*key)
            if not board.place(part, orientations):
                raise DemoError(f"{part.name} {part.width_mm:g}×{part.height_mm:g} mm 无法按指定纹理放入标准板")
            boards.append(board)
    return boards


def calculate_utilization(panels: list[PanelPart], board_count: int) -> float:
    if not board_count:
        return 0.0
    area = sum(Decimal(str(part.width_mm)) * Decimal(str(part.height_mm)) for part in panels)
    ratio = area * 100 / (board_count * BOARD_WIDTH * BOARD_LENGTH)
    return float(ratio.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _svg(boards: list[Board]) -> str:
    scale = 0.12
    columns = min(4, max(1, len(boards)))
    cell_width, cell_height = 174, 350
    rows = max(1, (len(boards) + columns - 1) // columns)
    palette = ("#83bba7", "#accbe2", "#edcc97", "#baafda")
    svg = [f'<svg viewBox="0 0 {columns * cell_width} {rows * cell_height}" width="100%" '
           'role="img" aria-label="板件排版图" xmlns="http://www.w3.org/2000/svg">']
    for index, board in enumerate(boards):
        x, y = (index % columns) * cell_width + 8, (index // columns) * cell_height + 40
        svg.append(f'<g transform="translate({x},{y})"><title>{escape(board.material)}</title>'
                   f'<text x="0" y="-19" fill="#24534b" font-size="12">板 {index + 1} · {board.grain}</text>'
                   '<text x="0" y="-5" fill="#566c66" font-size="10">1220 × 2440 mm</text>'
                   f'<rect width="{BOARD_WIDTH * scale}" height="{BOARD_LENGTH * scale}" '
                   'fill="#f3f6f5" stroke="#879c95" rx="2"/>')
        for position, placement in enumerate(board.placements):
            px, py = placement.x * scale, placement.y * scale
            width, height = placement.width * scale, placement.height * scale
            name = escape(placement.part.name)
            svg.append(f'<g><title>{name} {placement.part.width_mm:g} × {placement.part.height_mm:g} mm</title>'
                       f'<rect x="{px:.2f}" y="{py:.2f}" width="{width:.2f}" height="{height:.2f}" '
                       f'fill="{palette[position % len(palette)]}" stroke="#344d48" stroke-width=".5"/>')
            if width >= 27 and height >= 11:
                svg.append(f'<text x="{px + 2:.2f}" y="{py + 8:.2f}" font-size="7" fill="#182a25">{name}</text>')
            svg.append("</g>")
        svg.append("</g>")
    svg.append("</svg>")
    return "".join(svg)


def tool_generate_cutlist(requirement: SpaceRequirement) -> TracedCutList:
    parts = _cabinet_parts(requirement)
    boards = pack_panels(parts)
    return TracedCutList(panels=parts, board_count=len(boards),
                         utilization=calculate_utilization(parts, len(boards)), svg=_svg(boards))
