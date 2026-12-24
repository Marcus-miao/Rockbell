"""Beginner Modeling Coach: Natural-Language Feature-to-Steps Recipe Planner,
Colloquial SolidWorks Feature/Menu Finder, and Fastener/3D-Print Tolerance Reference.
"""

import re
from typing import Any, Dict, List


# ============================================================================
# 1. Preset Example Prompts for Beginner Modeling Step Generator
# ============================================================================
RECIPE_TEMPLATES = [
    {
        "id": "l_bracket",
        "label": "L型带加强筋电机支架",
        "prompt": "画一个长70宽50厚6的L型直角支架，竖板高55，中间加一块三角形加强筋，底面打4个M4沉头安装孔，外边缘倒R3圆角",
    },
    {
        "id": "sphere_demo",
        "label": "圆球 / 半球 / 空心球壳",
        "prompt": "画一个半径30的球",
    },
    {
        "id": "cyl_cone_demo",
        "label": "圆柱 / 圆管 / 圆锥体",
        "prompt": "画一个外径40内径24高60的空心圆管",
    },
    {
        "id": "mount_plate",
        "label": "四角沉头孔安装底板",
        "prompt": "长100宽60厚8的矩形安装底板，正中间挖一个直径28的圆孔，四个角各打一个M4通孔，四周倒C1.5斜角",
    },
    {
        "id": "flange_bushing",
        "label": "圆周均布6孔法兰轴套",
        "prompt": "底盘直径90厚8的圆形法兰，中间凸起外径44高32的圆柱，中心贯穿直径20通孔，底盘一圈均布6个M5安装孔",
    },
    {
        "id": "shell_box",
        "label": "薄壁圆角电子外壳盒",
        "prompt": "长90宽65高35的圆角塑料外壳盒子，四角圆角R6，顶部开口掏空壁厚2.5mm",
    },
    {
        "id": "hex_nut_prism",
        "label": "正六角螺母 / 多棱柱",
        "prompt": "对边宽30厚16的正六角螺母块，中心贯穿直径16通孔",
    },
    {
        "id": "step_shaft",
        "label": "阶梯传动圆轴",
        "prompt": "总长85的阶梯圆轴，左段直径14长25，中段直径22长35，右段直径14长25",
    },
]


