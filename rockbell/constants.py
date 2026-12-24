"""Pure-Python integer constants, material presets, 3D-printer profiles, and beginner fix guides.

Contains ONLY standard numeric API enumeration values and original presets —
zero proprietary DLLs or copyrighted files.
"""

# SolidWorks Document Types (swDocumentTypes_e)
SW_DOC_NONE = 0
SW_DOC_PART = 1
SW_DOC_ASSEMBLY = 2
SW_DOC_DRAWING = 3

DOC_TYPE_NAMES = {
    SW_DOC_PART: "零件 (.SLDPRT)",
    SW_DOC_ASSEMBLY: "装配体 (.SLDASM)",
    SW_DOC_DRAWING: "工程图 (.SLDDRW)",
}

# SolidWorks Revision Major -> Marketing Release Year (26 -> 2018 ... 31 -> 2023 ... 34 -> 2026)
# Formula for modern releases (>= 11 / SW 2003): year = 1992 + major
SW_KNOWN_PROGIDS = [
    (34, "2026", "SldWorks.Application.34"),
    (33, "2025", "SldWorks.Application.33"),
    (32, "2024", "SldWorks.Application.32"),
    (31, "2023", "SldWorks.Application.31"),
    (30, "2022", "SldWorks.Application.30"),
    (29, "2021", "SldWorks.Application.29"),
    (28, "2020", "SldWorks.Application.28"),
    (27, "2019", "SldWorks.Application.27"),
    (26, "2018", "SldWorks.Application.26"),
]

# Sketch constraint status (swConstrainedStatus_e)
SW_SKETCH_AUTODIMENSIONED = 1
SW_SKETCH_UNDER_DEFINED = 2
SW_SKETCH_FULLY_DEFINED = 3
SW_SKETCH_OVER_DEFINED = 4
SW_SKETCH_NO_SOLUTION = 5
SW_SKETCH_INVALID_SOLUTION = 6

SKETCH_STATUS_LABELS = {
    1: "自动标注",
    2: "欠定义 (-)",
    3: "完全定义",
    4: "过定义 (+)",
    5: "无解 (?)",
    6: "无效解 (?)",
}

# Unit systems (swUnitSystem_e)
SW_UNIT_CGS = 1
SW_UNIT_MKS = 2
SW_UNIT_IPS = 3      # Inch-Pound-Second (common beginner mistake!)
SW_UNIT_MMGS = 4     # Millimeter-Gram-Second (standard mechanical engineering default)
SW_UNIT_CUSTOM = 5

UNIT_SYSTEM_LABELS = {
    1: "CGS (厘米·克·秒)",
    2: "MKS (米·千克·秒)",
    3: "IPS (英寸·磅·秒 ⚠️英制)",
    4: "MMGS (毫米·克·秒)",
    5: "自定义单位制",
}

# CustomInfo data types (swCustomInfoType_e)
SW_CUSTOM_INFO_TEXT = 30

# Standard view orientations (swStandardViews_e)
SW_VIEW_FRONT = 1
SW_VIEW_BACK = 2
SW_VIEW_LEFT = 3
SW_VIEW_RIGHT = 4
SW_VIEW_TOP = 5
SW_VIEW_BOTTOM = 6
SW_VIEW_ISOMETRIC = 7

FOUR_VIEW_SPECS = [
    ("01_等轴测立体图", "*等轴测", "*Isometric", SW_VIEW_ISOMETRIC),
    ("02_主视图_Front", "*前视", "*Front", SW_VIEW_FRONT),
    ("03_俯视图_Top", "*上视", "*Top", SW_VIEW_TOP),
    ("04_左视图_Left", "*左视", "*Left", SW_VIEW_LEFT),
]

# OpenDoc options & SaveAs options
SW_OPEN_DOC_SILENT = 1
SW_OPEN_DOC_READONLY = 2
SW_SAVE_AS_CURRENT_VERSION = 0
SW_SAVE_AS_OPTIONS_SILENT = 1
SW_SAVE_AS_OPTIONS_COPY = 2

# Canonical Custom Property Keys (supports bilingual aliases when reading existing models)
CANONICAL_PROP_ALIASES = {
    "part_no": ["图号", "代号", "零件号", "PartNo", "Part Number", "Number"],
    "name": ["名称", "零件名称", "描述", "Description", "PartName", "Title"],
    "process": ["工艺", "加工工艺", "制造工艺", "Process", "Manufacturing"],
    "finish": ["表面处理", "后处理", "Finish", "Surface"],
    "remark": ["备注", "说明", "Remark", "Notes", "Comment"],
}

# Built-in dummy placeholder values found in default Chinese GB templates (gb_part.prtdot)
GB_TEMPLATE_PLACEHOLDERS = {
    "“图样代号”", '"图样代号"', "图样代号",
    "“零件名称”", '"零件名称"',
    "“单位名称”", '"单位名称"',
    "“材料”", '"材料"',
}

DEFAULT_WRITE_PROP_NAMES = {
    "part_no": "图号",
    "name": "名称",
    "process": "工艺",
    "finish": "表面处理",
    "remark": "备注",
}

