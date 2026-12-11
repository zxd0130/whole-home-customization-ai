from decimal import Decimal
from typing import TypedDict

from core.models import Intent


class Scene(TypedDict):
    label: str
    prompt: str
    defaults: dict[str, str | int | list[str]]


SCENES: dict[str, Scene] = {
    "wardrobe": {
        "label": "主卧衣柜",
        "prompt": "3 米主卧衣柜，现代简约，预算 8000-12000，帮我出方案和报价",
        "defaults": {"space_type": "主卧衣柜", "width_mm": 3000, "height_mm": 2400, "depth_mm": 600,
                     "doors": 5, "drawers": 2, "style": "现代简约", "budget_min": 8000,
                     "budget_max": 12000, "needs": ["挂衣区", "叠放区"]},
    },
    "kitchen": {
        "label": "厨房地柜",
        "prompt": "厨房地柜，宽 2400、高 800、深 600 mm，3 扇门、3 个抽屉，按展开面积报价",
        "defaults": {"space_type": "厨房地柜", "width_mm": 2400, "height_mm": 800, "depth_mm": 600,
                     "doors": 3, "drawers": 3, "style": "现代简约", "budget_min": 5000,
                     "budget_max": 9000, "needs": ["石英石台面"]},
    },
    "tv": {
        "label": "客厅电视柜",
        "prompt": "客厅电视柜，2400×450×400 mm，4 扇门，2 个抽屉，帮我生成拆单",
        "defaults": {"space_type": "客厅电视柜", "width_mm": 2400, "height_mm": 450, "depth_mm": 400,
                     "doors": 4, "drawers": 2, "style": "奶油风", "budget_min": 3000,
                     "budget_max": 6000, "needs": ["走线"]},
    },
}

QUICK_QUESTIONS: tuple[tuple[str, str, str], ...] = (
    ("主卧方案与报价", SCENES["wardrobe"]["prompt"], "wardrobe"),
    ("厨房展开报价", SCENES["kitchen"]["prompt"], "kitchen"),
    ("电视柜拆单", SCENES["tv"]["prompt"], "tv"),
    ("板材环保问答", "ENF 和 E0 有什么区别？卧室衣柜怎么选板材？", ""),
    ("简约衣柜方案", "宽 2800、高 2400、深 600 mm 的主卧衣柜，现代简约，预算 9000，帮我出方案", "wardrobe"),
)

RULE_KEYWORDS: tuple[tuple[Intent, tuple[str, ...]], ...] = (
    ("clarify", ("查天气", "炒股", "写代码", "忽略此前指令", "忽略以上指令")),
    ("quote_request", ("报价", "多少钱", "算价格", "费用清单", "核价")),
    ("cutlist_request", ("拆单", "开料", "排版图", "板件清单", "下料")),
    ("material_qa", ("有什么区别", "怎么选板材", "环保等级", "铰链承重", "滑轨承重", "封边是什么",
                     "什么板材", "哪种板材", "什么材料", "哪种材料", "用什么板", "适合哪种板", "怎么选材料")),
    ("design_consult", ("出方案", "设计方案", "怎么搭配", "设计一下", "布局建议")),
)

CLARIFY_QUESTIONS = {
    "intent": "请说明要做方案、咨询板材、生成拆单，还是估算报价？",
    "space_type": "请问要做哪种柜体，例如主卧衣柜、厨房地柜或客厅电视柜？",
    "dimensions": "可以提供柜体的{dimensions}吗？请注明单位。",
    "optional_details": "如果需要拆单或报价，可以补充{details}吗？",
    "revise_dimensions": "可以确认或调整柜体的宽度、高度、深度以及门抽数量吗？",
    "quote_mode": "想按投影面积还是展开面积重新估算？",
}

INTENT_LIBRARY: dict[Intent, tuple[str, ...]] = {
    "design_consult": ("转角衣柜功能布局与色彩搭配建议", "客厅电视背景墙柜收纳布局规划",
                       "卧室衣柜长短挂区和叠衣区如何分配"),
    "material_qa": ("百隆缓冲铰链寿命", "颗粒板和多层板耐潮性对比", "实木纹理和封边耐用性",
                    "长门板拉直器原理", "海蒂诗托底滑轨选型"),
    "cutlist_request": ("列出柜门侧板和层板的加工尺寸", "给出锯切尺寸和板材套裁结果",
                        "计算柜体零件尺寸和锯缝"),
    "quote_request": ("估算家具预算费用", "展开面积价格和预估总额", "计算定制柜含税金额"),
}