def _extract_number(pattern: str, text: str, default: float) -> float:
    m = re.search(pattern, text, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return default


def generate_modeling_recipe(description: str) -> Dict[str, Any]:
    """Parse a plain-Chinese part description (covering both basic 3D geometric primitives
    like spheres/cylinders/cones/cubes/toruses/prisms and mechanical parts like brackets/flanges/boxes)
    and output step-by-step SolidWorks instructions + live parametric 3D builder config.
    """
    desc = (description or "").strip()
    if not desc:
        desc = RECIPE_TEMPLATES[0]["prompt"]

    low = desc.lower()

    # Fallback bare number for concise prompts like "画一个半径30的球" or "边长40的正方体"
    all_nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", low)]
    first_num = all_nums[0] if all_nums else 50.0

    dims_3 = re.search(r"(\d+(?:\.\d+)?)\s*[*x×]\s*(\d+(?:\.\d+)?)\s*[*x×]\s*(\d+(?:\.\d+)?)", low)
    side_len = _extract_number(r"(?:边长|棱长|方体|方块)\s*(\d+(?:\.\d+)?)", desc, first_num)
    length = float(dims_3.group(1)) if dims_3 else _extract_number(r"(?:长|长度|总长)\s*(\d+(?:\.\d+)?)", desc, 80.0)
    width = float(dims_3.group(2)) if dims_3 else _extract_number(r"(?:宽|宽度|对边宽|对边)\s*(\d+(?:\.\d+)?)", desc, 50.0)
    thickness = float(dims_3.group(3)) if dims_3 else _extract_number(r"(?:厚|厚度|底厚)\s*(\d+(?:\.\d+)?)", desc, 6.0)
    height = _extract_number(r"(?:高|高度|竖板高|总高|柱高|锥高|管长)\s*(\d+(?:\.\d+)?)", desc, 50.0)

    # Distinguish explicit radius vs explicit diameter
    explicit_r = _extract_number(r"(?:球?半径)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
    if explicit_r <= 0 and "圆角" not in desc:
        explicit_r = _extract_number(r"(?:^|[^\u4e00-\u9fa5a-zA-Z])[rR]\s*(\d+(?:\.\d+)?)", desc, 0.0)
    explicit_d = _extract_number(r"(?:直径|外径|大径|底径|底面直径|底盘直径|圆盘直径|球径|[øØΦ])\s*(\d+(?:\.\d+)?)", desc, 0.0)

    if explicit_d > 0:
        outer_d = explicit_d
        radius = explicit_d / 2.0
    elif explicit_r > 0:
        radius = explicit_r
        outer_d = explicit_r * 2.0
    else:
        outer_d = first_num if all_nums else 60.0
        radius = outer_d / 2.0

    top_d = _extract_number(r"(?:上底直径|顶径|小径|顶面直径)\s*[øØ]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
    top_r = _extract_number(r"(?:上底半径|顶半径)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
    if top_r > 0 and top_d <= 0:
        top_d = top_r * 2.0

    boss_d = _extract_number(r"(?:凸起外径|凸台直径|中段直径)\s*[øØ]?\s*(\d+(?:\.\d+)?)", desc, round(outer_d * 0.52, 1))
    inner_r = _extract_number(r"(?:内半径)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
    inner_d = _extract_number(r"(?:内径|内孔|通孔直径|中心.*?直径|贯穿.*?直径|中间.*?直径|孔径)\s*[øØ]?\s*(\d+(?:\.\d+)?)", desc, inner_r * 2.0)
    wall_t = _extract_number(r"(?:壁厚|壳厚|管壁)\s*(\d+(?:\.\d+)?)", desc, 0.0)
    fillet_r = _extract_number(r"(?:圆角)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 3.0)
    chamfer_c = _extract_number(r"(?:倒角|斜角)\s*[cC]?\s*(\d+(?:\.\d+)?)", desc, 1.0)

    m_screw = re.search(r"m(\d+(?:\.\d+)?)", low)
    screw_m = float(m_screw.group(1)) if m_screw else 4.0
    hole_cnt_m = re.search(r"(\d+)\s*个\s*(?:m\d+|沉头|安装|通)?孔", low)
    hole_count = int(hole_cnt_m.group(1)) if hole_cnt_m else (6 if "均布" in desc or "一圈" in desc else 4)

    # Classify geometric archetype (primitives first, then composite mechanical structures!)
    is_sphere = any(k in desc for k in ("球", "半球", "球体", "圆球", "球壳"))
    is_torus = any(k in desc for k in ("圆环", "甜甜圈", "o型圈", "o形圈", "胶圈", "环体")) and "法兰" not in desc
    is_cone = any(k in desc for k in ("圆锥", "圆台", "锥体", "锥形", "漏斗"))
    is_cube = any(k in desc for k in ("正方体", "立方体"))
    is_polygon = any(k in desc for k in ("六角", "六边形", "六棱柱", "螺母", "八角", "八棱柱", "五边形", "三棱柱", "正多边形", "多棱柱"))
    is_sweep = any(k in desc for k in ("弯管", "扫描", "扫掠", "弹簧", "螺旋"))
    is_shaft = any(k in desc for k in ("阶梯轴", "传动轴", "阶梯圆轴")) and "法兰" not in desc
    is_flange = any(k in desc for k in ("法兰", "法兰盘", "带底盘轴套")) or ("轴套" in desc and ("均布" in desc or "底盘" in desc))
    is_cylinder = (
        any(k in desc for k in ("圆柱", "圆棒", "圆杆", "圆盘", "圆饼", "圆管", "空心管", "套筒", "圆筒", "直管"))
        and not is_flange and not is_sweep and not is_shaft
    )
    is_u_channel = any(k in low for k in ("u型", "u形", "凹槽", "槽钢", "c型槽"))
    is_t_bracket = any(k in low for k in ("t型", "t形", "丁字"))
    is_l_bracket = any(k in low for k in ("l型", "l形", "直角支架", "角码", "竖板"))
    is_shell_box = any(k in desc for k in ("抽壳", "掏空", "外壳", "盒子", "收纳盒", "壳体")) and not is_sphere and not is_cylinder

    has_hollow = any(k in desc for k in ("空心", "薄壁", "掏空", "抽壳", "圆管", "套筒", "球壳")) or inner_d > 0 or wall_t > 0
    has_rib = any(k in desc for k in ("加强筋", "筋", "肋板", "三角筋"))
    has_counterbore = any(k in desc for k in ("沉头", "内六角"))
    has_threaded = any(k in desc for k in ("螺纹孔", "攻丝", "螺孔"))
    has_holes = (has_counterbore or has_threaded or ("孔" in desc)) and not is_sphere and not is_torus and not is_cone
    if is_cylinder and "个" not in desc and not m_screw:
        # Single coaxial bore in a tube/cylinder is already handled by inner_d, not bolt-pattern holes
        has_holes = False
    if is_polygon and "个" not in desc:
        has_holes = False

    has_circular_pat = any(k in desc for k in ("均布", "一圈", "圆周阵列", "环形"))
    has_mirror = any(k in desc for k in ("对称", "镜像"))
    has_slot = any(k in desc for k in ("键槽", "腰型孔", "长圆孔", "插口", "开槽", "开口"))
    has_fillet = "圆角" in desc
    has_chamfer = any(k in desc for k in ("倒角", "斜角")) or bool(re.search(r"\bc\d+", low))

    steps: List[Dict[str, Any]] = []
    warnings: List[str] = []
    live_builder = None

    # Step 1: Universal Unit & Origin Preparation
    steps.append({
        "step": 1,
        "phase": "起手准备",
        "title": "确认毫米单位制（MMGS）并将几何中心对齐坐标原点",
        "menu": "右下角状态栏 → 确认显示「MMGS」",
        "shortcut": "Ctrl + N 新建零件",
        "detail": (
            "新建零件后先看一眼窗口右下角是否为 MMGS（毫米·克·秒）。\n"
            "新手黄金习惯：永远把草图的圆心或对称中心点在红色『坐标原点』上，这样草图一步变黑完全定义，后续剖视或镜像也天然对称。"
        ),
    })

    # Step 2: Archetype-Specific Base Solid Construction
    if is_sphere:
        is_hemi = "半球" in desc
        r_val = max(2.0, radius)
        d_val = r_val * 2.0
        eff_wall = wall_t if (has_hollow and wall_t > 0) else (max(1.5, r_val - inner_d / 2.0) if (has_hollow and 0 < inner_d < d_val) else 0.0)
        warnings.append("SolidWorks 工具栏里没有现成的『画球按钮』！标准画法是画一个闭合半圆（D字形）用『旋转凸台 360°』生成——千万不要画整圆去旋转，整圆跨越旋转轴两侧会报自相交错误！")
        if is_hemi:
            steps.append({
                "step": len(steps) + 1,
                "phase": "回转成球",
                "title": f"画 90° 四分之一扇形并旋转 360° 生成半球（R{r_val:g} / Ø{d_val:g} mm）",
                "menu": "前视基准面草图 → 特征 → 旋转凸台/基体",
                "shortcut": "旋转角度 360°",
                "detail": (
                    f"1. 选『前视基准面』进入草图，从原点向上画竖直中心线（旋转轴）；\n"
                    f"2. 从 `(0, {r_val:g})` 到 `({r_val:g}, 0)` 以原点为圆心画 90° 圆弧，再用两条直线连回原点封成扇形（全黑完全定义）；\n"
                    "3. 点击『特征 → 旋转凸台/基体』，旋转 360° 打勾即得标准半球！"
                ),
            })
        else:
            hollow_note = f"\n4. 空心球壳：再点『特征 → 抽壳』填壁厚 {eff_wall:g} mm（不选任何移除面，直接打勾即得封闭空心球；或在草图画内外双半圆环直接旋转）！" if eff_wall > 0 else ""
            steps.append({
                "step": len(steps) + 1,
                "phase": "回转成球",
                "title": f"画闭合半圆（D字轮廓）旋转 360° 生成标准球体（半径 R{r_val:g} / 直径 Ø{d_val:g} mm）",
                "menu": "前视基准面草图 → 中心线 + 半圆弧 → 特征 → 旋转凸台/基体",
                "shortcut": "切勿用整圆旋转",
                "detail": (
                    f"1. 选『前视基准面』进入草图，过原点画一根竖直『中心线』作为旋转轴；\n"
                    f"2. 最快画半圆法：以原点画直径 Ø{d_val:g} mm 的圆 → 画一条竖直实线穿过原点把圆一分为二 → 用『剪裁实体（强劲剪裁）』划掉左半边圆弧，只留右半边闭合 D 字形；\n"
                    f"3. 点击『特征 → 旋转凸台/基体』，旋转轴选刚才的竖直中心线，角度 360° 打勾即成完美圆球！{hollow_note}"
                ),
            })
        live_builder = {
            "kind": "sphere",
            "radius": r_val,
            "hemisphere": is_hemi,
            "wall": round(eff_wall, 2) if eff_wall > 0 else 0.0,
        }
        length = width = d_val
        height = r_val if is_hemi else d_val

    elif is_torus:
        tube_d = _extract_number(r"(?:管径|截面直径|线径|粗)\s*[øØ]?\s*(\d+(?:\.\d+)?)", desc, max(4.0, round(radius * 0.35, 1)))
        major_r = max(tube_d * 0.8, radius)
        steps.append({
            "step": len(steps) + 1,
            "phase": "回转成环",
            "title": f"偏心小圆绕中心轴旋转 360° 生成圆环（环中心半径 R{major_r:g} · 截面直径 Ø{tube_d:g}）",
            "menu": "前视基准面草图 → 特征 → 旋转凸台/基体",
            "shortcut": "旋转轴与圆分离",
            "detail": (
                "1. 选『前视基准面』，过原点画一根竖直『中心线』作为旋转中心轴；\n"
                f"2. 在中心线右侧画一个小圆，标小圆直径 Ø{tube_d:g} mm，标小圆圆心到竖直中心线的水平距离为 {major_r:g} mm（并给圆心与原点添加『水平』几何关系使草图全黑）；\n"
                "3. 点『特征 → 旋转凸台/基体』，选竖直中心线旋转 360° 即得圆环！"
            ),
        })
        live_builder = {"kind": "torus", "major_r": major_r, "tube_d": tube_d}
        length = width = round((major_r + tube_d / 2.0) * 2.0, 1)
        height = tube_d

    elif is_cone:
        r_bot = max(4.0, radius)
        r_top = max(0.0, top_d / 2.0) if ("圆台" in desc or "漏斗" in desc or top_d > 0) else 0.0
        h_cone = max(8.0, height if re.search(r"高\s*\d", desc) else r_bot * 1.5)
        shape_word = f"直角梯形（下底半径 {r_bot:g}、上底半径 {r_top:g}、高 {h_cone:g}）" if r_top > 0 else f"直角三角形（底边半径 {r_bot:g}、高 {h_cone:g}）"
        steps.append({
            "step": len(steps) + 1,
            "phase": "回转成锥",
            "title": f"画{('圆台半截面' if r_top > 0 else '直角三角形')}旋转 360° 生成{('圆台' if r_top > 0 else '圆锥')}",
            "menu": "前视基准面草图 → 特征 → 旋转凸台/基体",
            "shortcut": "单侧闭合截面旋转",
            "detail": (
                "1. 选『前视基准面』，过原点向上画竖直『中心线』作为旋转轴；\n"
                f"2. 用直线工具紧贴中心线右侧画出闭合 {shape_word}；\n"
                "3. 点『特征 → 旋转凸台/基体』旋转 360° 一次成型！"
            ),
        })
        live_builder = {"kind": "cone", "bottom_r": r_bot, "top_r": r_top, "height": h_cone}
        length = width = r_bot * 2.0
        height = h_cone

    elif is_cylinder:
        d_out = max(6.0, outer_d)
        h_cyl = thickness if ("圆盘" in desc or "圆饼" in desc) and re.search(r"厚\s*\d", desc) else (
            length if ("管" in desc or "棒" in desc or "杆" in desc) and re.search(r"长\s*\d", desc) and not re.search(r"高\s*\d", desc) else height
        )
        h_cyl = max(3.0, h_cyl)
        d_in = inner_d if (0 < inner_d < d_out) else (d_out - 2.0 * wall_t if (0 < wall_t < d_out / 2.0) else (round(d_out * 0.6, 1) if ("管" in desc or "空心" in desc or "套筒" in desc) else 0.0))
        if d_in > 0:
            steps.append({
                "step": len(steps) + 1,
                "phase": "主基体",
                "title": f"同心双圆一次拉伸生成空心圆管（外径 Ø{d_out:g} · 内径 Ø{d_in:g} · 高 {h_cyl:g} mm）",
                "menu": "上视基准面画同心双圆 → 特征 → 拉伸凸台/基体",
                "shortcut": "双圆同草图免二次切除",
                "detail": (
                    f"1. 选『上视基准面』进入草图，以坐标原点为圆心连续画两个同心圆，分别标外径 Ø{d_out:g} mm 和内径 Ø{d_in:g} mm；\n"
                    f"2. 直接点『特征 → 拉伸凸台/基体』，深度填 {h_cyl:g} mm（推荐选『两侧对称』）打勾一步出管，连第二次拉伸切除都省了！"
                ),
            })
        else:
            steps.append({
                "step": len(steps) + 1,
                "phase": "主基体",
                "title": f"以原点画圆拉伸生成实心圆柱（直径 Ø{d_out:g} · 高 {h_cyl:g} mm）",
                "menu": "上视基准面画圆 → 特征 → 拉伸凸台/基体",
                "shortcut": "原点定圆心一步全黑",
                "detail": (
                    f"1. 选『上视基准面』进入草图，点『圆』工具，圆心直接点在红色坐标原点上，智能尺寸标直径 Ø{d_out:g} mm；\n"
                    f"2. 点『特征 → 拉伸凸台/基体』，深度填 {h_cyl:g} mm 打勾完成。"
                ),
            })
        live_builder = {"kind": "cylinder", "outer_d": d_out, "inner_d": d_in, "height": h_cyl}
        length = width = d_out
        height = h_cyl

    elif is_cube:
        a_val = max(5.0, side_len)
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"用中心矩形 + 相等约束拉伸正方体（{a_val:g} × {a_val:g} × {a_val:g} mm）",
            "menu": "上视基准面 → 中心矩形 → 特征 → 拉伸凸台/基体（两侧对称）",
            "shortcut": "相邻边加『相等』约束",
            "detail": (
                f"1. 选『上视基准面』，用『中心矩形』以原点为中心拉出正方形，按住 Ctrl 选中相邻两条边添加**相等**几何关系，只需标一个边长 {a_val:g} mm 即可全黑；\n"
                f"2. 点『特征 → 拉伸凸台/基体』，选『两侧对称』深度填 {a_val:g} mm 打勾。"
            ),
        })
        live_builder = {"kind": "cube", "side": a_val}
        length = width = height = a_val

    elif is_polygon:
        sides = 8 if "八" in desc else (5 if "五" in desc else (3 if "三" in desc else 6))
        across_flats = width if re.search(r"(?:对边|宽)\s*\d", desc) else (outer_d if outer_d > 0 else 30.0)
        h_prism = thickness if re.search(r"厚\s*\d", desc) else (height if re.search(r"高\s*\d", desc) else round(across_flats * 0.55, 1))
        bore_p = inner_d if (0 < inner_d < across_flats * 0.85) else (round(across_flats * 0.5, 1) if "螺母" in desc else 0.0)
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"用草图「多边形」工具一键绘制正 {sides} 棱柱（对边/外径 {across_flats:g} · 厚 {h_prism:g} mm）",
            "menu": "上视基准面 → 草图『多边形 (Polygon)』→ 特征 → 拉伸凸台/基体",
            "shortcut": "勾选内切圆标对边宽",
            "detail": (
                f"1. 选『上视基准面』，点击草图工具栏里的**多边形**图标，左侧参数边数填 `{sides}`，勾选『内切圆』；\n"
                f"2. 点原点拉出正多边形，把其中一条边设为『水平』防止歪斜，智能尺寸标内切圆直径（即扳手对边宽度）为 {across_flats:g} mm；"
                + (f"\n3. 同草图以原点再画一个 Ø{bore_p:g} mm 的中心圆，拉伸 {h_prism:g} mm 一步做出带中心孔的六角螺母坯！" if bore_p > 0 else f"\n3. 点『特征 → 拉伸凸台/基体』拉伸 {h_prism:g} mm 完成。")
            ),
        })
        live_builder = {"kind": "polygon", "sides": sides, "across_flats": across_flats, "height": h_prism, "bore_d": bore_p}
        length = width = across_flats
        height = h_prism

    elif is_sweep:
        pipe_od = max(6.0, outer_d if explicit_d > 0 else 24.0)
        bend_r = max(pipe_od * 1.2, _extract_number(r"(?:转弯半径|弯曲半径|弯头半径)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 40.0))
        p_wall = wall_t if wall_t > 0 else 2.0
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"先画带 R{bend_r:g} 圆角的路径线，再用「圆形轮廓扫描」一步生成 90° 弯管",
            "menu": "前视基准面画路径 → 特征 → 扫描（勾选圆形轮廓 Ø" + f"{pipe_od:g}）",
            "shortcut": "免画截面圆神技",
            "detail": (
                f"1. 选『前视基准面』进入草图，从原点画两段互相垂直的直线，用『草图圆角』把拐角倒成 R{bend_r:g} mm，退出草图作为【路径】；\n"
                f"2. 点『特征 → 扫描』，直接勾选**圆形轮廓**（免建垂直基准面画圆！），直径填 {pipe_od:g} mm，勾选**薄壁特征**填壁厚 {p_wall:g} mm 打勾即成！"
            ),
        })
        live_builder = {"kind": "swept_pipe", "pipe_od": pipe_od, "bend_r": bend_r, "wall": p_wall}

    elif is_shaft:
        total_l = max(40.0, length if length != 80.0 else _extract_number(r"总长\s*(\d+(?:\.\d+)?)", desc, 85.0))
        d_mid = max(12.0, boss_d if "中段" in desc else 22.0)
        d_end = max(8.0, _extract_number(r"左段直径\s*(\d+(?:\.\d+)?)", desc, round(d_mid * 0.65, 1)))
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"用「旋转凸台」一次性画出全部阶梯轴段（总长 {total_l:g} · 中段 Ø{d_mid:g} · 轴端 Ø{d_end:g}）",
            "menu": "前视基准面草图 → 特征 → 旋转凸台/基体",
            "shortcut": "过中心线标直径 Ø",
            "detail": (
                "1. 选『前视基准面』，先过原点画一根水平『中心线』作为旋转轴；\n"
                "2. 只在中心线上半边用直线一笔画出阶梯轮廓（左低、中高、右低），底部贴住中心线封闭；\n"
                "3. 标尺寸技巧：点阶梯外缘线再点中心线，把鼠标移到中心线**另一侧**点左键，可直接标**直径 Ø** 而不用心算除以 2！\n"
                "4. 点『特征 → 旋转凸台/基体』旋转 360° 一次成型。"
            ),
        })
        live_builder = {"kind": "step_shaft", "total_length": total_l, "end_d": d_end, "mid_d": d_mid}

    elif is_u_channel or is_t_bracket:
        kind_ut = "u_channel" if is_u_channel else "t_bracket"
        label_ut = "U 型凹槽截面" if is_u_channel else "T 型横竖截面"
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"在侧面一次画出 {label_ut} 并两侧对称拉伸（{length:g}×{width:g}×高{height:g}）",
            "menu": "右视基准面草图 → 特征 → 拉伸凸台/基体（两侧对称）",
            "shortcut": "截面一次成型",
            "detail": (
                f"1. 选『右视基准面』进入草图，用直线工具一次画出闭合的 {label_ut}，标好总宽、总高与壁厚 {thickness:g} mm；\n"
                f"2. 点『特征 → 拉伸凸台/基体』，方向选『两侧对称』，拉伸长度填 {length:g} mm 打勾一步成型！"
            ),
        })
        live_builder = {"kind": kind_ut, "length": length, "width": width, "height": max(20.0, height), "thickness": min(thickness, 15.0)}

    elif is_flange:
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"绘制法兰底盘与中心凸台（外径 Ø{outer_d:.0f} + 凸台 Ø{boss_d:.0f}）",
            "menu": "上视基准面草图 → 特征 → 拉伸凸台/基体",
            "shortcut": "智能尺寸 D",
            "detail": (
                f"1. 选『上视基准面』，以坐标原点为圆心画圆，标直径 Ø{outer_d:.1f} mm，向上拉伸 {thickness:.1f} mm 作为法兰底盘；\n"
                f"2. 点选底盘顶面 → 新建草图 → 以原点画 Ø{boss_d:.1f} mm 的圆，向上拉伸至总高 {max(thickness + 8.0, height):.1f} mm；\n"
                f"3. 在顶面以原点画内孔圆 Ø{max(6.0, inner_d if inner_d > 0 else 20.0):.1f} mm →『特征 → 拉伸切除』选**完全贯穿**。"
            ),
        })
        eff_bore = inner_d if inner_d > 0 else 20.0
        live_builder = {
            "kind": "flange",
            "flange_od": outer_d,
            "flange_t": thickness,
            "boss_od": boss_d,
            "total_h": max(thickness + 8.0, height),
            "bore_id": min(eff_bore, boss_d - 6.0),
            "hole_d": round(screw_m + 0.5, 1),
            "hole_count": max(3, min(12, hole_count)),
        }

    elif is_l_bracket:
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"在侧面一次画出 L 型截面并「两侧对称拉伸」（{length:.0f}×{height:.0f}×宽{width:.0f}）",
            "menu": "右视基准面草图 → 特征 → 拉伸凸台/基体（方向：两侧对称）",
            "shortcut": "两侧对称 Mid Plane",
            "detail": (
                f"1. 选『右视基准面』进入草图，从原点出发用直线工具一笔画一个 L 形闭合轮廓；\n"
                f"2. 标底边总长 {length:.1f} mm、竖边总高 {height:.1f} mm、两处板厚均为 {thickness:.1f} mm；\n"
                f"3. 点『特征 → 拉伸凸台/基体』，终止条件选**两侧对称**，深度填宽度 {width:.1f} mm——右视基准面正好卡在正中央，下一步画加强筋无需新建基准面！"
            ),
        })
        live_builder = {
            "kind": "l_bracket",
            "length": length,
            "width": width,
            "height": max(25.0, height),
            "thickness": min(thickness, 15.0),
            "hole_d": round(screw_m + 0.5, 1),
            "fillet_r": fillet_r if has_fillet else 0.0,
        }

    elif is_shell_box:
        eff_wall_box = wall_t if wall_t > 0 else 2.5
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"用「中心矩形」拉伸实心盒体毛坯（{length:.0f}×{width:.0f}×{height:.0f}）",
            "menu": "上视基准面 → 中心矩形 → 特征 → 拉伸凸台/基体",
            "shortcut": "中心矩形自动对称",
            "detail": (
                f"1. 选『上视基准面』，选**中心矩形**点坐标原点拉开画矩形；\n"
                f"2. 标长 {length:.1f} mm、宽 {width:.1f} mm，向上拉伸高度 {height:.1f} mm 先做成实心块。"
            ),
        })
        if has_fillet:
            warnings.append("检测到同时包含『圆角』与『抽壳掏空』：已自动将外壁四角大圆角排在抽壳之前——这样抽壳后盒子内壁也会自动拥有均匀等壁厚的圆角！")
            steps.append({
                "step": len(steps) + 1,
                "phase": "外形圆角",
                "title": f"抽壳前先倒四角竖直外圆角（R{fillet_r:.1f}）",
                "menu": "特征 → 圆角（恒定大小圆角）",
                "shortcut": "先外圆角后抽壳",
                "detail": f"选中实心块四条竖直侧棱，设半径 R{fillet_r:.1f} mm 打勾。下一步抽壳时内腔会自动生成同心等壁厚圆角！",
            })
        steps.append({
            "step": len(steps) + 1,
            "phase": "薄壁抽壳",
            "title": f"使用「抽壳」一键掏空成均匀薄壁盒（壁厚 {eff_wall_box:.1f} mm）",
            "menu": "特征 → 抽壳 (Shell)",
            "shortcut": "点选要开口的顶面",
            "detail": (
                f"1. 点击『特征 → 抽壳』，厚度填 {eff_wall_box:.1f} mm；\n"
                "2. 在蓝色『要移除的面』框里点击盒子的**顶面**，勾选『显示预览』确认朝内抽壳后打勾。"
            ),
        })
        live_builder = {
            "kind": "hollow_box",
            "length": length,
            "width": width,
            "height": max(15.0, height),
            "wall": min(eff_wall_box, min(length, width) * 0.2),
            "fillet_r": fillet_r if has_fillet else 4.0,
        }

    else:
        # Rectangular block / mounting plate (use height if specified without thickness)
        eff_h = height if (re.search(r"高\s*\d", desc) and not re.search(r"厚\s*\d", desc)) else thickness
        bore = inner_d if ("中间" in desc or "中心" in desc) and inner_d > 0 else 0.0
        steps.append({
            "step": len(steps) + 1,
            "phase": "主基体",
            "title": f"用「中心矩形」拉伸矩形基体（{length:g}×{width:g}×{eff_h:g} mm）",
            "menu": "上视基准面 → 中心矩形 → 特征 → 拉伸凸台/基体",
            "shortcut": "原点锁中心",
            "detail": (
                f"1. 选『上视基准面』进入草图，用**中心矩形**点坐标原点拉出矩形，标长 {length:.1f} mm、宽 {width:.1f} mm；\n"
                f"2. 点『特征 → 拉伸凸台/基体』，深度填 {eff_h:.1f} mm 打勾。"
            ),
        })
        if bore > 0:
            steps.append({
                "step": len(steps) + 1,
                "phase": "主孔切除",
                "title": f"切除中心大圆孔（Ø{bore:.1f} mm）",
                "menu": "选中板顶面 → 草图画圆 → 特征 → 拉伸切除（完全贯穿）",
                "shortcut": "完全贯穿 Through All",
                "detail": f"点顶面新建草图，以原点为圆心画 Ø{bore:.1f} mm 圆，『拉伸切除』终止条件选**完全贯穿**。",
            })
        live_builder = {
            "kind": "plate",
            "length": length,
            "width": width,
            "thickness": eff_h,
            "center_bore": bore,
            "hole_d": round(screw_m + 0.5, 1) if has_holes else 0.0,
            "chamfer": chamfer_c if has_chamfer else 0.0,
        }

    # Step 2: Rib / Secondary Boss
    if has_rib:
        steps.append({
            "step": len(steps) + 1,
            "phase": "加强结构",
            "title": "用专属「筋 (Rib)」工具一笔生成三角形加强筋（免画封闭三角形！）",
            "menu": "右视基准面（中截面）画单根斜线 → 特征 → 筋 (Rib)",
            "shortcut": "只需画 1 根斜线",
            "detail": (
                "★ 90% 新手不知道的省力神技：画加强筋**不需要画封闭三角形**！\n"
                "1. 直接选穿过零件正中间的基准面进入草图，只画**一根连接竖板内壁与底板顶面的斜线**，标好两端距离；\n"
                f"2. 点『特征 → 筋』，厚度选『两侧对称』填 {max(3.0, round(thickness * 0.8, 1))} mm，确保灰色材质箭头指向L形内拐角，打勾自动贴合两面生成完美加强筋！"
            ),
        })

    # Step 3: Slots / Keyways / Cutouts
    if has_slot:
        steps.append({
            "step": len(steps) + 1,
            "phase": "开槽/接口",
            "title": "使用「直槽口」或「中心矩形」完成开槽/接口切除",
            "menu": "选中目标平面（或切平面）→ 草图『直槽口』→ 特征 → 拉伸切除",
            "shortcut": "直槽口工具",
            "detail": (
                "• 侧面矩形接口/窗口：直接点击侧面新建草图，画中心矩形标好宽高与离底边距离 →『拉伸切除』选**成形到下一面**（只切穿这一侧壁，不会误伤对面侧壁！）；\n"
                "• 轴上平键槽：新建一个与外圆柱面相切（或平行于前视面偏移半径）的『参考几何体 → 基准面』，用草图『中心点直槽口』一笔画出圆头键槽，向内拉伸切除槽深。"
            ),
        })

    # Step 4: Standard Holes & Patterning
    if has_holes:
        hole_kind_txt = (
            f"国标 GB 内六角圆柱头螺钉沉头孔 M{screw_m:g}"
            if has_counterbore
            else (f"国标 GB 螺纹孔（攻丝）M{screw_m:g}" if has_threaded else f"国标螺钉间隙通孔 M{screw_m:g}（推荐画 Ø{screw_m + 0.5:.1f} mm，3D打印建议 Ø{screw_m + 0.4:.1f}~{screw_m + 0.5:.1f} mm）")
        )
        steps.append({
            "step": len(steps) + 1,
            "phase": "标准孔系",
            "title": f"用「异形孔向导」一步打出标准 {hole_kind_txt}",
            "menu": "特征 → 异形孔向导 (Hole Wizard) → 选『类型』再切到『位置』选项卡点孔心",
            "shortcut": "免查国标沉头尺寸",
            "detail": (
                f"1. 点『特征 → 异形孔向导』，标准选 `GB`，类型选对应沉头孔/螺纹孔/直孔，大小选 `M{screw_m:g}`，终止条件选『完全贯穿』；\n"
                "2. 切换到顶部第二个选项卡**『位置』** → 点击要打孔的平面 → 点一下放置第 1 个孔心（若要打多个对称孔，可先画一个虚线构造矩形，把 4 个孔心点在构造矩形四个顶点上，一键全约束！）。"
            ),
        })

    if has_circular_pat:
        warnings.append("经验法则：做一圈均布孔时，尽量先只打 1 个孔，再用三维『特征 → 圆周阵列』复制，比在草图里阵列更容易修改孔数且更不易丢失约束。")
        steps.append({
            "step": len(steps) + 1,
            "phase": "特征阵列",
            "title": f"使用三维「圆周阵列」一键均布 {hole_count} 个特征",
            "menu": "特征 → 线性阵列下方小箭头 → 圆周阵列",
            "shortcut": "勾选等间距 360°",
            "detail": (
                f"1.『方向 1』旋转轴直接点击法兰/圆柱的**外圆柱面**（无需专门显示临时轴！）；\n"
                f"2. 勾选『等间距』（360°），数量填 `{hole_count}`；\n"
                "3. 在『特征和面』框里点选上一步打好的那个孔，打勾即刻均布一圈！"
            ),
        })
    elif has_mirror:
        steps.append({
            "step": len(steps) + 1,
            "phase": "对称镜像",
            "title": "利用中心基准面「镜像」对称特征",
            "menu": "特征 → 镜像 (Mirror)",
            "shortcut": "选前视/右视作镜像面",
            "detail": "因为第 1 步把原点放在了零件中心，直接选『前视基准面』或『右视基准面』作为镜像面，点选一侧特征即可精准镜像到另一侧。",
        })

    # Step 5: Finishing Fillets & Chamfers LAST!
    if (has_fillet and not is_shell_box) or has_chamfer:
        warnings.append("建模黄金顺序已应用：修饰性的『圆角 / 倒角』已自动排在最后一步——避免过早倒角吃掉直角边线，导致中间测距、打孔或画筋找不到参考边。")
        fin_parts = []
        if has_fillet and not is_shell_box:
            fin_parts.append(f"• 圆角：点『特征 → 圆角』，半径填 R{fillet_r:.1f} mm，一次性框选或点选同半径棱边（开启『切线延伸』可自动连选整圈顺滑边线）")
        if has_chamfer:
            fin_parts.append(f"• 倒角：点『特征 → 圆角下方箭头 → 倒角』，选距离-距离 45° 填 {chamfer_c:.1f} mm，点选外缘或孔口边线去毛刺")
        steps.append({
            "step": len(steps) + 1,
            "phase": "细节收尾",
            "title": "最后统一添加修饰圆角 / 倒角",
            "menu": "特征 → 圆角 / 倒角",
            "shortcut": "最后做防丢基准边",
            "detail": "\n".join(fin_parts),
        })

    # Final Step: Material & Rebuild Verification
    steps.append({
        "step": len(steps) + 1,
        "phase": "完工体检",
        "title": "赋材质、按 Ctrl+Q 强制完整重建并用 Rockbell 体检",
        "menu": "左侧特征树右键『材质』→ 按 Ctrl + Q → 回到 Rockbell 点『刷新模型』",
        "shortcut": "Ctrl + Q 完整重建",
        "detail": "检查左侧特征树里所有草图名字前面都没有 `(-)` 负号，即可保存并在本工作台一键导出 STEP/STL 或纯净四视图！",
    })

    return {
        "input_description": desc,
        "extracted_params": {
            "length_mm": length,
            "width_mm": width,
            "height_mm": height,
            "thickness_mm": thickness,
            "outer_d_mm": outer_d,
            "inner_d_mm": inner_d,
            "screw_m": f"M{screw_m:g}",
            "hole_count": hole_count,
        },
        "order_tips": warnings,
        "steps": steps,
        "live_builder": live_builder,
    }


