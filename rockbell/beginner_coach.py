"""Beginner Modeling Coach: Compositional Natural-Language Feature-to-3D Engine,
Multi-Clause Step Planner, Colloquial SolidWorks Menu Finder, and Fastener/3D-Print Reference.
"""

import re
from typing import Any, Dict, List, Optional, Tuple


# ============================================================================
# 1. Preset Templates (Base Solids + Step-2/3 Incremental Follow-ups)
# ============================================================================
RECIPE_TEMPLATES = [
    {
        "id": "bearing_block_full",
        "label": "复杂连招：立式带肋轴承座",
        "prompt": "先搞一块长120宽60厚12的底板，底面中间挖长64深3的前后贯通减重底槽，底板上方中心高46处加前后水平外径52长56的轴承圆筒带立柱，左右两侧加厚8的对称三角形加强筋，沿前后在离底面高46处打直径30的贯穿轴承孔，从顶面往下打直径6深18的注油盲孔，底板四角打4个直径9的通孔，底板四个角倒半径8的圆角",
    },
    {
        "id": "spur_gear_demo",
        "label": "机械传动：双面轮毂带键槽直齿轮",
        "prompt": "画一个20个齿、模数4、齿宽厚16的直齿轮，齿轮两面正中间各鼓出来一圈直径44、往外凸出6毫米高的圆台轮毂，最正中心捅穿一个直径20的轴孔，孔边上再顺着轴向挖穿一条宽6、深3毫米的平键槽",
    },
    {
        "id": "clevis_fork_demo",
        "label": "CSWA考题：双耳U型叉架连杆头",
        "prompt": "先搞一个长50、宽40、高60的方柱当叉头毛坯，从顶面正中间往下切掉一个左右宽26、深42的U型通槽前后全切穿，把左右两片耳朵顶上的前后四条横棱磨成R14的大圆角，在离最顶面往下20处从左往右水平打穿直径18的销轴孔，在最底面正中心往下接一根直径28、长35的圆柱杆，再从圆柱杆最底端往上钻一个直径14、深25的盲孔",
    },
    {
        "id": "motor_slide_plate",
        "label": "机加板件：双腰型槽沉头调节板",
        "prompt": "画一块长150、宽70、厚10的扁平钢板，四个角全磨成R12的圆角，圆心离左边边缘30且前后居中的地方打一个直径24的圆通孔并在顶面扩一圈直径34深4毫米的台阶沉孔，右半边前后对称开两条平行顺着长度方向的腰型通孔，每条腰型孔总长55、槽宽12，两条槽中心前后相距34，槽中心离板子右边边缘50",
    },
    {
        "id": "sphere_demo",
        "label": "基础几何：圆球 / 半球 / 空心球",
        "prompt": "画一个半径30的球",
    },
    {
        "id": "cyl_cone_demo",
        "label": "薄壁回转：带翻边圆锥出料漏斗",
        "prompt": "画个带翻边的圆锥漏斗，顶上大口外径120、底下小口外径28、锥斗竖直高65，最顶上外圈往外翻出一圈外径140、厚4毫米的平法兰边，最底下小口再竖直往下接一段外径28、长35的直出料管，从上到下里头全部掏空打通，壁厚统一留3毫米",
    },
    {
        "id": "l_bracket",
        "label": "结构支架：L型加强筋电机座",
        "prompt": "画一个长70宽50厚6的L型直角支架，竖板高55，中间加一块三角形加强筋，底面打4个M4安装孔",
    },
    {
        "id": "shell_box",
        "label": "电子外壳：带散热缝薄壁电子盒盖",
        "prompt": "先整一个长120宽80高45的长方体块，把立着的四条竖棱磨成半径10的圆角，把底面掀开往里头掏空留3毫米壁厚，在顶盖离最左边外侧30且前后居中处捅穿直径22的按钮圆洞，顶盖右半边开一排5条长40宽4间距10离最右边外侧35的平行散热缝切穿顶盖，最右边侧壁底下正中间往上挖宽16高12的走线方缺口",
    },
]

INCREMENTAL_STEP_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "inc_corner_fillet",
        "label": "第2步示例：外边四个角倒圆角",
        "prompt": "在当前模型边上四个角搞成半径5的圆角",
    },
    {
        "id": "inc_edge_chamfer",
        "label": "第2步示例：顶面外边缘倒45度斜角",
        "prompt": "把当前模型顶面外边缘倒2mm的45度倒角",
    },
    {
        "id": "inc_shell_hollow",
        "label": "第2步示例：底面或顶面开口抽壳掏空",
        "prompt": "把当前模型从顶面开口抽壳掏空，壁厚2.5mm",
    },
    {
        "id": "inc_center_hole",
        "label": "第2步示例：正中间打贯穿圆孔",
        "prompt": "在当前模型正中间上下打一个直径16的贯穿圆孔",
    },
    {
        "id": "inc_obround_slot",
        "label": "第2步示例：挖腰型长圆调节孔",
        "prompt": "在当前模型中间挖一个总长36宽10的贯穿腰型孔",
    },
    {
        "id": "inc_top_cyl",
        "label": "第2步示例：顶部叠加圆柱凸台",
        "prompt": "在当前模型顶部往上长一个直径24高30的圆柱凸台",
    },
    {
        "id": "inc_bottom_base",
        "label": "第2步示例：底部加方形支撑底座",
        "prompt": "在当前模型底部加一块长70宽70厚8的方形底座",
    },
    {
        "id": "inc_slice_bottom",
        "label": "第2步示例：切掉下半部分做平底",
        "prompt": "把当前模型的下半部分切掉做成平底",
    },
]


# ============================================================================
# 2. Colloquial Normalization, Unsupported-Scope Guard & Dimension Utilities
# ============================================================================
_CN_DIGIT_VALS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_num_to_int(cn: str) -> Optional[int]:
    s = (cn or "").strip()
    if not s:
        return None
    if s in _CN_DIGIT_VALS:
        return _CN_DIGIT_VALS[s]
    if s == "十":
        return 10
    if s.startswith("十") and len(s) == 2 and s[1] in _CN_DIGIT_VALS:
        return 10 + _CN_DIGIT_VALS[s[1]]
    if s.endswith("十") and len(s) == 2 and s[0] in _CN_DIGIT_VALS:
        return _CN_DIGIT_VALS[s[0]] * 10
    if len(s) == 3 and s[1] == "十" and s[0] in _CN_DIGIT_VALS and s[2] in _CN_DIGIT_VALS:
        return _CN_DIGIT_VALS[s[0]] * 10 + _CN_DIGIT_VALS[s[2]]
    return None


def _normalize_colloquial_input(text: str) -> str:
    """Normalize full-width chars, beginner typos, cm/dm units -> mm, blueprint shorthand, and Chinese numerals."""
    if not text:
        return ""
    s = text.translate(str.maketrans("０１２３４５６７８９．＊✕φΦ∅", "0123456789.*×ØØØ"))
    # Common beginner typos & colloquialisms (safe non-ambiguous replacements)
    for bad, good in (
        ("导圆角", "圆角"),
        ("倒原角", "圆角"),
        ("倒园角", "圆角"),
        ("原角", "圆角"),
        ("园角", "圆角"),
        ("斜倒角", "倒角"),
        ("到角", "倒角"),
        ("导角", "倒角"),
        ("导个R", "倒个R"),
        ("导个r", "倒个R"),
        ("导R", "倒R"),
        ("导r", "倒R"),
        ("导个C", "倒个C"),
        ("导个c", "倒个C"),
        ("导C", "倒C"),
        ("导c", "倒C"),
        ("螺丝洞", "螺丝孔"),
        ("圆窟窿", "圆孔"),
        ("窟窿眼", "圆孔"),
        ("掏成空壳", "抽壳"),
        ("抽空成壳", "抽壳"),
        ("正中心", "正中间"),
        ("正中央", "正中间"),
    ):
        s = s.replace(bad, good)

    # Blueprint count-hole shorthand: "4-M5", "4×M4", "6-Ø8" -> "4个M5", "6个Ø8"
    s = re.sub(r"(?<![a-zA-Z\d])(\d+)\s*[-×*]\s*(?=[mMøØΦ]\s*\d)", r"\1个", s)

    # Chinese numerals before metric units ("一公分" -> "1公分", "两厘米" -> "2厘米", "半厘米" -> "0.5厘米")
    s = re.sub(r"半\s*(厘米|公分|分米)", lambda m: f"0.5{m.group(1)}", s)

    def _conv_cn_unit(m: re.Match) -> str:
        val = _cn_num_to_int(m.group(1))
        return f"{val}{m.group(2)}" if val is not None else m.group(0)

    s = re.sub(
        r"(?<![一二两三四五六七八九十第])([一二两三四五六七八九十]{1,3})\s*(厘米|公分|分米|毫米)",
        _conv_cn_unit,
        s,
    )

    # Shorthand "10*6*1厘米" / "10×6cm" -> convert all components in the shorthand group to mm
    def _conv_xyz3_cm(m: re.Match) -> str:
        factor = 100.0 if m.group(6).lower() in ("分米", "dm") else 10.0
        a, b, c = float(m.group(1)) * factor, float(m.group(3)) * factor, float(m.group(5)) * factor
        return f"{a:g}{m.group(2)}{b:g}{m.group(4)}{c:g}毫米"

    def _conv_xyz2_cm(m: re.Match) -> str:
        factor = 100.0 if m.group(4).lower() in ("分米", "dm") else 10.0
        a, b = float(m.group(1)) * factor, float(m.group(3)) * factor
        return f"{a:g}{m.group(2)}{b:g}毫米"

    s = re.sub(
        r"(\d+(?:\.\d+)?)\s*([*x×]|乘以?)\s*(\d+(?:\.\d+)?)\s*([*x×]|乘以?)\s*(\d+(?:\.\d+)?)\s*(厘米|公分|cm|分米|dm)(?![a-zA-Z])",
        _conv_xyz3_cm,
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"(\d+(?:\.\d+)?)\s*([*x×]|乘以?)\s*(\d+(?:\.\d+)?)\s*(厘米|公分|cm|分米|dm)(?![a-zA-Z])",
        _conv_xyz2_cm,
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"(\d+(?:\.\d+)?)\s*(?:厘米|公分|cm)(?![a-zA-Z])",
        lambda m: f"{float(m.group(1)) * 10.0:g}毫米",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"(\d+(?:\.\d+)?)\s*(?:分米|dm)(?![a-zA-Z])",
        lambda m: f"{float(m.group(1)) * 100.0:g}毫米",
        s,
        flags=re.IGNORECASE,
    )

    # Convert Chinese count numerals ("二十四个" after 齿数, "二十八齿", "八个直径6的通孔", "六个M4")
    def _conv_cn_cnt(m: re.Match) -> str:
        val = _cn_num_to_int(m.group(1))
        return f"{val}{m.group(2)}" if val is not None else m.group(0)

    s = re.sub(
        r"(?<=齿数)\s*([一二两三四五六七八九十]{1,3})\s*(个?)",
        lambda m: f"{_cn_num_to_int(m.group(1)) or m.group(1)}{m.group(2)}",
        s,
    )
    s = re.sub(
        r"(?<![一二两三四五六七八九十第周])([二两三四五六七八九十]{1,3})\s*(个(?=\s*(?:直径|外径|半径|[øØΦmM]\d|圆?通?孔|盲孔|沉头孔|安装孔|螺丝孔|小?孔|圆?洞|眼|齿|凸耳))|个?齿|处(?=\s*(?:孔|洞|槽)))",
        _conv_cn_cnt,
        s,
    )
    return s


def _check_unsupported_cad_request(raw: str, stage: str = "base") -> Optional[Dict[str, Any]]:
    """Honest out-of-scope detector: NEVER silently draw a fake box/pipe/gear when the user asks
    for springs, bevel/helical gears, freeform lofts, text engraving, or in-place dimension edits."""
    txt = (raw or "").strip()
    low = txt.lower()
    if not txt:
        return None

    # 1. Springs / Helical threads
    if any(k in low for k in ("弹簧", "螺旋线", "涡状线", "麻花钻", "攻真螺纹", "实体螺纹牙", "外螺纹牙", "螺旋槽")):
        return {
            "diagnosis": {
                "ok": False,
                "status": "unsupported",
                "stage": stage,
                "redirect_stage": "",
                "recognized_summary": "螺旋线 / 弹簧 / 实体螺纹扫描（需手动曲线建模）",
                "error_title": "暂不支持全自动生成螺旋弹簧或实体螺纹牙（绝不乱画假模型充数）",
                "error_detail": f"「{txt}」需要三维螺旋空间曲线扫描，当前离线参数化引擎仅针对规则机械拉伸/回转/孔槽/圆角特征做 100% 精确生成。",
                "how_to_fix": "请直接按下方为您生成的 SolidWorks 标准 3 步手动菜单路径绘制，20 秒即可完成！",
                "missing_fields": [],
                "quick_examples": [
                    "画一个外径24转弯半径45壁厚2的90度弯管",
                    "画一个直径40高60的圆柱",
                ],
            },
            "steps": [
                _enrich_step_card({
                    "step": 1,
                    "phase": "基准圆与螺旋线",
                    "title": "画底圆并生成三维螺旋线 (Helix/Spiral)",
                    "menu": "上视基准面画底圆 → 插入 → 曲线 → 螺旋线/涡状线",
                    "shortcut": "定螺距与圈数",
                    "detail": "在上视基准面以原点画弹簧中径圆，退出草图后点『插入 → 曲线 → 螺旋线/涡状线』，设置『螺距和圈数』（或高度和圈数）打勾。",
                }, "base"),
                _enrich_step_card({
                    "step": 2,
                    "phase": "圆形轮廓扫描",
                    "title": "开启「圆形轮廓扫描」一键生成弹簧实体",
                    "menu": "特征 → 扫描 (Swept Boss/Base) → 勾选『圆形轮廓』",
                    "shortcut": "无需单独画截面基准面",
                    "detail": "SolidWorks 2016+ 无需建垂直基准面：直接点『特征 → 扫描』，切到『圆形轮廓』填入钢丝线径，路径点选刚才的螺旋线打勾即成！",
                }, "add"),
            ],
        }

    # 2. Complex non-spur gears (bevel, helical, worm, rack)
    if any(k in low for k in ("斜齿轮", "锥齿轮", "伞齿轮", "人字齿", "蜗杆", "蜗轮", "齿条", "链轮")):
        return {
            "diagnosis": {
                "ok": False,
                "status": "unsupported",
                "stage": stage,
                "redirect_stage": "",
                "recognized_summary": "复杂空间啮合传动件（建议调取 SW 内置国标 Toolbox）",
                "error_title": "自动生成器仅支持标准「渐开线直齿轮」，斜齿/锥齿/蜗轮请直接调取内置国标库",
                "error_detail": f"「{txt}」涉及空间螺旋角或球面渐开线，为避免画出错误齿形误导加工，已拦截自动假模型。",
                "how_to_fix": "在 SolidWorks 右侧打开『设计库 → Toolbox → GB → 动力传动 → 齿轮』拖出即可生成 100% 国标啮合模型；若只需普通直齿轮，请改写『直齿轮』。",
                "missing_fields": [],
                "quick_examples": [
                    "画一个20个齿、模数4、齿宽厚16的直齿轮",
                ],
            },
            "steps": [
                _enrich_step_card({
                    "step": 1,
                    "phase": "调用国标 Toolbox",
                    "title": "从 SolidWorks 右侧设计库直接生成 GB 标准齿轮/蜗杆",
                    "menu": "右侧任务窗格『设计库』→ Toolbox → 现在插入 → GB → 动力传动 → 齿轮",
                    "shortcut": "右键『生成零件』防关联丢失",
                    "detail": "右键对应锥齿轮/斜齿轮图标选『生成零件』，在左侧面板填入模数、齿数、螺旋角/压力角与轴孔直径打勾，另存为独立 .SLDPRT 即可。",
                }, "base"),
            ],
        }

    # 3. Freeform lofts / organic surfaces / 3D text engraving
    is_text_engrave = any(k in low for k in ("刻字", "印字", "浮雕字", "包覆")) or bool(
        re.search(r"(?:刻|雕|印)[^，,。]{0,14}(?:字|logo|文字)", low)
    )
    is_freeform_loft = any(
        k in low
        for k in (
            "莫比乌斯", "汽车外壳", "车壳", "超跑", "鼠标外壳", "流线型", "空气动力学",
            "曲面放样", "放样曲面", "放样", "边界曲面", "自由曲面", "螺旋桨", "叶轮", "扭曲叶片",
        )
    )
    if is_text_engrave or is_freeform_loft:
        is_text = is_text_engrave
        return {
            "diagnosis": {
                "ok": False,
                "status": "unsupported",
                "stage": stage,
                "redirect_stage": "",
                "recognized_summary": "文字包覆雕刻" if is_text else "多截面放样 / 自由曲面造型",
                "error_title": "文字雕刻与自由放样曲面需在视口手动拾取字体/引导线，暂不支持纯口语盲画",
                "error_detail": f"「{txt}」属于{'表面文字雕刻（需排版字体位置）' if is_text else '自由曲面/放样造型（需多基准面截面与引导线控制）'}。",
                "how_to_fix": "请按下方生成的 SolidWorks 标准菜单步骤在窗口内手动操作。",
                "missing_fields": [],
                "quick_examples": [
                    "画一块长100宽60厚10的底板",
                    "在正中间上下打一个直径16的贯穿圆孔",
                ],
            },
            "steps": [
                _enrich_step_card({
                    "step": 1,
                    "phase": "文字包覆雕刻" if is_text else "多平面放样造型",
                    "title": "用『草图文字 + 包覆 (Wrap)』在平面或圆柱面刻字" if is_text else "建立平行基准面画多个截面并用『放样凸台 (Loft)』连接",
                    "menu": "草图 → 文字 (A) → 特征 → 包覆 (Wrap)" if is_text else "参考几何体 → 基准面 → 特征 → 放样凸台/基体",
                    "shortcut": "蚀雕=凹字 / 浮雕=凸字" if is_text else "对齐截面控制点防扭曲",
                    "detail": (
                        "在目标平面（或切平面）新建草图点『A 文字』输入内容调好字号，退出草图点『特征 → 包覆』，选蚀雕（凹入）或浮雕（凸出），填深度 0.8~1.5 mm 点选目标面打勾。"
                        if is_text else
                        "用『参考几何体 → 基准面』建 2~3 个间距平面，分别画闭合截面草图，点『特征 → 放样凸台/基体』依次点选各截面同一侧对应点即可。"
                    ),
                }, "modify" if is_text else "base"),
            ],
        }

    # 4. In-place edit of previous feature requested in Stage 2 incremental box
    has_edit_verb = bool(re.search(r"(?:改大|改小|改矮|改高|改宽|改窄|改薄|改厚|改成|修改|撤回|撤销|删掉上一步|重画上一步)", low))
    if stage == "incremental" and (
        has_edit_verb
        or (any(k in low for k in ("刚才那", "上一步", "上一个")) and any(e in low for e in ("改", "换", "删", "错", "不对")))
    ):
        return {
            "diagnosis": {
                "ok": False,
                "status": "unsupported",
                "stage": "incremental",
                "redirect_stage": "",
                "recognized_summary": "修改已有特征的历史尺寸",
                "error_title": "【下一步】输入框用于追加新特征；改上一步尺寸请点『↩ 撤销最后一步』重输",
                "error_detail": f"「{txt}」是在修改已生成特征的尺寸，直接叠加会在原零件上重复打孔或长出多余凸台。",
                "how_to_fix": "最快方法：① 点页面顶部的『↩ 撤销最后一步』删掉刚才那步，再用新尺寸执行一次；或 ② 在 SolidWorks 左侧特征树双击对应特征，直接双击蓝色尺寸数字修改并按 Ctrl+B 重建！",
                "missing_fields": [],
                "quick_examples": [
                    "在正中间上下打一个直径20的贯穿圆孔",
                    "把四个角倒成半径5的圆角",
                ],
            },
            "steps": [],
        }

    return None


def _split_main_and_parens(text: str) -> Tuple[str, str]:
    """Separate explanatory parentheticals '（...）' / '(...)' so remarks like '（顺着140方向）'
    or '（按原来80乘80方块的中心算）' never pollute primary dimensions, while remaining queryable."""
    parens = " ； ".join(re.findall(r"[（(]([^）)]*)[）)]", text or ""))
    main = re.sub(r"[（(][^）)]*[）)]", " ", text or "")
    # Also strip directional reference numbers like "顺着140长度方向" / "前后50宽方向" / "在80宽的侧壁" / "直径36那段"
    return main, parens


def _strip_reference_context_numbers(text: str) -> str:
    """Remove numbers that refer to an EXISTING part's face/segment rather than the NEW feature's own size."""
    s = text
    # e.g. "顺着140方向", "顺着150长度方向", "前后50宽方向", "前后40方向"
    s = re.sub(r"(?:顺着|沿着|沿|前后|左右|上下)\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?\s*(?:长度|宽度|厚度|高|长|宽|厚)?\s*方向", " ", s)
    # e.g. "在最右边那面80宽的侧壁", "右边那个80乘50的完整侧面上", "中间那片10毫米厚的竖腹板上", "那两条12毫米宽底板耳朵上"
    s = re.sub(r"(?:那面|那个|那块|那片|那圈|那两条|那段|原来)\s*\d+(?:\.\d+)?(?:\s*(?:乘|[*x×])\s*\d+(?:\.\d+)?)?\s*(?:毫米|mm)?\s*(?:宽|长|厚|高)?(?:的)?\s*(?:完整)?(?:侧壁|侧面|方块|底盘|大圆盘|竖腹板|腹板|翼板|底板耳朵|耳朵|方疙瘩|方凸台|平台|连杆板|板)", " ", s)
    # e.g. "在直径30那段细轴", "直径36那段轴", "中间50粗的大轴肩", "直径36那头", "上面那段直径28的圆柱外表面"
    s = re.sub(r"(?:在)?(?:上面那段)?(?:外径|直径)?\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?(?:粗)?(?:的)?(?:那段|那头|那截|圆柱外表面)(?:细轴|粗轴|大轴肩|轴肩|圆柱|轴)?", " ", s)
    # Strip explanatory/purpose/remainder tails so they never trigger spurious actions or pollute dimensions!
    s = re.sub(r"(?:留出|用来|(?:这样)?(?:刚好|正好)|(?:中间)?剩下一层|千万别|别伤到|别留)[^，,；;。]*", " ", s)
    s = re.sub(r"穿过[^，,；;。]{0,8}缝", " ", s)
    return s

def _extract_size_numbers(clean_text: str) -> List[float]:
    """Extract only actual geometric dimension numbers (excluding counts like '4个', angles like '45度',
    M-thread codes like 'M4', and shape/tooth counts like '20齿' / '6边形')."""
    s = clean_text or ""
    s = re.sub(r"\b[23][dD]\b", " ", s)
    s = re.sub(r"[mM]\s*\d+(?:\.\d+)?", " ", s)
    s = re.sub(r"\d+(?:\.\d+)?\s*(?:度|°)", " ", s)
    s = re.sub(r"\d+\s*(?:个|处|条|排|片|块|根|圈|道|瓣|层)(?!\s*(?:毫米|mm|厘米|cm|公分))", " ", s)
    s = re.sub(r"第\s*\d+", " ", s)
    s = re.sub(r"\d+\s*(?:个?齿|边形|棱柱|角星|角柱)", " ", s)
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]


def _lookup_gb_fastener(screw_m: float) -> Optional[Dict[str, Any]]:
    if screw_m <= 0:
        return None
    tag = f"M{screw_m:g}".upper()
    for row in FASTENER_CLEARANCE_TABLE:
        if str(row.get("size", "")).upper() == tag:
            return row
    return None


def _enrich_step_card(st: Dict[str, Any], default_op_type: str = "add") -> Dict[str, Any]:
    """Attach visual operation category (`op_type`, `op_badge`) and structured 3-part breakdown
    (`target_where`, `menu`, `key_params`) so every step card is instantly distinguishable."""
    phase = str(st.get("phase") or "")
    title = str(st.get("title") or "")
    menu = str(st.get("menu") or "")
    detail = str(st.get("detail") or "")
    combined = phase + " " + title + " " + menu

    if st.get("op_type"):
        op_type = st["op_type"]
    elif any(k in combined for k in ("圆角", "倒角", "斜角", "抽壳", "薄壁抽壳")):
        op_type = "modify"
    elif any(k in combined for k in ("切除", "孔", "槽", "窝", "扁位", "斜坡", "切半", "切平", "凹腔", "缺口")):
        op_type = "cut"
    elif "基体" in phase or default_op_type == "base":
        op_type = "base"
    else:
        op_type = default_op_type

    badge_map = {
        "base": "第1步基体 · 新建主轮廓",
        "add": "加材料 · 生长凸台/筋",
        "cut": "减材料 · 打孔/切槽",
        "modify": "边面修饰 · 圆角/倒角/抽壳",
    }

    # Extract concise "在哪画 / 选什么" from menu or detail
    target_where = "零件目标表面 / 基准面"
    for cand in (
        "前视基准面", "上视基准面", "右视基准面",
        "顶面外轮廓", "底面外轮廓", "外周四条角棱", "外周立着的竖直棱边", "内孔口边缘", "交界根部",
        "零件顶面", "零件底面", "右侧面", "左侧面", "正前侧面", "背面", "外圆柱周面", "轴端端面",
    ):
        if cand in (title + " " + menu + " " + detail):
            target_where = cand
            break
    if target_where == "零件目标表面 / 基准面":
        if "→" in menu:
            first_seg = menu.split("→")[0].strip()
            if any(k in first_seg for k in ("面", "棱", "边", "端")):
                target_where = first_seg

    return {
        **st,
        "op_type": op_type,
        "op_badge": badge_map.get(op_type, "建模工序"),
        "target_where": st.get("target_where") or target_where,
    }


_HAS_THICK_RE = re.compile(r"厚(?:度)?\s*\d|\d+\s*(?:毫米|mm)?厚")