PROCESS_CATEGORIES = [
    "CNC机加",
    "钣金折弯",
    "激光切割",
    "3D打印",
    "外购标准件",
    "其他",
]

PROCESS_FOLDER_MAP = {
    "CNC机加": "01_CNC机加",
    "钣金折弯": "02_钣金与激光切割",
    "激光切割": "02_钣金与激光切割",
    "3D打印": "03_3D打印",
    "外购标准件": "04_外购标准件",
    "其他": "05_其他零件",
}

# Beginner-friendly common materials (density in g/cm^3, native SW database candidates, cost estimate)
COMMON_MATERIALS = [
    {
        "id": "pla",
        "label": "3D打印 PLA",
        "category": "3D打印",
        "density_g_cm3": 1.24,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["ABS", "ABS PC"],  # Fallback native plastic + custom density/property note
        "custom_display": "PLA (3D打印)",
        "default_process": "3D打印",
        "self_cost_per_g": 0.06,
        "shop_cost_per_g": 0.35,
        "tip": "桌面 FDM 打印首选，刚性好、易成型，常规建议壁厚 >= 1.6mm、填充 15%~25%。",
    },
    {
        "id": "petg",
        "label": "3D打印 PETG / ABS",
        "category": "3D打印",
        "density_g_cm3": 1.27,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["ABS", "PET"],
        "custom_display": "PETG",
        "default_process": "3D打印",
        "self_cost_per_g": 0.07,
        "shop_cost_per_g": 0.40,
        "tip": "韧性与耐温优于 PLA，适合结构卡扣、电机支架与户外小零件。",
    },
    {
        "id": "resin",
        "label": "光敏树脂 (SLA打印)",
        "category": "3D打印",
        "density_g_cm3": 1.18,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["Acrylic (Medium-high impact)", "ABS"],
        "custom_display": "光敏树脂",
        "default_process": "3D打印",
        "self_cost_per_g": 0.15,
        "shop_cost_per_g": 0.50,
        "tip": "表面精度极高，适合外观壳体与精细小件；代打起步价一般 5~10 元。",
    },
    {
        "id": "al6061",
        "label": "6061 铝合金",
        "category": "金属机加",
        "density_g_cm3": 2.70,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["6061 Alloy", "6061 合金", "1060 Alloy", "1060 合金"],
        "custom_display": "6061铝合金",
        "default_process": "CNC机加",
        "self_cost_per_g": 0.04,
        "shop_cost_per_g": 0.45,
        "tip": "竞赛与机器人结构件最常用轻质金属，适合 CNC 铣削与阳极氧化表面处理。",
    },
    {
        "id": "sus304",
        "label": "304 不锈钢",
        "category": "金属机加/钣金",
        "density_g_cm3": 7.93,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["AISI 304", "304"],
        "custom_display": "304不锈钢",
        "default_process": "钣金折弯",
        "self_cost_per_g": 0.03,
        "shop_cost_per_g": 0.30,
        "tip": "防锈耐腐蚀、强度高，常用于激光切割钣金折弯壳体、转轴与承力支架。",
    },
    {
        "id": "steel45",
        "label": "45号钢 / Q235 碳钢",
        "category": "金属机加",
        "density_g_cm3": 7.85,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["Plain Carbon Steel", "普通碳钢", "AISI 1045 Steel", "1045 钢"],
        "custom_display": "45号钢",
        "default_process": "CNC机加",
        "self_cost_per_g": 0.015,
        "shop_cost_per_g": 0.25,
        "tip": "高强度传动轴、齿轮、轴承座常用材料，注意需做发黑或防锈电镀处理。",
    },
    {
        "id": "acrylic",
        "label": "亚克力透明板 (PMMA)",
        "category": "激光切割",
        "density_g_cm3": 1.19,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["Acrylic (Medium-high impact)", "丙烯酸（中高强度冲击）"],
        "custom_display": "亚克力(PMMA)",
        "default_process": "激光切割",
        "self_cost_per_g": 0.04,
        "shop_cost_per_g": 0.18,
        "tip": "课设展示盖板与平面结构低成本神器，通常用 3mm/5mm 标准板厚直接导出 DXF 激光切割。",
    },
    {
        "id": "carbon",
        "label": "碳纤维板 (CFRP)",
        "category": "激光/CNC切割",
        "density_g_cm3": 1.75,
        "sw_db": "SOLIDWORKS Materials",
        "sw_names": ["Carbon fibers", "碳纤维"],
        "custom_display": "碳纤维板",
        "default_process": "激光切割",
        "self_cost_per_g": 0.22,
        "shop_cost_per_g": 0.80,
        "tip": "无人机与机甲底盘轻量高刚性板材，常规 2mm/3mm 平板导出 DXF CNC 雕刻。",
    },
]