# ============================================================================
# 1B. Incremental Follow-Up Step Parser ("在第一步已画好的模型上继续画第2、3步")
# ============================================================================
INCREMENTAL_STEP_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "inc_corner_fillet",
        "label": "第2步示例：外边四个角倒圆角",
        "prompt": "在当前模型边上四个角搞成半径5的圆角",
    },
    {
        "id": "inc_edge_chamfer",
        "label": "第2步示例：顶面外边缘/孔口倒斜角",
        "prompt": "把当前模型顶面外边缘倒2mm的45度倒角",
    },
    {
        "id": "inc_shell_hollow",
        "label": "第2步示例：顶面开口抽壳掏空",
        "prompt": "把当前模型从顶面开口抽壳掏空，壁厚2.5mm",
    },
    {
        "id": "inc_center_hole",
        "label": "第2步示例：正中间打贯穿圆孔",
        "prompt": "在当前模型正中间上下打一个直径16的贯穿圆孔",
    },
    {
        "id": "inc_top_cyl",
        "label": "第2步示例：顶部叠加圆柱凸台/手柄",
        "prompt": "在当前模型顶部往上长一个直径20高30的圆柱凸台",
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


def parse_incremental_step(description: str) -> Dict[str, Any]:
    """Parse a follow-up incremental modeling command to be stacked onto the CURRENT active 3D part."""
    desc = (description or "").strip()
    if not desc:
        desc = INCREMENTAL_STEP_TEMPLATES[0]["prompt"]
    low = desc.lower()

    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", low)]
    first_num = nums[0] if nums else 16.0

    m_screw = re.search(r"m(\d+(?:\.\d+)?)", low)
    screw_d = round(float(m_screw.group(1)) + 0.5, 1) if m_screw else 0.0

    explicit_r = _extract_number(r"(?:球?半径)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
    explicit_d = _extract_number(r"(?:直径|外径|孔径|[øØΦ])\s*(\d+(?:\.\d+)?)", desc, 0.0)
    diam = explicit_d if explicit_d > 0 else (explicit_r * 2.0 if explicit_r > 0 else (screw_d if screw_d > 0 else first_num))

    pcd = _extract_number(r"(?:分布圆直径|节圆直径|一圈直径|半径圈)\s*[øØ]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
    length = _extract_number(r"(?:长|长度|边长)\s*(\d+(?:\.\d+)?)", desc, 50.0)
    width = _extract_number(r"(?:宽|宽度)\s*(\d+(?:\.\d+)?)", desc, length if "方" in desc else 30.0)
    height = _extract_number(r"(?:高|高度|伸出|长出)\s*(\d+(?:\.\d+)?)", desc, 25.0)
    thickness = _extract_number(r"(?:厚|厚度)\s*(\d+(?:\.\d+)?)", desc, 8.0)
    depth = _extract_number(r"(?:深|深度|切掉|削掉)\s*(\d+(?:\.\d+)?)", desc, 0.0)
    off_x = _extract_number(r"(?:x偏|x向偏|往右|向右)\s*(\d+(?:\.\d+)?)", desc, 0.0)
    if any(k in desc for k in ("往左", "向左")):
        off_x = -_extract_number(r"(?:往左|向左)\s*(\d+(?:\.\d+)?)", desc, 15.0)
    off_y = _extract_number(r"(?:y偏|z偏|往上|往前)\s*(\d+(?:\.\d+)?)", desc, 0.0)

    axis = "y"  # default vertical (Top Plane)
    if any(k in desc for k in ("前后", "正面", "前视", "水平贯穿")):
        axis = "z"
    elif any(k in desc for k in ("左右", "侧面", "右视", "横向")):
        axis = "x"

    position = "top"
    if any(k in desc for k in ("底", "下面", "下方", "下半")):
        position = "bottom"
    elif any(k in desc for k in ("左半", "左侧", "左边")):
        position = "left"
    elif any(k in desc for k in ("右半", "右侧", "右边")):
        position = "right"
    elif any(k in desc for k in ("上半", "顶", "上面", "上方")):
        position = "top"

    cnt_m = re.search(r"(\d+)\s*个", low)
    hole_count = int(cnt_m.group(1)) if cnt_m else 6

    is_fillet_op = ("圆角" in desc) or ("倒圆" in desc) or bool(re.search(r"倒\s*[rR]\s*\d", desc))
    is_chamfer_op = ("倒角" in desc) or ("斜角" in desc) or ("去毛刺" in desc) or bool(re.search(r"倒\s*[cC]\s*\d", desc))
    is_shell_op = any(k in desc for k in ("抽壳", "掏空", "挖空", "做成空心"))
    is_cut_action = any(k in desc for k in ("切", "挖", "打", "钻", "开槽", "开孔", "通孔", "盲孔", "方孔", "削", "去掉")) and not is_shell_op
    is_slice = any(k in desc for k in ("下半", "上半", "左半", "右半", "切平", "削平", "切掉一半", "削掉"))
    is_bolt_circle = any(k in desc for k in ("均布", "一圈", "圆周")) and ("孔" in desc)
    is_corner_holes = any(k in desc for k in ("四角", "四个角")) and ("孔" in desc) and not is_fillet_op and not is_chamfer_op
    is_rect_shape = any(k in desc for k in ("方", "矩形", "槽", "底座", "长方")) and not is_fillet_op and not is_chamfer_op
    is_sphere_shape = ("球" in desc) and not is_fillet_op and not is_chamfer_op and not is_shell_op

    # Determine edge target for Fillet / Chamfer
    if any(k in desc for k in ("四个角", "四角", "侧棱", "竖边", "竖棱", "拐角")):
        edge_target = "four_corners"
        edge_target_cn = "外周四条角棱边（四个角）"
    elif any(k in desc for k in ("孔口", "孔边", "圆孔", "内孔")):
        edge_target = "hole_edges"
        edge_target_cn = "圆孔孔口边缘"
    elif any(k in desc for k in ("顶面", "上边", "上面", "顶部", "上缘")):
        edge_target = "top_outer"
        edge_target_cn = "顶面外轮廓边线"
    elif any(k in desc for k in ("底面", "下边", "下面", "底部", "下缘")):
        edge_target = "bottom_outer"
        edge_target_cn = "底面外轮廓边线"
    elif any(k in desc for k in ("全部", "所有")):
        edge_target = "all_outer"
        edge_target_cn = "全部主要外棱边"
    else:
        edge_target = "smart_outer"
        edge_target_cn = "外轮廓棱边（薄板大半径时自动优先生效于四角竖棱）"

    steps: List[Dict[str, Any]] = []
    tips: List[str] = ["连续叠加模式：此操作不会新建文件，而是直接在你当前打开的零件特征树末尾追加新特征（随时可点『撤销上步』回退）！"]

    if is_fillet_op:
        r_fil = _extract_number(r"(?:半径|圆角)\s*[rR]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
        if r_fil <= 0:
            r_fil = _extract_number(r"[rR]\s*(\d+(?:\.\d+)?)", desc, nums[-1] if nums else 5.0)
        r_fil = max(0.3, r_fil)
        op_cfg = {"op": "add_fillet", "radius": r_fil, "edge_target": edge_target}
        steps.append({
            "step": 1,
            "phase": "追加圆角",
            "title": f"在当前模型的{edge_target_cn}生成 R{r_fil:g} mm 三维圆角",
            "menu": "顶部『特征』选项卡 → 圆角 (Fillet) → 恒定大小圆角",
            "shortcut": "点选棱边而非点面",
            "detail": (
                f"1. 点击『特征 → 圆角』，左侧半径输入 `{r_fil:g} mm`；\n"
                "2. ★ 新手注意：如果只想把板子的**四个直角变圆角**，要旋转视角去点板子侧面那 **4 条短短的竖直棱边**（千万别点整个顶面，点顶面会把上下整圈横边也全倒圆，板薄时还会因为 2×R > 板厚报错！）；\n"
                "3. 确认黄色预览圆弧无误后打勾完成。"
            ),
        })
    elif is_chamfer_op:
        c_val = _extract_number(r"(?:倒角|斜角|距离|宽)\s*[cC]?\s*(\d+(?:\.\d+)?)", desc, 0.0)
        if c_val <= 0:
            c_val = _extract_number(r"[cC]\s*(\d+(?:\.\d+)?)", desc, nums[-1] if nums else 2.0)
        c_val = max(0.2, c_val)
        op_cfg = {"op": "add_chamfer", "width": c_val, "edge_target": edge_target}
        steps.append({
            "step": 1,
            "phase": "追加倒角",
            "title": f"在当前模型的{edge_target_cn}生成 C{c_val:g} × 45° 斜倒角",
            "menu": "顶部『特征』→『圆角』下方小箭头 → 倒角 (Chamfer)",
            "shortcut": "距离-角度 45°",
            "detail": (
                f"1. 点『圆角』按钮下方的小三角展开选**倒角**；\n"
                f"2. 参数填距离 `{c_val:g} mm`、角度 `45°`，点选目标{edge_target_cn}打勾即可。"
            ),
        })
    elif is_shell_op:
        w_sh = _extract_number(r"(?:壁厚|厚|厚度)\s*(\d+(?:\.\d+)?)", desc, first_num if first_num < 25 else 2.5)
        w_sh = max(0.5, w_sh)
        open_face = "none" if ("封闭" in desc or "不开口" in desc) else ("bottom" if "底" in desc else "top")
        op_cfg = {"op": "add_shell", "wall": w_sh, "open_face": open_face}
        steps.append({
            "step": 1,
            "phase": "追加抽壳",
            "title": f"把当前模型抽壳掏空（壁厚 {w_sh:g} mm · {('封闭空心' if open_face=='none' else ('底面开口' if open_face=='bottom' else '顶面开口'))}）",
            "menu": "顶部『特征』选项卡 → 抽壳 (Shell)",
            "shortcut": "蓝色框点选要开口的面",
            "detail": f"点『特征 → 抽壳』，厚度填 `{w_sh:g} mm`，在『要移除的面』框里点击要敞开的那个平面（若做封闭空心球则不选任何面），打勾即可一键掏空！",
        })
    elif is_slice:
        op_cfg = {"op": "cut_slice", "side": position, "trim_mm": depth}
        side_cn = {"bottom": "下半部分/底部", "top": "上半部分/顶部", "left": "左半部分", "right": "右半部分"}.get(position, "下半部分")
        steps.append({
            "step": 1,
            "phase": "追加切除",
            "title": f"在当前模型上切平 {side_cn}" + (f"（削去 {depth:g} mm）" if depth > 0 else "（沿中心面切半）"),
            "menu": "前视基准面画遮罩矩形 → 特征 → 拉伸切除（完全贯穿-两者）",
            "shortcut": "球面/曲面切平底神技",
            "detail": (
                "1. 在已有球体或曲面上做平底，不需要新建基准面！直接选穿过中心的『前视基准面』进草图；\n"
                f"2. 画一个覆盖住 {side_cn} 的大矩形，点击『特征 → 拉伸切除』，方向 1 和方向 2 都选**完全贯穿**，一刀切出平整底面！"
            ),
        })
    elif is_bolt_circle:
        op_cfg = {"op": "cut_bolt_circle", "hole_d": max(1.5, diam), "count": max(3, min(24, hole_count)), "pcd": pcd}
        steps.append({
            "step": 1,
            "phase": "追加孔系",
            "title": f"在当前模型上追加 {op_cfg['count']}×Ø{op_cfg['hole_d']:g} 圆周均布通孔",
            "menu": "上视基准面（或顶面）打 1 孔 → 特征 → 圆周阵列（或同草图均布切除）",
            "shortcut": "完全贯穿-两者",
            "detail": (
                f"1. 选『上视基准面』（或零件顶面）进入草图，在半径 {(pcd/2 if pcd>0 else 'R_节圆')} 处画 Ø{op_cfg['hole_d']:g} mm 圆；\n"
                f"2. 用『特征 → 拉伸切除（完全贯穿-两者）』切穿，再用『圆周阵列』等间距复制 {op_cfg['count']} 个。"
            ),
        })
    elif is_corner_holes:
        op_cfg = {"op": "cut_corner_holes", "hole_d": max(1.5, diam)}
        steps.append({
            "step": 1,
            "phase": "追加孔系",
            "title": f"在当前模型四角对称追加 4×Ø{op_cfg['hole_d']:g} 安装通孔",
            "menu": "顶面/上视基准面 → 构造矩形定四顶点 → 拉伸切除",
            "shortcut": "构造线矩形一键对称",
            "detail": "在顶面画一个中心在原点的虚线『构造中心矩形』，在四个顶点各画一个同直径圆（加『相等』约束），拉伸切除选『完全贯穿』。",
        })
    elif is_cut_action and is_rect_shape:
        op_cfg = {"op": "cut_rect_slot", "length": length, "width": width, "depth": depth, "axis": axis, "off_x": off_x, "off_y": off_y}
        steps.append({
            "step": 1,
            "phase": "追加挖槽",
            "title": f"在当前模型上切除矩形方孔/方槽（{length:g} × {width:g} mm" + (f" · 深 {depth:g} mm）" if depth > 0 else " · 完全贯穿）"),
            "menu": "中心基准面（或顶面）→ 中心矩形 → 特征 → 拉伸切除",
            "shortcut": "完全贯穿-两者",
            "detail": (
                "★ 在球体或曲面中间挖方孔技巧：球面没有平面可点时，直接点左侧特征树里的『上视基准面』（或前视基准面）画中心矩形，"
                "然后用『拉伸切除』勾选方向1+方向2**完全贯穿-两者**，就能从球心向两侧双向切穿！"
            ),
        })
    elif is_cut_action:
        op_cfg = {"op": "cut_hole", "hole_d": max(1.5, diam), "depth": depth, "axis": axis, "off_x": off_x, "off_y": off_y}
        ax_cn = {"y": "上下竖直方向（上视基准面）", "z": "前后水平方向（前视基准面）", "x": "左右横向（右视基准面）"}.get(axis, "上下竖直方向")
        steps.append({
            "step": 1,
            "phase": "追加打孔",
            "title": f"在当前模型上沿{ax_cn[:4]}打 Ø{op_cfg['hole_d']:g} mm " + (f"深 {depth:g} mm 盲孔" if depth > 0 else "贯穿圆孔"),
            "menu": f"选『{ax_cn[7:-1]}』画圆 → 特征 → 拉伸切除",
            "shortcut": "曲面零件选基准面打孔",
            "detail": (
                f"1. 如果第 1 步画的是球体或圆柱侧面，点不到平面？直接点左侧特征树里的**{ax_cn[7:-1]}**进入草图！\n"
                f"2. 在 ({off_x:g}, {off_y:g}) 位置画直径 Ø{op_cfg['hole_d']:g} mm 的圆；\n"
                "3. 点击『特征 → 拉伸切除』，终止条件选**完全贯穿-两者（Through All - Both）**，直接双向贯穿整个实体！"
            ),
        })
    elif is_sphere_shape:
        r_sph = explicit_r if explicit_r > 0 else max(5.0, diam / 2.0)
        op_cfg = {"op": "add_sphere_boss", "radius": r_sph, "position": position}
        steps.append({
            "step": 1,
            "phase": "追加球头",
            "title": f"在当前模型{('底部' if position=='bottom' else '顶部')}融合叠加 R{r_sph:g} 圆球头",
            "menu": "前视基准面画半圆（略微嵌入原实体）→ 旋转凸台（勾选合并结果）",
            "shortcut": "勾选『合并结果』焊成一体",
            "detail": "在前视基准面过中心画竖直旋转轴，在原模型顶端画闭合半圆（让球心稍微压入原模型顶面 1~2mm 保证无零厚度接触），勾选『合并结果』旋转 360° 即可无缝长在一起！",
        })
    elif is_rect_shape:
        eff_t = thickness if re.search(r"厚\s*\d", desc) else height
        op_cfg = {"op": "add_box_boss", "length": length, "width": width, "height": eff_t, "position": position}
        pos_cn = "底部下方" if position == "bottom" else "顶部上方"
        steps.append({
            "step": 1,
            "phase": "追加方块/底座",
            "title": f"在当前模型{pos_cn}融合叠加矩形结构（{length:g}×{width:g}×厚{eff_t:g} mm）",
            "menu": "基准面草图 → 特征 → 拉伸凸台（务必勾选『合并结果』！）",
            "shortcut": "与曲面略微相交防零厚报错",
            "detail": (
                "★ 曲面与平面拼接避坑：如果第 1 步是球体，在球最底端相切处直接画底座会报『零厚度几何体』错误！\n"
                "正确做法是让底座顶面稍微往上吃进球体底部 1~2mm（形成相贯面），并确保勾选**合并结果（Merge result）**，两者就会完美焊成单一实体！"
            ),
        })
    else:
        eff_h = height if re.search(r"(?:高|长|伸出)\s*\d", desc) else max(15.0, thickness)
        op_cfg = {"op": "add_cylinder_boss", "outer_d": max(4.0, diam), "height": eff_h, "position": position}
        pos_cn = {"bottom": "底部向下", "right": "右侧横向", "left": "左侧横向"}.get(position, "顶部向上")
        steps.append({
            "step": 1,
            "phase": "追加圆柱凸台",
            "title": f"在当前模型{pos_cn}融合生长 Ø{op_cfg['outer_d']:g} × 高 {eff_h:g} mm 圆柱凸台",
            "menu": "平面/中截面草图 → 特征 → 拉伸/旋转凸台（勾选『合并结果』）",
            "shortcut": "嵌入相交自动融合",
            "detail": (
                "1. 若原零件顶面是平面：直接点击顶面 → 新建草图画圆 → 向上拉伸并勾选『合并结果』；\n"
                "2. 若原零件是球体/曲面：用前视基准面画矩形绕中心线『旋转凸台』，或从内部基准面向上拉伸穿出球面，勾选『合并结果』即可无缝融合！"
            ),
        })

    return {
        "input_description": desc,
        "is_incremental": True,
        "order_tips": tips,
        "steps": steps,
        "op_cfg": op_cfg,
    }


# ============================================================================
# 2. Colloquial SolidWorks Feature & Menu Finder ("那个功能在哪？")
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
        "shortcut": "或用 Rockbell『穿模雷达』一键扫",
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
                # Character-level overlap for colloquial Chinese phrases like "怎么把零件掏空"
                ch_hits = sum(1 for ch in set(tok) if "\u4e00" <= ch <= "\u9fff" and ch in hay_primary)
                if ch_hits >= 2:
                    score += ch_hits * 3
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: -x[0])
    return [x[1] for x in scored]


# ============================================================================
# 3. Fastener Hole & 3D-Printing Clearance Reference Data
# ============================================================================
FASTENER_CLEARANCE_TABLE: List[Dict[str, Any]] = [
    {
        "size": "M2",
        "pitch": 0.4,
        "cnc_through": 2.2,
        "fdm_through": 2.35,
        "sla_through": 2.25,
        "cbore_d": 4.3,
        "cbore_h": 2.2,
        "self_tap_fdm": 1.75,
        "heat_insert_d": 3.2,
        "heat_insert_depth": 4.0,
        "nut_across_flats": 4.0,
        "nut_trap_fdm": 4.2,
    },
    {
        "size": "M2.5",
        "pitch": 0.45,
        "cnc_through": 2.7,
        "fdm_through": 2.85,
        "sla_through": 2.75,
        "cbore_d": 5.0,
        "cbore_h": 2.7,
        "self_tap_fdm": 2.2,
        "heat_insert_d": 3.5,
        "heat_insert_depth": 4.5,
        "nut_across_flats": 5.0,
        "nut_trap_fdm": 5.2,
    },
    {
        "size": "M3",
        "pitch": 0.5,
        "cnc_through": 3.2,
        "fdm_through": 3.4,
        "sla_through": 3.3,
        "cbore_d": 6.0,
        "cbore_h": 3.2,
        "self_tap_fdm": 2.7,
        "heat_insert_d": 4.2,
        "heat_insert_depth": 5.0,
        "nut_across_flats": 5.5,
        "nut_trap_fdm": 5.7,
    },
    {
        "size": "M4",
        "pitch": 0.7,
        "cnc_through": 4.3,
        "fdm_through": 4.5,
        "sla_through": 4.35,
        "cbore_d": 7.8,
        "cbore_h": 4.2,
        "self_tap_fdm": 3.5,
        "heat_insert_d": 5.6,
        "heat_insert_depth": 6.5,
        "nut_across_flats": 7.0,
        "nut_trap_fdm": 7.25,
    },
    {
        "size": "M5",
        "pitch": 0.8,
        "cnc_through": 5.3,
        "fdm_through": 5.5,
        "sla_through": 5.4,
        "cbore_d": 9.2,
        "cbore_h": 5.2,
        "self_tap_fdm": 4.4,
        "heat_insert_d": 6.4,
        "heat_insert_depth": 8.0,
        "nut_across_flats": 8.0,
        "nut_trap_fdm": 8.25,
    },
    {
        "size": "M6",
        "pitch": 1.0,
        "cnc_through": 6.4,
        "fdm_through": 6.6,
        "sla_through": 6.5,
        "cbore_d": 11.0,
        "cbore_h": 6.3,
        "self_tap_fdm": 5.3,
        "heat_insert_d": 8.0,
        "heat_insert_depth": 9.0,
        "nut_across_flats": 10.0,
        "nut_trap_fdm": 10.3,
    },
    {
        "size": "M8",
        "pitch": 1.25,
        "cnc_through": 8.4,
        "fdm_through": 8.7,
        "sla_through": 8.55,
        "cbore_d": 14.0,
        "cbore_h": 8.3,
        "self_tap_fdm": 7.1,
        "heat_insert_d": 10.0,
        "heat_insert_depth": 11.0,
        "nut_across_flats": 13.0,
        "nut_trap_fdm": 13.35,
    },
]

PRINT_FIT_GRADES: List[Dict[str, Any]] = [
    {
        "grade": "过盈压入（紧配敲进去不掉）",
        "single_side_mm": 0.05,
        "diam_delta_mm": "+0.10 mm",
        "example": "Ø8mm 光轴死死卡在打印件孔里：孔画 Ø8.10 mm（竖孔）/ Ø8.15 mm（横孔）",
    },
    {
        "grade": "过渡定位（手用力按能装上、不晃）",
        "single_side_mm": 0.10,
        "diam_delta_mm": "+0.20 mm",
        "example": "盒盖止口插接、轴承外圈压入 3D 打印座（如 608 外径 22mm → 孔画 Ø22.15~22.20 mm）",
    },
    {
        "grade": "顺滑插拔 / 滑动抽屉",
        "single_side_mm": 0.20,
        "diam_delta_mm": "+0.40 mm",
        "example": "滑块导轨、电池仓推拉盖、螺丝顺畅穿过通孔",
    },
    {
        "grade": "自由旋转铰链 / 一体打印活动件",
        "single_side_mm": 0.30,
        "diam_delta_mm": "+0.60 mm",
        "example": "转轴与轴套自由转动不卡死、一体打印活页铰链",
    },
]

COMMON_BEARINGS: List[Dict[str, Any]] = [
    {"model": "608ZZ (最常用滑板/小车轴承)", "id_mm": 8, "od_mm": 22, "b_mm": 7, "fdm_hole_mm": 22.18, "shoulder_od_mm": 19.0},
    {"model": "688ZZ (薄壁轻量机器人关节)", "id_mm": 8, "od_mm": 16, "b_mm": 5, "fdm_hole_mm": 16.15, "shoulder_od_mm": 14.0},
    {"model": "625ZZ (3D打印机V轮/M5轴常用)", "id_mm": 5, "od_mm": 16, "b_mm": 5, "fdm_hole_mm": 16.15, "shoulder_od_mm": 13.5},
    {"model": "MR105ZZ (微型舵机/连杆副轴)", "id_mm": 5, "od_mm": 10, "b_mm": 4, "fdm_hole_mm": 10.12, "shoulder_od_mm": 8.6},
    {"model": "6700ZZ (10mm轴超薄轴承)", "id_mm": 10, "od_mm": 15, "b_mm": 4, "fdm_hole_mm": 15.15, "shoulder_od_mm": 13.6},
]