def _extract_number(pattern: str, text: str, default: float) -> float:
    m = re.search(pattern, text, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return default


def _bdim(text: str, kw_pat: str, default: float = 0.0) -> float:
    """Bidirectional dimension extractor: matches '高度45mm', '板厚统一5mm', '拉个80毫米长', '1.5模的', '16的洞'."""
    m1 = re.search(
        rf"(?:{kw_pat})(?:度)?\s*(?:统一|都|各|均)?\s*(?:按|为|是|都?留|统一留|大概|约|=|:|：)?\s*[øØΦrRdDcC]?\s*(\d+(?:\.\d+)?)\s*(cm|厘米|公分|mm|毫米)?",
        text,
        re.IGNORECASE,
    )
    if m1:
        val = float(m1.group(1))
        unit = (m1.group(2) or "").lower()
        return val * 10.0 if unit in ("cm", "厘米", "公分") else val

    m2 = re.search(
        rf"(?<![深高长宽厚距离mMrRdDcCøØΦ\d.])(\d+(?:\.\d+)?)\s*(cm|厘米|公分|mm|毫米)?\s*(?:的)?\s*(?:{kw_pat})(?![a-zA-Z0-9])",
        text,
        re.IGNORECASE,
    )
    if m2:
        val = float(m2.group(1))
        unit = (m2.group(2) or "").lower()
        return val * 10.0 if unit in ("cm", "厘米", "公分") else val
    return default


def _parse_xyz_shorthand(text: str) -> Optional[Tuple[float, float, Optional[float]]]:
    """Match '120*60*12', '120×60×12', '120乘60乘12', or '80乘80'."""
    m3 = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:[*x×]|乘以?)\s*(\d+(?:\.\d+)?)\s*(?:[*x×]|乘以?)\s*(\d+(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    )
    if m3:
        return float(m3.group(1)), float(m3.group(2)), float(m3.group(3))
    m2 = re.search(r"(\d+(?:\.\d+)?)\s*(?:[*x×]|乘以?)\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if m2:
        return float(m2.group(1)), float(m2.group(2)), None
    return None


def _extract_explicit_axis_dims(text: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Extract axis-qualified dimensions ('左右长/宽 64', '前后长/宽/厚 20', '上下高/往上升高 40') -> (X, Z, Y)."""
    dx = dz = dy = None
    mx = re.search(r"左右(?:总)?(?:也是)?\s*(?:长|宽|厚)?\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?(?:长|宽|厚)?", text)
    if mx and not any(k in text[max(0, mx.start()-4):mx.end()+4] for k in ("离左右", "偏离", "间距", "各")):
        dx = float(mx.group(1))
    mz = re.search(r"前后(?:顺着[^，,]*?方向)?(?:总)?(?:也是)?\s*(?:长|宽|厚)?\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?(?:长|宽|厚)?", text)
    if mz and not any(k in text[max(0, mz.start()-4):mz.end()+4] for k in ("离前后", "相距", "间距", "各")):
        dz = float(mz.group(1))
    my = re.search(r"(?:上下(?:总)?高|往上升高?|往上长出?高?)\s*(\d+(?:\.\d+)?)", text)
    if my:
        dy = float(my.group(1))
    return dx, dz, dy


_BASE_SOLID_NOUNS = (
    "球", "半球", "钢珠", "珠子", "圆珠", "圆锥", "圆台", "锥", "漏斗", "圆环", "甜甜圈", "o型圈", "胶圈",
    "圆柱", "圆棒", "圆杆", "圆棍", "柱子", "圆饼", "圆盘", "圆管", "钢管", "碳管", "铝管", "铜管", "管子", "圆筒", "套筒", "主管", "轮毂", "转盘",
    "正方体", "立方体", "方块", "方铁块", "方柱", "长方体", "长方板", "扁平钢板", "钢板", "铝板",
    "底板", "垫板", "垫座", "滑板", "板子", "板", "底座", "台子", "叉头", "毛坯", "阀块", "分流块", "块",
    "六角", "六边形", "六棱柱", "螺母", "八角", "八棱柱", "五边形", "三棱柱", "多边形", "多棱柱",
    "五角星", "六角星", "星形", "齿轮", "直齿轮", "正齿轮", "直齿", "齿盘",
    "哑铃", "葫芦", "阶梯轴", "传动轴", "阶梯圆轴", "定位轴肩",
    "弯管", "十字", "工字", "h型", "h形", "u型", "u形", "凹槽", "槽钢",
    "t型", "t形", "t字", "丁字", "l型", "l形", "角铁", "角码", "直角支架", "直角L", "直角铝件", "支架", "安装架",
    "梯形", "燕尾", "楔形", "斜坡块", "三角块", "半圆柱", "拱门", "拱形", "d型轴",
    "法兰", "端盖", "轴套", "夹持座", "外壳", "盒子", "盒盖", "收纳盒", "壳体", "防护壳",
    "轮坯", "皮带轮", "带轮", "工作台", "转台", "连杆", "摇臂", "曲柄", "拨叉", "散热器",
)

_ACTION_VERBS = (
    "磨成", "磨个", "磨圆", "磨一圈", "磨一个", "倒成", "倒个", "倒一圈", "倒一个", "倒圆", "倒角",
    "修圆", "弄圆", "搞圆", "变圆",
    "削出", "削一圈", "削一个", "削个", "削成", "削掉", "削平",
    "掀开", "抽壳", "掏空", "挖空", "掏一个", "掏个", "浅浅掏", "浅掏", "掏一圈", "掏穿",
    "捅穿", "打穿", "打通", "打一个", "打个", "打4", "打5", "打6", "打8", "打3", "打2", "均匀打", "均匀排", "均布打", "各打", "各开", "一字排开打", "对穿",
    "钻一个", "钻个", "钻一条", "钻压力", "往里钻", "往上钻", "往下钻",
    "挖一条", "挖一个", "挖个", "挖掉", "挖穿", "挖宽",
    "铣一个", "铣个", "铣一条", "铣出", "铣穿", "往下铣",
    "切掉", "切一个", "切个", "切穿", "切宽", "切出", "切通", "拉一条", "拉通", "车一圈", "车掉", "车个", "车出", "啃进去",
    "开一排", "开两条", "开一条", "开个", "开一个", "开槽", "扩一圈", "扩一个", "扩直径",
    "往上立", "立起", "立一根", "立一块", "一直立", "长出一根", "长出一个", "长出一段", "长出一块", "长出4", "长出", "往上长",
    "鼓出来", "鼓起", "凸出一圈", "凸出", "接出去", "接一根", "接一段",
    "加一块", "加一个", "加两块", "加厚", "加外径", "各焊", "各贴", "连着",
)

_INCREMENTAL_KEYWORDS = _ACTION_VERBS + (
    "圆角", "斜角", "去毛刺", "通孔", "盲孔", "盲坑", "沉头孔", "台阶沉孔", "沉孔", "安装眼", "圆洞", "销轴孔", "顶杆孔", "侧锁孔",
    "腰型孔", "腰形孔", "腰型通孔", "腰型槽", "腰形减重", "腰形长圆", "长圆孔", "长圆槽", "跑道孔",
    "键槽", "平键槽", "皮带槽", "v型槽", "v带槽", "v槽", "环形油槽", "油槽", "密封槽", "减重槽", "减重底槽", "燕尾槽", "倒t型卡槽",
    "散热缝", "散热槽", "散热深槽", "百叶", "方缺口", "出线缺口", "u型通槽", "开口缝", "夹紧缝", "扳手", "扁位",
    "半球窝", "球窝", "浅圆坑", "圆坑", "方形凹坑", "止口", "加强筋", "三角筋", "筋板", "肋板",
    "轮毂", "凸台", "方柱墩子", "墩子", "耳朵", "凸耳", "螺丝柱",
)


def _clause_has_executable_intent(c: str) -> bool:
    """Return True if clause already contains a concrete CAD base solid or modifier action."""
    c_str = c.strip()
    c_clean = _strip_reference_context_numbers(c_str)
    if any(v in c_clean for v in _ACTION_VERBS) or bool(
        re.search(r"(?:打|钻|挖|切|铣|开|掏|扩|车)\s*(?:直径|外径|半径|宽|长|深|[øØΦmM]\s*\d|\d)", c_clean)
    ):
        return True
    # Target/location preambles ("把皮带轮最外圈...大圆边", "把整个长方体阀块...12条外直棱", "在底下那个大圆盘上...", "回到...耳朵上")
    if c_str.startswith(("把", "在", "回到", "转到", "翻到", "翻回", "顺着", "沿着", "绕着")):
        if not any(k in c_clean for k in ("圆角", "倒角", "斜角", "抽壳", "掏空", "加强筋", "键槽", "燕尾槽", "倒t型")):
            return False
        if any(loc_tail in c_str for loc_tail in ("的位置", "扇形块上", "正中心", "实心区", "外表面", "那一圈", "分度圆")):
            return False
    if any(k in c_clean for k in ("圆角", "倒角", "斜角", "抽壳", "掏空", "加强筋", "键槽", "腰型", "腰形", "燕尾槽", "倒t型")):
        return True
    if any(b in c_clean for b in _BASE_SOLID_NOUNS) and bool(re.search(r"\d", c_clean)):
        return True
    return False


def _is_pure_incremental_clause(clause: str) -> bool:
    """Return True if a single clause is clearly an incremental modifier/cut on an existing model."""
    c = clause.strip()
    if any(c.startswith(p) for p in (
        "在当前", "把当前", "把零件", "把立着", "把底面", "把底座", "把上面", "把左右",
        "从顶", "从最顶", "从底", "从右", "从左", "在顶", "在圆饼顶", "在底", "在叉头",
        "在正中", "正中间", "左右两", "外边四", "四个角", "底板四", "绕着中心", "绕中心",
        "顶底一圈", "沿前后", "沿左右", "顺着前后", "顺着半球", "在内孔", "在外圆",
        "粗圆柱和", "中间50", "在它一头", "另一头", "在直径", "左边那条", "在右边", "在最右边", "顶盖",
    )):
        return True
    has_inc = any(k in c for k in _INCREMENTAL_KEYWORDS)
    has_base_start = any(k in c for k in ("画一个", "画个", "画一块", "先搞", "先画", "先整", "一口气", "给我拉", "给我画", "帮我画", "帮我直接画", "新建"))
    if has_inc and not has_base_start:
        if any(k in c for k in ("圆角", "倒圆", "磨圆", "倒角", "斜角", "抽壳", "掏空", "切掉", "削掉", "削平", "键槽", "腰型", "跑道", "加强筋", "三角筋", "v型槽", "皮带槽", "半球窝", "球窝", "燕尾槽")):
            return True
        if any(k in c for k in ("洞", "孔", "眼", "槽", "坑", "缝", "缺口")) and not any(b in c for b in ("底板", "垫板", "钢板", "法兰", "支架", "螺母", "齿轮", "盒子", "外壳", "漏斗", "支撑梁", "工字", "端盖", "皮带轮")):
            return True
    return False


_CONTINUATION_PREFIX_RE = re.compile(
    r"^(?:每[个条片块处根圈道]|单[个条片块处]|相邻|其中|孔心|圆心|槽心|槽的?中心|两个?孔心|四个?孔心|"
    r"两条槽|左右两个孔|左右两个半圆|前后两个半圆|正中间一条|左右各\d+条|中间那个孔|最中间第?\d*条?|"
    r"分布圆|分度圆|节圆|壁厚|四周留|四周侧壁|锥斗|厚度|齿宽|竖板高|竖直板高|竖直高|"
    r"通孔直径|先用直径|从右侧面往里扩|顶面往下扩|顶面这[0-9一二三四五六七八九十两]*个孔口|再从[^，,]{0,12}扩|再在[^，,]{0,12}扩|"
    r"从顶面一直往下切深|从顶面往下钻深|从孔壁往里|往里钻深|钻深\s*\d|槽底|里面槽底|里面的?平槽顶|"
    r"环槽内径|外径\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?\s*[（(]|上下两面各往里掏深|(?:中间)?剩下一层|"
    r"转弯半径|弯曲半径|左段|中段|右段|第一段|第二段|第三段|上底|下底|顶上大口|底下小口|"
    r"顶面往里|顶边往里|左边侧面往下|右边侧面往下|斜着一刀|削完|顺着轴往里|"
    r"一直穿|全部打穿|全部切穿|直接切通|直接打穿|直接切穿|直接打通|直接贯通|全切穿|全打穿|两片耳朵都穿|两边都穿|上下全贯通|前后彻底贯通|前后方向完全切通|"
    r"深度?\s*\d|离两边|孔心距|"
    r"(?:这样)?(?:刚好|正好)|千万别|别伤到|别切到|别留|用来|"
    r"留出|算上|整根|零件总|截面总高|上下两块横翼板|正中间竖着连起来|由横竖两条)"
)


def _split_compound_clauses(desc: str) -> List[str]:
    """Split a messy colloquial paragraph into atomic CAD operation clauses while keeping
    location preambles, multi-phrase dimension specs, and counterbore tails attached."""
    normalized = desc or ""
    # Preserve colons after structural intro headers or before parameter specs!
    normalized = re.sub(r"^([^：:\d]{2,28})[：:]\s*", r"\1 ", normalized)
    normalized = re.sub(r"[：:]\s*(?=(?:先用直径|四个孔心|孔心离|通孔直径|贴着|正中间一条|槽宽|环槽内径))", "，", normalized)
    normalized = re.sub(r"——\s*", "，", normalized)
    normalized = re.sub(r"\s*且(?=.{0,18}(?:倒|磨|削)[一圈个]*[rRcC\d])", "，", normalized)
    normalized = re.sub(r"、(?=(?:最顶|最底|内孔|孔口|外圆|止口|顶上|底板)[^，,；;。]{1,25}(?:削|倒|磨))", "，", normalized)
    normalized = re.sub(r"[，,]\s*(另一头|另一端)", r"；\1", normalized)
    normalized = re.sub(r"(?:^|[，,；;。]\s*)再(转到|回到|翻到|翻回)", r"；\1", normalized)
    normalized = re.sub(r"\s*顺手(?=在)", "，", normalized)

    # Keep counterbore tails ('并在顶面扩...', '再从顶面...扩...', '再在右侧面孔口扩...') attached to the hole clause!
    normalized = re.sub(
        r"[，,]\s*(?=(?:顺便|再)?(?:在|从)[^，,]{0,16}(?:顶面|右侧面|左侧面|孔口|窗口外圈|耳朵顶面)[^，,]{0,10}(?:各)?(?:浅)?(?:扩|掏)一?[个圈]?)",
        " ",
        normalized,
    )

    raw_parts = re.split(
        r"[，,；;。！!：:\n]+|\s*(?:然后|接着|随后|再从(?!.{0,14}扩)|再在(?!.{0,16}扩)|再把|最后(?!边))\s*",
        normalized,
    )

    clauses: List[str] = []
    for raw in raw_parts:
        s = raw.strip()
        if not s:
            continue
        if not clauses:
            clauses.append(s)
            continue

        prev = clauses[-1]
        prev_main, _ = _split_main_and_parens(prev)

        # 1. Unified multi-phrase base introducers (keep base part's own dimension clauses attached to clauses[0]!)
        c0_low = clauses[0].lower()
        has_inc_cut_or_mod = any(
            k in s
            for k in (
                "打孔", "打个", "打一个", "打4", "打6", "打8", "钻", "捅穿", "挖", "铣", "切掉", "切穿",
                "圆角", "倒角", "斜角", "抽壳", "键槽", "腰型", "加强筋", "三角筋",
            )
        )
        if ("漏斗" in clauses[0]) and any(k in s for k in ("大口", "小口", "上口", "下口", "锥斗", "翻出", "平法兰边", "出料", "细管", "直管", "掏空", "壁厚", "整体壁厚")):
            clauses[-1] = prev + "，" + s
            continue
        if ("哑铃" in clauses[0]) and len(clauses) == 1 and any(k in s for k in ("中间", "握把", "两头", "两端", "圆饼", "圆杆", "配重块", "总长")) and not any(
            k in s for k in ("斜角", "倒角", "圆角", "磨", "削")
        ):
            clauses[-1] = prev + "，" + s
            continue
        if ("阶梯" in clauses[0]) and len(clauses) == 1 and any(k in s for k in ("左头", "右头", "左段", "中段", "右段", "两头", "两端", "中间", "粗段", "轴肩", "轴颈", "总长")) and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if ("工字" in clauses[0] or "h型" in c0_low) and len(clauses) == 1 and any(k in s for k in ("截面总高", "总高", "横翼板", "翼缘", "翼板", "腹板", "总长")) and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if ("十字" in clauses[0]) and len(clauses) == 1 and any(
            k in s for k in ("底盘", "十字交叉", "跨度", "臂宽", "臂展", "板厚")
        ) and "卡槽" not in s and "t型" not in s.lower() and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if any(k in c0_low for k in ("l型", "直角l", "角码", "角铁", "直角支架", "直角铝件")) and len(clauses) == 1 and any(
            k in s for k in ("水平底板", "往上立起一块", "竖直电机安装板", "底边", "立起来", "两边外", "宽度", "板厚", "板壁厚", "宽", "厚", "高")
        ) and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if any(k in c0_low for k in ("u型", "u形", "槽钢", "铝槽", "t型", "t形", "t字", "丁字")) and len(clauses) == 1 and any(
            k in s for k in ("顶上横梁", "总宽", "外宽", "总高", "立边", "板厚", "槽壁厚", "壁厚", "往里拉伸", "拉个", "总长")
        ) and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if any(k in clauses[0] for k in ("齿轮", "直齿", "正齿")) and len(clauses) == 1 and any(
            k in s for k in ("模数", "模的", "齿数", "齿", "齿宽", "厚度", "厚")
        ) and not has_inc_cut_or_mod and "轮毂" not in s:
            clauses[-1] = prev + "，" + s
            continue
        if any(k in clauses[0] for k in ("圆台", "圆锥")) and len(clauses) == 1 and any(
            k in s for k in ("底下大圆", "顶上小圆", "大圆", "小圆", "上底", "下底", "高度", "高")
        ) and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if any(k in clauses[0] for k in ("法兰", "端盖")) and len(clauses) == 1 and any(
            k in s for k in ("大圆盘", "外径", "同心凸台", "凸起", "正中间再留", "留个")
        ) and not any(k in s for k in ("分度圆", "节圆", "均布", "四角", "圆角", "倒角", "键槽")):
            clauses[-1] = prev + "，" + s
            continue
        if any(k in clauses[0] for k in ("管", "轴套", "圆棒", "定位销", "圆柱")) and len(clauses) == 1 and any(
            k in s for k in ("外径", "外头", "内径", "内孔", "里头", "壁厚", "拉个", "截成", "总长", "直径", "高")
        ) and not has_inc_cut_or_mod:
            clauses[-1] = prev + "，" + s
            continue
        if len(clauses) == 1 and not has_inc_cut_or_mod and re.match(
            r"^(?:长|宽|高|厚|直径|外径|内径|半径|板厚|壁厚|总长|总宽|总高|底面|\d+(?:\.\d+)?\s*(?:毫米|mm)?(?:长|宽|高|厚|的底面))",
            s,
        ):
            clauses[-1] = prev + "，" + s
            continue
        if ("摇臂" in clauses[0] or "连杆" in clauses[0]) and len(clauses) == 1 and any(
            k in s for k in ("大圆筒", "平板连杆", "一直往右伸", "小头外径", "两头中心距", "圆筒高", "中间连板", "连板厚")
        ):
            clauses[-1] = prev + "，" + s
            continue
        if ("V带槽" in prev or "梯形V" in prev or "燕尾槽" in prev or "倒T型卡槽" in prev or "螺丝柱" in prev) and any(
            k in s for k in ("往里车深", "槽底", "切深", "平槽顶", "两边斜着", "紧接着对称加宽", "自攻螺丝盲孔")
        ):
            clauses[-1] = prev + "，" + s
            continue

        # 2. If previous clause is purely a location/orientation preamble without an executable feature yet, attach forward!
        if not _clause_has_executable_intent(prev_main):
            clauses[-1] = prev + "，" + s
            continue

        # 3. If previous clause introduced a fillet/chamfer/shell without its numeric size yet (e.g. "把四条竖棱都磨圆" + "搞成半径10的圆角")
        if any(k in prev_main for k in ("磨圆", "倒圆", "圆角", "倒角", "斜角", "掏空", "抽壳")) and not re.search(r"\d", _strip_reference_context_numbers(prev_main)):
            if any(k in s for k in ("半径", "圆角", "倒角", "斜角", "壁厚", "肉厚", "留")) or re.match(r"^(?:搞成|做成|磨成|倒成)", s):
                clauses[-1] = prev + "，" + s
                continue

        # 4. If previous clause introduced a cylinder/box boss without height yet ("立一根粗圆柱，外径76" + "从底盘顶面再往上长34高")
        if any(k in prev_main for k in ("立一根", "立一块", "长出一根", "鼓出来", "接出去", "接一根")) and not re.search(r"(?:高|长|凸出)\s*\d|\d+\s*(?:毫米|mm)?(?:高|长)", _strip_reference_context_numbers(prev_main)):
            if re.search(r"^(?:外径|直径|宽|长|高|从.*顶面.*往上(?:长|高))\s*\d", s) and not any(k in s for k in ("孔", "洞", "圆角", "斜角", "槽")):
                clauses[-1] = prev + "，" + s
                continue

        # 5. Explicit parameter / spacing / termination continuations (never swallow a new location/action opener backward!)
        is_new_opener = bool(
            re.match(r"^(?:在|回到|转到|翻到|翻回|把|从(?!顶面一直往下切深|顶面往下钻深|右侧面往里扩|孔壁往里)|顺着(?!轴往里)|沿着|绕着|紧贴|围着)", s)
        ) or any(v in s for v in _ACTION_VERBS) or any(k in s for k in ("圆角", "倒角", "斜角", "掏空", "抽壳"))

        is_param_cont = (
            bool(_CONTINUATION_PREFIX_RE.match(s))
            or bool(re.search(r"方向(?:直接|全|全部|完全)?(?:切通|切穿|打穿|贯通)$", s))
            or (
                not is_new_opener
                and not re.search(r"\d", s)
                and not any(k in s for k in ("切掉下半", "切掉上半", "做成平底", "左半部分", "右半部分"))
            )
            or (not is_new_opener and not any(k in s for k in _INCREMENTAL_KEYWORDS) and not any(k in s for k in _BASE_SOLID_NOUNS))
        )

        # 6. Classic atomic composite templates when clause 0 explicitly requested them
        prev0 = clauses[0]
        is_atomic_composite_tail = (
            (
                ("L型" in prev0 or "l型" in prev0 or "直角支架" in prev0)
                and len(clauses) == 1
                and ("加强筋" in s)
                and not any(k in s for k in ("两侧", "两块", "最外侧", "各焊", "各贴"))
            )
            or (("外壳" in prev0 or "盒子" in prev0) and ("掏空" in s or "抽壳" in s) and len(clauses) <= 2 and "掀开" not in s)
            or (("阶梯" in prev0) and "端盖" not in prev0 and "法兰" not in prev0 and any(k in s for k in ("左段", "中段", "右段", "两端")))
        )

        if is_param_cont or is_atomic_composite_tail:
            clauses[-1] = prev + "，" + s
        else:
            clauses.append(s)

    return clauses


def _extract_relative_anchors(text: str) -> Dict[str, Any]:
    """Extract human relative positioning rules ('离左边外侧30', '离底面高42', '离最顶面往下20',
    '左右两头各...离边缘20', '前后对称...相距34') resolved at runtime against live 3D solid bounds."""
    anchors: Dict[str, Any] = {}

    m_left = re.search(r"离(?:板子|零件)?(?:最)?左(?:边|侧|头)?(?:外侧|外头|边缘|边)?\s*(\d+(?:\.\d+)?)", text)
    if m_left:
        anchors["x_from_left"] = float(m_left.group(1))

    m_right = re.search(r"离(?:板子|零件)?(?:最)?右(?:边|侧|头)?(?:外侧|外头|边缘|边)?\s*(\d+(?:\.\d+)?)", text)
    if m_right:
        anchors["x_from_right"] = float(m_right.group(1))

    m_sym_lr = re.search(r"离左右(?:最)?(?:外头|两侧|外侧|外边|两边|边缘|边)*(?:都是|各是|各为|各)?\s*(\d+(?:\.\d+)?)", text)
    if m_sym_lr:
        anchors["sym_x_margin"] = float(m_sym_lr.group(1))

    m_sym_fb = re.search(r"离前后(?:最)?(?:两端|两侧|外侧|外边|两边|边缘|边)*(?:都是|各是|各为|各)?\s*(\d+(?:\.\d+)?)", text)
    if m_sym_fb:
        anchors["sym_z_margin"] = float(m_sym_fb.group(1))

    m_sym_both = re.search(
        r"(?:孔心)?(?:离|距)(?:两边|四周|外边|侧边|外沿|边沿)(?:外沿|边沿|边缘|边|距离)*(?:都是|统一|各是|各为|为|是)?\s*(\d+(?:\.\d+)?)",
        text,
    )
    if m_sym_both:
        v_mg = float(m_sym_both.group(1))
        anchors.setdefault("sym_x_margin", v_mg)
        anchors.setdefault("sym_z_margin", v_mg)

    m_bot_rng = re.search(r"离(?:最底下|最)?底面(?:高|往上)?\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?(?:到|至|~|-)\s*(\d+(?:\.\d+)?)", text)
    if m_bot_rng:
        anchors["y_from_bottom"] = (float(m_bot_rng.group(1)) + float(m_bot_rng.group(2))) / 2.0
    else:
        m_bot = re.search(r"离(?:最底下|最)?底面(?:同样)?(?:高|往上)?\s*(\d+(?:\.\d+)?)", text)
        if m_bot:
            anchors["y_from_bottom"] = float(m_bot.group(1))

    m_off_center_r = re.search(r"从正中心往右偏\s*(\d+(?:\.\d+)?)", text)
    if m_off_center_r:
        anchors["x_offset_center"] = float(m_off_center_r.group(1))
    m_off_center_l = re.search(r"从正中心往左偏\s*(\d+(?:\.\d+)?)", text)
    if m_off_center_l:
        anchors["x_offset_center"] = -float(m_off_center_l.group(1))

    m_lr_sym_off = re.search(r"左右(?:对称)?偏离中线各\s*(\d+(?:\.\d+)?)|左右对称离中心各\s*(\d+(?:\.\d+)?)", text)
    if m_lr_sym_off:
        v_off = float(m_lr_sym_off.group(1) or m_lr_sym_off.group(2))
        anchors["sym_x_spacing"] = v_off * 2.0

    m_boss_target = "left_boss" if any(k in text for k in ("左边大头圆筒", "左边大圆筒", "大头圆筒正中心")) else (
        "right_boss" if any(k in text for k in ("右边小头圆筒", "右边小圆筒", "小头圆筒正中心")) else ""
    )
    if m_boss_target:
        anchors["boss_center"] = m_boss_target

    m_from_big_end = re.search(r"离(?:左边)?大头(?:圆筒)?中心往右\s*(\d+(?:\.\d+)?)(?:\s*(?:毫米|mm)?(?:和|到|与)\s*(\d+(?:\.\d+)?))?", text)
    if m_from_big_end:
        if m_from_big_end.group(2):
            anchors["x_from_left_boss"] = (float(m_from_big_end.group(1)) + float(m_from_big_end.group(2))) / 2.0
        else:
            anchors["x_from_left_boss"] = float(m_from_big_end.group(1))

    m_from_back_rng = re.search(r"离最背面\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?和\s*(\d+(?:\.\d+)?)", text)
    if m_from_back_rng:
        # Center of two semicircle centers from rear face (zmin) + radius? No, midpoint of semicircle centers IS the slot center!
        anchors["z_from_back"] = (float(m_from_back_rng.group(1)) + float(m_from_back_rng.group(2))) / 2.0

    m_top = re.search(r"离(?:最)?顶面(?:往下|向下|下)?\s*(\d+(?:\.\d+)?)", text)
    if m_top:
        anchors["y_from_top"] = float(m_top.group(1))

    m_front = re.search(r"离(?:最)?前(?:面|边|端)(?:边缘|边|往后)?\s*(\d+(?:\.\d+)?)", text)
    if m_front:
        anchors["z_from_front"] = float(m_front.group(1))

    m_back = re.search(r"离(?:最)?后(?:面|边|端)(?:边缘|边|往前)?\s*(\d+(?:\.\d+)?)", text)
    if m_back:
        anchors["z_from_back"] = float(m_back.group(1))

    m_fb_span = re.search(r"(?:前后|两条槽中心前后|两孔前后)(?:对称)?(?:相距|间距|中心距)\s*(\d+(?:\.\d+)?)", text)
    if m_fb_span:
        anchors["sym_z_spacing"] = float(m_fb_span.group(1))

    m_lr_span = re.search(r"(?:左右|两孔左右)(?:对称)?(?:相距|间距|中心距)\s*(\d+(?:\.\d+)?)", text)
    if m_lr_span:
        anchors["sym_x_spacing"] = float(m_lr_span.group(1))

    # Target cylindrical segment or specific hole diameter hint: e.g. "在直径30那段细轴", "中间那个Ø26大孔"
    m_seg_d = re.search(r"(?:外径|直径|[øØΦ])\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?(?:那段|那头|那截)", text)
    if not m_seg_d:
        m_seg_d = re.search(r"那个\s*(?:直径|[øØΦ])?\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?\s*(?:的)?(?:大孔|小孔|圆孔|通孔|盲孔|孔)", text)
    if m_seg_d:
        anchors["target_segment_d"] = float(m_seg_d.group(1))

    return anchors


def _parse_single_incremental_clause(desc: str, prev_end_pos: str = "") -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Parse ONE atomic incremental clause into (op_cfg, steps, used_end_pos)."""
    raw_main, paren_txt = _split_main_and_parens(desc)
    clean_main = _strip_reference_context_numbers(raw_main)
    low = clean_main.lower()
    full_low = desc.lower()

    anchors = _extract_relative_anchors(desc)
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", low)]
    first_num = nums[0] if nums else 16.0
    xyz = _parse_xyz_shorthand(clean_main)

    m_screw = re.search(r"m(\d+(?:\.\d+)?)", low)
    screw_m = float(m_screw.group(1)) if m_screw else 0.0
    screw_d = round(screw_m + 0.5, 1) if screw_m > 0 else 0.0

    explicit_r = _bdim(clean_main, r"半球窝半径|球窝半径|球?半径", 0.0)
    if explicit_r <= 0 and "圆角" not in clean_main:
        explicit_r = _extract_number(r"(?:^|[^\u4e00-\u9fa5a-zA-Z])[rR]\s*(\d+(?:\.\d+)?)", clean_main, 0.0)

    # Careful not to mistake PCD ("在Ø60的圆周上" / "按Ø68的节圆" / "沿着Ø72的分度圆" / "直径84mm的圆圈") or counterbore for hole diameter!
    pcd = _bdim(desc, r"分度圆直径|分布圆直径|节圆直径|绕着中心直径|绕中心直径|一圈直径", 0.0)
    if pcd <= 0:
        m_pcd_pre = re.search(
            r"(?:直径|[øØΦ])\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?\s*的?\s*(?:分度圆|分布圆|节圆|圆周|圆圈)",
            desc,
        )
        if m_pcd_pre:
            pcd = float(m_pcd_pre.group(1))
    if pcd <= 0:
        m_pcd_post = re.search(
            r"(?:分度圆|分布圆|节圆)\s*(?:直径)?\s*[øØΦ]?\s*(\d+(?:\.\d+)?)",
            desc,
        )
        if m_pcd_post:
            pcd = float(m_pcd_post.group(1))
    if pcd <= 0:
        m_pcd2 = re.search(r"(?:绕着?(?:正中间|中心)|沿着?).*?(?:直径|[øØΦ])\s*(\d+(?:\.\d+)?)\s*(?:毫米|mm)?(?:的那一圈|的分度圆|的圆周|的圆圈)", desc)
        if m_pcd2:
            pcd = float(m_pcd2.group(1))
    if pcd <= 0:
        pcd_r = _bdim(desc, r"分度圆半径|分布圆半径|节圆半径", 0.0)
        if pcd_r <= 0:
            m_rad_c = re.search(r"孔心离.*?中心(?:都是|各是|为|是)?\s*(\d+(?:\.\d+)?)", desc)
            if m_rad_c:
                pcd_r = float(m_rad_c.group(1))
        if pcd_r > 0:
            pcd = pcd_r * 2.0

    hole_text = re.sub(
        r"(?:绕着?(?:正中间|中心)?|沿着?|在|按)?[^，,打钻排开均]{0,10}?(?:直径|半径|[øØΦ])\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?\s*的?\s*(?:分度圆|分布圆|节圆|圆周|圆圈|那一圈)",
        " ",
        clean_main,
    )
    hole_text = re.sub(
        r"(?:分度圆|分布圆|节圆)\s*(?:直径|半径)?\s*[øØΦ]?\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?",
        " ",
        hole_text,
    )
    hole_text = re.sub(r"(?:并在|顺便在|再在|再从|顶面这[0-9一二三四五六七八九十两]*个孔口)[^，,]*?(?:扩|浅掏)[^，,]*", " ", hole_text)
    # Strip existing-hole reference like "中间那个Ø26大孔的上口边缘" when chamfering/filleting
    if any(k in clean_main for k in ("倒角", "斜角", "圆角")) or re.search(r"[cCrR]\s*\d", clean_main):
        hole_text = re.sub(r"那个\s*[øØΦ]?\s*\d+(?:\.\d+)?\s*(?:大孔|小孔|圆孔|孔)", " ", hole_text)
    explicit_d = (
        _extract_number(r"[øØΦ]\s*(\d+(?:\.\d+)?)", hole_text, 0.0)
        or _bdim(hole_text, r"通孔直径|盲孔直径|内孔直径|先用直径|每个孔直径|外径|直径|孔径|大径|圆通孔|通孔|盲孔|盲坑|内孔|轴孔|主轴孔|轴承大孔|轴承孔|销轴孔|顶杆孔|侧锁孔|安装孔|螺丝孔|安装眼儿?|圆洞|浅圆坑|圆坑|洞|孔|眼儿?|圆筒|圆台轮毂|中间圆台|环台|圆柱杆|粗圆柱|圆柱|柱子|圆盘|法兰", 0.0)
    )
    diam = explicit_d if explicit_d > 0 else (explicit_r * 2.0 if explicit_r > 0 else (screw_d if screw_d > 0 else first_num))

    inner_d = _bdim(clean_main, r"内径|内圈直径|内圈|小孔直径", 0.0)

    # Directional slot / box dimensions ("前后长40、左右宽4", "左右宽26、往下深42", "宽16高12")
    ax_dx, ax_dz, ax_dy = _extract_explicit_axis_dims(clean_main)
    fb_len = _bdim(clean_main, r"前后长|前后宽|前后厚", 0.0) or (ax_dz or 0.0)
    lr_wid = _bdim(clean_main, r"左右宽|左右长", 0.0) or (ax_dx or 0.0)
    thick_src = re.sub(r"(?:前后|左右)\s*(?:也是)?\s*(?:厚\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:毫米|mm)?厚)", " ", clean_main)
    length = ax_dx if ax_dx else (xyz[0] if xyz else (fb_len if fb_len > 0 and lr_wid <= 0 else _bdim(clean_main, r"总长|槽长|长度|长|边长", 50.0)))
    width = ax_dz if ax_dz else (xyz[1] if xyz else (lr_wid if lr_wid > 0 and not ax_dx else _bdim(clean_main, r"总宽|槽宽|口宽|宽度|宽", length if ("正方" in clean_main or "方底座" in clean_main) else 24.0)))
    height = ax_dy if ax_dy else ((xyz[2] if (xyz and xyz[2] is not None) else 0.0) or _bdim(clean_main, r"往上升高|往上长|往上高|往外凸出|凸出|总高|高度|高|伸出|长出|立起|长", 25.0))
    thickness = (xyz[2] if (xyz and xyz[2] is not None) else 0.0) or _bdim(thick_src, r"壁厚|肉厚|厚度|厚|留", 8.0)
    depth = _bdim(hole_text, r"往下切深|往下掏深|往里钻深|往里车深|往里掏深|往下深|往孔外深|往里啃进去大概|往里深|往下算深|掏深|钻深|切深|孔深|槽深|深度|深|切入|挖深", 0.0)
    if any(k in hole_text for k in ("圆通孔", "通孔", "捅穿", "打穿", "一路对穿", "对穿")) and not any(
        k in hole_text for k in ("盲孔", "盲坑", "盲槽", "通槽", "散热深槽")
    ):
        depth = 0.0

    spacing = _bdim(desc, r"相邻两条槽中心隔开|相邻中心间距|中心间距|隔开|间距|间隔|孔距|步距", 0.0)
    if spacing <= 0:
        m_sp_paren = re.search(r"离中间孔各\s*(\d+(?:\.\d+)?)", desc)
        if m_sp_paren:
            spacing = float(m_sp_paren.group(1))

    center_h = anchors.get("y_from_bottom", 0.0) or _bdim(clean_main, r"中心高|离底高|轴心高|中心离底", 0.0)

    off_x = _extract_number(r"(?:x偏|x向偏|往右偏?|向右偏?)\s*(\d+(?:\.\d+)?)", clean_main, 0.0)
    if any(k in clean_main for k in ("往左偏", "向左偏")):
        off_x = -_extract_number(r"(?:往左偏?|向左偏?)\s*(\d+(?:\.\d+)?)", clean_main, 15.0)
    off_y = _extract_number(r"(?:y偏|z偏|往上偏?|向上偏?|往前偏?)\s*(\d+(?:\.\d+)?)", clean_main, 0.0)
    if any(k in clean_main for k in ("往下偏", "向下偏", "往后偏")):
        off_y = -_extract_number(r"(?:往下偏?|向下偏?|往后偏?)\s*(\d+(?:\.\d+)?)", clean_main, 12.0)

    # 6-way direction, entry_side & position detection
    # Strip relative coordinate references ("离最底面高44", "离最左边外侧30") so they don't hijack face/axis!
    dir_desc = re.sub(
        r"离(?:板子|零件)?(?:最底下|最)?(?:底面|顶面|左(?:边|侧|外侧|外边)?|右(?:边|侧|外侧|外边)?|背面|前面|后面|前后|左右)[^，,]{0,12}?\d+(?:\.\d+)?",
        " ",
        desc,
    )
    dir_desc = re.sub(r"(?:一路)?对穿到左侧面|直通最?底面|切到底板顶面", " ", dir_desc)
    explicit_top_face = any(k in dir_desc for k in ("顶面", "最顶上", "顶盖", "翻回顶面")) and not any(
        k in dir_desc for k in ("翻过来在底面", "翻到底面", "在底面", "最底面", "最底端", "底座底下", "底面正中", "从底面", "从最底")
    )
    explicit_bottom_face = any(
        k in dir_desc for k in ("翻过来在底面", "翻到底面", "在底面", "从底面", "从最底", "最底面", "最底端", "底座底下", "底面正中", "底面中间", "底部往", "底下往", "下半部分")
    )

    axis = "y"
    entry_side = "top"
    if explicit_bottom_face:
        axis, entry_side = "y", "bottom"
    elif any(k in dir_desc for k in ("从右往左", "从右侧", "转到右侧", "右侧面", "右边那个", "最右边", "右侧末端", "右侧长", "右边长", "右侧加")):
        axis, entry_side = "x", "right"
    elif any(k in dir_desc for k in ("从左往右", "从左侧", "左侧的外壁", "最左侧", "左边那个", "最左边", "左侧末端", "左侧长", "左边长", "左侧加")):
        axis, entry_side = "x", "left"
    elif any(k in dir_desc for k in ("从后往前", "转到背面", "转到后侧", "后侧面上", "从后", "背面往", "后面往")):
        axis, entry_side = "z", "back"
    elif any(k in dir_desc for k in ("顺着前后", "沿前后", "前后水平", "横着架", "回到正面", "回到前侧", "前侧面", "在正面", "从前", "正面往", "前面往", "竖腹板上", "后面那块竖板上")):
        axis, entry_side = "z", "front"
    elif any(k in dir_desc for k in ("沿左右", "横向水平")):
        axis, entry_side = "x", "left"

    position = "top"
    used_end = ""
    if "另一头" in dir_desc or "另一端" in dir_desc:
        position = "end_b" if prev_end_pos == "end_a" else "bottom"
        used_end = "end_b"
    elif "一头圆面" in dir_desc or "一端圆面" in dir_desc or "一头正中心" in dir_desc:
        position = "end_a"
        used_end = "end_a"
    elif explicit_bottom_face and not explicit_top_face:
        position = "bottom"
    elif any(k in dir_desc for k in ("最右边", "右侧面", "右侧", "右边", "右半")) and not explicit_top_face:
        position = "right"
    elif any(k in dir_desc for k in ("最左边", "左侧面", "最左侧", "左侧", "左边", "左半")) and not explicit_top_face:
        position = "left"
    elif any(k in dir_desc for k in ("正面", "前侧壁", "前侧面", "前面", "前侧")):
        position = "front"
    elif any(k in dir_desc for k in ("背面", "后侧壁", "后侧面", "后面", "后侧")):
        position = "back"

    both_sides = any(k in desc for k in ("两面正中间各", "上下两面各", "顶底两面各", "左右两头对称各", "两面各"))

    cnt_m = re.search(r"(\d+)\s*[个条排片块齿眼孔洞道]", low)
    count = int(cnt_m.group(1)) if cnt_m else (2 if "两条" in desc else (4 if "四个爪子" in desc or "四角" in desc else 6))

    # Feature intent classification
    fillet_check_txt = re.sub(r"圆角(?:位置|处|内侧|旁边)", " ", clean_main)
    is_corner_bosses = ("螺丝柱" in desc or ("四个圆角" in desc and "柱" in desc)) and any(k in desc for k in ("立", "长出"))
    is_poly_boss = (
        any(k in re.sub(r"六角柱顶面", " ", clean_main) for k in ("六边形", "六角柱", "正六边", "八边形", "正多边形"))
        and any(k in clean_main for k in ("长出", "立起", "鼓", "加"))
    )
    is_fillet_op = (
        (
            any(k in fillet_check_txt for k in ("圆角", "倒圆", "磨圆", "导圆", "修圆", "弄圆", "搞圆", "变圆", "圆滑", "r角"))
            or bool(re.search(r"(?:倒|磨|修|弄|加|给|来|做)[一圈个]*\s*[rR]\s*\d", fillet_check_txt))
        )
        and not is_corner_bosses
    )
    is_chamfer_op = (
        any(k in clean_main for k in ("倒角", "斜角", "去毛刺", "切斜角"))
        or bool(re.search(r"(?:倒|削|做|来|给|加)[一圈个]*\s*[cC]\s*\d", clean_main))
        or bool(re.search(r"倒[一圈个]*[^，,]{0,12}45\s*(?:度|°)角?", clean_main))
    )
    is_wrench_flats = (
        ("扁位" in desc or (("扳手" in desc or "对称" in desc) and any(k in desc for k in ("削平", "铣平", "切平"))))
        and not is_poly_boss
    )
    is_slope_cut = (
        any(k in desc for k in ("削掉一截斜坡", "削成斜面", "切个斜面", "削个斜坡", "斜切一刀", "斜着一刀切掉", "削掉一角", "斜切面"))
        and not is_chamfer_op and not is_wrench_flats
    )
    is_shell_op = any(k in clean_main for k in ("抽壳", "掏空成一个壳", "掏空成敞口壳", "往里头掏空", "掏空", "挖空", "做成空心"))
    is_rib_op = any(k in clean_main for k in ("加强筋", "三角筋", "筋板", "肋板", "三角撑", "撑板"))
    is_transverse_barrel = (
        ("轴承圆筒" in clean_main or "横着架" in clean_main or ("圆筒" in clean_main and ("中心高" in clean_main or "立柱" in clean_main)))
        and not any(k in clean_main for k in ("打穿", "打一个", "通孔", "车一圈"))
    )
    is_dovetail = "燕尾槽" in clean_main or ("燕尾" in clean_main and any(k in clean_main for k in ("挖", "切", "掏", "开", "槽")))
    is_t_slot = ("t型卡槽" in full_low or "t型槽" in full_low or "倒t型" in full_low) and any(k in clean_main for k in ("槽", "铣", "切"))
    is_keyway = any(k in clean_main for k in ("键槽", "平键槽"))
    is_outer_groove = (
        any(k in clean_main for k in ("皮带槽", "v型槽", "v带槽", "v槽", "外圆槽", "卡簧槽", "密封槽", "环形油槽", "油槽"))
        or (("外圆" in desc or "外表面" in desc or "侧面" in desc) and any(k in desc for k in ("车一圈", "车掉一圈")) and "槽" in desc)
    )
    is_annular_pocket = ("环形" in clean_main or ("外径" in clean_main and "内径" in clean_main)) and any(k in clean_main for k in ("减重", "腹板", "凹腔", "凹槽", "环槽")) and not is_outer_groove
    is_linear_pat = (
        any(k in desc for k in ("一排", "一列", "一字排开", "等距排", "密集鳍片", "平行散热"))
        and any(k in desc for k in ("孔", "洞", "眼", "槽", "缝", "鳍片", "百叶"))
    )
    is_obround = any(k in desc for k in ("腰型", "腰形", "长圆孔", "长圆槽", "长圆调节", "跑道孔", "跑道槽", "直槽口", "胶囊孔")) and not is_linear_pat
    is_dimple_cut = any(k in clean_main for k in ("半球窝", "球窝", "半球坑", "球形坑", "球形凹坑")) and not any(k in clean_main for k in ("顺着半球窝", "顶杆孔"))
    is_radial_lugs = any(k in clean_main for k in ("一圈", "均布", "周围")) and any(k in clean_main for k in ("耳朵", "凸耳", "扇叶", "叶片", "凸起", "外齿")) and "环台" not in clean_main
    bolt_check_txt = re.sub(r"(?:扩|浅掏|掏|车|鼓|凸出)一圈[^，,]*", " ", clean_main)
    is_bolt_circle = (
        (any(k in bolt_check_txt for k in ("均匀打", "均匀排", "均匀转一圈", "均布", "那一圈", "分度圆", "节圆", "分布圆", "圆周", "圆圈", "周围一圈", "四个爪子")) and any(k in bolt_check_txt for k in ("孔", "洞", "眼")))
        and not is_fillet_op and not is_chamfer_op
    )
    is_corner_holes = any(k in clean_main for k in ("四角", "四个角", "四个角落")) and any(k in clean_main for k in ("孔", "洞", "眼")) and not is_fillet_op and not is_chamfer_op and not is_corner_bosses
    is_additive_verb = any(k in clean_main for k in ("往上长出", "往上长", "同心往上拉伸", "往上拉伸", "往上鼓", "往上凸", "往上立", "立起", "鼓出来", "往外凸出"))
    is_twin_ears = any(k in clean_main for k in ("两块板", "两片耳", "双耳板", "两块立板", "夹板")) and is_additive_verb and not is_fillet_op
    is_split_slit = any(k in clean_main for k in ("开口缝", "开口夹紧缝", "夹紧缝", "抱紧缝", "开口槽", "拉一条口子")) and not any(k in clean_main for k in ("螺丝孔", "锁紧孔"))
    is_cross_slots = ("十字" in clean_main and any(k in clean_main for k in ("槽", "切", "挖", "铣"))) and not is_t_slot and not is_bolt_circle
    is_slice = any(k in clean_main for k in ("下半部分", "上半部分", "切平", "切掉一半")) and not is_slope_cut and not is_wrench_flats
    is_cut_action = (
        any(k in clean_main for k in ("切", "挖", "铣", "打", "钻", "捅", "穿", "掏", "浅掏", "扩", "车掉", "铣穿", "拉通", "啃", "开槽", "开孔", "通孔", "盲孔", "盲坑", "凹坑", "盲槽", "沉头孔", "沉孔", "方孔", "圆坑", "洞", "眼", "削", "去掉", "缺口", "缝"))
        and not is_additive_verb and not is_shell_op and not is_fillet_op and not is_chamfer_op and not is_corner_bosses
    )
    is_round_hole = (
        any(k in clean_main for k in ("圆孔", "圆通孔", "圆形减重孔", "圆形减重", "圆形盲槽", "圆形盲坑", "圆沉槽", "圆槽", "圆定位盲坑", "通孔", "盲孔", "盲坑", "轴承大孔", "轴承孔", "安装孔", "固定孔", "螺丝孔", "锁紧孔", "侧锁孔", "顶杆孔", "销轴通孔", "销轴孔", "主轴孔", "油道", "浅圆坑", "圆坑", "圆洞", "安装眼"))
        or (bool(re.search(r"(?:直径|[øØΦ])\s*\d", clean_main)) and not any(k in clean_main for k in ("方孔", "方槽", "方形", "矩形", "底槽", "通槽", "缺口", "方柱", "方墩", "方立柱", "方疙瘩")))
    )
    if is_cut_action:
        is_rect_shape = (
            any(k in clean_main for k in ("方缺口", "出线缺口", "方形凹坑", "方坑", "方形坑", "方形槽", "方孔", "方洞", "方槽", "方盲槽", "盲槽", "凹槽", "矩形", "减重底槽", "底槽", "u型通槽", "通槽", "叉口", "避空槽", "缺口"))
            and not is_round_hole and not is_obround and not is_keyway and not is_outer_groove and not is_annular_pocket and not is_dovetail and not is_t_slot
        )
    else:
        is_rect_shape = (
            any(k in clean_main for k in ("方柱墩子", "方墩子", "方立柱", "方疙瘩", "方形定位凸台", "方凸台", "方底座", "长方", "底座", "板"))
            and not is_round_hole and not is_rib_op
        )
    is_sphere_shape = ("球" in clean_main) and not is_dimple_cut and not is_fillet_op and not is_shell_op

    # Fine-grained Edge Target classification for Fillet & Chamfer
    has_hole_ref = any(k in desc for k in ("内孔", "大孔", "小孔", "圆孔", "通孔", "盲孔", "轴孔", "孔口", "孔边", "洞口"))
    if any(k in desc for k in ("交界", "根部", "过渡圆角")):
        edge_target, edge_target_cn = "neck_junction", "轴肩/凸台交界根部圆环棱"
    elif any(k in desc for k in ("最顶上内孔口", "顶面内孔", "上内孔口")) or (has_hole_ref and any(k in desc for k in ("上口", "顶口", "顶面", "上缘", "最顶上"))):
        edge_target, edge_target_cn = "top_hole_edges", "顶面内孔口圆棱"
    elif (any(k in desc for k in ("最底面", "底面")) and any(k in desc for k in ("孔口", "内孔口", "轴孔"))) or (has_hole_ref and any(k in desc for k in ("下口", "底口", "下缘"))):
        edge_target, edge_target_cn = "bottom_hole_edges", "底面内孔口圆棱"
    elif any(k in desc for k in ("孔口", "孔边", "内孔口", "两个内孔口", "洞口")):
        edge_target, edge_target_cn = "hole_edges", "内孔口边缘"
    elif anchors.get("target_segment_d") and any(k in desc for k in ("外面的圆端面", "端面", "那头")):
        edge_target, edge_target_cn = "end_cap_by_diam", f"Ø{anchors['target_segment_d']:g} 轴端外圆棱"
    elif any(k in desc for k in ("大圆盘", "底盘外沿")) and any(k in desc for k in ("顶边", "顶面", "上边", "上缘")):
        edge_target, edge_target_cn = "max_radius_top_circle", "大圆盘顶面外缘圆棱"
    elif any(k in desc for k in ("大配重块", "大外圆棱", "大圆边", "四圈棱", "4圈棱")) or (
        any(k in desc for k in ("最外圈", "外圈")) and any(k in desc for k in ("上下两", "两个端面", "上下端面", "两道圆边"))
    ):
        edge_target, edge_target_cn = "max_radius_circles", "最外圈大外圆棱"
    elif any(k in desc for k in ("顶上的前后", "耳朵顶上的前后", "前后四条横棱", "顶面前后")):
        edge_target, edge_target_cn = "top_front_back_edges", "顶部前后水平横棱"
    elif any(k in desc for k in ("顶面左右两条", "顶上左右两条", "最顶面左右两条")):
        edge_target, edge_target_cn = "top_left_right_edges", "顶面左右两条肩棱"
    elif any(k in desc for k in ("竖棱", "竖着的", "竖着", "立边", "外立边", "四条竖", "四条立", "竖直大棱", "竖直拐角", "竖直大拐角", "外竖拐角", "立着的", "短竖棱", "竖边")):
        edge_target, edge_target_cn = "vertical_corners", "外周立着的竖直棱边"
    elif any(k in desc for k in ("四个角", "四角", "侧棱", "拐角")):
        edge_target, edge_target_cn = "four_corners", "外周四条角棱边"
    elif any(k in desc for k in ("全部12条", "12条外直棱", "所有棱", "全部外棱")):
        edge_target, edge_target_cn = "all_outer", "全部主要外棱边"
    elif any(k in desc for k in ("最顶上一圈", "最顶面外圆边", "顶面", "上边", "上面", "顶部", "上缘")):
        edge_target, edge_target_cn = "top_outer", "顶面外轮廓边线"
    elif any(k in desc for k in ("底面", "下边", "下面", "底部", "下缘")):
        edge_target, edge_target_cn = "bottom_outer", "底面外轮廓边线"
    elif any(k in desc for k in ("全部", "所有")):
        edge_target, edge_target_cn = "all_outer", "全部主要外棱边"
    else:
        edge_target, edge_target_cn = "smart_outer", "外轮廓棱边"

    steps: List[Dict[str, Any]] = []

    if is_fillet_op:
        r_fil = _bdim(clean_main, r"半径|圆角", 0.0) or _extract_number(r"[rR]\s*(\d+(?:\.\d+)?)", clean_main, nums[-1] if nums else 5.0)
        r_fil = max(0.3, r_fil)
        op_cfg: Optional[Dict[str, Any]] = {
            "op": "add_fillet",
            "radius": r_fil,
            "edge_target": edge_target,
            "target_segment_d": anchors.get("target_segment_d", 0.0),
        }
        steps.append({
            "step": 1, "phase": "圆角特征",
            "title": f"在{edge_target_cn}生成 R{r_fil:g} mm 圆角",
            "menu": "特征 → 圆角 (Fillet) → 恒定大小圆角",
            "shortcut": "点选目标棱边",
            "detail": f"点『特征 → 圆角』输入半径 {r_fil:g} mm，拾取{edge_target_cn}后打勾。",
        })

    elif is_chamfer_op:
        ch_txt = re.sub(r"\d+(?:\.\d+)?\s*(?:度|°)\s*(?:的)?", " ", clean_main)
        c_val = (
            _extract_number(r"(?:削|倒)一?[个圈]?\s*[cC]?\s*(\d+(?:\.\d+)?)", ch_txt, 0.0)
            or _bdim(ch_txt, r"倒角|斜角|距离|宽", 0.0)
            or _extract_number(r"[cC]\s*(\d+(?:\.\d+)?)", ch_txt, 0.0)
        )
        if c_val <= 0:
            ch_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", ch_txt)]
            c_val = ch_nums[-1] if ch_nums else 2.0
        c_val = max(0.2, c_val)
        op_cfg = {
            "op": "add_chamfer",
            "width": c_val,
            "edge_target": edge_target,
            "target_segment_d": anchors.get("target_segment_d", 0.0),
        }
        steps.append({
            "step": 1, "phase": "倒角特征",
            "title": f"在{edge_target_cn}生成 C{c_val:g} × 45° 斜倒角",
            "menu": "特征 → 圆角下拉 → 倒角 (Chamfer)",
            "shortcut": "距离-角度 45°",
            "detail": f"选择『倒角』，距离填 {c_val:g} mm、角度 45°，点选{edge_target_cn}打勾。",
        })

    elif is_shell_op:
        w_sh = _bdim(clean_main, r"壁厚|壳厚|肉厚|厚度|厚|留", first_num if first_num < 25 else 2.5)
        w_sh = max(0.5, w_sh)
        open_face = "none" if ("封闭" in desc or "不开口" in desc) else ("bottom" if "底" in desc else "top")
        op_cfg = {"op": "add_shell", "wall": w_sh, "open_face": open_face}
        steps.append({
            "step": 1, "phase": "薄壁抽壳",
            "title": f"掀开{'底面' if open_face == 'bottom' else '顶面'}向内抽壳掏空（壁厚 {w_sh:g} mm）",
            "menu": "特征 → 抽壳 (Shell)",
            "shortcut": "点选要移除的开口面",
            "detail": f"点『抽壳』填壁厚 {w_sh:g} mm，点击{'底面' if open_face == 'bottom' else '顶面'}作为敞口打勾完成。",
        })

    elif is_wrench_flats:
        across = _bdim(clean_main, r"之间留|留|厚度|厚|宽", 22.0)
        flat_l = _bdim(clean_main, r"往里削|削|长度|长", 20.0)
        op_cfg = {
            "op": "cut_wrench_flats",
            "across_flats": max(2.0, across),
            "flat_len": max(3.0, flat_l),
            "target_segment_d": anchors.get("target_segment_d", 0.0),
            "side": position,
        }
        steps.append({
            "step": 1, "phase": "扳手扁位",
            "title": f"在轴端对称铣削双面扳手夹持扁位（对边留 {across:g} · 长 {flat_l:g} mm）",
            "menu": "轴端端面/侧面画上下对称双矩形 → 特征 → 拉伸切除",
            "shortcut": "对称双矩形定距切除",
            "detail": f"以轴心对称画出间距 {across:g} mm 的上下两条弦线封闭外圆，向轴内拉伸切除 {flat_l:g} mm。",
        })

    elif is_dovetail:
        open_w = _bdim(desc, r"槽口窄[，, ]*宽|上窄|窄口|槽口宽|开口宽|上口宽|小宽", 0.0)
        wide_w = _bdim(desc, r"平槽顶宽|槽顶宽|下宽|底宽|大宽|内宽|槽底宽", 0.0)
        if wide_w <= 0 and open_w <= 0:
            wide_w = max(12.0, width)
            open_w = round(wide_w * 0.68, 1)
        elif open_w > 0 and wide_w <= 0:
            wide_w = round(open_w * 1.42, 1)
        elif wide_w > 0 and open_w <= 0:
            open_w = round(wide_w * 0.70, 1)
        if open_w > wide_w:
            open_w, wide_w = wide_w, open_w
        dt_depth = max(3.0, depth if depth > 0 else round((wide_w - open_w) * 0.85, 1))
        face_pos = "bottom" if "底" in desc else "top"
        op_cfg = {
            "op": "cut_dovetail_slot",
            "open_w": open_w,
            "wide_w": wide_w,
            "depth": dt_depth,
            "face": face_pos,
        }
        steps.append({
            "step": 1, "phase": "燕尾导轨槽",
            "title": f"在{'底面' if face_pos == 'bottom' else '顶面'}贯穿切削梯形燕尾槽（开口 {open_w:g} · 内底 {wide_w:g} · 深 {dt_depth:g} mm）",
            "menu": "端面画对称等腰梯形 → 特征 → 拉伸切除（完全贯穿）",
            "shortcut": "等腰梯形一刀贯通",
            "detail": f"在端面画出开口宽 {open_w:g}、底宽 {wide_w:g}、深 {dt_depth:g} mm 的梯形轮廓，完全贯穿切除。",
        })

    elif is_t_slot:
        nw = _bdim(desc, r"窄槽口宽|槽口宽|上口宽", 10.0)
        nh = _bdim(desc, r"窄槽口.*?往下切深|上段深", 6.0)
        hw = _bdim(desc, r"加宽成|螺母腔宽|底腔宽", round(nw * 1.8, 1))
        m_hh = re.search(r"加宽成.*?(?:再)?往下切深\s*(\d+(?:\.\d+)?)", desc)
        hh = float(m_hh.group(1)) if m_hh else max(4.0, (depth - nh) if depth > nh else 8.0)
        cross_90 = any(k in desc for k in ("十字", "90度"))
        op_cfg = {"op": "cut_t_slot", "neck_w": nw, "neck_h": nh, "head_w": hw, "head_h": hh, "cross_90": cross_90}
        steps.append({
            "step": 1, "phase": "倒T型卡槽",
            "title": f"铣削{'90°十字交叉' if cross_90 else ''}倒T型卡槽（上口 {nw:g}×{nh:g} + 底腔 {hw:g}×{hh:g} mm）",
            "menu": "侧面画倒凸字T型闭合截面 → 特征 → 拉伸切除（完全贯穿）",
            "shortcut": "T型截面一刀成型",
            "detail": f"画出上窄 {nw:g}、下宽 {hw:g}、总深 {nh+hh:g} mm 的倒T截面双向完全贯穿切除。",
        })

    elif is_corner_bosses:
        od_cb = _bdim(clean_main, r"直径|外径", 10.0)
        m_bd = re.search(r"钻.*?直径\s*(\d+(?:\.\d+)?).*?深\s*(\d+(?:\.\d+)?)", desc)
        bd_v = float(m_bd.group(1)) if m_bd else 3.2
        bh_v = float(m_bd.group(2)) if m_bd else 15.0
        op_cfg = {
            "op": "add_corner_bosses",
            "outer_d": od_cb,
            "bore_d": bd_v,
            "bore_depth": bh_v,
            "anchors": anchors,
        }
        steps.append({
            "step": 1, "phase": "四角螺丝柱",
            "title": f"在内腔四角融合立起 4×Ø{od_cb:g} 螺丝柱并钻 Ø{bd_v:g}×深{bh_v:g} 底孔",
            "menu": "底面画四角圆拉伸至内顶面（合并结果）→ 拉伸切除自攻底孔",
            "shortcut": "与内圆角微咬合融合",
            "detail": "在内腔四角定位四根圆柱向上拉伸融合进顶盖内壁，再从底面钻自攻盲孔。",
        })

    elif is_poly_boss:
        sides_pb = 8 if "八" in clean_main else 6
        af_pb = _bdim(clean_main, r"对边宽|对边|宽", 36.0)
        h_pb = _bdim(clean_main, r"高|长|厚", height)
        op_cfg = {"op": "add_polygon_boss", "sides": sides_pb, "across_flats": af_pb, "height": h_pb}
        steps.append({
            "step": 1, "phase": "多边形螺母台",
            "title": f"向上融合生长正 {sides_pb} 边形扳手柱（对边宽 {af_pb:g} · 高 {h_pb:g} mm）",
            "menu": "顶面画内切圆多边形 → 特征 → 拉伸凸台（合并结果）",
            "shortcut": "同轴融合一体",
            "detail": f"在顶面以原点画对边宽 {af_pb:g} mm 的正 {sides_pb} 边形，向上拉伸 {h_pb:g} mm 合并成型。",
        })

    elif is_transverse_barrel:
        ch_val = center_h if center_h > 0 else max(30.0, height)
        od_val = max(14.0, explicit_d if explicit_d > 0 else 50.0)
        bl_val = max(12.0, _bdim(clean_main, r"筒长|长|宽", 52.0))
        web_w = _bdim(clean_main, r"立柱宽|柱宽|颈宽", round(od_val * 0.66, 1))
        op_cfg = {"op": "add_transverse_barrel", "center_h": ch_val, "outer_d": od_val, "length": bl_val, "web_w": web_w}
        steps.append({
            "step": 1, "phase": "轴承圆筒",
            "title": f"在底板上方中心高 {ch_val:g} mm 处架设 Ø{od_val:g}×长{bl_val:g} 横向圆筒与连接立柱",
            "menu": "前视基准面画圆筒外圆+支撑立柱 → 两侧对称拉伸（合并结果）",
            "shortcut": "中面对称拉伸",
            "detail": f"在前视基准面距底面 {ch_val:g} mm 处画 Ø{od_val:g} 圆及下方立柱，对称拉伸 {bl_val:g} mm 并合并结果。",
        })

    elif is_rib_op:
        rt_val = max(2.0, _bdim(clean_main, r"左右厚|筋厚|厚度|厚|宽", 8.0))
        sym = any(k in desc for k in ("左右", "前后两个大面", "两侧", "两边", "对称", "双", "两块", "各焊", "各贴"))
        flush_outer = any(k in desc for k in ("最外侧贴边", "贴边各", "左右外侧贴边"))
        front_back = any(k in desc for k in ("前后两个大面", "前后两侧", "前后对称各贴"))
        run_l = _bdim(desc, r"往前.*?伸|往外.*?伸|底板伸", 0.0)
        rise_h = _bdim(desc, r"往上.*?爬|竖板爬", 0.0)
        op_cfg = {
            "op": "add_symmetric_ribs",
            "thickness": rt_val,
            "symmetric": sym,
            "flush_outer_x": flush_outer,
            "front_back": front_back,
            "run_len": run_l,
            "rise_h": rise_h,
        }
        steps.append({
            "step": 1, "phase": "加强筋板",
            "title": f"添加{'双侧对称' if sym else '中央'}三角形加强筋（厚 {rt_val:g} mm）",
            "menu": "基准面画斜撑三角形 → 特征 → 筋 / 拉伸凸台（合并结果）",
            "shortcut": "嵌入微重叠防零厚",
            "detail": f"连接底板顶面与立柱/竖板外壁生成厚 {rt_val:g} mm 的三角形补强肋板。",
        })

    elif is_keyway:
        kw = max(2.0, _bdim(clean_main, r"键宽|槽宽|宽", 6.0))
        kd = max(1.0, _bdim(clean_main, r"往孔外深|往下算深|键深|槽深|深", 3.0))
        kl = _bdim(clean_main, r"槽长|键长|长", 0.0)
        is_ext_shaft_kw = any(k in desc for k in ("轴的侧面", "外圆面", "轴外圆", "轴侧面", "那段轴")) or (kl > 0 and "孔" not in desc)
        op_cfg = {
            "op": "cut_keyway",
            "width": kw,
            "depth": kd,
            "length": kl,
            "external_shaft": is_ext_shaft_kw,
            "target_segment_d": anchors.get("target_segment_d", 0.0),
        }
        steps.append({
            "step": 1, "phase": "外轴平键槽" if is_ext_shaft_kw else "内孔平键槽",
            "title": (
                f"在外圆轴段铣削平键槽（长 {kl:g} × 宽 {kw:g} × 深 {kd:g} mm）"
                if is_ext_shaft_kw
                else f"在中心轴孔内壁拉削贯穿平键槽（宽 {kw:g} × 深 {kd:g} mm）"
            ),
            "menu": "切平面/端面画键槽轮廓 → 特征 → 拉伸切除",
            "shortcut": "外轴定深铣 / 内孔贯穿拉",
            "detail": "对准轴心对称画出键槽宽度与深度轮廓，拉伸切除成型。",
        })

    elif is_outer_groove:
        gw = max(1.5, _bdim(clean_main, r"上下宽|槽宽|口宽|宽", 6.0))
        gd = max(1.0, _bdim(clean_main, r"往里深|槽深|深", 3.0))
        is_v = any(k in full_low for k in ("v型", "v带", "v槽", "皮带", "锥槽", "梯形槽"))
        op_cfg = {
            "op": "cut_outer_groove",
            "width": gw,
            "depth": gd,
            "v_shape": is_v,
            "y_from_top": anchors.get("y_from_top", 0.0),
            "y_from_bottom": anchors.get("y_from_bottom", 0.0),
        }
        steps.append({
            "step": 1, "phase": "外圆环槽",
            "title": f"在外圆柱周面车削一圈{'V型皮带槽' if is_v else '矩形环槽/油槽'}（宽 {gw:g} × 深 {gd:g} mm）",
            "menu": "轴向剖面画旋转中心线 + 外壁槽截面 → 特征 → 旋转切除 360°",
            "shortcut": "旋转切除 360°",
            "detail": "在通过轴心的基准面上贴外圆边线画环槽截面，绕中心轴旋转切除 360°。",
        })

    elif is_annular_pocket:
        od_p = max(16.0, _bdim(clean_main, r"外径|大径", 90.0))
        id_p = max(8.0, inner_d if inner_d > 0 else round(od_p * 0.48, 1))
        dp_p = max(1.5, depth if depth > 0 else 5.0)
        dbl = any(k in desc for k in ("顶面和底面", "上下两面", "两面", "两侧", "双面", "各挖"))
        op_cfg = {"op": "cut_annular_pocket", "outer_d": od_p, "inner_d": id_p, "depth": dp_p, "both_sides": dbl}
        steps.append({
            "step": 1, "phase": "环形减重腔",
            "title": f"{'双面' if dbl else '端面'}车削环形腹板凹腔（Ø{id_p:g}~Ø{od_p:g} · 深 {dp_p:g} mm）",
            "menu": "端面同心双圆 → 特征 → 拉伸切除（或旋转切除）",
            "shortcut": "留出中心轮毂与外缘",
            "detail": f"画内径 Ø{id_p:g}、外径 Ø{od_p:g} 同心圆环定深切除 {dp_p:g} mm。",
        })

    elif is_obround:
        sw = max(3.0, _bdim(clean_main, r"槽宽|宽度|宽", width if width < 30 else 10.0))
        sl = _bdim(desc, r"总长|槽长", 0.0)
        if sl <= 0:
            c_dist = _bdim(desc, r"圆心距", 0.0)
            if c_dist > 0:
                sl = c_dist + sw
        if sl <= 0:
            sl = max(10.0, _bdim(clean_main, r"长度|长", length if length > 12 else 40.0))
        if sw >= sl:
            sl = sw * 2.5
        twin_check = re.sub(r"(?:左右|前后|两头)两个半圆[^，,]*", " ", desc)
        twin = (
            "两条" in twin_check
            or "两个腰" in twin_check
            or "双腰" in twin_check
            or anchors.get("sym_z_spacing", 0.0) > 0
            or anchors.get("sym_x_spacing", 0.0) > 0
        )
        along_ax = "z" if ("前后方向" in desc or "顺着宽" in desc) else "x"
        op_cfg = {
            "op": "cut_obround_slot",
            "slot_len": sl,
            "slot_w": sw,
            "depth": depth,
            "axis": axis,
            "along": along_ax,
            "twin": twin,
            "off_x": off_x,
            "off_y": off_y,
            "anchors": anchors,
        }
        steps.append({
            "step": 1, "phase": "腰型长圆槽",
            "title": f"切除{'前后对称双' if twin else ''}腰型长圆通孔（总长 {sl:g} × 槽宽 {sw:g} mm）",
            "menu": "草图『直槽口 (Straight Slot)』→ 特征 → 拉伸切除",
            "shortcut": "两头半圆相切直槽",
            "detail": f"使用直槽口绘制总长 {sl:g}（圆心距 {sl-sw:g} + 两端 R{sw/2:g} 半圆）、宽 {sw:g} mm 的腰型孔并完全贯穿切除。",
        })

    elif is_dimple_cut:
        r_dim = explicit_r if explicit_r > 0 else max(4.0, diam / 2.0)
        op_cfg = {"op": "cut_hemisphere_dimple", "radius": r_dim, "off_x": off_x}
        steps.append({
            "step": 1, "phase": "半球窝切除",
            "title": f"在顶面中心旋转切除 R{r_dim:g} mm 半球窝",
            "menu": "前视基准面画 90° 四分之一圆扇形 → 特征 → 旋转切除 360°",
            "shortcut": "旋转切除挖球窝",
            "detail": f"在前视基准面从顶面中心向下画半径 R{r_dim:g} mm 的 90° 扇形，绕中心轴旋转切除 360°。",
        })

    elif is_linear_pat:
        is_slot_pat = any(k in desc for k in ("槽", "缝", "鳍片", "百叶")) and not any(k in clean_main for k in ("圆通孔", "圆孔", "盲孔"))
        side_wall_vent = ("左右两侧" in desc and "侧壁" in desc and is_slot_pat)
        hd_lp = max(1.5, (_bdim(clean_main, r"槽宽|缝宽|宽", lr_wid if lr_wid > 0 else width)) if is_slot_pat else diam)
        sl_lp = max(hd_lp * 1.5, _bdim(clean_main, r"总高|总长|前后长|槽长|长", fb_len if fb_len > 0 else length)) if is_slot_pat else 0.0
        only_top_wall = any(k in desc for k in ("切穿顶盖", "顶盖", "顶壳"))
        through_top_channel = any(k in desc for k in ("鳍片", "散热深槽", "散热槽", "切通")) and depth > 0 and not only_top_wall and not side_wall_vent
        m_lcb = re.search(r"扩.*?(?:直径|外径)\s*(\d+(?:\.\d+)?).*?深\s*(\d+(?:\.\d+)?)", desc)
        op_cfg = {
            "op": "cut_linear_holes",
            "count": max(2, min(25, count)),
            "hole_d": hd_lp,
            "slot_len": sl_lp,
            "depth": depth,
            "spacing": spacing,
            "axis": "x" if side_wall_vent else axis,
            "side_wall_vent": side_wall_vent,
            "only_top_wall": only_top_wall,
            "through_channel": through_top_channel,
            "cbore_d": float(m_lcb.group(1)) if m_lcb else 0.0,
            "cbore_h": float(m_lcb.group(2)) if m_lcb else 0.0,
            "anchors": anchors,
        }
        steps.append({
            "step": 1, "phase": "线性阵列特征",
            "title": f"等距一字排开切除 {op_cfg['count']} 处{'平行散热条槽' if is_slot_pat else f'Ø{hd_lp:g} 圆孔'}",
            "menu": "先切第 1 处 → 顶部『特征 → 线性阵列』",
            "shortcut": "等间距线性阵列",
            "detail": f"按中心间距 {spacing or '自动均布'} mm 线性排列切除 {op_cfg['count']} 处特征。",
        })

    elif is_radial_lugs:
        lw = max(4.0, width if re.search(r"宽\s*\d", clean_main) else 12.0)
        ll = max(5.0, _bdim(clean_main, r"伸出|长出|耳长|长", 18.0))
        lt = max(2.0, thickness if re.search(r"厚\s*\d", clean_main) else 8.0)
        op_cfg = {"op": "add_radial_lugs", "count": max(2, min(24, count)), "lug_w": lw, "lug_len": ll, "lug_t": lt}
        steps.append({
            "step": 1, "phase": "圆周外凸耳",
            "title": f"沿外周均布长出 {op_cfg['count']} 个径向凸耳（宽 {lw:g} × 伸出 {ll:g} mm）",
            "menu": "拉伸单个凸耳（合并结果）→ 特征 → 圆周阵列 360°",
            "shortcut": "圆周阵列",
            "detail": f"向外拉伸 1 个凸耳并嵌入主体融合，再圆周均布阵列 {op_cfg['count']} 份。",
        })

    elif is_slope_cut:
        sx = _bdim(desc, r"顶面往里退|往里退|水平退|宽", width if width > 0 else 16.0)
        sy = _bdim(desc, r"侧面往下退|往下退|竖直退|高", sx)
        corner_side = "left" if "左" in desc else ("right" if "右" in desc else position)
        op_cfg = {"op": "cut_slope_wedge", "side": corner_side, "width": max(2.0, sx), "height": max(2.0, sy)}
        steps.append({
            "step": 1, "phase": "斜坡切削",
            "title": f"沿{'左侧' if corner_side == 'left' else '外侧'}顶边斜切 {sx:g} × {sy:g} mm 导向斜面",
            "menu": "前视基准面画直角三角形 → 特征 → 拉伸切除（完全贯穿-两者）",
            "shortcut": "剖面三角形斜切",
            "detail": f"在前视基准面顶角按水平退 {sx:g} mm、向下退 {sy:g} mm 连斜线封闭外角，双向贯穿切除。",
        })

    elif is_slice:
        op_cfg = {"op": "cut_slice", "side": position, "trim_mm": depth}
        side_cn = {"bottom": "下半部分/底部", "top": "上半部分/顶部", "left": "左半部分", "right": "右半部分"}.get(position, "下半部分")
        steps.append({
            "step": 1, "phase": "平面切半",
            "title": f"切平当前模型的{side_cn}",
            "menu": "前视基准面画遮罩矩形 → 特征 → 拉伸切除（完全贯穿-两者）",
            "shortcut": "曲面切平底",
            "detail": f"框住{side_cn}双向完全贯穿切除得到平整切面。",
        })

    elif is_bolt_circle:
        start_ang = 45.0 if any(k in desc for k in ("45度", "斜对角")) else 0.0
        op_cfg = {
            "op": "cut_bolt_circle",
            "hole_d": max(1.5, diam),
            "count": max(3, min(24, count)),
            "pcd": pcd,
            "depth": depth,
            "axis": axis,
            "start_angle_deg": start_ang,
        }
        steps.append({
            "step": 1, "phase": "圆周孔系",
            "title": f"绕中心节圆 Ø{pcd or 0:g} 均匀打 {op_cfg['count']}×Ø{op_cfg['hole_d']:g} mm {'定深 ' + str(depth) + ' mm 盲孔' if depth > 0 else '通孔'}",
            "menu": "打第 1 个孔 → 特征 → 圆周阵列 360°",
            "shortcut": "等间距 360° 阵列",
            "detail": f"在分布圆上切除第 1 个 Ø{op_cfg['hole_d']:g} {'盲孔' if depth > 0 else '通孔'}，圆周均布阵列 {op_cfg['count']} 个。",
        })

    elif is_corner_holes:
        has_cb = any(k in desc for k in ("沉头", "台阶沉孔", "沉孔", "沉头坑"))
        gb_row = _lookup_gb_fastener(screw_m) if (has_cb and screw_m > 0) else None
        m_ccb = re.search(r"扩.*?(?:直径|外径)\s*(\d+(?:\.\d+)?).*?深\s*(\d+(?:\.\d+)?)", desc)
        if m_ccb:
            cb_d, cb_h = float(m_ccb.group(1)), float(m_ccb.group(2))
        elif has_cb:
            cb_d = _bdim(desc, r"扩一圈直径|沉头直径|沉孔直径|大孔直径", gb_row["cbore_d"] if gb_row else round(diam * 1.75, 1))
            cb_h = _bdim(desc, r"沉头深|沉孔深|扩.*?深", gb_row["cbore_h"] if gb_row else round(diam * 0.85, 1))
        else:
            cb_d, cb_h = 0.0, 0.0
        only_bot_flange = any(k in desc for k in ("底翼板", "最底下那块"))
        sq_xy = _parse_xyz_shorthand(clean_main) if ("正方形" in desc or "围着" in desc) else None
        op_cfg = {
            "op": "cut_corner_holes",
            "hole_d": max(1.5, diam),
            "counterbore": has_cb,
            "cbore_d": cb_d,
            "cbore_h": cb_h,
            "only_bottom_flange": only_bot_flange,
            "axis": "z" if ("竖板上" in desc or "围着这个大圆孔" in desc) else axis,
            "pitch_u": sq_xy[0] if sq_xy else 0.0,
            "pitch_v": sq_xy[1] if sq_xy else 0.0,
            "anchors": anchors,
        }
        steps.append({
            "step": 1, "phase": "四角安装孔",
            "title": f"在四角对称打出 4×Ø{op_cfg['hole_d']:g} mm {'沉头' if has_cb else ''}安装孔",
            "menu": "基准面构造矩形四顶点定位 → 异形孔向导 / 拉伸切除",
            "shortcut": "四孔对称定位",
            "detail": "按边距定位四个对称孔心一次切除。",
        })

    elif is_twin_ears:
        ew = max(12.0, length if re.search(r"长\s*\d", clean_main) else 32.0)
        eh = max(15.0, height if re.search(r"高\s*\d", clean_main) else 36.0)
        et = max(3.0, thickness if re.search(r"厚\s*\d", clean_main) else 8.0)
        gap_w = max(8.0, _bdim(clean_main, r"间距|间隔|槽宽|中间留", 20.0))
        op_cfg = {"op": "add_twin_ears", "ear_w": ew, "ear_h": eh, "ear_t": et, "gap": gap_w}
        steps.append({
            "step": 1, "phase": "双耳立板",
            "title": f"在顶面向上对称立起两块平行耳板（高 {eh:g} · 厚 {et:g} · 间距 {gap_w:g} mm）",
            "menu": "顶面画对称双矩形 → 特征 → 拉伸凸台（合并结果）",
            "shortcut": "双耳镜像对称",
            "detail": f"关于中心对称画两块厚 {et:g}、间距 {gap_w:g} mm 的矩形向上拉伸 {eh:g} mm。",
        })

    elif is_split_slit or is_cross_slots or (is_cut_action and is_rect_shape):
        if is_split_slit:
            slit_w = max(1.0, _bdim(clean_main, r"缝宽|口宽|槽宽|宽", min(width, 4.0)))
            op_cfg = {"op": "cut_rect_slot", "width": slit_w, "length": length, "depth": depth, "open_mode": "split_clamp_slit", "side": position}
            title_s = f"切开宽 {slit_w:g} mm 开口抱紧夹持缝直通中心孔"
        elif is_cross_slots:
            cw = max(3.0, _bdim(clean_main, r"槽宽|宽", width))
            cd = max(2.0, depth if depth > 0 else 6.0)
            op_cfg = {"op": "cut_rect_slot", "width": cw, "length": length, "depth": cd, "open_mode": "cross_top_slots"}
            title_s = f"在顶面正交切削十字交叉贯穿槽（宽 {cw:g} × 深 {cd:g} mm）"
        elif any(k in desc for k in ("侧壁底下", "侧面底下", "贴着最底下敞口边", "走线", "出线")) and any(k in desc for k in ("缺口", "方口", "口")):
            nw = max(3.0, _bdim(clean_main, r"宽", 16.0))
            nh = max(3.0, _bdim(clean_main, r"总高|高|深", 12.0))
            arch_t = any(k in desc for k in ("倒u", "倒U", "半圆拱顶", "拱顶"))
            op_cfg = {"op": "cut_rect_slot", "width": nw, "height": nh, "depth": depth, "open_mode": "side_bottom_notch", "side": position, "arch_top": arch_t}
            title_s = f"在侧壁底部正中挖出 {nw:g} × {nh:g} mm {'倒U型' if arch_t else '方形'}走线缺口"
        else:
            open_s = "through"
            slot_span_x = length
            slot_span_z = width
            if explicit_bottom_face and any(k in desc for k in ("凹坑", "方坑", "盲坑", "盲槽")) and not any(k in desc for k in ("切通", "贯通", "底槽")):
                open_s = "bottom_pocket"
            elif "底" in desc and (depth > 0 or "底槽" in desc or "减重" in desc):
                open_s = "bottom_through_z"
                # In "挖一条长60（顺着140方向）、深4毫米的减重底槽", 60 is along X!
                slot_span_x = _bdim(clean_main, r"左右宽|槽长|长|宽", length)
            elif any(k in desc for k in ("u型", "u形", "叉口", "从顶面正中间往下", "从顶面往下")) and (depth > 0 or "通槽" in desc):
                open_s = "top_through_z"
                slot_span_x = lr_wid if lr_wid > 0 else _bdim(clean_main, r"左右宽|槽宽|宽", width)
            elif (
                depth > 0
                or any(k in desc for k in ("方坑", "方形坑", "凹坑", "凹槽", "沉槽", "盲槽", "方盲槽", "盲坑"))
            ) and not any(k in desc for k in ("切穿", "铣穿", "挖穿", "打穿", "贯通", "通槽", "通孔")):
                open_s = "top_pocket"
            op_cfg = {
                "op": "cut_rect_slot",
                "length": slot_span_x,
                "width": slot_span_z,
                "depth": depth if depth > 0 else 6.0,
                "open_mode": open_s,
                "axis": axis,
                "off_x": off_x,
                "off_y": off_y,
            }
            title_s = f"切除矩形槽/通槽（{slot_span_x:g} × 深 {op_cfg['depth']:g} mm）" if open_s != "through" else f"贯穿切除矩形方孔（{slot_span_x:g} × {slot_span_z:g} mm）"

        steps.append({
            "step": 1, "phase": "槽口/缺口切除",
            "title": title_s,
            "menu": "基准面/表面画矩形轮廓 → 特征 → 拉伸切除",
            "shortcut": "开口通槽双向贯穿",
            "detail": "画出矩形槽截面，通槽选『完全贯穿-两者』，盲槽选『给定深度』。",
        })

    elif is_cut_action and (
        is_round_hole
        or any(k in clean_main for k in ("孔", "洞", "眼", "坑", "止口", "扩", "钻", "捅"))
        or explicit_d > 0
        or screw_m > 0
    ):
        has_cb = any(k in desc for k in ("沉头", "台阶沉孔", "浅圆沉台", "密封垫圈", "浅平坑", "环形台阶", "扩一圈", "扩一个"))
        gb_row = _lookup_gb_fastener(screw_m) if (has_cb and screw_m > 0) else None
        cb_d = 0.0
        cb_h = 0.0
        if has_cb:
            m_cb = re.search(r"(?:扩|浅掏)一?[圈个]?.*?直径\s*(\d+(?:\.\d+)?).*?深\s*(\d+(?:\.\d+)?)", desc)
            if m_cb:
                cb_d, cb_h = float(m_cb.group(1)), float(m_cb.group(2))
            else:
                cb_d = _bdim(desc, r"沉头直径|台阶直径|沉孔直径|大孔直径", gb_row["cbore_d"] if gb_row else round(diam * 1.6, 1))
                cb_h = _bdim(desc, r"沉头深|沉孔深|台阶深", gb_row["cbore_h"] if gb_row else 4.0)

        only_wall = any(k in desc for k in ("顶盖", "侧壁")) and depth <= 0
        op_cfg = {
            "op": "cut_hole",
            "hole_d": max(1.2, diam),
            "depth": depth,
            "axis": axis,
            "entry_side": entry_side,
            "off_x": off_x,
            "off_y": off_y,
            "cbore_d": cb_d,
            "cbore_h": cb_h,
            "only_wall": only_wall,
            "symmetric_lr": bool("左右两头" in desc and "各打" in desc),
            "anchors": anchors,
        }
        steps.append({
            "step": 1, "phase": "孔系/止口切除",
            "title": f"切除 Ø{op_cfg['hole_d']:g} mm " + (
                f"通孔 + Ø{cb_d:g}×深{cb_h:g} 台阶沉孔" if has_cb else (f"定深 {depth:g} mm 盲孔/止口" if depth > 0 else "贯穿圆孔")
            ),
            "menu": "特征 → 异形孔向导 / 画圆拉伸切除",
            "shortcut": "相对边缘精准定位",
            "detail": f"按指定基准边距离定位圆心画 Ø{op_cfg['hole_d']:g} mm 圆，{'给定深度 ' + str(depth) + ' mm' if depth > 0 else '完全贯穿'}切除。",
        })

    elif is_sphere_shape:
        r_sph = explicit_r if explicit_r > 0 else max(4.0, diam / 2.0)
        op_cfg = {"op": "add_sphere_boss", "radius": r_sph, "position": position}
        steps.append({
            "step": 1, "phase": "叠加圆球",
            "title": f"融合生长 R{r_sph:g} mm 圆球头",
            "menu": "前视基准面画半圆 → 旋转凸台 360°（合并结果）",
            "shortcut": "微嵌入融合",
            "detail": "画闭合半圆略微嵌入接触面，旋转 360° 合并为单一实体。",
        })

    elif is_rect_shape:
        eff_l = ax_dx if ax_dx else (xyz[0] if xyz else _bdim(clean_main, r"长", length))
        eff_w = ax_dz if ax_dz else (xyz[1] if xyz else _bdim(clean_main, r"宽", width))
        eff_h = ax_dy if ax_dy else _bdim(thick_src, r"往上升高|往上高|往上长|高|厚", height if re.search(r"高\s*\d", clean_main) else thickness)
        op_cfg = {"op": "add_box_boss", "length": eff_l, "width": eff_w, "height": eff_h, "position": position}
        steps.append({
            "step": 1, "phase": "叠加方柱/凸台",
            "title": f"融合叠加矩形凸台墩子（{eff_l:g} × {eff_w:g} × 高 {eff_h:g} mm）",
            "menu": "表面画中心矩形 → 特征 → 拉伸凸台（勾选合并结果）",
            "shortcut": "勾选合并结果",
            "detail": f"在目标表面居中画 {eff_l:g}×{eff_w:g} mm 矩形，向外拉伸 {eff_h:g} mm 并合并为一体。",
        })

    elif any(k in clean_main for k in ("圆柱", "圆台", "圆杆", "圆棒", "圆管", "圆筒", "圆盘", "圆饼", "圆轴", "细轴", "粗轴", "轴段", "柱子", "细杆", "法兰", "轮毂", "轴毂", "立柱", "凸台")) and not is_cut_action and not is_fillet_op and not is_chamfer_op:
        is_end_flange = any(k in clean_main for k in ("法兰", "圆饼", "圆盘"))
        eff_h = (
            _bdim(clean_main, r"往上长|往上高|往外凸出|凸出|长|高|伸出", 0.0)
            or (thickness if (is_end_flange and re.search(r"厚\s*\d", clean_main)) else height)
        )
        eff_pos = position if position in ("end_a", "end_b", "bottom", "left", "right", "front", "back") else (
            entry_side if entry_side != "top" else "top"
        )
        op_cfg = {
            "op": "add_cylinder_boss",
            "outer_d": max(4.0, diam),
            "inner_d": inner_d,
            "height": max(2.0, eff_h),
            "position": eff_pos,
            "both_sides": both_sides,
            "is_end_cap": is_end_flange,
            "off_x": off_x,
            "off_z": off_y,
        }
        steps.append({
            "step": 1, "phase": "叠加圆柱/轮毂",
            "title": f"{'双面对称' if both_sides else ''}融合生长 Ø{op_cfg['outer_d']:g} × {op_cfg['height']:g} mm 圆柱/轮毂",
            "menu": "端面画同心圆 → 特征 → 拉伸凸台（勾选合并结果）",
            "shortcut": "同轴融合一体",
            "detail": f"在目标端面以轴心画 Ø{op_cfg['outer_d']:g} mm 圆，向外拉伸 {op_cfg['height']:g} mm 并合并结果。",
        })

    else:
        op_cfg = None
        steps.append({
            "step": 1, "phase": "补充尺寸提示",
            "title": "未能从该句提取出明确的几何动作，请补充形状词与毫米尺寸",
            "menu": "支持：打孔/盲孔/沉头孔/圆周孔/一排槽/腰型孔/键槽/燕尾槽/油槽/球窝/斜切/扳手扁位/圆柱/方墩/加强筋/圆角/倒角/抽壳",
            "shortcut": "带尺寸更精准",
            "detail": "例如：『底面正中间挖直径90深4的浅圆坑』『根部磨R5圆角，顶上内孔口削C2斜角』。",
        })

    return op_cfg, steps, used_end


def _diagnose_single_incremental_clause(clause: str, op_cfg: Optional[Dict[str, Any]], step_idx_label: str = "") -> Dict[str, Any]:
    """Check whether an incremental follow-up clause has enough information to execute unambiguously,
    and pinpoint EXACTLY what was recognized vs which millimeter dimension or shape is missing."""
    raw = (clause or "").strip()
    prefix = f"{step_idx_label}" if step_idx_label else ""
    raw_main, _ = _split_main_and_parens(raw)
    clean_main = _strip_reference_context_numbers(raw_main)
    low = clean_main.lower()
    size_nums = _extract_size_numbers(clean_main)
    all_size_nums = _extract_size_numbers(_strip_reference_context_numbers(raw))
    xyz = _parse_xyz_shorthand(clean_main)
    ax_dx, ax_dz, ax_dy = _extract_explicit_axis_dims(clean_main)
    m_screw = re.search(r"m(\d+(?:\.\d+)?)", low)
    screw_m = float(m_screw.group(1)) if m_screw else 0.0

    # 1. Stage mismatch: user typed a brand-new standalone base part into the Next-Step incremental box!
    if any(raw.startswith(p) for p in ("画一个", "画个", "画一块", "先搞", "先画", "先整", "新建", "给我画", "帮我画", "一口气")) and not any(
        k in raw for k in (
            "当前", "已有", "在顶面", "在底面", "从顶面", "从底面", "在左侧", "在右侧", "在正面", "在背面",
            "在正中", "在中间", "往上长", "往下切", "往下钻", "往里", "叠加",
        )
    ):
        return {
            "ok": False,
            "status": "stage_mismatch",
            "stage": "incremental",
            "redirect_stage": "base",
            "recognized_summary": f"新建独立主基体零件（「{raw}」）",
            "error_title": "填错输入框啦：这句话是「新建第 1 步零件」，但你填在了「下一步叠加」框里",
            "error_detail": f"「{raw}」描述的是从零新建一个独立零件主基体，而当前输入框用于在已有零件上继续打孔、挖槽、长凸台或倒圆角。",
            "how_to_fix": "点击下方『转到第 1 步新建此零件』即可一键新建；或者改成『在顶面往上长出一个...』叠加到当前零件上。",
            "missing_fields": [],
            "quick_examples": [
                "在正中间上下打一个直径16的贯穿圆孔",
                "在顶面往上长出一个直径24高30的圆柱凸台",
                "外边四个角倒半径5的圆角",
            ],
        }

    # 2. Unrecognized / too vague (op_cfg is None)
    if op_cfg is None:
        has_pos_only = any(k in raw for k in ("顶面", "底面", "左边", "右边", "正面", "背面", "中间", "正中", "四角", "四个角"))
        has_vague_verb = any(k in raw for k in ("切", "挖", "加", "长", "弄", "搞", "做", "修", "改", "打", "钻", "开"))
        if has_pos_only and not has_vague_verb:
            err_t = f"{prefix}只写了位置，还没写要做什么特征和尺寸"
            err_d = f"你写了位置「{raw}」，但没有说明要在这里打圆孔、挖方槽、长圆柱还是倒角，也没有写毫米尺寸。"
        elif has_vague_verb:
            err_t = f"{prefix}只写了动作，缺少具体的几何形状名称与毫米尺寸"
            err_d = f"在「{raw}」里看到了加工动作，但还不清楚具体形状（是圆孔、方槽、腰型孔、圆柱凸台、圆角还是抽壳？）以及具体多少毫米。"
        else:
            err_t = f"{prefix}未能听懂要叠加的特征：缺少【加工动作 + 特征形状 + 毫米尺寸】"
            err_d = f"「{raw}」没有包含可识别的 SolidWorks 特征词与数值。"
        return {
            "ok": False,
            "status": "unrecognized",
            "stage": "incremental",
            "redirect_stage": "",
            "recognized_summary": "暂未识别出具体三维特征",
            "error_title": err_t,
            "error_detail": err_d,
            "how_to_fix": "请按『在哪里 + 做什么特征 + 尺寸多少毫米』描述，或直接点击下方分类快捷按钮填入模板。",
            "missing_fields": [],
            "quick_examples": [
                "在正中间上下打一个直径16的通孔",
                "在顶面正中间挖一个长36宽10的贯穿腰型孔",
                "在顶面往上长一个直径24高20的圆柱凸台",
                "把四个角倒成半径5的圆角",
            ],
        }

    # 3. Recognized op_cfg -> Verify all mandatory dimensions were explicitly supplied by user!
    op = str(op_cfg.get("op") or "")
    missing: List[Dict[str, Any]] = []
    rec_label = op

    hole_text = re.sub(
        r"(?:绕着?(?:正中间|中心)?|沿着?|在|按)?[^，,打钻排开均]{0,10}?(?:直径|半径|[øØΦ])\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?\s*的?\s*(?:分度圆|分布圆|节圆|圆周|圆圈|那一圈)",
        " ",
        clean_main,
    )
    hole_text = re.sub(
        r"(?:分度圆|分布圆|节圆)\s*(?:直径|半径)?\s*[øØΦ]?\s*\d+(?:\.\d+)?\s*(?:毫米|mm)?",
        " ",
        hole_text,
    )
    hole_text = re.sub(r"(?:并在|顺便在|再在|再从|顶面这[0-9一二三四五六七八九十两]*个孔口)[^，,]*?(?:扩|浅掏)[^，,]*", " ", hole_text)
    explicit_r = _bdim(clean_main, r"半球窝半径|球窝半径|球?半径", 0.0) or (
        _extract_number(r"(?:^|[^\u4e00-\u9fa5a-zA-Z])[rR]\s*(\d+(?:\.\d+)?)", clean_main, 0.0) if "圆角" not in clean_main else 0.0
    )
    explicit_d = (
        _extract_number(r"[øØΦ]\s*(\d+(?:\.\d+)?)", hole_text, 0.0)
        or _bdim(
            hole_text,
            r"通孔直径|盲孔直径|内孔直径|先用直径|每个孔直径|外径|直径|孔径|大径|圆通孔|通孔|盲孔|盲坑|内孔|轴孔|主轴孔|轴承大孔|轴承孔|销轴孔|顶杆孔|侧锁孔|安装孔|螺丝孔|安装眼儿?|圆洞|浅圆坑|圆坑|洞|孔|眼儿?|圆筒|圆台轮毂|中间圆台|环台|圆柱杆|粗圆柱|圆柱|柱子|圆盘|法兰",
            0.0,
        )
    )

    if op == "add_fillet":
        rec_label = "倒圆角特征"
        has_r = (
            _bdim(clean_main, r"半径|圆角", 0.0) > 0
            or bool(re.search(r"[rR]\s*\d+(?:\.\d+)?", clean_main))
            or bool(re.search(r"(?:磨成|倒成|搞成|磨个|倒个)\s*\d+(?:\.\d+)?", clean_main))
        )
        if not has_r:
            missing.append({"key": "radius", "label": "圆角半径 R (mm)", "default": 5.0, "patch_template": "，半径{val}"})

    elif op == "add_chamfer":
        rec_label = "倒 45° 斜角特征"
        ch_txt = re.sub(r"\d+(?:\.\d+)?\s*(?:度|°)\s*(?:的)?", " ", clean_main)
        has_c = (
            _extract_number(r"(?:削|倒)一?[个圈]?\s*[cC]?\s*(\d+(?:\.\d+)?)", ch_txt, 0.0) > 0
            or _bdim(ch_txt, r"倒角|斜角|距离|宽", 0.0) > 0
            or bool(re.search(r"[cC]\s*\d+(?:\.\d+)?", ch_txt))
        )
        if not has_c:
            missing.append({"key": "width", "label": "倒角距离宽度 C (mm)", "default": 2.0, "patch_template": "，倒角宽{val}mm"})

    elif op == "add_shell":
        rec_label = f"薄壁抽壳掏空（{'底面' if op_cfg.get('open_face') == 'bottom' else '顶面'}开口）"
        has_w = _bdim(clean_main, r"壁厚|壳厚|肉厚|厚度|厚|留", 0.0) > 0
        if not has_w:
            missing.append({"key": "wall", "label": "保留壁厚 (mm)", "default": 2.5, "patch_template": "，壁厚{val}mm"})

    elif op in ("cut_hole", "cut_bolt_circle", "cut_corner_holes"):
        rec_label = {"cut_hole": "打圆孔/盲孔/沉头孔", "cut_bolt_circle": "打圆周均布孔系", "cut_corner_holes": "打四角对称安装孔"}[op]
        if explicit_d <= 0 and explicit_r <= 0 and screw_m <= 0:
            missing.append({"key": "hole_d", "label": "孔的直径 Ø (mm)", "default": 10.0, "patch_template": "，直径{val}"})
        if op == "cut_bolt_circle" and float(op_cfg.get("pcd", 0.0)) <= 0 and "四个爪子" not in raw:
            missing.append({"key": "pcd", "label": "分布圆/分度圆直径 PCD (mm)", "default": 60.0, "patch_template": "，分度圆直径{val}"})
        if any(k in hole_text for k in ("盲孔", "盲坑", "浅圆坑", "浅平坑")) and float(op_cfg.get("depth", 0.0)) <= 0:
            missing.append({"key": "depth", "label": "盲孔/凹坑深度 (mm)", "default": 12.0, "patch_template": "，深{val}"})
        has_cb_word = any(k in raw for k in ("沉头", "台阶沉孔", "沉孔", "沉头坑"))
        if has_cb_word and screw_m <= 0:
            gave_cb = bool(re.search(r"(?:扩|浅掏).*?\d", raw)) or (_bdim(raw, r"沉头直径|台阶直径|沉孔直径|大孔直径|扩一圈直径", 0.0) > 0)
            if not gave_cb:
                base_hd = float(op_cfg.get("hole_d") or 6.5)
                missing.append({"key": "cbore_d", "label": "沉头大孔直径 Ø (mm)", "default": round(base_hd * 1.7, 1), "patch_template": "，顶面扩直径{val}"})
                missing.append({"key": "cbore_h", "label": "沉头深度 (mm)", "default": round(base_hd * 0.8, 1), "patch_template": "深{val}"})

    elif op == "cut_obround_slot":
        rec_label = "切腰型长圆孔/槽"
        gave_l = (_bdim(raw, r"总长|槽长|圆心距|长度|长", 0.0) > 0) or (xyz is not None)
        gave_w = (_bdim(clean_main, r"槽宽|宽度|宽", 0.0) > 0) or (xyz is not None)
        if not gave_l:
            missing.append({"key": "slot_len", "label": "腰型孔总长 (mm)", "default": 36.0, "patch_template": "，总长{val}"})
        if not gave_w:
            missing.append({"key": "slot_w", "label": "腰型孔槽宽 (mm)", "default": 10.0, "patch_template": "，槽宽{val}"})

    elif op == "cut_rect_slot":
        mode = str(op_cfg.get("open_mode") or "through")
        rec_label = "切矩形槽/方孔/缺口"
        if mode == "split_clamp_slit":
            if _bdim(clean_main, r"缝宽|口宽|槽宽|宽", 0.0) <= 0:
                missing.append({"key": "width", "label": "开口夹紧缝宽 (mm)", "default": 3.0, "patch_template": "，宽{val}"})
        elif mode == "side_bottom_notch":
            if _bdim(clean_main, r"宽", 0.0) <= 0 and not xyz:
                missing.append({"key": "width", "label": "缺口宽度 (mm)", "default": 16.0, "patch_template": "，宽{val}"})
            if _bdim(clean_main, r"总高|高|深", 0.0) <= 0 and not xyz:
                missing.append({"key": "height", "label": "缺口高度 (mm)", "default": 12.0, "patch_template": "，高{val}"})
        elif mode in ("top_through_z", "bottom_through_z", "cross_top_slots"):
            if _bdim(clean_main, r"左右宽|槽宽|槽长|宽|长", 0.0) <= 0 and ax_dx is None and not xyz:
                missing.append({"key": "length", "label": "通槽宽度 (mm)", "default": 24.0, "patch_template": "，宽{val}"})
            if _bdim(clean_main, r"往下切深|往下深|切深|槽深|深度|深", 0.0) <= 0:
                missing.append({"key": "depth", "label": "通槽切深 (mm)", "default": 8.0, "patch_template": "，深{val}"})
        elif mode in ("top_pocket", "bottom_pocket"):
            if not xyz and _bdim(clean_main, r"长|宽|边长", 0.0) <= 0:
                missing.append({"key": "length", "label": "凹槽长度 (mm)", "default": 40.0, "patch_template": "，长{val}"})
                missing.append({"key": "width", "label": "凹槽宽度 (mm)", "default": 30.0, "patch_template": "，宽{val}"})
            if float(op_cfg.get("depth", 0.0)) <= 0 or _bdim(clean_main, r"往下掏深|往下切深|掏深|切深|槽深|深度|深", 0.0) <= 0:
                missing.append({"key": "depth", "label": "凹坑深度 (mm)", "default": 5.0, "patch_template": "，深{val}"})
        else:
            if not xyz:
                if _bdim(clean_main, r"总长|槽长|长度|长|边长", 0.0) <= 0 and ax_dx is None:
                    missing.append({"key": "length", "label": "方孔长度 (mm)", "default": 30.0, "patch_template": "，长{val}"})
                if _bdim(clean_main, r"总宽|槽宽|口宽|宽度|宽", 0.0) <= 0 and ax_dz is None and "正方" not in clean_main:
                    missing.append({"key": "width", "label": "方孔宽度 (mm)", "default": 20.0, "patch_template": "，宽{val}"})

    elif op == "cut_keyway":
        rec_label = "切平键槽"
        if _bdim(clean_main, r"键宽|槽宽|宽", 0.0) <= 0:
            missing.append({"key": "width", "label": "键槽宽度 (mm)", "default": 6.0, "patch_template": "，宽{val}"})
        if _bdim(clean_main, r"往孔外深|往下算深|往里啃进去大概|键深|槽深|深", 0.0) <= 0:
            missing.append({"key": "depth", "label": "键槽深度 (mm)", "default": 3.0, "patch_template": "，深{val}"})

    elif op == "cut_outer_groove":
        rec_label = "车削外圆环槽/V带槽"
        if _bdim(clean_main, r"上下宽|槽口宽|槽宽|口宽|宽", 0.0) <= 0:
            missing.append({"key": "width", "label": "环槽宽度 (mm)", "default": 6.0, "patch_template": "，宽{val}"})
        if _bdim(raw, r"往里车深|往里深|槽深|深", 0.0) <= 0:
            missing.append({"key": "depth", "label": "环槽车深 (mm)", "default": 3.0, "patch_template": "，深{val}"})

    elif op == "cut_annular_pocket":
        rec_label = "车削环形减重凹腔"
        if _bdim(clean_main, r"外径|大径", 0.0) <= 0:
            missing.append({"key": "outer_d", "label": "环槽外径 Ø (mm)", "default": 80.0, "patch_template": "，外径{val}"})
        if _bdim(clean_main, r"内径|内圈直径|内圈", 0.0) <= 0:
            missing.append({"key": "inner_d", "label": "环槽内径 Ø (mm)", "default": 40.0, "patch_template": "，内径{val}"})
        if _bdim(raw, r"掏深|槽深|深度|深", 0.0) <= 0:
            missing.append({"key": "depth", "label": "环槽深度 (mm)", "default": 5.0, "patch_template": "，深{val}"})

    elif op == "cut_dovetail_slot":
        rec_label = "切梯形燕尾导轨槽"
        if len(all_size_nums) < 2:
            missing.append({"key": "open_w", "label": "燕尾槽窄口宽 (mm)", "default": 24.0, "patch_template": "，槽口宽{val}"})
            missing.append({"key": "wide_w", "label": "燕尾槽内底宽 (mm)", "default": 36.0, "patch_template": "，槽底宽{val}"})
            missing.append({"key": "depth", "label": "燕尾槽切深 (mm)", "default": 10.0, "patch_template": "，深{val}"})

    elif op == "cut_t_slot":
        rec_label = "铣削倒T型卡槽"
        if len(all_size_nums) < 2:
            missing.append({"key": "neck_w", "label": "上窄槽口宽 (mm)", "default": 10.0, "patch_template": "，槽口宽{val}往下切深6，加宽成18再往下切深8"})

    elif op == "cut_hemisphere_dimple":
        rec_label = "旋转切除半球窝"
        if explicit_r <= 0 and explicit_d <= 0:
            missing.append({"key": "radius", "label": "半球窝半径 R (mm)", "default": 15.0, "patch_template": "，半径{val}"})

    elif op == "cut_slope_wedge":
        rec_label = "顶角斜坡切削"
        if len(all_size_nums) == 0:
            missing.append({"key": "width", "label": "斜切退刀宽度 (mm)", "default": 15.0, "patch_template": "，顶面往里退{val}、侧面往下退{val}"})

    elif op == "cut_wrench_flats":
        rec_label = "铣削双面扳手扁位"
        if len(size_nums) == 0:
            missing.append({"key": "across_flats", "label": "两平面间留厚 (mm)", "default": 20.0, "patch_template": "，两平面之间留{val}厚、削20长"})

    elif op == "cut_linear_holes":
        is_slot_pat = float(op_cfg.get("slot_len", 0.0)) > 0
        rec_label = "线性阵列条槽/散热缝" if is_slot_pat else "线性阵列一排圆孔"
        if is_slot_pat:
            if _bdim(clean_main, r"槽宽|缝宽|左右宽|宽", 0.0) <= 0 and ax_dx is None:
                missing.append({"key": "hole_d", "label": "单条槽/缝宽度 (mm)", "default": 4.0, "patch_template": "，宽{val}"})
            if not op_cfg.get("through_channel") and _bdim(clean_main, r"总高|总长|前后长|槽长|长", 0.0) <= 0 and ax_dz is None:
                missing.append({"key": "slot_len", "label": "单条槽/缝长度 (mm)", "default": 36.0, "patch_template": "，长{val}"})
        else:
            if explicit_d <= 0 and screw_m <= 0:
                missing.append({"key": "hole_d", "label": "每个圆孔直径 Ø (mm)", "default": 8.0, "patch_template": "，直径{val}"})

    elif op == "add_symmetric_ribs":
        rec_label = "添加三角形加强筋"
        if _bdim(clean_main, r"左右厚|筋厚|厚度|厚|宽", 0.0) <= 0:
            missing.append({"key": "thickness", "label": "加强筋板厚 (mm)", "default": 6.0, "patch_template": "，厚{val}"})

    elif op == "add_cylinder_boss":
        rec_label = "叠加圆柱凸台/轮毂"
        if explicit_d <= 0 and explicit_r <= 0:
            missing.append({"key": "outer_d", "label": "圆柱凸台外径 Ø (mm)", "default": 24.0, "patch_template": "，直径{val}"})
        gave_h = _bdim(clean_main, r"往上长|往上高|往外凸出|凸出|总高|高度|长|高|伸出|厚", 0.0) > 0 or ax_dy is not None
        if not gave_h:
            missing.append({"key": "height", "label": "圆柱凸出高度/长度 (mm)", "default": 25.0, "patch_template": "，高{val}"})

    elif op == "add_box_boss":
        rec_label = "叠加方形凸台/底座"
        thick_src = re.sub(r"(?:前后|左右)\s*(?:也是)?\s*(?:厚\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:毫米|mm)?厚)", " ", clean_main)
        has_2d = (xyz is not None) or ("正方" in clean_main and len(size_nums) >= 1)
        gave_l = has_2d or (ax_dx is not None) or (_bdim(clean_main, r"左右长|左右宽|总长|长度|长|边长", 0.0) > 0)
        gave_w = has_2d or (ax_dz is not None) or ("跟底座齐平" in raw) or (_bdim(clean_main, r"前后宽|前后厚|前后长|总宽|宽度|宽", 0.0) > 0)
        gave_h = (xyz is not None and xyz[2] is not None) or (ax_dy is not None) or (_bdim(thick_src, r"往上升高|往上高|往上长|高度|高|厚度|板厚|厚", 0.0) > 0)
        if not gave_l:
            missing.append({"key": "length", "label": "方台长度 L (mm)", "default": 50.0, "patch_template": "，长{val}"})
        if not gave_w:
            missing.append({"key": "width", "label": "方台宽度 W (mm)", "default": 50.0, "patch_template": "，宽{val}"})
        if not gave_h:
            missing.append({"key": "height", "label": "方台高度/厚度 (mm)", "default": 12.0, "patch_template": "，高{val}"})

    elif op == "add_sphere_boss":
        rec_label = "叠加圆球头"
        if explicit_r <= 0 and explicit_d <= 0:
            missing.append({"key": "radius", "label": "圆球头半径 R (mm)", "default": 15.0, "patch_template": "，半径{val}"})

    elif op == "add_polygon_boss":
        rec_label = "叠加正多边形螺母柱"
        if _bdim(clean_main, r"对边宽|对边|宽|外径|直径", 0.0) <= 0:
            missing.append({"key": "across_flats", "label": "多边形对边宽 (mm)", "default": 32.0, "patch_template": "，对边宽{val}"})
        if _bdim(clean_main, r"高|长|厚", 0.0) <= 0:
            missing.append({"key": "height", "label": "多边形凸台高度 (mm)", "default": 16.0, "patch_template": "，高{val}"})

    elif op == "add_transverse_barrel":
        rec_label = "架设横向轴承圆筒立柱"
        if explicit_d <= 0:
            missing.append({"key": "outer_d", "label": "轴承圆筒外径 Ø (mm)", "default": 50.0, "patch_template": "，外径{val}"})
        if _bdim(clean_main, r"筒长|长|宽", 0.0) <= 0:
            missing.append({"key": "length", "label": "轴承圆筒长度 (mm)", "default": 52.0, "patch_template": "，长{val}"})

    elif op in ("add_twin_ears", "add_radial_lugs", "add_corner_bosses"):
        rec_label = {"add_twin_ears": "叠加双耳立板", "add_radial_lugs": "叠加外周均布凸耳", "add_corner_bosses": "立内腔四角螺丝柱"}[op]
        if len(all_size_nums) == 0:
            missing.append({"key": "height", "label": "特征关键尺寸 (mm)", "default": 20.0, "patch_template": "，高{val}"})

    if missing:
        miss_names = "、".join(f"【{m['label']}】" for m in missing)
        return {
            "ok": False,
            "status": "incomplete",
            "stage": "incremental",
            "redirect_stage": "",
            "recognized_summary": f"已识别你想做：{rec_label}",
            "error_title": f"{prefix}尺寸说得还不够：缺少 {miss_names}",
            "error_detail": f"系统已听懂你要在模型上『{rec_label}』，但从「{raw}」中没找到 {miss_names}，为防止瞎猜画错，请先确认该数值。",
            "how_to_fix": "直接在下方参数框填入数字点『补齐尺寸并立即执行』，或在原句末尾补上对应毫米数。",
            "missing_fields": missing,
            "quick_examples": [
                "在正中间上下打一个直径16的贯穿圆孔",
                "把外边四个角磨成半径5的圆角",
                "在顶面往上长一个直径24高30的圆柱凸台",
            ],
        }

    return {
        "ok": True,
        "status": "ok",
        "stage": "incremental",
        "redirect_stage": "",
        "recognized_summary": rec_label,
        "error_title": "",
        "error_detail": "",
        "how_to_fix": "",
        "missing_fields": [],
        "quick_examples": [],
    }


def _diagnose_single_base_clause(clause: str, live_builder: Optional[Dict[str, Any]], has_follow_ups: bool = False) -> Dict[str, Any]:
    """Check whether the Step-1 primary base solid clause has a recognizable shape and complete millimeter dimensions."""
    raw = (clause or "").strip()
    raw_main, _ = _split_main_and_parens(raw)
    clean_main = _strip_reference_context_numbers(raw_main)
    size_nums = _extract_size_numbers(clean_main)
    all_size_nums = _extract_size_numbers(_strip_reference_context_numbers(raw))
    xyz = _parse_xyz_shorthand(clean_main)
    ax_dx, ax_dz, ax_dy = _extract_explicit_axis_dims(clean_main)

    if live_builder is None:
        has_mod = any(k in raw for k in ("打", "挖", "切", "钻", "掏", "倒", "磨", "抽壳", "孔", "槽", "圆角", "斜角"))
        if has_mod:
            err_t = "未写第 1 步的主基体形状（这看起来像是在已有零件上加工的下一步动作）"
            err_d = f"「{raw}」包含打孔/切削/修饰动作，但没说第 1 步的零件主基体是什么形状（如底板、圆柱、圆球、法兰盘等）。"
            fix_s = "若要改当前已打开的零件，请把这句话填到下方的【下一步 · 在当前模型上继续画】专属输入框；若要新建零件，请先描述主基体形状与尺寸。"
        else:
            err_t = "未识别出具体的三维几何形状：请写出【形状名称 + 毫米尺寸】"
            err_d = f"从「{raw}」中未找到支持建模的三维几何体名称（如：长方体板、圆柱、圆球、圆锥、圆环、直齿轮、六角螺母、L型支架、法兰盘、外壳盒子等）。"
            fix_s = "请用大白话写明形状与尺寸，例如：『画一块长100宽60厚10的底板』或『画一个直径40高60的圆柱』。"
        return {
            "ok": False,
            "status": "unrecognized",
            "stage": "base",
            "redirect_stage": "incremental" if has_mod else "",
            "recognized_summary": "暂未识别出主基体形状",
            "error_title": err_t,
            "error_detail": err_d,
            "how_to_fix": fix_s,
            "missing_fields": [],
            "quick_examples": [
                "画一块长100宽60厚10的底板",
                "画一个直径40高60的圆柱",
                "画一个半径30的球",
                "画一个20个齿、模数4、齿宽厚16的直齿轮",
            ],
        }

    kind = str(live_builder.get("kind") or "")
    missing: List[Dict[str, Any]] = []
    kind_cn_map = {
        "sphere": "圆球/半球体",
        "cube": "正方体",
        "cylinder": "圆柱/圆盘/圆管",
        "plate": "长方体板件/方块",
        "hollow_box": "薄壁外壳盒",
        "cone": "圆锥/圆台体",
        "funnel": "带翻边薄壁圆锥漏斗",
        "torus": "圆环体",
        "gear": "渐开线直齿轮",
        "polygon": "正多棱柱/六角件",
        "l_bracket": "L型直角支架",
        "u_channel": "U型槽钢构件",
        "t_bracket": "T型结构支架",
        "flange": "法兰盘/端盖",
        "step_shaft": "阶梯传动轴",
        "swept_pipe": "90°扫描弯管",
        "dumbbell": "一体回转哑铃",
        "crank_link": "偏心摇臂连杆",
        "cross": "十字形底盘",
        "h_beam": "工字型支撑梁",
        "star": "星形柱体",
        "trapezoid": "梯形/楔形台体",
        "semi_cyl": "半圆柱/拱门件",
    }
    rec_label = f"新建{kind_cn_map.get(kind, '三维基体')}"

    explicit_r = _bdim(clean_main, r"球?半径", 0.0) or (
        _extract_number(r"(?:^|[^\u4e00-\u9fa5a-zA-Z])[rR]\s*(\d+(?:\.\d+)?)", clean_main, 0.0) if "圆角" not in clean_main else 0.0
    )
    explicit_d = _bdim(
        clean_main,
        r"顶上大口外径|大口外径|底面直径|下底直径|底盘直径|圆盘直径|外径|大径|底径|直径|球径|圆饼|圆柱|圆筒|圆管|主管|轮坯|皮带轮",
        0.0,
    ) or _extract_number(r"[øØΦ]\s*(\d+(?:\.\d+)?)", clean_main, 0.0)
    base_thick_src = re.sub(r"(?:前后|左右)\s*(?:也是)?\s*(?:厚\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:毫米|mm)?厚)", " ", clean_main)

    if kind == "sphere":
        if explicit_r <= 0 and explicit_d <= 0 and len(size_nums) == 0:
            missing.append({"key": "radius", "label": "球体半径 R (mm)", "default": 30.0, "patch_template": "，半径{val}"})
        if any(k in clean_main for k in ("空心", "薄壁", "球壳")) and _bdim(raw, r"壁厚|壳厚|内径|内半径|留", 0.0) <= 0:
            missing.append({"key": "wall", "label": "空心球壁厚 (mm)", "default": 3.0, "patch_template": "，壁厚{val}"})

    elif kind == "cube":
        if len(size_nums) == 0:
            missing.append({"key": "side", "label": "正方体边长 (mm)", "default": 40.0, "patch_template": "，边长{val}"})

    elif kind == "cylinder":
        strict_d_txt = re.sub(r"(?:高|厚|长|壁厚)(?:度)?\s*(?:为|是|=|:)?\s*\d+(?:\.\d+)?\s*(?:mm|毫米|cm|厘米)?", " ", clean_main)
        cyl_h_txt = re.sub(r"(?:壁厚|管壁|壳厚|肉厚)\s*(?:为|是|=|:)?\s*\d+(?:\.\d+)?\s*(?:mm|毫米|cm|厘米)?", " ", clean_main)
        gave_d = (
            _bdim(strict_d_txt, r"外径|外头|大径|底盘直径|圆盘直径|直径|半径|圆饼|圆柱|圆筒|圆管|钢管|碳管|主管|轮坯|皮带轮|轮毂|转盘", 0.0) > 0
            or bool(re.search(r"[øØΦrRdD]\s*\d", strict_d_txt))
            or (xyz is not None)
        )
        gave_h = (
            _bdim(cyl_h_txt, r"上下总厚|厚度|板厚|(?<!壁)厚|总高|高度|柱高|管长|高|拉个|截成|总长|长度|长", 0.0) > 0
            or (xyz is not None)
            or (ax_dy is not None)
        )
        if not gave_d:
            missing.append({"key": "outer_d", "label": "外径/直径 Ø (mm)", "default": 40.0, "patch_template": "，直径{val}"})
        if not gave_h:
            missing.append({"key": "height", "label": "高度/长度 H (mm)", "default": 50.0, "patch_template": "，长{val}"})
        if (not has_follow_ups) and any(k in clean_main for k in ("圆管", "钢管", "碳管", "铝管", "铜管", "空心管", "空心圆柱", "套筒")) and (
            _bdim(raw, r"内径|内孔|里头|壁厚|管壁|留", 0.0) <= 0 and not re.search(r"内孔\s*[øØΦ]?\s*\d", raw)
        ) and len(size_nums) < 3:
            missing.append({"key": "inner_d", "label": "圆管内径或壁厚 (mm)", "default": 24.0, "patch_template": "，内径{val}"})

    elif kind in ("plate", "hollow_box"):
        has_xyz3 = (xyz is not None and xyz[2] is not None)
        has_xyz2 = (xyz is not None) or bool(re.search(r"\d+(?:\.\d+)?\s*(?:毫米|mm)?\s*见方", clean_main))
        gave_l = has_xyz2 or (ax_dx is not None) or ("正方" in clean_main and len(size_nums) >= 1) or (_bdim(clean_main, r"左右长|左右宽|总长|长度|长|边长", 0.0) > 0)
        gave_w = has_xyz2 or (ax_dz is not None) or ("正方" in clean_main and len(size_nums) >= 1) or (_bdim(clean_main, r"前后宽|前后厚|前后长|总宽|宽度|宽", 0.0) > 0)
        gave_t = has_xyz3 or (ax_dy is not None) or (_bdim(base_thick_src, r"上下总厚|板厚|厚度|厚", 0.0) > 0) or (_bdim(clean_main, r"上下高|总高|高度|高", 0.0) > 0)
        if not gave_l:
            missing.append({"key": "length", "label": "长度 L (mm)", "default": 100.0, "patch_template": "，长{val}"})
        if not gave_w:
            missing.append({"key": "width", "label": "宽度 W (mm)", "default": 60.0, "patch_template": "，宽{val}"})
        if not gave_t:
            t_key = "height" if kind == "hollow_box" else "thickness"
            t_lbl = "盒子高度 H (mm)" if kind == "hollow_box" else "板厚/高度 (mm)"
            t_pat = "，高{val}" if kind == "hollow_box" else "，厚{val}"
            missing.append({"key": t_key, "label": t_lbl, "default": 35.0 if kind == "hollow_box" else 10.0, "patch_template": t_pat})

    elif kind == "cone":
        if explicit_d <= 0 and explicit_r <= 0:
            missing.append({"key": "bottom_r", "label": "底面半径 R1 (mm)", "default": 25.0, "patch_template": "，底面半径{val}"})
        if _bdim(clean_main, r"锥高|竖直高|总高|高度|高", 0.0) <= 0:
            missing.append({"key": "height", "label": "圆锥/圆台高度 H (mm)", "default": 50.0, "patch_template": "，高{val}"})
        has_top_d = (
            _bdim(raw, r"底下小口外径|小口外径|顶上小圆直径|顶上小圆|上底直径|顶面直径|顶径|小径|上口直径|上底半径|顶半径|小口半径", 0.0) > 0
            or bool(re.search(r"(?:顶上|上底|小圆|小口)[^，,]*?[øØΦ]\s*\d", raw))
        )
        if "圆台" in clean_main and not has_top_d:
            missing.append({"key": "top_r", "label": "圆台顶面小半径 R2 (mm)", "default": 12.0, "patch_template": "，上底半径{val}"})

    elif kind == "torus":
        if _bdim(clean_main, r"环半径|中心半径|大半径|外径|直径|半径", 0.0) <= 0 and explicit_r <= 0:
            missing.append({"key": "major_r", "label": "圆环中心大半径 R (mm)", "default": 35.0, "patch_template": "，半径{val}"})
        if _bdim(clean_main, r"管径|截面直径|线径|粗", 0.0) <= 0:
            missing.append({"key": "tube_d", "label": "环管粗细截面直径 Ø (mm)", "default": 10.0, "patch_template": "，管径{val}"})

    elif kind == "gear":
        if _bdim(raw, r"齿数|个齿|齿", 0.0) <= 0:
            missing.append({"key": "teeth", "label": "直齿轮齿数 z", "default": 20, "patch_template": "，{val}个齿"})
        if _bdim(raw, r"模数|模|m=", 0.0) <= 0:
            missing.append({"key": "module", "label": "齿轮模数 m (mm)", "default": 3.0, "patch_template": "，模数{val}"})
        if _bdim(raw, r"齿宽厚|齿宽|厚度|厚", 0.0) <= 0:
            missing.append({"key": "height", "label": "齿轮齿宽厚度 (mm)", "default": 14.0, "patch_template": "，齿宽厚{val}"})

    elif kind == "polygon":
        if _bdim(clean_main, r"对边宽|对边距离|对边|六角宽|宽|外径|直径", 0.0) <= 0 and explicit_d <= 0:
            missing.append({"key": "across_flats", "label": "多边形对边宽度 (mm)", "default": 30.0, "patch_template": "，对边宽{val}"})
        if _bdim(clean_main, r"厚|厚度|高|高度|长", 0.0) <= 0:
            missing.append({"key": "height", "label": "多棱柱高度/厚度 (mm)", "default": 16.0, "patch_template": "，厚{val}"})

    elif kind in ("l_bracket", "u_channel", "t_bracket"):
        has_xyz3 = (xyz is not None and xyz[2] is not None)
        has_two_legs = bool(re.search(r"两边(?:外)?(?:尺寸|长|边长)?(?:分别)?(?:都是|各是|是|为)?\s*\d", raw))
        if not has_xyz3:
            if not has_two_legs and (ax_dx is None and ax_dz is None) and _bdim(raw, r"底边长|往里拉伸|拉伸|拉个|前后长|总长|长度|长", 0.0) <= 0:
                missing.append({"key": "length", "label": "底长 L (mm)", "default": 70.0, "patch_template": "，长{val}"})
            if (ax_dx is None) and _bdim(raw, r"横梁宽|外宽|左右宽|总宽|宽度|宽", 0.0) <= 0:
                missing.append({"key": "width", "label": "宽度 W (mm)", "default": 50.0, "patch_template": "，宽{val}"})
            if not has_two_legs and _bdim(raw, r"立起来那面高|立边外高|立边高|竖板高|往上立起一块高|总高|高度|高", 0.0) <= 0:
                missing.append({"key": "height", "label": "总高度 H (mm)", "default": 55.0, "patch_template": "，高{val}"})
            if _bdim(raw, r"板壁厚|槽壁厚|板厚|壁厚|厚度|厚", 0.0) <= 0:
                missing.append({"key": "thickness", "label": "板材壁厚 T (mm)", "default": 6.0, "patch_template": "，厚{val}"})

    elif kind == "flange":
        if explicit_d <= 0:
            missing.append({"key": "flange_od", "label": "法兰底盘外径 Ø (mm)", "default": 90.0, "patch_template": "，法兰外径{val}"})
        if _bdim(raw, r"法兰厚|底厚|板厚|厚", 0.0) <= 0 and _bdim(raw, r"总高|高度|高", 0.0) <= 0:
            missing.append({"key": "flange_t", "label": "法兰底盘厚度 (mm)", "default": 8.0, "patch_template": "，底厚{val}，总高32"})

    elif kind == "swept_pipe":
        if explicit_d <= 0:
            missing.append({"key": "pipe_od", "label": "弯管外径 Ø (mm)", "default": 24.0, "patch_template": "，外径{val}"})
        if _bdim(raw, r"转弯半径|弯曲半径|弯头半径|半径", 0.0) <= 0:
            missing.append({"key": "bend_r", "label": "转弯中心半径 R (mm)", "default": 45.0, "patch_template": "，转弯半径{val}"})

    elif kind == "step_shaft":
        if _bdim(raw, r"总长|长", 0.0) <= 0:
            missing.append({"key": "total_length", "label": "阶梯轴总长 (mm)", "default": 90.0, "patch_template": "，总长{val}"})
        if len(all_size_nums) < 2:
            missing.append({"key": "mid_d", "label": "中段粗轴直径 Ø (mm)", "default": 26.0, "patch_template": "，中间直径{val}，两端直径16"})

    elif kind in ("funnel", "dumbbell", "crank_link", "cross", "h_beam", "star", "trapezoid", "semi_cyl"):
        min_req = 2 if kind in ("star", "semi_cyl") else 3
        if len(all_size_nums) < min_req:
            sample_patch_map = {
                "funnel": "，顶上大口外径120、底下小口外径28、高65、壁厚3",
                "dumbbell": "，总长160、两头配重直径70厚30、中间握把直径24",
                "crank_link": "，大头外径48、小头外径32、两头中心距90、圆筒高24、连板宽22厚12",
                "cross": "，长120、宽44、厚10",
                "h_beam": "，长140、截面总高80、翼板宽60厚12、腹板厚10",
                "star": "，半径35、厚10",
                "trapezoid": "，下底宽70、上底宽36、高35、宽45",
                "semi_cyl": "，半径30、厚25",
            }
            missing.append({"key": "_detail", "label": f"{rec_label}核心尺寸 (mm)", "default": "", "patch_template": sample_patch_map.get(kind, "")})

    if missing:
        miss_names = "、".join(f"【{m['label']}】" for m in missing)
        return {
            "ok": False,
            "status": "incomplete",
            "stage": "base",
            "redirect_stage": "",
            "recognized_summary": f"已识别主基体形状：{rec_label}",
            "error_title": f"尺寸信息还差一点：缺少 {miss_names}",
            "error_detail": f"已经听懂你想『{rec_label}』，但从「{raw}」中还没找到 {miss_names}，无法确定零件真实大小。",
            "how_to_fix": "请直接在下方缺失参数框里填入毫米数点『补齐尺寸并立即新建』，或在描述里补充该尺寸。",
            "missing_fields": missing,
            "quick_examples": [
                "画一块长100宽60厚10的底板",
                "画一个直径40高60的圆柱",
                "画一个半径30的球",
            ],
        }

    return {
        "ok": True,
        "status": "ok",
        "stage": "base",
        "redirect_stage": "",
        "recognized_summary": rec_label,
        "error_title": "",
        "error_detail": "",
        "how_to_fix": "",
        "missing_fields": [],
        "quick_examples": [],
    }


def parse_incremental_step(description: str) -> Dict[str, Any]:
    """Parse single-action OR multi-clause colloquial follow-up step(s) stacked onto the active part."""
    raw_in = (description or "").strip()
    if not raw_in:
        diag_empty = {
            "ok": False,
            "status": "incomplete",
            "stage": "incremental",
            "redirect_stage": "",
            "recognized_summary": "尚未输入下一步特征",
            "error_title": "下一步输入框还是空的",
            "error_detail": "请先在【下一步 · 在当前模型上继续画】输入框里写下你要追加的特征与尺寸。",
            "how_to_fix": "可以直接点选上方的分类动作标签（打孔 / 挖槽 / 长圆柱 / 倒圆角 / 抽壳），或输入如『在正中间打直径16的通孔』。",
            "missing_fields": [],
            "quick_examples": [t["prompt"] for t in INCREMENTAL_STEP_TEMPLATES[:4]],
        }
        return {
            "input_description": "",
            "is_incremental": True,
            "diagnosis": diag_empty,
            "order_tips": [],
            "steps": [],
            "op_cfg": None,
            "op_cfgs": [],
        }

    unsup_inc = _check_unsupported_cad_request(raw_in, stage="incremental")
    if unsup_inc is not None:
        return {
            "input_description": raw_in,
            "is_incremental": True,
            "diagnosis": unsup_inc["diagnosis"],
            "order_tips": [unsup_inc["diagnosis"]["how_to_fix"]],
            "steps": unsup_inc["steps"],
            "op_cfg": None,
            "op_cfgs": [],
        }

    desc = _normalize_colloquial_input(raw_in)
    sub_clauses = _split_compound_clauses(desc)
    op_cfgs: List[Dict[str, Any]] = []
    all_steps: List[Dict[str, Any]] = []
    prev_end = ""
    first_bad_diag: Optional[Dict[str, Any]] = None

    for idx_c, sc in enumerate(sub_clauses, 1):
        cfg, st_list, used_end = _parse_single_incremental_clause(sc, prev_end_pos=prev_end)
        if used_end:
            prev_end = used_end
        lbl = f"第 {idx_c} 小句（「{sc[:18]}{'…' if len(sc) > 18 else ''}」）" if len(sub_clauses) > 1 else ""
        c_diag = _diagnose_single_incremental_clause(sc, cfg, step_idx_label=lbl)
        if not c_diag["ok"] and first_bad_diag is None:
            first_bad_diag = c_diag
        if cfg is not None:
            op_cfgs.append(cfg)
        for st in st_list:
            enriched = _enrich_step_card(st, default_op_type="add")
            enriched["step"] = len(all_steps) + 1
            all_steps.append(enriched)

    final_diag = first_bad_diag or {
        "ok": True,
        "status": "ok",
        "stage": "incremental",
        "redirect_stage": "",
        "recognized_summary": " + ".join(s["phase"] for s in all_steps) if all_steps else "叠加特征",
        "error_title": "",
        "error_detail": "",
        "how_to_fix": "",
        "missing_fields": [],
        "quick_examples": [],
    }

    tips = ["连续叠加模式：直接在当前激活零件上追加特征（做错随时可点『↩ 撤销上一步』一键回退）！"]
    if len(op_cfgs) > 1:
        tips.insert(0, f"多步连加识别：已将这句话拆解为 {len(op_cfgs)} 个连续工序，将按顺序叠加到当前零件上！")

    return {
        "input_description": desc,
        "is_incremental": True,
        "diagnosis": final_diag,
        "order_tips": tips,
        "steps": all_steps,
        "op_cfg": op_cfgs[0] if op_cfgs else None,
        "op_cfgs": op_cfgs,
    }


# ============================================================================
# 3. Primary Base Solid Clause Parser + Multi-Clause Pipeline Orchestrator
# ============================================================================
def _parse_single_base_clause(desc: str, has_follow_ups: bool = False) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], List[str], Dict[str, Any]]:
    """Parse the primary base solid clause into (live_builder, tutorial_steps, warnings, extracted_params)."""
    raw_main, paren_txt = _split_main_and_parens(desc)
    clean_main = _strip_reference_context_numbers(raw_main)
    low = clean_main.lower()
    full_low = desc.lower()

    all_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", low)]
    first_num = all_nums[0] if all_nums else 50.0
    xyz = _parse_xyz_shorthand(clean_main)
    ax_dx, ax_dz, ax_dy = _extract_explicit_axis_dims(clean_main)

    side_len = _bdim(clean_main, r"边长|棱长|正方体|立方体|正方块", first_num)
    m_sq = re.search(r"(\d+(?:\.\d+)?)\s*(?:毫米|mm)?\s*见方", clean_main)
    sq_val = float(m_sq.group(1)) if m_sq else 0.0
    base_thick_src = re.sub(r"(?:前后|左右)\s*(?:也是)?\s*(?:厚\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:毫米|mm)?厚)", " ", clean_main)
    length = sq_val if sq_val > 0 else (ax_dx if ax_dx else (xyz[0] if xyz else _bdim(clean_main, r"往里拉伸|拉伸|拉个|截成|底边长|总长|拉一段长|长度|长", 80.0)))
    width = sq_val if sq_val > 0 else (ax_dz if ax_dz else (xyz[1] if xyz else _bdim(clean_main, r"横梁宽|翼缘宽|翼板宽|外宽|总宽|宽度|宽|对边宽|对边", 50.0)))
    thickness = (xyz[2] if (xyz and xyz[2] is not None) else 0.0) or _bdim(base_thick_src, r"齿宽厚|齿宽|上下总厚|底厚|板壁厚|槽壁厚|板厚|厚度|厚", 8.0)
    height = ax_dy if ax_dy else ((xyz[2] if (xyz and xyz[2] is not None) else 0.0) or _bdim(clean_main, r"立起来那面高|立边外高|立边高|截面总高|竖直高|上下高|总高|竖板高|柱高|锥高|管长|高度|高", 45.0))

    m_two_legs = re.search(
        r"两边(?:外)?(?:尺寸|长|边长)?(?:分别)?(?:都是|各是|是|为)?\s*(\d+(?:\.\d+)?)(?:\s*(?:毫米|mm)?\s*(?:和|与|、|\*)\s*(\d+(?:\.\d+)?))?",
        desc,
    )
    if m_two_legs:
        length = float(m_two_legs.group(1))
        height = float(m_two_legs.group(2) or m_two_legs.group(1))

    explicit_r = _bdim(clean_main, r"球?半径", 0.0)
    if explicit_r <= 0 and "圆角" not in clean_main:
        explicit_r = _extract_number(r"(?:^|[^\u4e00-\u9fa5a-zA-Z])[rR]\s*(\d+(?:\.\d+)?)", clean_main, 0.0)
    explicit_d = _bdim(clean_main, r"大圆盘外径|顶上大口外径|大口外径|上口外径|底下大圆直径|底面直径|下底直径|底盘直径|圆盘直径|外径|外头|大径|底径|直径|球径|圆饼|圆柱|圆筒|圆管|主管|轮坯|皮带轮", 0.0)
    if explicit_d <= 0:
        explicit_d = _extract_number(r"[øØΦ]\s*(\d+(?:\.\d+)?)", clean_main, 0.0)

    if explicit_d > 0:
        outer_d = explicit_d
        radius = explicit_d / 2.0
    elif explicit_r > 0:
        radius = explicit_r
        outer_d = explicit_r * 2.0
    else:
        outer_d = first_num if all_nums else 60.0
        radius = outer_d / 2.0

    top_d = _bdim(desc, r"底下小口外径|小口外径|顶上小圆直径|顶上小圆|上底直径|顶面直径|顶径|小径|上口直径", 0.0)
    if top_d <= 0:
        m_top_phi = re.search(r"(?:顶上|上底|小圆|小口)[^，,]{0,8}?[øØΦ]\s*(\d+(?:\.\d+)?)", desc)
        if m_top_phi:
            top_d = float(m_top_phi.group(1))
    top_r = _bdim(desc, r"上底半径|顶半径|小口半径", 0.0)
    if top_r > 0 and top_d <= 0:
        top_d = top_r * 2.0

    boss_d = _bdim(clean_main, r"同心凸台|中心凸台|凸起外径|凸台直径|中段直径", round(outer_d * 0.52, 1))
    inner_r = _bdim(clean_main, r"内半径", 0.0)
    inner_d = _bdim(clean_main, r"里头内孔|内径|内孔|轴孔|中心孔|通孔直径", inner_r * 2.0)
    if inner_d <= 0:
        m_bore_keep = re.search(r"(?:留个|正中间|中心|里头)[^，,]{0,10}?[øØΦ]\s*(\d+(?:\.\d+)?)\s*(?:的)?(?:通孔|内孔|轴孔)?", clean_main)
        if m_bore_keep:
            inner_d = float(m_bore_keep.group(1))
    wall_t = _bdim(desc, r"整体壁厚|壁厚都统一留|壁厚统一留|槽壁厚|壁厚|壳厚|管壁|留", 0.0)
    fillet_r = _bdim(desc, r"圆角", 3.0)
    chamfer_c = _bdim(clean_main, r"倒角|斜角", 1.0)

    m_screw = re.search(r"m(\d+(?:\.\d+)?)", low)
    screw_m = float(m_screw.group(1)) if m_screw else 4.0
    hole_cnt_m = re.search(r"(\d+)\s*[个处]\s*(?:m\d+|沉头|安装|通|小)?[孔洞眼]", low)
    hole_count = int(hole_cnt_m.group(1)) if hole_cnt_m else (6 if ("均布" in desc or "一圈" in desc) else 4)

    # Archetype classification (specific shapes first!)
    is_gear = any(k in desc for k in ("齿轮", "直齿轮", "正齿轮", "小直齿", "大直齿", "齿盘")) or ("直齿" in desc and "锥" not in desc)
    is_star = any(k in desc for k in ("五角星", "六角星", "星形"))
    is_dumbbell = any(k in desc for k in ("哑铃", "两头大中间细", "葫芦"))
    is_link_arm = any(k in desc for k in ("连杆", "摇臂", "曲柄", "两头大圆", "两头圆")) and not is_dumbbell
    is_shaft = any(k in desc for k in ("阶梯轴", "传动轴", "阶梯圆轴", "中间粗两头细")) and not is_gear and "定位轴肩" not in desc and "端盖" not in desc and "法兰" not in desc
    is_sphere = any(k in clean_main for k in ("球", "半球", "球体", "圆球", "球壳", "钢珠", "珠子", "圆珠")) and "球窝" not in clean_main
    is_torus = any(k in clean_main for k in ("圆环", "甜甜圈", "o型圈", "o形圈", "胶圈", "环体")) and "法兰" not in clean_main
    is_funnel = "漏斗" in desc
    is_cone = any(k in clean_main for k in ("圆锥", "圆台", "锥体", "锥形", "喇叭")) or is_funnel
    is_cube = any(k in clean_main for k in ("正方体", "立方体", "正方块"))
    is_polygon = any(k in clean_main for k in ("六角", "六边形", "六棱柱", "螺母", "八角", "八棱柱", "五边形", "三棱柱", "正多边形", "多棱柱")) and not ("法兰圆饼" in clean_main or "圆形法兰" in clean_main)
    is_sweep = any(k in clean_main for k in ("弯管", "扫描", "扫掠"))
    is_cross = ("十字" in desc) and not any(k in full_low for k in ("十字槽", "十字t槽", "十字t型槽", "t型槽", "十字通槽"))
    is_h_beam = any(k in full_low for k in ("工字", "h型", "h形"))
    is_trapezoid = any(k in clean_main for k in ("梯形", "燕尾块")) and "燕尾槽" not in clean_main
    is_wedge = any(k in clean_main for k in ("楔形", "斜坡块", "三角块", "直角三角")) and "加强筋" not in clean_main
    is_semi_cyl = any(k in clean_main for k in ("半圆柱", "拱门", "拱形", "d型轴"))
    is_u_channel = any(k in low for k in ("u型", "u形", "凹槽", "槽钢", "铝槽", "c型槽")) and "叉头" not in clean_main and "通槽" not in clean_main
    is_t_bracket = (
        any(k in low for k in ("t型", "t形", "t字", "丁字"))
        and "t槽" not in low
        and not any(k in clean_main for k in ("底下是一块", "底下先铺", "底板"))
    )
    is_l_bracket = any(k in low for k in ("l型", "l形", "直角l", "直角支架", "直角铝件", "角码", "角铁")) or ("支架" in clean_main and "竖板" in desc)
    is_flange = (
        (any(k in clean_main for k in ("法兰", "法兰盘", "端盖", "带底盘轴套")) or ("轴套" in clean_main and "底盘" in clean_main))
        and not is_cross and not is_funnel and not is_polygon
        and not (has_follow_ups and any(k in clean_main for k in ("圆饼", "圆盘", "大圆法兰底盘", "圆柱", "圆筒", "主管")))
    )
    has_rect_lw = (xyz is not None) or sq_val > 0 or (
        _bdim(clean_main, r"长度|长", 0.0) > 0 and _bdim(clean_main, r"宽度|宽", 0.0) > 0
    )
    is_cylinder = (
        (
            any(k in clean_main for k in ("圆柱", "圆棒", "圆杆", "圆棍", "柱子", "圆盘", "圆饼", "圆形", "大圆法兰底盘", "圆管", "钢管", "碳管", "铝管", "铜管", "管子", "主管", "空心管", "套筒", "轴套", "圆筒", "直管", "轮坯", "轮毂", "皮带轮", "带轮", "工作台", "转台", "转盘", "定位轴肩"))
            or (explicit_d > 0 and not has_rect_lw and not is_cone and not is_sphere and not is_torus and not is_polygon and not is_star and not is_semi_cyl)
        )
        and not is_flange and not is_sweep and not is_shaft and not is_dumbbell and not is_link_arm and not is_gear
    )
    is_shell_box = (
        any(k in clean_main for k in ("外壳", "盒子", "收纳盒", "壳体", "防护壳"))
        and not any(k in clean_main for k in ("实心", "毛坯", "壳体块", "盒子块"))
        and not is_sphere and not is_cylinder and not has_follow_ups
    )
    is_rect_plate = (
        any(k in clean_main for k in ("板", "底座", "方块", "方铁块", "方柱", "长方体", "台子", "叉头", "毛坯", "夹持座", "滑块", "散热器", "阀块", "分流块", "盒盖", "外壳", "盒子", "块"))
        or (xyz is not None)
        or bool(re.search(r"长\s*\d+.*宽\s*\d+", clean_main))
    )

    has_hollow = any(k in clean_main for k in ("空心", "薄壁", "掏空", "抽壳", "圆管", "管子", "套筒", "球壳", "漏斗")) or inner_d > 0 or wall_t > 0
    steps: List[Dict[str, Any]] = []
    warnings: List[str] = []
    live_builder: Optional[Dict[str, Any]] = None

    if is_gear:
        teeth = int(max(6, min(100, _bdim(clean_main, r"齿数|个齿|齿", 18.0))))
        mod = max(0.8, _bdim(clean_main, r"模数|模|m=", 3.0))
        g_thick = max(3.0, _bdim(clean_main, r"齿宽厚|齿宽|厚度|厚", thickness if _HAS_THICK_RE.search(clean_main) else 14.0))
        # Only cut default bore inside gear if clause 0 itself asked for a bore (otherwise follow-up hubs/bore clauses do it cleanly!)
        g_bore = inner_d if inner_d > 0 else (round(mod * teeth * 0.25, 1) if not has_follow_ups else 0.0)
        pitch_d = mod * teeth
        steps.append({
            "step": 2, "phase": "直齿轮基体",
            "title": f"拉伸标准渐开线直齿轮（齿数 z={teeth} · 模数 m={mod:g} · 分度圆 Ø{pitch_d:g} · 齿宽 {g_thick:g} mm）",
            "menu": "上视基准面生成标准轮齿闭合轮廓 → 特征 → 拉伸凸台（两侧对称）",
            "shortcut": f"齿顶圆 Ø{mod*(teeth+2):g} / 齿根圆 Ø{mod*(teeth-2.5):g}",
            "detail": f"围绕原点按齿顶圆 Ø{mod*(teeth+2):g}、分度圆 Ø{pitch_d:g}、齿根圆 Ø{mod*(teeth-2.5):g} 生成 {teeth} 齿对称闭合草图，两侧对称拉伸 {g_thick:g} mm。",
        })
        live_builder = {"kind": "gear", "module": mod, "teeth": teeth, "height": g_thick, "bore_d": g_bore}
        length = width = pitch_d + 2.0 * mod
        height = g_thick

    elif is_funnel:
        top_od = max(24.0, _bdim(desc, r"顶上大口外径|大口外径|上口外径|大口直径|上口直径|外径", outer_d))
        bot_od = _bdim(desc, r"底下小口外径|小口外径|出料细管外径|细管外径|出料管外径|下口外径|小口直径|下口直径", 0.0)
        if bot_od <= 0:
            m_bot_f = re.search(r"(?:底下|下口|小口|细管|出料管)[^，,]*?(?:外径|直径|[øØΦ])\s*(\d+(?:\.\d+)?)", desc)
            bot_od = float(m_bot_f.group(1)) if m_bot_f else round(top_od * 0.25, 1)
        bot_od = max(8.0, bot_od)
        cone_h = max(12.0, _bdim(desc, r"锥斗那段高|锥斗这段竖直高|锥斗竖直高|锥斗高|竖直高|锥高|高", height))
        m_flg = re.search(r"(?:往外翻出|翻出一圈|平法兰边)[^，,]*?外径\s*(\d+(?:\.\d+)?)[^，,]*?厚\s*(\d+(?:\.\d+)?)", desc)
        flange_od = float(m_flg.group(1)) if m_flg else _bdim(desc, r"翻边外径|法兰外径", 0.0)
        flange_t = float(m_flg.group(2)) if m_flg else _bdim(desc, r"翻边厚|法兰厚", 4.0 if flange_od > 0 else 0.0)
        m_spt = re.search(r"(?:往下接|出料细管|出料管|细管|直管)[^，,]*?(?:长|高)\s*(\d+(?:\.\d+)?)", desc)
        spout_l = float(m_spt.group(1)) if m_spt else _bdim(desc, r"出料管长|细管长|直管长", 0.0)
        f_wall = max(1.0, wall_t if wall_t > 0 else 2.5)
        steps.append({
            "step": 2, "phase": "薄壁漏斗回转",
            "title": f"单草图旋转一体成型带翻边出料管薄壁圆锥漏斗（总外径 Ø{max(top_od, flange_od):g} · 总高 {cone_h + spout_l:g} · 壁厚 {f_wall:g} mm）",
            "menu": "前视基准面画竖直旋转轴 + 右侧等壁厚闭合折线剖面 → 特征 → 旋转凸台 360°",
            "shortcut": "单次旋转免抽壳零破面",
            "detail": f"在前视基准面右侧依次连接顶部平翻边 Ø{flange_od or top_od:g}、锥斗斜壁（Ø{top_od:g}→Ø{bot_od:g} 高 {cone_h:g}）与底部直管（长 {spout_l:g}），向内偏移壁厚 {f_wall:g} mm 封闭后旋转 360° 一次成型。",
        })
        live_builder = {
            "kind": "funnel",
            "top_od": top_od,
            "bot_od": bot_od,
            "cone_h": cone_h,
            "flange_od": flange_od,
            "flange_t": flange_t,
            "spout_l": spout_l,
            "wall": f_wall,
        }
        length = width = max(top_od, flange_od)
        height = cone_h + spout_l

    elif is_dumbbell:
        m_mid = re.search(r"(?:中间|握把)[^，,]*?(?:直径|[øØΦ])\s*(\d+(?:\.\d+)?)[^，,]*?长\s*(\d+(?:\.\d+)?)", desc)
        m_end = re.search(r"(?:两头|两端|配重块)[^，,]*?(?:直径|[øØΦ])\s*(\d+(?:\.\d+)?)[^，,]*?(?:厚|长)\s*(\d+(?:\.\d+)?)", desc)
        mid_d = float(m_mid.group(1)) if m_mid else _bdim(desc, r"中间直径|握把直径|圆杆|细杆直径|杆径|小径", 24.0)
        mid_l = float(m_mid.group(2)) if m_mid else _bdim(desc, r"握把长|中间长", 0.0)
        end_d = float(m_end.group(1)) if m_end else max(mid_d * 1.5, _bdim(desc, r"配重块直径|两头直径|大头直径|大径|外径|直径", 60.0))
        end_l = float(m_end.group(2)) if m_end else _bdim(desc, r"配重块厚|两头厚", 0.0)
        tl = _bdim(desc, r"总长", (mid_l + 2.0 * end_l) if (mid_l > 0 and end_l > 0) else 120.0)
        if end_l <= 0 and mid_l > 0 and tl > mid_l:
            end_l = (tl - mid_l) / 2.0
        elif end_l <= 0:
            end_l = round(tl * 0.22, 1)
        steps.append({
            "step": 2, "phase": "一体回转哑铃",
            "title": f"用「旋转凸台」一次生成一体式哑铃（总长 {tl:g} · 配重 Ø{end_d:g}×{end_l:g} · 握把 Ø{mid_d:g} mm）",
            "menu": "前视基准面画中心线 + 半剖工字轮廓 → 旋转凸台 360°",
            "shortcut": "单次旋转成型",
            "detail": f"绕水平轴画出两端半径 {end_d/2:g}（宽 {end_l:g}）与中间握把半径 {mid_d/2:g} 的闭合折线，旋转 360° 一体成型。",
        })
        live_builder = {"kind": "dumbbell", "total_length": tl, "end_d": end_d, "end_len": end_l, "mid_d": mid_d}
        length, width, height = tl, end_d, end_d

    elif is_link_arm:
        cc_l = max(35.0, _bdim(desc, r"中心距|孔距|两头中心距|长", 90.0))
        d_left = max(18.0, _bdim(desc, r"大头外径|大头直径|左头直径|一头外径|大圆直径|外径", 44.0))
        d_right = max(14.0, _bdim(desc, r"小头外径|小头直径|右头直径|另一头外径|小圆直径", round(d_left * 0.72, 1)))
        h_boss = max(8.0, _bdim(desc, r"两端高|圆筒高|凸台高|总厚|高|厚", 22.0))
        bar_w = max(8.0, _bdim(desc, r"连板宽|杆宽|中间板宽|宽", round(min(d_left, d_right) * 0.65, 1)))
        bar_t = max(4.0, _bdim(desc, r"连板厚|板厚|杆厚|腹板厚", round(h_boss * 0.5, 1)))
        b1 = _bdim(desc, r"大头孔径|大孔直径|左孔直径", 0.0)
        b2 = _bdim(desc, r"小头孔径|小孔直径|右孔直径", 0.0)
        steps.append({
            "step": 2, "phase": "摇臂连杆基体",
            "title": f"对称拉伸大小双圆毂与连接腹板（中心距 {cc_l:g} · 大头 Ø{d_left:g} · 小头 Ø{d_right:g} mm）",
            "menu": "上视基准面分别对称拉伸两端圆毂与中间连接板（勾选合并结果）",
            "shortcut": "中心距定双轴基准",
            "detail": f"在 X=±{cc_l/2:g} 处画 Ø{d_left:g} 与 Ø{d_right:g} 两圆毂拉伸 {h_boss:g} mm，中间用宽 {bar_w:g}×厚 {bar_t:g} mm 腹板嵌入融合。",
        })
        live_builder = {
            "kind": "crank_link",
            "center_dist": cc_l,
            "left_od": d_left,
            "right_od": d_right,
            "boss_h": h_boss,
            "bar_w": bar_w,
            "bar_t": bar_t,
            "left_id": b1,
            "right_id": b2,
        }
        length = cc_l + (d_left + d_right) / 2.0
        width = max(d_left, d_right)
        height = h_boss

    elif is_cross:
        arm_l = _bdim(desc, r"总跨度|跨度|臂展|两条长|横竖长|总长|长", length if length > 30 else 120.0)
        arm_w = _bdim(desc, r"臂宽|宽", width if width < arm_l else round(arm_l * 0.38, 1))
        arm_t = _bdim(clean_main, r"板厚|厚|高", thickness)
        c_fil = _bdim(desc, r"八个直角全倒|直角全倒|圆角", 0.0)
        if c_fil <= 0:
            m_cf = re.search(r"直角.*?[rR]\s*(\d+(?:\.\d+)?)", desc)
            if m_cf:
                c_fil = float(m_cf.group(1))
        steps.append({
            "step": 2, "phase": "十字底盘基体",
            "title": f"单草图绘制 12 顶点正交十字轮廓并拉伸（臂展 {arm_l:g} × 臂宽 {arm_w:g} × 厚 {arm_t:g} mm）",
            "menu": "上视基准面画十字交叉矩形并剪裁内部线 → 特征 → 拉伸凸台",
            "shortcut": "单闭合轮廓零多体",
            "detail": f"以原点对称画出横竖 {arm_l:g}×{arm_w:g} mm 十字闭合多边形，拉伸 {arm_t:g} mm" + (f" 并为外周 8 条凸直角竖棱倒 R{c_fil:g} 圆角。" if c_fil > 0 else "。"),
        })
        live_builder = {"kind": "cross", "arm_span": arm_l, "arm_width": arm_w, "height": arm_t, "outer_fillet_r": c_fil}
        length, width, height = arm_l, arm_l, arm_t

    elif is_h_beam:
        beam_l = _bdim(desc, r"拉一段长|总长|梁长|长度|长", length if length > 30 else 140.0)
        tot_h = _bdim(desc, r"截面总高|总高|高", height if height > 20 else 80.0)
        m_fw = re.search(r"翼(?:板|缘)(?:都是|各是|为)?\s*宽\s*(\d+(?:\.\d+)?)\s*[,，、 ]*厚\s*(\d+(?:\.\d+)?)", desc)
        m_both_t = re.search(r"(?:腹板和翼缘|翼缘和腹板|腹板与翼板)[^，,\d]{0,10}(\d+(?:\.\d+)?)", desc)
        flange_w = float(m_fw.group(1)) if m_fw else _bdim(desc, r"翼缘宽|翼板宽|横翼板宽|宽", width if width > 15 else 60.0)
        flange_t = float(m_both_t.group(1)) if m_both_t else (float(m_fw.group(2)) if m_fw else _bdim(desc, r"翼缘厚|翼板厚|横翼板厚", 12.0))
        web_t = float(m_both_t.group(1)) if m_both_t else _bdim(desc, r"腹板厚|竖板厚", 10.0)
        steps.append({
            "step": 2, "phase": "工字钢主梁",
            "title": f"绘制对称工字形 12 顶点截面并对称拉伸（长 {beam_l:g} · 高 {tot_h:g} · 翼板 {flange_w:g}×{flange_t:g} · 腹板厚 {web_t:g} mm）",
            "menu": "右视基准面画闭合正工字轮廓 → 特征 → 拉伸凸台（两侧对称）",
            "shortcut": "单草图对称工字",
            "detail": f"在右视基准面画出上下翼板 {flange_w:g}×{flange_t:g}、中央腹板厚 {web_t:g}、总高 {tot_h:g} mm 的闭合工字截面，两侧对称拉伸 {beam_l:g} mm。",
        })
        live_builder = {
            "kind": "h_beam",
            "length": beam_l,
            "total_h": tot_h,
            "flange_w": flange_w,
            "flange_t": flange_t,
            "web_t": web_t,
        }
        length, width, height = beam_l, flange_w, tot_h

    elif is_star:
        pts_n = 6 if "六角星" in desc else 5
        r_out = max(10.0, radius)
        h_st = max(3.0, thickness if re.search(r"厚\s*\d", clean_main) else 10.0)
        steps.append({
            "step": 2, "phase": "星形拉伸",
            "title": f"绘制对称 {pts_n} 角星闭合轮廓并拉伸（外接半径 R{r_out:g} · 厚 {h_st:g} mm）",
            "menu": "上视基准面内外构造圆定顶点 → 拉伸凸台",
            "shortcut": "交替连星形顶点",
            "detail": f"以原点交替连接 {pts_n*2} 个内外星角顶点形成闭合多边形，拉伸 {h_st:g} mm。",
        })
        live_builder = {"kind": "star", "points": pts_n, "outer_r": r_out, "height": h_st}

    elif is_sphere:
        is_hemi = "半球" in clean_main
        r_val = max(2.0, radius)
        eff_wall = wall_t if (has_hollow and wall_t > 0) else (max(1.5, r_val - inner_d / 2.0) if (has_hollow and 0 < inner_d < r_val * 2) else 0.0)
        warnings.append("SolidWorks 画球必知：必须画闭合『D字半圆』旋转 360°（画整圆旋转会自相交报错）！")
        steps.append({
            "step": 2, "phase": "回转成球",
            "title": f"画闭合{'90°扇形' if is_hemi else '180°半圆'}旋转 360° 生成{'半球' if is_hemi else '圆球'}（R{r_val:g} / Ø{r_val*2:g} mm）",
            "menu": "前视基准面 → 中心线 + 半圆弧 → 特征 → 旋转凸台 360°",
            "shortcut": "半圆旋转成球",
            "detail": f"过原点画竖直中心线，右侧画半径 R{r_val:g} mm 闭合半圆，点『旋转凸台』360°。",
        })
        live_builder = {"kind": "sphere", "radius": r_val, "hemisphere": is_hemi, "wall": round(eff_wall, 2)}

    elif is_torus:
        tube_d = max(3.0, _bdim(clean_main, r"管径|截面直径|线径|粗", round(radius * 0.35, 1)))
        major_r = max(tube_d * 0.8, radius)
        steps.append({
            "step": 2, "phase": "回转成环",
            "title": f"偏心小圆绕中心轴旋转 360° 生成圆环（环中心半径 R{major_r:g} · 管径 Ø{tube_d:g} mm）",
            "menu": "前视基准面 → 竖直中心线 + 右侧偏心圆 → 旋转凸台 360°",
            "shortcut": "轴圆分离成环",
            "detail": f"在距竖直中心轴 {major_r:g} mm 处画 Ø{tube_d:g} mm 圆，旋转 360° 成环。",
        })
        live_builder = {"kind": "torus", "major_r": major_r, "tube_d": tube_d}

    elif is_cone:
        r_bot = max(4.0, radius)
        r_top = max(0.0, top_d / 2.0) if ("圆台" in clean_main or top_d > 0) else 0.0
        gave_cone_h = _bdim(clean_main, r"锥高|竖直高|总高|高度|高", 0.0)
        h_cone = max(8.0, gave_cone_h if gave_cone_h > 0 else r_bot * 1.4)
        c_wall = wall_t if (has_hollow and wall_t > 0) else 0.0
        steps.append({
            "step": 2, "phase": "回转锥台",
            "title": f"旋转生成{'空心圆台' if c_wall > 0 else ('圆台' if r_top > 0 else '圆锥')}（底 R{r_bot:g}" + (f" · 顶 R{r_top:g}" if r_top > 0 else "") + f" · 高 {h_cone:g} mm）",
            "menu": "前视基准面画半剖面 → 特征 → 旋转凸台 360°",
            "shortcut": "半剖直角梯形旋转",
            "detail": "过原点画竖直旋转轴与右侧半剖轮廓，旋转 360° 一步成型。",
        })
        live_builder = {"kind": "cone", "bottom_r": r_bot, "top_r": r_top, "height": h_cone, "wall": c_wall}

    elif is_trapezoid or is_wedge:
        w_bot = max(12.0, _bdim(clean_main, r"下底宽|底宽|下底|长", length))
        w_top = 0.0 if is_wedge else max(4.0, _bdim(clean_main, r"上底宽|顶宽|上底", round(w_bot * 0.55, 1)))
        h_trap = max(8.0, height)
        extr_d = max(8.0, width)
        steps.append({
            "step": 2, "phase": "斜面台体",
            "title": f"绘制{'直角三角楔块' if is_wedge else f'等腰梯形（下底 {w_bot:g} · 上底 {w_top:g}）'}对称拉伸（高 {h_trap:g} · 宽 {extr_d:g}）",
            "menu": "前视基准面画梯形/三角形 → 特征 → 拉伸凸台（两侧对称）",
            "shortcut": "斜侧面直接草图成型",
            "detail": "在前视基准面画出斜边闭合截面，两侧对称拉伸成型。",
        })
        live_builder = {"kind": "trapezoid", "bottom_w": w_bot, "top_w": w_top, "height": h_trap, "depth": extr_d}

    elif is_semi_cyl:
        is_arch = "拱门" in clean_main or ("拱" in clean_main and has_hollow)
        r_sc = max(10.0, radius)
        d_sc = max(8.0, thickness if re.search(r"厚\s*\d", clean_main) else width)
        leg_h = _bdim(clean_main, r"直墙高|腿高|高", round(r_sc * 0.8, 1)) if "拱" in clean_main else 0.0
        steps.append({
            "step": 2, "phase": "半圆/拱形基体",
            "title": f"绘制{'拱门' if is_arch else '半圆柱'}截面并对称拉伸（半径 R{r_sc:g} · 厚 {d_sc:g} mm）",
            "menu": "前视基准面画 180° 半圆弧封底 → 拉伸凸台",
            "shortcut": "三点圆弧封底",
            "detail": "画出半圆与直边闭合轮廓，两侧对称拉伸。",
        })
        live_builder = {"kind": "semi_cyl", "radius": r_sc, "leg_h": leg_h, "depth": d_sc, "arch_hollow": is_arch}

    elif is_cylinder:
        d_out = max(6.0, outer_d)
        gave_cyl_l = _bdim(clean_main, r"拉个|截成|管长|总长|长度|长", 0.0)
        gave_cyl_h = _bdim(clean_main, r"总高|柱高|高度|高", 0.0)
        gave_cyl_t = _bdim(base_thick_src, r"上下总厚|板厚|厚度|厚", 0.0)
        if gave_cyl_t > 0 and gave_cyl_h <= 0 and gave_cyl_l <= 0:
            h_cyl = gave_cyl_t
        elif ("圆盘" in clean_main or "圆饼" in clean_main or "底盘" in clean_main or "底座" in clean_main or "轮坯" in clean_main or "轮毂" in clean_main or "皮带轮" in clean_main or "工作台" in clean_main or "转台" in clean_main or "转盘" in clean_main) and gave_cyl_t > 0:
            h_cyl = gave_cyl_t
        elif gave_cyl_l > 0 and gave_cyl_h <= 0:
            h_cyl = gave_cyl_l
        else:
            h_cyl = gave_cyl_h if gave_cyl_h > 0 else height
        h_cyl = max(3.0, h_cyl)
        d_in = inner_d if (0 < inner_d < d_out) else (d_out - 2.0 * wall_t if (0 < wall_t < d_out / 2.0) else (round(d_out * 0.6, 1) if any(k in clean_main for k in ("圆管", "钢管", "碳管", "空心管")) else 0.0))
        steps.append({
            "step": 2, "phase": "圆柱/圆盘基体",
            "title": f"以原点拉伸{'空心圆管' if d_in > 0 else '圆柱/圆盘'}（外径 Ø{d_out:g}" + (f" · 内径 Ø{d_in:g}" if d_in > 0 else "") + f" · 厚/高 {h_cyl:g} mm）",
            "menu": "上视基准面画圆 → 特征 → 拉伸凸台",
            "shortcut": "原点锁轴心",
            "detail": f"在上视基准面以原点画 Ø{d_out:g} 圆，拉伸 {h_cyl:g} mm。",
        })
        live_builder = {"kind": "cylinder", "outer_d": d_out, "inner_d": d_in, "height": h_cyl}
        length = width = d_out
        height = h_cyl

    elif is_cube:
        a_val = max(5.0, side_len)
        steps.append({
            "step": 2, "phase": "正方体基体",
            "title": f"中心正方形对称拉伸正方体（{a_val:g} × {a_val:g} × {a_val:g} mm）",
            "menu": "上视基准面 → 中心矩形 → 拉伸凸台",
            "shortcut": "对称拉伸",
            "detail": f"以原点画 {a_val:g}×{a_val:g} 正方形，对称拉伸 {a_val:g} mm。",
        })
        live_builder = {"kind": "cube", "side": a_val}

    elif is_polygon:
        sides = 8 if "八" in clean_main else (5 if "五" in clean_main else (3 if "三" in clean_main else 6))
        across_flats = _bdim(clean_main, r"对边宽|对边距离|对边|六角宽|宽", outer_d if outer_d > 0 else 30.0)
        h_prism = thickness if re.search(r"厚\s*\d", clean_main) else (height if re.search(r"(?:高|长)\s*\d", clean_main) else round(across_flats * 0.55, 1))
        bore_p = inner_d if (0 < inner_d < across_flats * 0.85) else (round(across_flats * 0.5, 1) if ("螺母" in clean_main and not has_follow_ups) else 0.0)
        steps.append({
            "step": 2, "phase": "正多棱柱基体",
            "title": f"绘制正 {sides} 棱柱（对边宽 {across_flats:g} · 高 {h_prism:g} mm" + (f" · 内孔 Ø{bore_p:g}）" if bore_p > 0 else "）"),
            "menu": "上视基准面 → 多边形工具 → 特征 → 拉伸凸台",
            "shortcut": "内切圆定对边宽",
            "detail": f"画出对边宽 {across_flats:g} mm 的正 {sides} 边形，拉伸 {h_prism:g} mm。",
        })
        live_builder = {"kind": "polygon", "sides": sides, "across_flats": across_flats, "height": h_prism, "bore_d": bore_p}

    elif is_sweep:
        pipe_od = max(6.0, outer_d if explicit_d > 0 else 24.0)
        bend_r = max(pipe_od * 1.2, _bdim(desc, r"转弯半径|弯曲半径|弯头半径", 40.0))
        p_wall = wall_t if wall_t > 0 else 2.0
        steps.append({
            "step": 2, "phase": "路径扫描",
            "title": f"圆形轮廓扫描 90° 弯管（外径 Ø{pipe_od:g} · 壁厚 {p_wall:g} · 弯半径 R{bend_r:g} mm）",
            "menu": "前视基准面画圆弧路径 → 特征 → 扫描（圆形轮廓+薄壁）",
            "shortcut": "免画截面圆",
            "detail": f"画带 R{bend_r:g} 圆弧的 90° 路径，勾选圆形轮廓 Ø{pipe_od:g} 与薄壁 {p_wall:g} mm 扫描成型。",
        })
        live_builder = {"kind": "swept_pipe", "pipe_od": pipe_od, "bend_r": bend_r, "wall": p_wall}

    elif is_shaft:
        m_asym = re.search(
            r"左(?:头|段|端)[^，,\d]*(?:直径|[øØΦ])?\s*(\d+(?:\.\d+)?)[^，,\d]*长\s*(\d+(?:\.\d+)?).*?"
            r"中(?:间|段)[^，,\d]*(?:直径|[øØΦ])?\s*(\d+(?:\.\d+)?)[^，,\d]*长\s*(\d+(?:\.\d+)?).*?"
            r"右(?:头|段|端)[^，,\d]*(?:直径|[øØΦ])?\s*(\d+(?:\.\d+)?)[^，,\d]*长\s*(\d+(?:\.\d+)?)",
            desc,
        )
        m_sym_ends = re.search(
            r"两(?:头|端)[^，,\d]*(?:直径|[øØΦ])?\s*(\d+(?:\.\d+)?)[^，,\d]*长\s*(\d+(?:\.\d+)?).*?"
            r"中(?:间|段)[^，,\d]*(?:直径|[øØΦ])?\s*(\d+(?:\.\d+)?)[^，,\d]*长\s*(\d+(?:\.\d+)?)",
            desc,
        )
        segs_cfg = None
        if m_asym:
            d1, l1, d2, l2, d3, l3 = [float(m_asym.group(i)) for i in range(1, 7)]
            segs_cfg = [{"diameter": d1, "length": l1}, {"diameter": d2, "length": l2}, {"diameter": d3, "length": l3}]
            total_l, d_mid, d_end = l1 + l2 + l3, d2, min(d1, d3)
        elif m_sym_ends:
            de, le, dm, lm = [float(m_sym_ends.group(i)) for i in range(1, 5)]
            segs_cfg = [{"diameter": de, "length": le}, {"diameter": dm, "length": lm}, {"diameter": de, "length": le}]
            total_l, d_mid, d_end = 2.0 * le + lm, dm, de
        else:
            total_l = max(40.0, _bdim(desc, r"总长|长", 85.0))
            d_mid = max(12.0, boss_d if "中段" in desc else _bdim(desc, r"中间直径|粗径|大径", 22.0))
            d_end = max(6.0, _bdim(desc, r"左段直径|两端直径|轴端直径|小径", round(d_mid * 0.65, 1)))
        steps.append({
            "step": 2, "phase": "阶梯回转轴",
            "title": f"旋转生成阶梯圆轴（总长 {total_l:g} · 中段 Ø{d_mid:g} · 轴颈 Ø{d_end:g} mm）",
            "menu": "前视基准面画中心线 + 上半阶梯折线 → 旋转凸台 360°",
            "shortcut": "一次旋转三段轴",
            "detail": "只画上半边阶梯轮廓绕中心轴旋转 360° 一次成型。",
        })
        live_builder = {"kind": "step_shaft", "total_length": total_l, "end_d": d_end, "mid_d": d_mid}
        if segs_cfg:
            live_builder["segments"] = segs_cfg

    elif is_u_channel or is_t_bracket:
        kind_ut = "u_channel" if is_u_channel else "t_bracket"
        t_wall = _bdim(clean_main, r"槽壁厚|板壁厚|板厚|壁厚|厚度|厚", min(thickness, 12.0))
        steps.append({
            "step": 2, "phase": "型材基体",
            "title": f"绘制 {'U型槽' if is_u_channel else 'T型'} 闭合截面并对称拉伸（{length:g}×{width:g}×高{height:g} mm）",
            "menu": "右视基准面画闭合轮廓 → 特征 → 拉伸凸台（两侧对称）",
            "shortcut": "截面一次拉伸",
            "detail": f"在右视基准面画出壁厚 {t_wall:g} mm 的闭合截面，两侧对称拉伸 {length:g} mm。",
        })
        live_builder = {"kind": kind_ut, "length": length, "width": width, "height": max(16.0, height), "thickness": min(t_wall, 18.0)}

    elif is_flange:
        m_fboss = re.search(r"(?:同心凸台|中心凸台|凸台)[^，,\d]*(?:外径|直径|[øØΦ])?\s*(\d+(?:\.\d+)?)", desc)
        eff_boss_d = float(m_fboss.group(1)) if m_fboss else boss_d
        boss_proj = _bdim(desc, r"凸起|凸出|凸台高", 0.0)
        eff_tot_h = (thickness + boss_proj) if boss_proj > 0 else max(thickness + 6.0, height)
        eff_bore = inner_d if inner_d > 0 else (0.0 if has_follow_ups else 20.0)
        wants_perim_holes = any(k in clean_main for k in ("均布", "一圈", "安装孔", "螺丝孔", "分度圆", "节圆"))
        eff_h_cnt = max(3, min(12, hole_count)) if (wants_perim_holes and not has_follow_ups) else 0
        steps.append({
            "step": 2, "phase": "法兰/端盖基体",
            "title": f"同心拉伸法兰盘 Ø{outer_d:g}×{thickness:g} 与中心凸台 Ø{eff_boss_d:g}（总高 {eff_tot_h:g} mm）",
            "menu": "上视基准面同心分步拉伸",
            "shortcut": "同心原点定轴",
            "detail": f"以原点先后拉伸法兰外盘 Ø{outer_d:g} 与凸台 Ø{eff_boss_d:g}。",
        })
        live_builder = {
            "kind": "flange",
            "flange_od": outer_d,
            "flange_t": thickness,
            "boss_od": eff_boss_d,
            "total_h": eff_tot_h,
            "bore_id": min(eff_bore, eff_boss_d - 4.0) if eff_bore > 0 else 0.0,
            "hole_d": round(screw_m + 0.5, 1) if eff_h_cnt > 0 else 0.0,
            "hole_count": eff_h_cnt,
        }

    elif is_l_bracket:
        has_inline_rib = ("加强筋" in clean_main) and not has_follow_ups
        rear_wall = any(k in desc for k in ("贴着底板最后边", "最后边往上立", "后面那块竖板"))
        l_len = (ax_dz if ax_dz else length) if rear_wall else length
        l_wid = (ax_dx if ax_dx else width) if rear_wall else width
        l_tot_h = _bdim(desc, r"总高", height) if rear_wall else max(25.0, height)
        steps.append({
            "step": 2, "phase": "L型支架基体",
            "title": f"侧面一笔画 L 型直角截面并对称拉伸（底长 {l_len:g}×竖高 {l_tot_h:g}×宽 {l_wid:g} · 板厚 {thickness:g} mm）",
            "menu": "右视基准面画 L 闭合折线 → 特征 → 拉伸凸台（两侧对称）",
            "shortcut": "中面对称免建基准面",
            "detail": f"在右视基准面画厚 {thickness:g} mm 的 L 闭合轮廓，向两侧对称拉伸 {l_wid:g} mm。",
        })
        live_builder = {
            "kind": "l_bracket",
            "length": l_len,
            "width": l_wid,
            "height": max(25.0, l_tot_h),
            "thickness": min(thickness, 20.0),
            "rear_vertical_wall": rear_wall,
            "with_rib": has_inline_rib,
            "hole_d": round(screw_m + 0.5, 1) if ("孔" in clean_main and not has_follow_ups) else 0.0,
            "fillet_r": fillet_r if ("圆角" in clean_main and not has_follow_ups) else 0.0,
        }

    elif is_shell_box:
        eff_wall_box = wall_t if wall_t > 0 else 2.5
        steps.append({
            "step": 2, "phase": "薄壁盒体",
            "title": f"拉伸 {length:g}×{width:g}×{height:g} 毛坯并抽壳为壁厚 {eff_wall_box:g} mm 外壳盒",
            "menu": "上视基准面中心矩形拉伸 → 外圆角 → 抽壳",
            "shortcut": "先外圆角后抽壳",
            "detail": f"拉伸实心块，倒四角圆角，最后抽壳壁厚 {eff_wall_box:g} mm。",
        })
        live_builder = {
            "kind": "hollow_box",
            "length": length,
            "width": width,
            "height": max(15.0, height),
            "wall": min(eff_wall_box, min(length, width) * 0.2),
            "fillet_r": fillet_r if "圆角" in desc else 0.0,
        }

    elif is_rect_plate:
        eff_h = height if (re.search(r"高\s*\d", clean_main) and not _HAS_THICK_RE.search(base_thick_src)) else thickness
        bore = inner_d if (("中间" in clean_main or "中心" in clean_main) and inner_d > 0 and not has_follow_ups) else 0.0
        has_corner_h = (("四角" in clean_main or "四个角" in clean_main) and any(k in clean_main for k in ("孔", "洞", "眼")) and not has_follow_ups)
        steps.append({
            "step": 2, "phase": "矩形块/板基体",
            "title": f"用中心矩形拉伸主基体（长 {length:g} × 宽 {width:g} × 高/厚 {eff_h:g} mm）",
            "menu": "上视基准面 → 中心矩形 → 特征 → 拉伸凸台",
            "shortcut": "原点锁对称中心",
            "detail": f"在上视基准面以原点画 {length:g}×{width:g} mm 中心矩形，向上拉伸 {eff_h:g} mm。",
        })
        live_builder = {
            "kind": "plate",
            "length": length,
            "width": width,
            "thickness": eff_h,
            "center_bore": bore,
            "hole_d": (_bdim(clean_main, r"孔径|直径|孔|眼", round(screw_m + 0.5, 1))) if has_corner_h else 0.0,
            "chamfer": chamfer_c if ("倒角" in clean_main and not has_follow_ups) else 0.0,
        }

    params_summary = {
        "length_mm": round(length, 1),
        "width_mm": round(width, 1),
        "height_mm": round(height, 1),
        "thickness_mm": round(thickness, 1),
        "outer_d_mm": round(outer_d, 1),
        "inner_d_mm": round(inner_d, 1),
        "screw_m": f"M{screw_m:g}",
        "hole_count": hole_count,
    }
    return live_builder, steps, warnings, params_summary


def generate_modeling_recipe(description: str) -> Dict[str, Any]:
    """Decompose ANY single-feature OR multi-clause complex colloquial Chinese description
    into an ordered 1..N tutorial + pinpoint diagnosis + executable compound 3D build pipeline.
    """
    raw_in = (description or "").strip()
    if not raw_in:
        diag_empty = {
            "ok": False,
            "status": "incomplete",
            "stage": "base",
            "redirect_stage": "",
            "recognized_summary": "尚未输入第 1 步主基体",
            "error_title": "第 1 步输入框还是空的",
            "error_detail": "请先输入你想新建的零件形状与毫米尺寸（如：画一块长100宽60厚10的底板），或点选上方模板。",
            "how_to_fix": "点选上方任意基础几何/零件模板，或用大白话输入形状与毫米数值。",
            "missing_fields": [],
            "quick_examples": [
                "画一块长100宽60厚10的底板",
                "画一个直径40高60的圆柱",
                "画一个半径30的球",
            ],
        }
        return {
            "input_description": "",
            "extracted_params": None,
            "diagnosis": diag_empty,
            "prep_tip": "起手准备：确认右下角状态栏单位为 MMGS（毫米），草图中心锁在坐标原点。",
            "finish_tip": "完工自检：按 Ctrl+Q 强制完整重建，确认特征树无 (-) 欠定义草图。",
            "order_tips": [],
            "steps": [],
            "live_builder": None,
        }

    unsup_base = _check_unsupported_cad_request(raw_in, stage="base")
    if unsup_base is not None:
        return {
            "input_description": raw_in,
            "extracted_params": None,
            "diagnosis": unsup_base["diagnosis"],
            "prep_tip": "提示：复杂空间曲线/自由曲面建议在 SolidWorks 视口按下方标准路径手动完成。",
            "finish_tip": "完工自检：按 Ctrl+Q 强制完整重建，确认无几何自相交错误。",
            "order_tips": [unsup_base["diagnosis"]["how_to_fix"]],
            "steps": unsup_base["steps"],
            "live_builder": None,
        }

    desc = _normalize_colloquial_input(raw_in)
    clauses = _split_compound_clauses(desc)

    # Case 1: Pure incremental modifier(s) typed into Step-1 Base box (e.g. "四个角磨成R5圆角" or "在中间打直径16的孔")
    if clauses and all(_is_pure_incremental_clause(c) for c in clauses):
        inc = parse_incremental_step(desc)
        inc_diag = inc.get("diagnosis") or {}
        op_cfgs = inc.get("op_cfgs") or ([inc["op_cfg"]] if inc.get("op_cfg") else [])
        live_b = {"kind": "__append_only__", "op_cfgs": op_cfgs} if op_cfgs else None
        if inc_diag.get("ok"):
            box_diag = {
                "ok": False,
                "status": "stage_mismatch",
                "stage": "base",
                "redirect_stage": "incremental",
                "recognized_summary": f"在已有零件上叠加：{inc_diag.get('recognized_summary', '局部特征')}",
                "error_title": "填错输入框啦：这是「下一步叠加特征」，不能用来从零新建零件",
                "error_detail": f"「{desc}」是在已有模型上做局部加工（打孔/挖槽/倒圆角等），你在【第 1 步 · 新建零件主基体】里还没有画主基体。",
                "how_to_fix": "如果 SolidWorks 里已经打开了零件，请点下方『直接叠加到当前零件上』（或以后填在下方【下一步】专属输入框）；如果要新建零件，请先在【第 1 步】画一个底板/圆柱等基体！",
                "missing_fields": [],
                "quick_examples": [
                    "画一块长100宽60厚10的底板",
                    "画一个直径50高40的圆柱",
                ],
            }
        else:
            box_diag = dict(inc_diag)
            box_diag["redirect_stage"] = "incremental"
        return {
            "input_description": desc,
            "extracted_params": None,
            "diagnosis": box_diag,
            "prep_tip": "提示：局部打孔/切槽/倒角请使用下方的【下一步 · 在当前模型上继续画】专属输入框。",
            "finish_tip": "完工自检：按 Ctrl+Q 强制完整重建，确认单实体与草图完全定义。",
            "order_tips": ["识别到这是对已有零件的叠加修改特征：请使用【下一步】框直接叠加在当前打开的零件上！"],
            "steps": inc["steps"],
            "live_builder": live_b,
        }

    # Case 2: Base solid clause + 0..N sequential follow-up incremental clauses
    has_extra = len(clauses) > 1
    base_builder, raw_base_steps, warnings, params_summary = _parse_single_base_clause(clauses[0], has_follow_ups=has_extra)
    base_diag = _diagnose_single_base_clause(clauses[0], base_builder, has_follow_ups=has_extra)

    steps: List[Dict[str, Any]] = []
    for idx_bs, st in enumerate(raw_base_steps):
        enriched = _enrich_step_card(st, default_op_type="base" if idx_bs == 0 else "add")
        enriched["step"] = len(steps) + 1
        steps.append(enriched)

    follow_up_ops: List[Dict[str, Any]] = []
    prev_end = ""
    first_follow_bad: Optional[Dict[str, Any]] = None

    if base_builder is not None and has_extra:
        for idx_fc, extra_clause in enumerate(clauses[1:], 2):
            cfg, st_list, used_end = _parse_single_incremental_clause(extra_clause, prev_end_pos=prev_end)
            if used_end:
                prev_end = used_end
            lbl = f"第 {idx_fc} 步（「{extra_clause[:18]}{'…' if len(extra_clause) > 18 else ''}」）"
            f_diag = _diagnose_single_incremental_clause(extra_clause, cfg, step_idx_label=lbl)
            if not f_diag["ok"] and first_follow_bad is None:
                first_follow_bad = f_diag
            if cfg is not None:
                follow_up_ops.append(cfg)
                for st in st_list:
                    enriched = _enrich_step_card(st, default_op_type="add")
                    enriched["step"] = len(steps) + 1
                    steps.append(enriched)

        if follow_up_ops:
            base_builder = dict(base_builder)
            base_builder["follow_up_ops"] = follow_up_ops
            warnings.insert(0, f"多工序口语连招拆解：已将整段描述拆解为『第 1 步主基体 + 后续 {len(follow_up_ops)} 步特征叠加』（共 {len(steps)} 步，与左侧特征树一一对应）！")

    final_diag = base_diag if not base_diag["ok"] else (first_follow_bad or base_diag)

    if base_builder is None:
        warnings.append("暂未识别出支持自动生成的三维基体关键词（支持圆球/圆锥/漏斗/圆环/圆柱/圆盘/圆管/方体/棱柱/螺母/直齿轮/哑铃/阶梯轴/摇臂连杆/弯管/十字/工字梁/梯形/楔块/半圆拱/U槽/T件/L架/法兰端盖/外壳盒/板件等），请补充形状与尺寸。")

    return {
        "input_description": desc,
        "extracted_params": params_summary if base_builder is not None else None,
        "diagnosis": final_diag,
        "prep_tip": "起手准备：确认 SolidWorks 右下角单位为 MMGS（毫米），第 1 步主草图中心锁在坐标原点。",
        "finish_tip": "完工自检：按 Ctrl+Q 强制完整重建，确认特征树无 (-) 欠定义草图且合并为单实体。",
        "order_tips": warnings,
        "steps": steps,
        "live_builder": base_builder,
    }


# ============================================================================
# 4. Colloquial SolidWorks Feature & Menu Finder ("那个功能在哪？")
# ============================================================================
SW_FEATURE_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "normal_to",
        "name": "正视于（把歪掉的草图摆正对着自己）",
        "category": "草图与视角",
        "menu_path": "前导视图工具栏 → 视图定向 → 正视于 (Normal To)",
        "shortcut": "Ctrl + 8（或按空格键选正视于）",
        "aliases": "摆正 歪了 斜了 正面看 正对草图 垂直看 视角回正",
        "summary": "进草图后画面是斜的不好画线时，按一下 Ctrl+8 立刻把当前草图平面旋转到正对屏幕；再按一次可翻转 180° 看背面。",
        "tip": "按『空格键』也能呼出透明方向盒，直接点任意一个面就能正对那个面！",
    },
    {
        "id": "hole_wizard",
        "name": "异形孔向导（标准螺丝沉头孔 / 螺纹攻丝孔 / 锥孔）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 → 异形孔向导 (Hole Wizard)",
        "shortcut": "支持 GB 国标 M1.6~M64",
        "aliases": "打孔 挖洞 螺丝孔 沉头孔 内六角孔 螺纹孔 攻丝 螺孔 通孔 销钉孔",
        "summary": "不用自己查国标手册算 M3/M4 沉头直径和深度！选好标准 GB 和规格 M4，再切到『位置』标签页点一下平面就自动打出标准孔，出工程图还能自动生成孔标注。",
        "tip": "切到『位置』页后，先在平面随便左键点一下放下孔，再用智能尺寸标它离两条边的距离使草图点变黑！",
    },
    {
        "id": "shell",
        "name": "抽壳（把实心块一键掏空成薄壁盒子/外壳）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 → 抽壳 (Shell)",
        "shortcut": "需点选要开口的面",
        "aliases": "掏空 挖空 做盒子 薄壁 壳体 外壳 空心",
        "summary": "把实心拉伸体按固定壁厚掏空成壳体，同时移除你点选的开口面（如盒盖顶面）。",
        "tip": "如果要做圆角外壳，**先给实心块倒外圆角，再点抽壳**，这样盒子内壁也会自动带均匀圆角！",
    },
    {
        "id": "rib",
        "name": "筋（只画一根斜线自动长出三角形加强筋）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 → 筋 (Rib)",
        "shortcut": "无需画封闭三角形",
        "aliases": "加强筋 肋板 三角撑 支撑板 补强",
        "summary": "在两块垂直板中间的基准面上只画一根斜线段，点『筋』填厚度即可自动延伸贴合两侧壁面生成加强筋。",
        "tip": "如果提示无法生成，点一下属性栏里的『反转材料方向』小箭头让箭头指向内拐角即可。",
    },
    {
        "id": "combine",
        "name": "组合 / 布尔运算（两个实体合并、相减挖腔、求交集）",
        "category": "隐藏深处神技",
        "menu_path": "顶部文字菜单『插入 (Insert)』→ 特征 (Features) → 组合 (Combine)",
        "shortcut": "默认不在工具栏上！",
        "aliases": "布尔 合并实体 合体 相减 差集 交集 两个零件合一起 模具挖槽",
        "summary": "当一个零件里有多个独立实体（取消了『合并结果』）时，用『组合』做添加（合体）、删减（用一个实体在另一个上压出贴合凹槽）或共同（交集）。",
        "tip": "按钮是灰色不可点时，说明你当前只有 1 个实体（多实体零件左侧会有『实体(2)』文件夹）。",
    },
    {
        "id": "scale",
        "name": "缩放比例（整体放大缩小 / 3D打印缩水率补偿）",
        "category": "隐藏深处神技",
        "menu_path": "顶部文字菜单『插入』→ 特征 → 缩放比例 (Scale)",
        "shortcut": "可按质心或原点缩放",
        "aliases": "放大 缩小 等比缩放 尺寸翻倍 缩水率 ABS收缩",
        "summary": "按比例（如 1.005 或 0.5）把整个零件几何体一键等比缩放，也常用于英制误画成公制后乘 25.4 抢救。",
        "tip": "标准机械改尺寸请优先双击特征改草图数字；只有整体比例缩放或模具缩水补偿才用『缩放比例』。",
    },
    {
        "id": "move_body",
        "name": "移动/复制实体（在单零件内部平移或旋转实体）",
        "category": "隐藏深处神技",
        "menu_path": "顶部文字菜单『插入』→ 特征 → 移动/复制实体",
        "shortcut": "点底部『平移/旋转』按钮",
        "aliases": "移动零件 旋转角度 挪位置 摆正导入的STEP",
        "summary": "从外部导入的 STEP 文件方向歪了，不用进装配体，直接用『移动/复制实体』绕 X/Y/Z 轴转 90° 摆正！",
        "tip": "如果面板里只看到『配合』找不到输入角度的地方，点面板最底下的『平移/旋转』切换按钮就出来了！",
    },
    {
        "id": "circular_pattern",
        "name": "圆周阵列（围着圆心均布一圈孔、齿或叶片）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 →『线性阵列』下方小箭头 → 圆周阵列",
        "shortcut": "方向直接选圆柱外表面",
        "aliases": "环形阵列 绕一圈复制 均布孔 齿轮一圈 旋转复制",
        "summary": "把孔、凸台或切除特征绕中心轴等角度复制一圈（勾选『等间距』360°）。",
        "tip": "找不到中心轴？直接点击任意同心的**圆柱面或圆孔内壁**就能当作旋转轴，不用建基准轴！",
    },
    {
        "id": "mirror",
        "name": "镜像（对称复制特征或另一半整个零件）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 → 镜像 (Mirror)",
        "shortcut": "对称件只需画一半",
        "aliases": "左右对称 翻转复制 另一半 对称孔",
        "summary": "选一个基准面或零件平面作为镜子，把特征（或勾选『要镜像的实体』把整个半边模型）对称复制过去。",
        "tip": "镜像整块半边实体时记得勾选底部的『合并实体』，左右两半就会无缝焊成一体。",
    },
    {
        "id": "sweep",
        "name": "扫描凸台/切除（顺着弯曲路径长管子、电线、弹簧、螺纹）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 → 扫描 / 扫描切除",
        "shortcut": "圆管可免画截面勾选圆形轮廓",
        "aliases": "弯管 管道 弹簧 导线 轨道 沿路径拉伸 螺旋线",
        "summary": "让一个截面沿着一条弯曲轨迹线扫掠成型；画圆管或圆铁丝只需画一条路径草图，直接勾选『圆形轮廓』填直径即可！",
        "tip": "画弹簧需先在『插入 → 曲线 → 螺旋线/涡状线』生成螺旋路径，再扫描圆形轮廓。",
    },
    {
        "id": "loft",
        "name": "放样凸台（把天圆地方、不同大小的两个截面平滑连起来）",
        "category": "三维特征",
        "menu_path": "顶部『特征』选项卡 → 放样凸台/基体 (Lofted Boss)",
        "shortcut": "至少需要两个不同基准面上的草图",
        "aliases": "变截面 天圆地方 漏斗 机翼 过渡连接 异形手柄",
        "summary": "把不同平面上的两个或多个草图轮廓（例如底下是方形、上面是圆形）光滑过渡连接成实体。",
        "tip": "如果放样出来扭麻花了，拖动草图上绿色的连接控制点，让两个截面的绿点对齐同一方位角即可解开！",
    },
    {
        "id": "ref_plane",
        "name": "新建基准面（偏移平面 / 圆柱切平面 / 斜面）",
        "category": "草图与视角",
        "menu_path": "顶部『特征』选项卡 → 参考几何体 → 基准面 (Plane)",
        "shortcut": "按住 Ctrl 拖拽现有基准面可秒建平行偏移面！",
        "aliases": "建平面 半空中画草图 圆柱侧面打孔 斜面 偏移面",
        "summary": "要在半空中、斜面上或圆柱外壁切向打孔时，先建一个辅助基准面再在上面画草图。",
        "tip": "快捷神技：按住键盘 `Ctrl` 直接用鼠标拖动前视/上视基准面的边框往外拉，1 秒直接建出平行偏移基准面！",
    },
    {
        "id": "convert_entities",
        "name": "转换实体引用（把已有模型的边线一键投影描边成当前草图线）",
        "category": "草图与视角",
        "menu_path": "顶部『草图』选项卡 → 转换实体引用 (Convert Entities)",
        "shortcut": "自动全黑联动更新",
        "aliases": "投影边线 描边 复制外轮廓 引用边",
        "summary": "不用重新画一遍底面轮廓！选中已有零件的面或边线点『转换实体引用』，立刻投影成黑色完全定义的草图线，原零件改尺寸它也自动跟着变。",
        "tip": "旁边的『等距实体 (Offset Entities)』可以把轮廓往里或往外缩一圈（做止口/密封槽必用）！",
    },
    {
        "id": "sketch_text",
        "name": "草图文字（在零件表面刻字 / 凸起浮雕 Logo 编号）",
        "category": "草图与视角",
        "menu_path": "进草图 → 顶部『草图』选项卡 → 文字（大写字母 A 图标）",
        "shortcut": "拉伸 0.5mm 或切除 0.5mm",
        "aliases": "刻字 写字 印名字 浮雕文字 打标 编号",
        "summary": "在平面进草图后点『A 文字』输入汉字或英文（取消勾选『使用文档字体』即可改字号和黑体），退出后拉伸凸台或拉伸切除 0.4~0.8mm。",
        "tip": "想让文字沿着圆弧排列？先在草图画一段圆弧并勾选『作为构造线』，在文字面板『曲线』框里点选这段圆弧即可！",
    },
    {
        "id": "section_view",
        "name": "剖面视图（假想把零件切开一半检查内部孔道与装配间隙）",
        "category": "测量与检查",
        "menu_path": "画布顶部的悬浮透明前导工具栏 → 剖面视图（半个圆柱切开图标）",
        "shortcut": "仅视觉剖开，不真切坏模型",
        "aliases": "切开看里面 剖视 看内部 内部结构 螺母撞没撞",
        "summary": "拖动剖切平面实时透视零件或装配体内部盲孔、螺纹啮合与间隙，再点一次图标立即恢复完整外观。",
        "tip": "这是装配件排查内部有没有顶死、留没留够螺丝长度的最直观工具。",
    },
    {
        "id": "measure",
        "name": "测量工具（量两点距离、圆孔直径、两孔中心距、面夹角）",
        "category": "测量与检查",
        "menu_path": "顶部『评估 (Evaluate)』选项卡 → 测量（卷尺图标）",
        "shortcut": "M（直接按键盘 M 键）",
        "aliases": "量尺寸 测距离 查直径 圆心距 量角度 尺子",
        "summary": "按 M 键点任意边线看长度/直径，连续点两个圆孔内壁可直接读出两孔『中心距』以及 ΔX / ΔY / ΔZ 分量。",
        "tip": "如果按 M 没反应，检查输入法是否处于中文状态，切英文输入法按 M 秒出卷尺！",
    },
    {
        "id": "interference",
        "name": "干涉检查（排查装配体里有没有两个零件互相穿模重叠）",
        "category": "测量与检查",
        "menu_path": "装配体下 → 顶部『评估』选项卡 → 干涉检查 (Interference Detection)",
        "shortcut": "3D打印与发厂前必跑",
        "aliases": "穿模 碰撞 重叠 装不进去 打架 卡住",
        "summary": "一键算出装配体中所有互相吃进对方肉里的零件重叠体积并以鲜红色高亮显示，3D 打印与发厂前必跑！",
        "tip": "标准紧固件螺纹啮合本来就有牙型重叠，可在选项中勾选『忽略螺纹干涉』或排查大体积真碰撞。",
    },
    {
        "id": "width_mate",
        "name": "宽度配合（让滑块/支架一键自动居中卡在两面正中间！）",
        "category": "装配与配合",
        "menu_path": "装配体 → 配合 (Mate) → 切到『高级配合』标签 → 宽度 (Width)",
        "shortcut": "免算距离自动永远居中",
        "aliases": "居中配合 卡在正中间 左右对称对齐 轴承居中",
        "summary": "不用拿尺子量槽宽减块宽除以 2！『宽度选择』选外槽左右两内壁，『薄片选择』选零件左右两外壁，零件瞬间死死居中，以后槽变宽它也依然自动居中！",
        "tip": "装配体第一块主底板若不小心飘走了，在左侧特征树右键它选『固定 (Fix)』就能钉死作基准。",
    },
    {
        "id": "lost_tree",
        "name": "救急：左侧特征树（FeatureManager 设计树）突然消失不见了！",
        "category": "界面丢了救急",
        "menu_path": "键盘直接按 F9（或看画布最左边缘中间有一个极小的 ▶ 展开柄）",
        "shortcut": "F9",
        "aliases": "左边栏没了 特征树消失 找不到草图列表 侧边栏关掉了",
        "summary": "不小心误触 F9 会把左侧设计树收起，再按一下 F9 立即恢复！",
        "tip": "同理：顶部大图标工具栏不见了按 **F10**；全屏回不来了按 **F11**！",
    },
    {
        "id": "force_rebuild",
        "name": "强制完整重建（按了红绿灯还是有奇怪显示残影或属性没刷新）",
        "category": "界面丢了救急",
        "menu_path": "键盘按 Ctrl + Q（比普通 Ctrl + B 重建彻底得多）",
        "shortcut": "Ctrl + Q",
        "aliases": "刷新模型 重算质量 破面残影 红绿灯重建",
        "summary": "Ctrl+B 只重建刚改动过的特征，而 Ctrl+Q 会从特征树第 1 步开始全部彻底重算一遍，交作业与发图前必按一次！",
        "tip": "按完 Ctrl+Q 如果没有跳红叉，才说明整个特征树真正 100% 健康稳固。",
    },
    {
        "id": "fully_define_sketch",
        "name": "草图完全定义（草图线条全是蓝色能随便拽，怎么变黑锁死？）",
        "category": "草图与视角",
        "menu_path": "顶部『草图』选项卡 → 智能尺寸 (Smart Dimension) + 左侧草图名确认无 (-) 负号",
        "shortcut": "蓝色=欠定义(-) / 黑色=完全定义",
        "aliases": "蓝色线条 变黑 锁死 随便拽 欠定义 固定草图 原点重合 智能尺寸",
        "summary": "草图线是蓝色说明还缺『位置尺寸』或『大小尺寸』！先把图形中心或一角拖到红色坐标原点重合，再用智能尺寸标齐长宽/直径，所有线条变纯黑即完全锁死。",
        "tip": "复杂导入草图懒得一个个标？点顶部『工具 → 尺寸 → 完全定义草图』点计算打勾即可一键全变黑！",
    },
    {
        "id": "material_and_mass",
        "name": "赋予材质与质量属性（换 6061 铝合金并计算零件有多重/克数）",
        "category": "测量与检查",
        "menu_path": "左侧特征树右键『材质 <未指定> → 编辑材质』；顶部『评估 → 质量属性』",
        "shortcut": "自动算克数/体积/重心",
        "aliases": "换材质 6061铝合金 算重量 有多重 质量属性 密度 重心 转动惯量",
        "summary": "先在左侧特征树『材质』右键选铝合金/45钢/ABS塑料点应用，再去顶部『评估 → 质量属性』即可精确读出质量（克/千克）、体积和重心坐标。",
        "tip": "也可以直接在 Rockbell『规格海报 & 材质』或右侧边栏一键秒赋常用国标材料并自动重算总重！",
    },
    {
        "id": "make_2d_drawing",
        "name": "从零件制作 2D 工程图（把 3D 零件一键摆成标准三视图去标尺寸）",
        "category": "三维特征",
        "menu_path": "顶部『文件 → 从零件制作工程图』→ 从右侧『视图调色板』拖入主/俯/左三视图",
        "shortcut": "自动投影对齐三视图",
        "aliases": "出2D工程图 三视图 标尺寸 出图纸 投影视图 图框 标题栏",
        "summary": "不用在 CAD 里手画三视图！选好 A4/A3 图框后，从右侧调色板把『前视』拖进图纸，鼠标往上/往右一拉就自动生成严格对齐的俯视图、左视图和等轴测图！",
        "tip": "进工程图后点『注解 → 模型项目』还能把建模时标的尺寸一键全部自动导入到三视图上。",
    },
    {
        "id": "display_style_transparency",
        "name": "显示样式与半透明玻璃外观（去掉表面黑框棱线 / 线架图 / 透明看内部）",
        "category": "草图与视角",
        "menu_path": "画布顶部悬浮前导工具栏 →『显示样式（立方体图标）』；右键零件 →『更改透明度』",
        "shortcut": "不带边线上色 / 75% 半透明",
        "aliases": "去掉黑框 黑边棱线 眼花 不带黑边 线架图 半透明 玻璃透明 隐藏线可见",
        "summary": "点画布顶部的立方体『显示样式』可切换『带边线上色 / 不带边线上色（去黑边更清爽）/ 隐藏线可见 / 线架图』；右键零件选『更改透明度』一秒变半透明玻璃态！",
        "tip": "渲染答辩大图时切到『不带边线上色』+ 开启小电视图标里的『RealView / 环境阻挡』质感直接拉满。",
    },
]