# Common 3D Printer Build Volumes (L x W x H in mm, sorted smallest to largest)
PRINTER_BEDS = [
    {"name": "拓竹 A1 mini (紧凑型)", "size_mm": (180, 180, 180)},
    {"name": "Ender-3 / 常规桌面机", "size_mm": (220, 220, 250)},
    {"name": "拓竹 P1S / X1C / A1 (标准型)", "size_mm": (256, 256, 256)},
    {"name": "大型工业/工作室光固化或FDM", "size_mm": (350, 350, 350)},
]

# Plain-Chinese Beginner Fix Tutorials keyed by audit rule code
BEGINNER_FIX_GUIDES = {
    "UNDER_DEFINED_SKETCH": {
        "title": "草图未完全定义（特征树带 (-) 号）",
        "why": "草图里还有没锁死位置或尺寸的蓝色线条，后期改一个相邻尺寸整个模型极易歪掉或报错，也是《工程制图》作业高频扣分点。",
        "how": "1. 点击本条右侧「在 SW 中定位」（或在左侧特征树找到带 (-) 的草图）→ 右键选「编辑草图」；\n2. 观察画布：黑色线=已完全定义，蓝色线/蓝点=欠定义；\n3. 试着拖动蓝色点看它往哪动，用「智能尺寸」补齐长宽距离，或按住 Ctrl 选中草图点与坐标原点添加「重合/水平/竖直」几何关系，直到左下角状态栏显示「完全定义」且线条全变黑。",
    },
    "OVER_DEFINED_SKETCH": {
        "title": "草图过定义 / 几何冲突（带 (+) 或 (?) 号）",
        "why": "同一个尺寸被重复标注或几何约束互相打架，会导致特征无法重建。",
        "how": "右键该草图 →「编辑草图」→ 点击SolidWorks底部状态栏红色的「过定义」提示打开 SketchXpert 诊断，删掉黄色/红色多余的重复尺寸或冲突几何关系。",
    },
    "FEATURE_ERROR": {
        "title": "特征树存在报错或警告（红叉 / 黄叹号）",
        "why": "拉伸、圆角、切除或配合引用了已删除的边线，模型可能停留在旧几何未真正更新。",
        "how": "在左侧特征树右键带红叉/黄叹号的特征 → 点击「什么错 (What's Wrong)」查看具体丢失的面/边线 → 点「编辑特征」重新拾取蓝色高亮框里的边线或草图平面。",
    },
    "UNIT_SYSTEM_IPS": {
        "title": "单位制误设成了英制 IPS（英寸·磅·秒）",
        "why": "新手用默认英文模板新建文件常踩的坑！你输的「50」实际变成了 50 英寸（1270 毫米），做出来大 25.4 倍！",
        "how": "看 SolidWorks 窗口最右下角状态栏的「IPS」按钮 → 点开切换为「MMGS（毫米、克、秒）」，随后检查草图里的关键尺寸数值是否正确。",
    },
    "MISSING_MATERIAL": {
        "title": "未指定零件材质（重量与重心不准）",
        "why": "没设材质时 SolidWorks 默认按密度 1.0 算体积，BOM 重量是假的，静力学仿真也无法运行。",
        "how": "可直接在上方「新手工具箱 → 常用材料一键赋予」点选 PLA / 6061铝合金 / 304不锈钢一键写入；或在 SW 左侧特征树右键「材质 <未指定>」→「编辑材料」挑选。",
    },
    "MISSING_PROPS": {
        "title": "缺少工程图标题栏属性（图号 / 名称 / 工艺）",
        "why": "出 2D 工程图时右下角标题栏会自动拉取零件属性，缺属性会导致图纸标题栏留白。",
        "how": "切到上方「BOM 与 Excel 双向同步」页 → 点「导出 Excel 属性清单」批量填好后再上传一键写回，比逐个打开零件填快 10 倍！",
    },
    "MISSING_DRAWING": {
        "title": "机加/钣金件未找到同名 2D 工程图 (.SLDDRW)",
        "why": "CNC 机加若有公差/螺纹孔（如 M4 攻丝、H7 轴承孔），只发 STEP 三维图工厂不知道哪儿要攻丝，需配一张同名 .SLDDRW 转出的 PDF 图纸。",
        "how": "如果该件没有螺纹孔或公差要求（如 3D 打印件），将工艺设为「3D打印」即可忽略；若有螺纹/公差，在 SW 中点「文件 → 从零件制作工程图」保存于同目录同名即可。",
    },
    "MISSING_REFERENCE": {
        "title": "装配体存在压缩或丢失引用的子零件",
        "why": "移动过零件路径或只复制了部分文件，拷给老师或队友打开会直接弹窗报错缺件。",
        "how": "在 SW 装配体特征树找到灰色压缩件 → 右键「解压」并重新指定文件路径；交作业前务必使用本工具「一键收齐作业包」把所有引用零件集中打包！",
    },
    "ZERO_MASS": {
        "title": "零件质量为 0（空模型或纯曲面/草图）",
        "why": "文件里可能只画了草图还没有拉伸成实体，或者实体被隐藏/全部压缩。",
        "how": "打开该零件确认是否已完成「凸台-拉伸 / 旋转」生成实体，或按 Ctrl+Q 强制完整重建模型。",
    },
}
