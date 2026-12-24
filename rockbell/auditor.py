"""Beginner + Pro CAD Health Auditor, 3D-Print Estimator, and Version Compatibility Analyzer."""

from typing import Any, Dict, List

from .constants import (
    BEGINNER_FIX_GUIDES,
    CANONICAL_PROP_ALIASES,
    GB_TEMPLATE_PLACEHOLDERS,
    PRINTER_BEDS,
    PROCESS_CATEGORIES,
    SW_SKETCH_OVER_DEFINED,
    SW_SKETCH_UNDER_DEFINED,
    SW_UNIT_IPS,
    UNIT_SYSTEM_LABELS,
)


def resolve_canonical_props(raw_props: Dict[str, str]) -> Dict[str, str]:
    """Extract canonical fields (part_no, name, process, finish, remark) across CN/EN key aliases."""
    out = {}
    lower_map = {}
    for k, v in (raw_props or {}).items():
        if v is None:
            continue
        sv = str(v).strip()
        if sv in GB_TEMPLATE_PLACEHOLDERS:
            continue
        lower_map[str(k).strip().lower()] = sv
    for canon_key, aliases in CANONICAL_PROP_ALIASES.items():
        val = ""
        for al in aliases:
            v = lower_map.get(al.lower(), "")
            if v:
                val = v
                break
        out[canon_key] = val
    return out


def estimate_3d_print(volume_cm3: float, bbox_mm: List[float]) -> Dict[str, Any]:
    """Estimate FDM 3D printing filament usage, cost, and printer-bed compatibility."""
    dims = sorted([round(float(x), 1) for x in (bbox_mm or [0, 0, 0])])
    vol = max(0.0, float(volume_cm3 or 0.0))
    # Typical mechanical print (3 perimeters + 20% infill) averages ~45% effective solid density
    eff_factor = 0.48 if vol >= 12.0 else 0.68
    est_pla_g = round(vol * 1.24 * eff_factor, 1)
    solid_pla_g = round(vol * 1.24, 1)
    self_cost = round(max(0.2, est_pla_g * 0.065), 1) if vol > 0 else 0.0
    shop_cost = round(max(5.0, est_pla_g * 0.36), 1) if vol > 0 else 0.0

    beds = []
    smallest_fit = None
    for b in PRINTER_BEDS:
        bs = sorted(b["size_mm"])
        fits = dims[0] <= bs[0] and dims[1] <= bs[1] and dims[2] <= bs[2] and max(dims) > 0
        beds.append({"printer": b["name"], "bed_mm": f"{b['size_mm'][0]}×{b['size_mm'][1]}×{b['size_mm'][2]}", "fits": fits})
        if fits and smallest_fit is None:
            smallest_fit = b["name"]

    return {
        "bbox_str": f"{bbox_mm[0]:.1f} × {bbox_mm[1]:.1f} × {bbox_mm[2]:.1f}" if bbox_mm and len(bbox_mm) == 3 else "未知",
        "est_filament_g": est_pla_g,
        "solid_pla_g": solid_pla_g,
        "self_cost_rmb": self_cost,
        "shop_cost_rmb": shop_cost,
        "smallest_fit_printer": smallest_fit or ("尺寸超常规桌面机，建议拆件打印" if max(dims) > 0 else "无几何体"),
        "beds": beds,
    }