def search_sw_features(query: str = "", category: str = "") -> List[Dict[str, Any]]:
    """Fuzzy keyword + colloquial alias search over SolidWorks high-frequency features & rescues."""
    q = (query or "").strip().lower()
    cat = (category or "").strip()
    tokens = [t for t in re.split(r"[\s,，、/]+", q) if t]

    scored = []
    for item in SW_FEATURE_CATALOG:
        if cat and cat != "全部" and item["category"] != cat:
            continue
        if not tokens:
            scored.append((100, item))
            continue
        hay_primary = (item["name"] + " " + item["aliases"] + " " + item["shortcut"]).lower()
        hay_full = hay_primary + " " + (item["menu_path"] + " " + item["summary"] + " " + item["tip"]).lower()
        score = 0
        for tok in tokens:
            if tok in hay_primary:
                score += 15
            elif tok in hay_full:
                score += 6
            else:
                ch_hits = sum(1 for ch in set(tok) if "\u4e00" <= ch <= "\u9fff" and ch in hay_primary)
                if ch_hits >= 2:
                    score += ch_hits * 3
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: -x[0])
    return [x[1] for x in scored]


# ============================================================================
# 5. Fastener Hole & 3D-Printing Clearance Reference Data
# ============================================================================
FASTENER_CLEARANCE_TABLE: List[Dict[str, Any]] = [
    {"size": "M2", "pitch": 0.4, "cnc_through": 2.2, "fdm_through": 2.35, "sla_through": 2.25, "cbore_d": 4.3, "cbore_h": 2.2, "self_tap_fdm": 1.75, "heat_insert_d": 3.2, "heat_insert_depth": 4.0, "nut_across_flats": 4.0, "nut_trap_fdm": 4.2},
    {"size": "M2.5", "pitch": 0.45, "cnc_through": 2.7, "fdm_through": 2.85, "sla_through": 2.75, "cbore_d": 5.0, "cbore_h": 2.7, "self_tap_fdm": 2.2, "heat_insert_d": 3.5, "heat_insert_depth": 4.5, "nut_across_flats": 5.0, "nut_trap_fdm": 5.2},
    {"size": "M3", "pitch": 0.5, "cnc_through": 3.2, "fdm_through": 3.4, "sla_through": 3.3, "cbore_d": 6.0, "cbore_h": 3.2, "self_tap_fdm": 2.7, "heat_insert_d": 4.2, "heat_insert_depth": 5.0, "nut_across_flats": 5.5, "nut_trap_fdm": 5.7},
    {"size": "M4", "pitch": 0.7, "cnc_through": 4.3, "fdm_through": 4.5, "sla_through": 4.35, "cbore_d": 7.8, "cbore_h": 4.2, "self_tap_fdm": 3.5, "heat_insert_d": 5.6, "heat_insert_depth": 6.5, "nut_across_flats": 7.0, "nut_trap_fdm": 7.25},
    {"size": "M5", "pitch": 0.8, "cnc_through": 5.3, "fdm_through": 5.5, "sla_through": 5.4, "cbore_d": 9.2, "cbore_h": 5.2, "self_tap_fdm": 4.4, "heat_insert_d": 6.4, "heat_insert_depth": 8.0, "nut_across_flats": 8.0, "nut_trap_fdm": 8.25},
    {"size": "M6", "pitch": 1.0, "cnc_through": 6.4, "fdm_through": 6.6, "sla_through": 6.5, "cbore_d": 11.0, "cbore_h": 6.3, "self_tap_fdm": 5.3, "heat_insert_d": 8.0, "heat_insert_depth": 9.0, "nut_across_flats": 10.0, "nut_trap_fdm": 10.3},
    {"size": "M8", "pitch": 1.25, "cnc_through": 8.4, "fdm_through": 8.7, "sla_through": 8.55, "cbore_d": 14.0, "cbore_h": 8.3, "self_tap_fdm": 7.1, "heat_insert_d": 10.0, "heat_insert_depth": 11.0, "nut_across_flats": 13.0, "nut_trap_fdm": 13.35},
]