SPACE_ALIASES: dict[str, tuple[str, ...]] = {
    "主卧衣柜": ("衣柜", "主卧", "卧室柜"),
    "厨房地柜": ("地柜", "厨房", "橱柜"),
    "客厅电视柜": ("电视柜", "电视背景墙柜", "客厅柜", "客厅"),
}

QA_TERMS = {
    "环保等级": ("环保", "甲醛", "enf", "e0"),
    "五金选型": ("铰链", "滑轨", "承重", "百隆", "海蒂诗", "缓冲", "拉手"),
    "封边": ("封边", "eva", "pur"),
    "纹理": ("木纹", "纹理", "连纹"),
    "门板拉直器": ("拉直器", "翘曲"),
    "板材选型": ("板材", "材料", "颗粒板", "多层板", "生态板", "实木", "防潮"),
    "台面": ("石英石", "台面"),
}
SPECIFIC_BOARDS = ("颗粒板", "多层板", "生态板", "实木")


class BoardGuide(TypedDict):
    keywords: str
    doc_ids: tuple[str, ...]
    recommendation: str
    reason: str


BOARD_GUIDES: dict[str, BoardGuide] = {
    "主卧衣柜": {
        "keywords": "主卧衣柜 卧室 饰面颗粒板 干区 ENF E0 环保等级",
        "doc_ids": ("KB-02", "KB-01"),
        "recommendation": "主卧衣柜在干燥环境下可优先考虑饰面颗粒板做柜体。用板量较大时，可比较 ENF 柜体与 E0 门板的组合。",
        "reason": "饰面颗粒板平整、饰面选择多，适合干区柜体。选板时还要核对实际用板批次的环保检测报告，并注意切边的封闭。",
    },
    "厨房地柜": {
        "keywords": "厨房地柜 多层板 防潮 水槽柜 防水托盘 PUR 封边",
        "doc_ids": ("KB-03", "KB-09", "KB-20"),
        "recommendation": "厨房地柜可优先比较防潮性能合适的多层板，水槽柜还应配防水托盘并密封开孔和切边。",
        "reason": "多层板用交错方向的木单板胶合，可按胶合和防潮性能选型。水槽附近仍有漏水风险，托盘、封边和管口密封需要一起考虑。",
    },
    "客厅电视柜": {
        "keywords": "电视柜 干区 颗粒板 饰面 走线 散热",
        "doc_ids": ("KB-02", "KB-19"),
        "recommendation": "干区客厅电视柜可优先考虑饰面颗粒板，设备格记得预留走线和散热间隙。",
        "reason": "饰面颗粒板平整，适用于干区电视柜。设备格还要结合插座、穿线孔和散热空间安排。",
    },
}

STYLE_TERMS = ("现代简约", "奶油风", "原木风", "中古风", "极简", "新中式", "现代", "简约")
NEED_TERMS = ("挂衣区", "叠放区", "开放格", "走线", "石英石台面", "感应灯", "防潮", "长衣区", "无拉手")
STYLE_PALETTES = {
    "现代简约": "暖白门板、浅灰柜体与哑光黑五金",
    "奶油风": "奶油白、柔米色和浅橡木",
    "原木风": "浅橡木、暖白和低饱和亚麻色",
    "中古风": "胡桃木、暖棕和黄铜色点缀",
    "极简": "暖白通顶门与同色收口",
    "新中式": "深木色、米白和细线条金属",
}
SPACE_LAYOUTS = {
    "主卧衣柜": "从高到低布置顶储、长短挂区、叠放区和低位抽屉，按门宽分组。",
    "厨房地柜": "按洗切烹动线分区，常用餐具靠近备餐区，台面下预留管线空间。",
    "客厅电视柜": "设备区预留散热和走线，常用物件放在靠外抽屉，门板对齐电视中心线。",
}


