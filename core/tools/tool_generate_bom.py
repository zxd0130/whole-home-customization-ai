from collections import Counter
from decimal import Decimal, ROUND_HALF_UP

from pydantic import model_validator

from core.mock_data import DEFAULT_STORE_ID, STORE_PRICE_TABLE, Price
from core.models import BOMItem as BaseBOMItem
from core.models import CutListResult, DemoError, PanelPart
from core.tools.tool_generate_cutlist import DOOR_NAME, DRAWER_FRONT_NAME, SIDE_NAME, TOP_NAME

PROJECTION_BASIS = "柜体投影面积"
MONEY = Decimal("0.01")


class BOMItem(BaseBOMItem):
    store_id: str = DEFAULT_STORE_ID

    @model_validator(mode="before")
    @classmethod
    def accept_legacy_bom(cls, item: object) -> object:
        if isinstance(item, BaseBOMItem) and not isinstance(item, cls):
            return item.model_dump()
        return item


def money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def _metres_squared(area_mm: Decimal) -> Decimal:
    return (area_mm / Decimal("1000000")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _area(parts: list[PanelPart]) -> Decimal:
    square_mm = sum((Decimal(str(part.width_mm)) * Decimal(str(part.height_mm)) for part in parts), Decimal(0))
    return _metres_squared(square_mm)


def store_prices(store_id: str) -> dict[str, Price]:
    if store_id not in STORE_PRICE_TABLE:
        raise DemoError(f"未知报价门店：{store_id}")
    return STORE_PRICE_TABLE[store_id]


def price_item(key: str, spec: str, qty: Decimal, store_id: str = DEFAULT_STORE_ID) -> BOMItem:
    price = store_prices(store_id)[key]
    return BOMItem(category=price["category"], name=price["name"], spec=spec, qty=qty, unit=price["unit"],
                   unit_price=price["unit_price"], total_price=money(qty * price["unit_price"]),
                   store_id=price["store_id"])


def _hinge_count(door: PanelPart) -> int:
    if door.height_mm > 1800:
        return 4
    return 3 if door.height_mm > 1000 else 2


def tool_generate_bom(cutlist: CutListResult, store_id: str = DEFAULT_STORE_ID) -> list[BOMItem]:
    store_prices(store_id)
    panels = cutlist.panels
    doors = [panel for panel in panels if panel.name.startswith(DOOR_NAME)]
    drawer_fronts = [panel for panel in panels if panel.name.startswith(DRAWER_FRONT_NAME)]
    front_panels = doors + drawer_fronts
    body_panels = [panel for panel in panels if not panel.name.startswith((DOOR_NAME, DRAWER_FRONT_NAME))]

    items = []
    for key, parts in (("carcass", body_panels), ("door", front_panels)):
        if parts:
            thicknesses = Counter(part.thickness_mm for part in parts)
            spec = "、".join(f"{thickness} mm × {count} 件" for thickness, count in sorted(thicknesses.items()))
            items.append(price_item(key, spec, _area(parts), store_id))
    for key, spec, count in (
        ("hinge", "缓冲快装，按门高估算", sum(_hinge_count(door) for door in doors)),
        ("slide", "一组抽屉一副", len(drawer_fronts)),
        ("handle", "每扇门、每个抽面各一只", len(front_panels)),
    ):
        if count:
            items.append(price_item(key, spec, Decimal(count), store_id))

    tops = [panel for panel in panels if panel.name.startswith(TOP_NAME)]
    side = next((panel for panel in panels if panel.name.startswith(SIDE_NAME)), None)
    if any("台面下" in part.name for part in tops):
        items.append(price_item("countertop", "按柜顶面积估算", _area(tops), store_id))
    if tops and side:
        width = sum(Decimal(str(part.width_mm)) for part in tops)
        height = Decimal(str(side.height_mm)) + 2 * side.thickness_mm
        items.append(BOMItem(
            category="计价依据", name=PROJECTION_BASIS, spec=f"{width:g} × {height:g} mm",
            qty=_metres_squared(width * height), unit="㎡", unit_price=Decimal(0), total_price=Decimal(0), store_id=store_id,
        ))
    return items