PRINT_FIT_GRADES: List[Dict[str, Any]] = [
    {"grade": "过盈压入（紧配敲进去不掉）", "single_side_mm": 0.05, "diam_delta_mm": "+0.10 mm", "example": "Ø8mm 光轴死死卡在打印件孔里：孔画 Ø8.10 mm（竖孔）/ Ø8.15 mm（横孔）"},
    {"grade": "过渡定位（手用力按能装上、不晃）", "single_side_mm": 0.10, "diam_delta_mm": "+0.20 mm", "example": "盒盖止口插接、轴承外圈压入 3D 打印座（如 608 外径 22mm → 孔画 Ø22.15~22.20 mm）"},
    {"grade": "顺滑插拔 / 滑动抽屉", "single_side_mm": 0.20, "diam_delta_mm": "+0.40 mm", "example": "滑块导轨、电池仓推拉盖、螺丝顺畅穿过通孔"},
    {"grade": "自由旋转铰链 / 一体打印活动件", "single_side_mm": 0.30, "diam_delta_mm": "+0.60 mm", "example": "转轴与轴套自由转动不卡死、一体打印活页铰链"},
]

COMMON_BEARINGS: List[Dict[str, Any]] = [
    {"model": "608ZZ (最常用滑板/小车轴承)", "id_mm": 8, "od_mm": 22, "b_mm": 7, "fdm_hole_mm": 22.18, "shoulder_od_mm": 19.0},
    {"model": "688ZZ (薄壁轻量机器人关节)", "id_mm": 8, "od_mm": 16, "b_mm": 5, "fdm_hole_mm": 16.15, "shoulder_od_mm": 14.0},
    {"model": "625ZZ (3D打印机V轮/M5轴常用)", "id_mm": 5, "od_mm": 16, "b_mm": 5, "fdm_hole_mm": 16.15, "shoulder_od_mm": 13.5},
    {"model": "MR105ZZ (微型舵机/连杆副轴)", "id_mm": 5, "od_mm": 10, "b_mm": 4, "fdm_hole_mm": 10.12, "shoulder_od_mm": 8.6},
    {"model": "6700ZZ (10mm轴超薄轴承)", "id_mm": 10, "od_mm": 15, "b_mm": 4, "fdm_hole_mm": 15.15, "shoulder_od_mm": 13.6},
]