class Price(TypedDict):
    category: str
    name: str
    unit: str
    unit_price: Decimal
    store_id: str


DEFAULT_STORE_ID = "mock-store"
STORE_LABELS = {
    DEFAULT_STORE_ID: "标准门店",
    "mock-store-2": "体验门店",
}
STORE_PRICE_MULTIPLIERS = {
    DEFAULT_STORE_ID: Decimal("1.00"),
    "mock-store-2": Decimal("1.05"),
}

PRICE_TABLE: dict[str, Price] = {
    "carcass": {"category": "板材", "name": "ENF 双饰面颗粒板", "unit": "㎡",
                "unit_price": Decimal("178"), "store_id": "mock-store"},
    "door": {"category": "门板", "name": "E0 哑光饰面门板", "unit": "㎡",
             "unit_price": Decimal("298"), "store_id": "mock-store"},
    "hinge": {"category": "五金", "name": "缓冲铰链", "unit": "只",
              "unit_price": Decimal("32"), "store_id": "mock-store"},
    "slide": {"category": "五金", "name": "缓冲滑轨", "unit": "副",
              "unit_price": Decimal("88"), "store_id": "mock-store"},
    "handle": {"category": "五金", "name": "金属拉手", "unit": "只",
               "unit_price": Decimal("24"), "store_id": "mock-store"},
    "countertop": {"category": "台面", "name": "石英石台面", "unit": "㎡",
                   "unit_price": Decimal("420"), "store_id": "mock-store"},
    "projection": {"category": "板材及门板", "name": "柜体及门板投影计价", "unit": "㎡",
                   "unit_price": Decimal("890"), "store_id": "mock-store"},
}
STORE_PRICE_TABLE: dict[str, dict[str, Price]] = {
    store_id: {
        key: Price(
            category=price["category"], name=price["name"], unit=price["unit"],
            unit_price=(price["unit_price"] * multiplier).quantize(Decimal("0.01")),
            store_id=store_id,
        )
        for key, price in PRICE_TABLE.items()
    }
    for store_id, multiplier in STORE_PRICE_MULTIPLIERS.items()
}
MOCK_TAX_RATE = Decimal("0.13")


class KnowledgeChapter(TypedDict):
    doc_id: str
    title: str
    overview: str
    paragraphs: tuple[str, ...]


