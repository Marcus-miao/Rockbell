"""Assembly Interference Radar, Mate Error Doctor, Floating-Part Detector & Fastener Procurement Summarizer."""

import math
import re
from typing import Any, Dict, List

MATE_TYPE_LABELS = {
    "MateCoincident": "重合配合",
    "MateConcentric": "同心配合",
    "MateDistanceDim": "距离配合",
    "MateAngleDim": "角度配合",
    "MateParallel": "平行配合",
    "MatePerpendicular": "垂直配合",
    "MateTangent": "相切配合",
    "MateSymmetric": "对称配合",
    "MateWidth": "宽度居中配合",
    "MateLock": "锁定配合",
    "MateProfileCenter": "轮廓中心配合",
    "MateGearDim": "齿轮配合",
    "MateRackPinionDim": "齿轮齿条配合",
    "MateCamFollower": "凸轮推杆配合",
    "MateSlot": "槽口配合",
    "MateHinge": "铰链配合",
    "MateInPlace": "原位配合",
}

FASTENER_KEYWORDS = (
    "std", "gb", "iso", "din", "螺栓", "螺钉", "螺丝", "螺母", "垫圈", "垫片", "弹垫", "平垫",
    "轴承", "销", "卡簧", "挡圈", "铜柱", "隔离柱", "紧定", "铆钉",
)


def classify_clash_severity(volume_mm3: float, name_a: str, name_b: str) -> Dict[str, str]:
    """Classify an interference pair into human-readable severity & actionable fix guidance."""
    low_pair = f"{name_a} {name_b}".lower()
    is_fastener_pair = any(k in low_pair for k in ("螺", "gb", "din", "iso", "紧定", "铜柱"))
    if is_fastener_pair and volume_mm3 < 85.0:
        return {
            "severity": "warning",
            "badge": "疑似螺纹/紧固咬合",
            "advice": "标准螺丝与螺纹底孔出现微小体积重叠多为内外螺纹牙咬合（属常见现象）；若为通孔，请检查孔径是否忘记留间隙（如 M4 通孔应画 Ø4.5mm）。",
        }
    if volume_mm3 >= 50.0:
        return {
            "severity": "error",
            "badge": "严重实体硬穿模",
            "advice": "两零件在空间中直接硬撞重叠，3D 打印或机加后绝对无法装配！请检查距离/重合配合方向是否反了，或在被穿零件上做避空切除。",
        }
    if volume_mm3 >= 1.5:
        return {
            "severity": "error",
            "badge": "局部过盈穿模",
            "advice": "边缘或止口存在明显干涉（重叠 > 1.5 mm³），实物装配会顶死装不进去，建议留出 0.15~0.25 mm 装配间隙。",
        }
    return {
        "severity": "warning",
        "badge": "微米级轻擦过盈",
        "advice": "存在 < 1.5 mm³ 微小接触过盈（如压入轴承或零间隙圆弧贴合），建议核对是否为有意设计的过盈压配。",
    }


def diagnose_mate_error_human(mate_type: str, err_code: int, is_warning: bool, suppressed: bool) -> Dict[str, str]:
    """Translate opaque SolidWorks mate error codes into plain-Chinese beginner troubleshooting."""
    t_cn = MATE_TYPE_LABELS.get(mate_type, mate_type or "装配配合")
    if suppressed:
        return {
            "type_label": t_cn,
            "status": "suppressed",
            "title": f"{t_cn}（当前已压缩停用）",
            "why": "该配合已被临时压缩，不参与当前位置求解。",
            "how": "若需要恢复约束可点右侧『解压恢复』；若确属多余废配合，可在 SW 配合文件夹内直接删除。",
        }
    if err_code == 0 and not is_warning:
        return {
            "type_label": t_cn,
            "status": "ok",
            "title": f"{t_cn}（正常）",
            "why": "",
            "how": "",
        }
    # Specific SW mate error hints (e.g. 27/28/29 overdefined or dangling missing face)
    if err_code in (21, 22, 23, 24, 38, 41) or is_warning and err_code > 0:
        return {
            "type_label": t_cn,
            "status": "warning" if is_warning else "error",
            "title": f"{t_cn}引用丢失（原配合面/边线在改零件后消失）",
            "why": "修改子零件（如重新拉伸或倒掉圆角）后，这条配合原本吸住的那个面或圆孔边找不到了（悬空断链）。",
            "how": "点击『🎯 在 SW 中定位』→ 右键该配合点『编辑特征』→ 在蓝色丢失引用框里重新点选新的面/孔边打勾即可修复。",
        }
    return {
        "type_label": t_cn,
        "status": "warning" if is_warning else "error",
        "title": f"{t_cn}过定义冲突（两条配合把零件往不同方向硬拽）",
        "why": "已有的几条重合/同心/距离配合互相打架（例如孔距 40mm 的件硬往孔距 42mm 的底板上塞两个同心配合），导致整串配合爆红/爆黄！",
        "how": "直接点右侧『⏸ 临时压缩此配合测试』——如果压缩它之后整机红叉立刻消失，说明就是这条配合冲突，删掉或改用『槽口/宽度配合』即可！",
    }