def analyze_snapshot(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Run full Beginner + Pro health check, BOM aggregation, and version rescue analysis."""
    comps = snapshot.get("components") or []
    all_issues: List[Dict[str, Any]] = []
    enriched_comps: List[Dict[str, Any]] = []

    total_instances = 0
    total_mass_g = 0.0
    by_process = {p: {"distinct": 0, "instances": 0, "mass_g": 0.0} for p in PROCESS_CATEGORIES}
    max_saved_year = int(snapshot.get("saved_year") or 2023)

    for idx, comp in enumerate(comps, 1):
        c_props = resolve_canonical_props(comp.get("properties") or {})
        proc = c_props["process"] if c_props["process"] in PROCESS_CATEGORIES else (
            "外购标准件" if "STD" in comp["file_name"].upper() else ("钣金折弯" if comp.get("is_sheet_metal") else "其他")
        )
        qty = max(1, int(comp.get("qty") or 1))
        unit_mass = round(float(comp.get("mass_g") or 0.0), 2)
        sub_mass = round(unit_mass * qty, 2)
        total_instances += qty
        total_mass_g += sub_mass
        max_saved_year = max(max_saved_year, int(comp.get("saved_year") or 0))

        by_process[proc]["distinct"] += 1
        by_process[proc]["instances"] += qty
        by_process[proc]["mass_g"] = round(by_process[proc]["mass_g"] + sub_mass, 2)

        comp_issues = []

        def add_issue(severity: str, code: str, detail: str, feature_name: str = "", auto_fix: str = ""):
            guide = BEGINNER_FIX_GUIDES.get(code, {"title": code, "why": "", "how": ""})
            item = {
                "part_id": comp["id"],
                "file_name": comp["file_name"],
                "file_path": comp["file_path"],
                "severity": severity,  # error | warning | info
                "code": code,
                "title": guide["title"],
                "detail": detail,
                "why": guide["why"],
                "how": guide["how"],
                "feature_name": feature_name,
                "auto_fix": auto_fix,
            }
            comp_issues.append(item)
            all_issues.append(item)

        # 1. Suppressed / missing reference
        if comp.get("suppressed") or comp.get("missing_file"):
            add_issue("error", "MISSING_REFERENCE", f"组件处于压缩或丢失引用状态：{comp['file_name']}")

        # 2. Unit system check (IPS inch mistake)
        u_sys = int(comp.get("unit_system") or 4)
        if u_sys == SW_UNIT_IPS:
            add_issue("error", "UNIT_SYSTEM_IPS", f"当前单位为英制 {UNIT_SYSTEM_LABELS.get(u_sys)}，尺寸可能放大 25.4 倍", auto_fix="fix_mmgs")

        # 3. Feature errors / warnings
        for fe in comp.get("feature_errors") or []:
            sev = "error" if fe.get("kind") == "error" else "warning"
            add_issue(sev, "FEATURE_ERROR", f"特征「{fe['feature']}」：{fe.get('detail', '重建异常')}", feature_name=fe["feature"])

        # 4. Sketch constraint checks
        for sk in comp.get("sketches") or []:
            st = int(sk.get("status") or 3)
            if st == SW_SKETCH_UNDER_DEFINED:
                add_issue("warning", "UNDER_DEFINED_SKETCH", f"草图「{sk['name']}」未完全定义 (-)", feature_name=sk["name"])
            elif st >= SW_SKETCH_OVER_DEFINED:
                add_issue("error", "OVER_DEFINED_SKETCH", f"草图「{sk['name']}」过定义或几何无解", feature_name=sk["name"])

        # 5. Zero mass
        if unit_mass <= 0.001 and not comp.get("suppressed"):
            add_issue("error", "ZERO_MASS", "零件质量为 0 g，疑似未生成实体或全被隐藏")

        # 6. Material check
        mat = (comp.get("material") or "").strip()
        if not mat and proc != "外购标准件":
            add_issue("warning", "MISSING_MATERIAL", "尚未指定零件材料，重量计算不准确", auto_fix="pick_material")

        # 7. Title-block custom properties check
        if proc != "外购标准件":
            missing_fields = []
            if not c_props["part_no"]:
                missing_fields.append("图号")
            if not c_props["name"]:
                missing_fields.append("名称")
            if not c_props["process"]:
                missing_fields.append("工艺")
            if missing_fields:
                add_issue("warning", "MISSING_PROPS", f"缺少自定义属性：{'、'.join(missing_fields)}")

        # 8. 2D engineering drawing check for CNC / Sheet Metal
        if proc in ("CNC机加", "钣金折弯") and not comp.get("has_drawing"):
            add_issue("info", "MISSING_DRAWING", f"该{proc}件未检测到同目录同名 .SLDDRW 工程图")

        print_est = estimate_3d_print(comp.get("volume_cm3", 0.0), comp.get("bbox_mm", [0, 0, 0]))

        err_n = sum(1 for x in comp_issues if x["severity"] == "error")
        warn_n = sum(1 for x in comp_issues if x["severity"] == "warning")
        health = "error" if err_n else ("warning" if warn_n else "ok")

        enriched_comps.append({
            **comp,
            "index": idx,
            "canonical": c_props,
            "effective_process": proc,
            "unit_label": UNIT_SYSTEM_LABELS.get(u_sys, "未知"),
            "subtotal_mass_g": sub_mass,
            "print_estimate": print_est,
            "health": health,
            "issue_counts": {"error": err_n, "warning": warn_n, "info": len(comp_issues) - err_n - warn_n},
            "issues": comp_issues,
        })

    err_total = sum(1 for x in all_issues if x["severity"] == "error")
    warn_total = sum(1 for x in all_issues if x["severity"] == "warning")
    info_total = sum(1 for x in all_issues if x["severity"] == "info")

    score = max(0, 100 - err_total * 18 - warn_total * 6 - info_total * 2)
    if score >= 95 and err_total == 0:
        grade = "S · 可直接发厂/交作业"
    elif score >= 80 and err_total == 0:
        grade = "A · 整体良好（少量待补项）"
    elif err_total == 0:
        grade = "B · 建议补齐规范后再发图"
    else:
        grade = "C · 存在高危错误，请先修复红项"

    # Cross-version compatibility matrix for beginners taking files to school computer labs
    lab_versions = []
    for yr in (2018, 2020, 2022, 2023, 2024, 2025):
        can_open_native = yr >= max_saved_year
        lab_versions.append({
            "year": f"SolidWorks {yr}",
            "native_ok": can_open_native,
            "advice": "可直接双击打开原文件" if can_open_native else "低版本无法直开原件 → 请用「跨低版本急救包」导出 .x_t / .STEP 导入",
        })

    return {
        "doc_title": snapshot.get("doc_title", ""),
        "doc_path": snapshot.get("doc_path", ""),
        "doc_type": snapshot.get("doc_type", 2),
        "sw_version_label": snapshot.get("sw_version_label", ""),
        "max_saved_year": max_saved_year,
        "score": score,
        "grade": grade,
        "summary": {
            "distinct_parts": len(enriched_comps),
            "total_instances": total_instances,
            "total_mass_g": round(total_mass_g, 2),
            "total_mass_kg": round(total_mass_g / 1000.0, 3),
            "error_count": err_total,
            "warning_count": warn_total,
            "info_count": info_total,
            "by_process": by_process,
        },
        "version_compatibility": lab_versions,
        "issues": all_issues,
        "components": enriched_comps,
    }