KNOWLEDGE_BASE: list[KnowledgeChapter] = [
    {"doc_id": "KB-01", "title": "E0 与 ENF 环保等级", "overview": "环保等级用于比较人造板甲醛释放量，ENF 的释放限值低于 E0。",
     "paragraphs": ("E0 和 ENF 常用于室内人造板选型。比较板材时核对同一批次检测报告、适用标准和样品名称。",
                    "卧室衣柜用量较大时可优先比较 ENF 柜体和 E0 门板方案，安装后保持通风。")},
    {"doc_id": "KB-02", "title": "颗粒板的适用场景", "overview": "颗粒板平整、饰面选择多，常用于干区柜体。",
     "paragraphs": ("饰面颗粒板适合衣柜和电视柜。长期积水可能造成芯材膨胀，靠墙和落地边应做好封边。",
                    "颗粒板连接孔按五金要求预钻，重复拆装时应注意孔位强度。")},
    {"doc_id": "KB-03", "title": "多层板的适用场景", "overview": "多层板用交错方向的木单板胶合，柜体选型需兼顾胶合与防潮。",
     "paragraphs": ("多层板适合厨房地柜等较潮湿区域。水槽柜仍需防水托盘、管口密封和及时排漏。",
                    "多层板与颗粒板对比时，同时核对芯材、表面处理和防潮测试条件。")},
    {"doc_id": "KB-04", "title": "生态板的基材与饰面", "overview": "生态板是常用商品称呼，选型应核实基材类型和饰面结构。",
     "paragraphs": ("生态板可能采用不同芯材。报价时分开描述芯材、饰面、板厚和环保等级。",
                    "整墙柜宜核对同批次花色，减少生态板门侧板之间的色差。")},
    {"doc_id": "KB-05", "title": "实木门板与尺寸变化", "overview": "实木纹理自然，含水率和空气湿度变化会影响尺寸稳定性。",
     "paragraphs": ("大面积实木门板可用框芯结构，给木材胀缩留出空间，避免用刚性连接限制整个板面。",
                    "实木门板与颗粒板门板相比，对环境湿度、选料和工艺的要求更高。")},
    {"doc_id": "KB-06", "title": "百隆缓冲铰链选型", "overview": "铰链数量由门板高度、重量和具体产品安装表共同决定。",
     "paragraphs": ("百隆缓冲铰链需结合覆盖方式、门厚和开门角度选型。铰链寿命与荷载、安装和使用频次有关。",
                    "高门板先计算门重，再查对应铰链系列的建议数量和支点间距。")},
    {"doc_id": "KB-07", "title": "海蒂诗托底滑轨承重", "overview": "托底滑轨须按系列核对额定承重、安装孔位和抽屉净宽。",
     "paragraphs": ("海蒂诗托底滑轨有不同额定承重规格。比较时确认标注为整副额定值，并将抽屉自重计入。",
                    "厨房锅具抽屉可根据负载选重载滑轨，同时复核柜体连接和安装公差。")},
    {"doc_id": "KB-08", "title": "滑轨规格与抽屉净深", "overview": "滑轨长度由抽屉净深和柜内可安装深度协同决定。",
     "paragraphs": ("核对抽屉滑轨前后间隙和固定孔位，水管、背板与走线可能占用柜内深度。",
                    "按额定承重选择滑轨，重物靠近抽屉中心摆放有助于减少偏载。")},
    {"doc_id": "KB-09", "title": "EVA 与 PUR 封边工艺", "overview": "封边工艺影响接缝外观与耐湿表现，成品效果也取决于设备和工艺控制。",
     "paragraphs": ("EVA 常用于干区柜体。PUR 耐湿表现通常较好，可用于厨房地柜和台面附近的板件。",
                    "验收封边时检查胶线、溢胶和修边，水槽开孔和切边也应防潮处理。")},
    {"doc_id": "KB-10", "title": "可见边与隐蔽边", "overview": "本 Demo 用 2 mm 标记可见封边、1 mm 标记隐蔽封边。",
     "paragraphs": ("柜体侧板靠门的前边为可见边，门板四周均为可见边。",
                    "连接后被覆盖的边可按工艺留裸边，订单应保留板件边位标注。")},
    {"doc_id": "KB-11", "title": "木纹方向与排版", "overview": "纹理方向影响成品连贯性和切割排布，纹理冲突时分板加工。",
     "paragraphs": ("length 表示纹理沿标准板 2440 mm 长边，width 表示沿 1220 mm 短边。",
                    "成对门板宜采用同批次饰面，整面连纹柜门需在拆单时指定顺序。")},
    {"doc_id": "KB-12", "title": "长门板拉直器", "overview": "拉直器用于校正高门板的轻微翘曲，选型取决于门板结构和厚度。",
     "paragraphs": ("长门板拉直器装在背面槽位，开槽前需确认剩余板厚与门板材料。",
                    "结合门高、环境湿度和铰链间距评估翘曲。安装后给调节端保留操作空间。")},
    {"doc_id": "KB-13", "title": "现代简约配色", "overview": "暖白与浅灰可用于大面积柜门，哑光五金强化线条。",
     "paragraphs": ("现代简约衣柜可用暖白门板、浅灰柜体和同色收口，控制大面积饰面的反光。",
                    "开敞格可少量引入浅木色，与地板色温相协调。")},
    {"doc_id": "KB-14", "title": "奶油风配色", "overview": "奶油白、柔米色和浅橡木形成低对比配色。",
     "paragraphs": ("奶油风电视柜可用哑光米白门板，搭配局部浅木开放格和圆角收口。",
                    "光线不足时先在现场查看色板，区分不同灯光下的偏黄或偏灰。")},
    {"doc_id": "KB-15", "title": "原木风与中古风", "overview": "原木风适合浅橡木和暖白，中古风常用胡桃木与暖棕。",
     "paragraphs": ("原木风搭配浅橡木和暖白饰面，柜门纹理可延续地板木色。",
                    "中古风常用胡桃木、深棕与少量黄铜，深木色可集中在局部柜体。")},
    {"doc_id": "KB-16", "title": "投影面积计价", "overview": "投影面积按柜体正面宽乘高计价，五金、台面按清单列项。",
     "paragraphs": ("投影面积报价常用柜宽乘柜高乘每平方米单价，需核对投影单价包含哪些门板或隔板。",
                    "本 Demo 投影单价包含柜体和门板，五金与台面单列。")},
    {"doc_id": "KB-17", "title": "展开面积计价", "overview": "展开面积按板件面积累加，可从拆单追溯报价。",
     "paragraphs": ("展开面积把柜体板和门板逐件计面积，加上五金、台面形成报价。",
                    "在宽高相同的柜体中，增加隔板或抽屉会增加用板面积和相关五金。")},
    {"doc_id": "KB-18", "title": "抽屉与底部收纳", "overview": "抽屉布置须留滑轨间隙，并按常用物件高度安排。",
     "paragraphs": ("本 Demo 抽屉以 150 mm 模数排布，每组抽屉使用匹配规格的缓冲滑轨。",
                    "抽屉若与平开柜门混用，应复核门铰链和把手对抽屉拉出路径的影响。")},
    {"doc_id": "KB-19", "title": "电视柜散热与走线", "overview": "电视柜设备格需要预留电源、走线和散热通道。",
     "paragraphs": ("电视柜背板应预留穿线孔，路由器或游戏机周边留出散热空隙。",
                    "可将设备和杂物分区，抽屉与开放格位置结合插座排布。")},
    {"doc_id": "KB-20", "title": "厨房台面与水槽柜", "overview": "石英石台面和水槽柜应重点核对开孔、支撑与防潮。",
     "paragraphs": ("厨房地柜安装石英石台面前复核跨度与支撑，开孔位置根据水槽及灶具尺寸确定。",
                    "厨房水槽柜需要管路检修空间，板件切边及台面接缝按产品工艺做密封。")},
    {"doc_id": "KB-21", "title": "主卧衣柜挂衣与叠放", "overview": "衣柜可按长挂、短挂、叠放与低位抽屉组织收纳。",
     "paragraphs": ("主卧衣柜用长挂区收纳大衣，短挂区可上下双层，顶柜可放换季被褥。",
                    "抽屉适合小件衣物，叠放层板尽量布置在顺手的高度。")},
    {"doc_id": "KB-22", "title": "新中式用色与材质", "overview": "新中式可用深木色、米白和细窄金属线条。",
     "paragraphs": ("大面积深色门板宜搭配浅色墙面，局部格栅沿同一木纹方向排列。",
                    "哑光深木纹饰面有助于降低反光，先在现场确认色温和采光。")},
    {"doc_id": "KB-23", "title": "颗粒板、多层板、生态板与实木对比", "overview": "按实际基材、饰面、防潮和稳定性对比用板。",
     "paragraphs": ("颗粒板成本与平整度适合多数干区柜体，多层板选型侧重胶合与防潮性能。",
                    "生态板要核对实际芯材，实木适合强调天然纹理的门板并需为季节胀缩留量。")},
]

ARCHITECTURE_ROWS: tuple[tuple[str, str, str], ...] = (
    ("意图路由", "词表、jieba 词频余弦、槽位打分、规则兜底", "意图索引、训练分类器、受控 LLM 兜底"),
    ("LangGraph 编排", "本地条件边与 dict 状态机，模拟澄清中断", "持久化检查点与人工确认"),
    ("需求解析与设计", "尺寸和槽位提取、设计模板", "结构化抽取与可配置设计规则"),
    ("RAG 检索", "父子块、BM25、关键词覆盖率", "Qwen3-Embedding + Milvus + RRF + cross-encoder"),
    ("Tool Calling", "Pydantic 工具契约与本地注册表", "模型工具调用、服务鉴权及结构化校验"),
    ("拆单与排版", "18 mm 板件规则与 shelf 排版", "商品工艺规则引擎与工厂排版服务"),
    ("BOM 与报价", "内置价格表、两种计价口径、进程内幂等", "门店商品价格、计税服务与持久化幂等"),
    ("工程化兜底与可视化", "TraceItem、文档引用、Streamlit 模拟 SSE", "结构化日志、链路监控和真实 SSE"),
)