def summarize_hardware_fasteners(snapshot: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Aggregate standard fasteners, bearings & hardware across the assembly with +10% spare count."""
    out: List[Dict[str, Any]] = []
    for comp in snapshot.get("components") or []:
        fn = str(comp.get("file_name") or "")
        props = comp.get("properties") or {}
        proc = str(props.get("工艺") or "")
        nm = str(props.get("名称") or "")
        pno = str(props.get("图号") or "")
        hay = f"{fn} {nm} {pno} {proc}".lower()
        if proc == "外购标准件" or any(k in hay for k in FASTENER_KEYWORDS):
            qty = max(1, int(comp.get("qty") or 1))
            spare_qty = max(qty + 2, int(math.ceil(qty * 1.15)))
            m_spec = re.search(r"(m\d+(?:\.\d+)?(?:\s*[*x×-]\s*\d+)?|6\d{2,3}zz|mr\d+zz)", hay, re.IGNORECASE)
            spec_tag = m_spec.group(1).upper().replace(" ", "") if m_spec else (pno or "标准规格")
            out.append({
                "file_name": fn,
                "display_name": nm or fn.replace(".SLDPRT", ""),
                "spec": spec_tag,
                "material": comp.get("material") or "标准件",
                "qty": qty,
                "recommend_buy_qty": spare_qty,
                "remark": props.get("备注") or "建议多备 15% 防装配掉螺丝",
            })
    return out


def build_demo_assembly_doctor_state() -> Dict[str, Any]:
    """Rich realistic initial state for Demo Mode (`RC-2026 四轮巡检小车总装`) so users without
    SolidWorks can test clash highlighting in 3D Showroom and one-click Mate Suppression rescue!"""
    return {
        "is_assembly": True,
        "interferences": [
            {
                "id": "clash_01",
                "comp_a": "RC01_主底板-1",
                "comp_b": "零件5_前保险杠草稿-1",
                "part_id_a": "part_01",
                "part_id_b": "part_05",
                "file_a": "RC01_主底板.SLDPRT",
                "file_b": "零件5_前保险杠草稿.SLDPRT",
                "volume_mm3": 142.5,
                **classify_clash_severity(142.5, "RC01_主底板", "零件5_前保险杠草稿"),
            },
            {
                "id": "clash_02",
                "comp_a": "RC02_行星电机安装座-2",
                "comp_b": "STD_深沟球轴承_688ZZ-3",
                "part_id_a": "part_02",
                "part_id_b": "part_08",
                "file_a": "RC02_行星电机安装座.SLDPRT",
                "file_b": "STD_深沟球轴承_688ZZ.SLDPRT",
                "volume_mm3": 0.85,
                **classify_clash_severity(0.85, "RC02_行星电机安装座", "STD_深沟球轴承_688ZZ"),
            },
        ],
        "mates": [
            {
                "name": "重合1_底板基准锁死",
                "sw_type": "MateCoincident",
                "err_code": 0,
                "is_warning": False,
                "suppressed": False,
            },
            {
                "name": "同心4_前保险杠右安装孔冲突",
                "sw_type": "MateConcentric",
                "err_code": 29,
                "is_warning": False,
                "suppressed": False,
            },
            {
                "name": "距离2_雷达罩定位面丢失",
                "sw_type": "MateDistanceDim",
                "err_code": 22,
                "is_warning": True,
                "suppressed": False,
            },
            {
                "name": "平行1_旧调试冗余配合",
                "sw_type": "MateParallel",
                "err_code": 0,
                "is_warning": False,
                "suppressed": True,
            },
        ],
        "floating_components": [
            {
                "comp_name": "RC03_激光雷达防护罩-1",
                "file_name": "RC03_激光雷达防护罩.SLDPRT",
                "file_path": "demo://RC-2026_Rover_Chassis/parts/RC03_激光雷达防护罩.SLDPRT",
                "is_fixed": False,
                "reason": "欠定义 (-) · 尚未限制绕中心轴旋转自由度，拖动时会原地打转",
            },
            {
                "comp_name": "RC06_亚克力上盖板-1",
                "file_name": "RC06_亚克力上盖板.SLDPRT",
                "file_path": "demo://RC-2026_Rover_Chassis/parts/RC06_亚克力上盖板.SLDPRT",
                "is_fixed": False,
                "reason": "欠定义 (-) · 仅添加了底面重合，前后左右尚未添加孔同心定位",
            },
        ],
        "has_fixed_base": True,
        "fixed_base_name": "RC01_主底板-1",
    }


def format_assembly_health_report(raw_state: Dict[str, Any], snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Enrich raw COM / Demo assembly scan data into clean UI cards & summary counters."""
    if not raw_state.get("is_assembly"):
        return {
            "is_assembly": False,
            "doc_title": snapshot.get("doc_title") or "当前单零件",
            "message": "当前激活的是单个零件 (.SLDPRT)。在 SolidWorks 中打开任意装配体 (.SLDASM) 后点击刷新，即可实机扫描穿模干涉与报错配合（或切至内置巡检小车离线示例体验）！",
            "summary": {
                "clash_count": 0,
                "hard_clash_count": 0,
                "error_mate_count": 0,
                "warning_mate_count": 0,
                "suppressed_mate_count": 0,
                "floating_count": 0,
                "has_fixed_base": True,
            },
            "interferences": [],
            "mates": [],
            "floating_components": [],
            "fasteners": summarize_hardware_fasteners(snapshot),
        }

    clashes = raw_state.get("interferences") or []
    mates_out = []
    err_mates = 0
    warn_mates = 0
    sup_mates = 0

    for m in raw_state.get("mates") or []:
        sup = bool(m.get("suppressed", False))
        ec = 0 if sup else int(m.get("err_code") or 0)
        iw = False if sup else bool(m.get("is_warning", False))
        diag = diagnose_mate_error_human(m.get("sw_type", ""), ec, iw, sup)
        st = diag["status"]
        if st == "error":
            err_mates += 1
        elif st == "warning":
            warn_mates += 1
        elif st == "suppressed":
            sup_mates += 1
        mates_out.append({
            "name": m["name"],
            "sw_type": m.get("sw_type", ""),
            "suppressed": sup,
            "err_code": ec,
            **diag,
        })

    # Put broken/warning/suppressed mates at top so user doesn't hunt through 50 healthy mates
    order_rank = {"error": 0, "warning": 1, "suppressed": 2, "ok": 3}
    mates_out.sort(key=lambda x: (order_rank.get(x["status"], 9), x["name"]))

    floating = raw_state.get("floating_components") or []
    hard_clashes = sum(1 for c in clashes if c.get("severity") == "error")

    return {
        "is_assembly": True,
        "doc_title": snapshot.get("doc_title") or "当前装配体",
        "has_fixed_base": bool(raw_state.get("has_fixed_base", True)),
        "fixed_base_name": raw_state.get("fixed_base_name") or "",
        "summary": {
            "clash_count": len(clashes),
            "hard_clash_count": hard_clashes,
            "error_mate_count": err_mates,
            "warning_mate_count": warn_mates,
            "suppressed_mate_count": sup_mates,
            "total_mate_count": len(mates_out),
            "floating_count": len(floating),
            "has_fixed_base": bool(raw_state.get("has_fixed_base", True)),
        },
        "interferences": clashes,
        "mates": mates_out,
        "floating_components": floating,
        "fasteners": summarize_hardware_fasteners(snapshot),
    }
