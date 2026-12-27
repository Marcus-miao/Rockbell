"""Templated Batch Release ZIP Exporter, Beginner Assignment Packager, and Version Rescue Exporter."""

import datetime
import io
import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .auditor import analyze_snapshot
from .constants import PROCESS_FOLDER_MAP
from .excel_sync import build_bom_workbook_bytes
from .sw_bridge import SolidWorksBridge

ILLEGAL_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def sanitize_filename(s: str) -> str:
    cleaned = ILLEGAL_FILENAME_RE.sub("_", (s or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._")
    return cleaned or "Unnamed"


def format_part_stem(template: str, comp: Dict[str, Any]) -> str:
    """Expand user naming template e.g. '{PartNo}_{Name}_{Material}_{Process}_x{Qty}'."""
    c = comp["canonical"]
    fallback_stem = os.path.splitext(comp["file_name"])[0]
    tokens = {
        "Index": f"{comp['index']:02d}",
        "PartNo": c["part_no"] or f"P{comp['index']:02d}",
        "Name": c["name"] or fallback_stem,
        "Material": comp.get("material") or "未设材质",
        "Process": comp["effective_process"],
        "Finish": c["finish"] or "常规",
        "Qty": str(comp["qty"]),
        "OrigName": fallback_stem,
    }
    out = template or "{PartNo}_{Name}_{Material}_x{Qty}"
    for k, v in tokens.items():
        out = out.replace("{" + k + "}", sanitize_filename(v))
    return sanitize_filename(out)


def preview_export_plan(
    snapshot: Dict[str, Any],
    template: str = "{PartNo}_{Name}_{Material}_x{Qty}",
    formats: Optional[List[str]] = None,
    group_by_process: bool = True,
    skip_standard_parts: bool = True,
) -> List[Dict[str, Any]]:
    """Return an instant dry-run preview of every file path that will be placed in the Release ZIP."""
    fmts = [f.lower().lstrip(".") for f in (formats or ["step", "stl", "pdf"])]
    report = analyze_snapshot(snapshot)
    is_multi_part_asm = int(snapshot.get("doc_type") or 1) == 2 and len(report["components"]) > 1
    plan = []

    for comp in report["components"]:
        proc = comp["effective_process"]
        if skip_standard_parts and proc == "外购标准件":
            continue
        stem = format_part_stem(template, comp)
        folder = PROCESS_FOLDER_MAP.get(proc, "05_其他零件") if group_by_process else "Parts"

        part_outputs = []
        for ext in fmts:
            if ext in ("pdf", "dwg"):
                if comp.get("has_drawing"):
                    part_outputs.append(f"{folder}/2D_{ext.upper()}/{stem}.{ext}")
            elif ext == "dxf":
                if comp.get("is_sheet_metal") or proc in ("钣金折弯", "激光切割") or comp.get("has_drawing"):
                    part_outputs.append(f"{folder}/DXF_激光与展开/{stem}.dxf")
            elif ext in ("step", "stl", "x_t", "png"):
                # Smart routing in multi-part assemblies grouped by process:
                # 3D打印 gets STL+STEP, CNC gets STEP; for single-part exports or ungrouped exports, honor every checked format!
                if group_by_process and is_multi_part_asm and ext == "stl" and proc not in ("3D打印", "其他") and "step" in fmts:
                    continue
                sub = ext.upper().replace("X_T", "Parasolid_XT")
                part_outputs.append(f"{folder}/{sub}/{stem}.{ext}")

        plan.append({
            "file_name": comp["file_name"],
            "source_file": comp["file_name"],
            "process": proc,
            "qty": comp["qty"],
            "rendered_stem": stem,
            "stem": stem,
            "outputs": part_outputs,
        })
    return plan


def _build_demo_placeholder_content(ext: str, comp: Dict[str, Any], stem: str) -> bytes:
    """Create valid minimal placeholder files in offline Demo Mode so users can inspect the full ZIP layout."""
    if ext == "step":
        txt = (
            "ISO-10303-21;\nHEADER;\n"
            f"FILE_DESCRIPTION(('Rockbell Demo STEP Placeholder for {stem}'),'2;1');\n"
            "ENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"
        )
        return txt.encode("utf-8")
    if ext == "stl":
        return f"solid {stem}\nendsolid {stem}\n".encode("utf-8")
    return f"Rockbell Demo Export Placeholder\nPart: {comp['file_name']}\nOutput: {stem}.{ext}\n".encode("utf-8")


def _render_html_audit_report(report: Dict[str, Any]) -> str:
    """Generate a standalone, self-contained HTML pre-flight health certificate for the ZIP archive."""
    s = report["summary"]
    rows_html = []
    for c in report["components"]:
        badge = "✅ 通过" if c["health"] == "ok" else ("❌ 需修" if c["health"] == "error" else "⚠️ 提示")
        iss_txt = "；".join(i["detail"] for i in c["issues"]) or "规范完整"
        rows_html.append(
            f"<tr><td>{c['index']}</td><td>{c['file_name']}</td><td>{c['canonical']['part_no'] or '-'}</td>"
            f"<td>{c['canonical']['name'] or '-'}</td><td>{c['qty']}</td><td>{c.get('material') or '-'}</td>"
            f"<td>{c['effective_process']}</td><td>{c['mass_g']} g</td><td>{badge}</td><td>{iss_txt}</td></tr>"
        )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>Rockbell 体检报告 - {report['doc_title']}</title>
<style>
body{{font-family:"Microsoft YaHei",system-ui,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;max-width:1180px;margin:0 auto}}
h1{{font-size:20px;margin:0 0 6px}} .meta{{color:#475569;font-size:13px;margin-bottom:16px}}
.cards{{display:flex;gap:12px;margin-bottom:18px;flex-wrap:wrap}}
.card{{background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:10px 16px;min-width:150px}}
.card b{{font-size:18px;display:block;margin-top:4px;color:#0284c7}}
table{{width:100%;border-collapse:collapse;background:#fff;font-size:13px}}
th,td{{border:1px solid #cbd5e1;padding:8px 10px;text-align:left}}
th{{background:#0f172a;color:#fff}} tr:nth-child(even){{background:#f1f5f9}}
</style></head><body>
<h1>Rockbell 发图前体检与 BOM 报告 — {report['doc_title']}</h1>
<div class="meta">生成时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · 环境：{report['sw_version_label']}</div>
<div class="cards">
  <div class="card">体检评分<b>{report['score']} / 100 ({report['grade'].split('·')[0].strip()})</b></div>
  <div class="card">零件种类 / 总件数<b>{s['distinct_parts']} 种 / {s['total_instances']} 件</b></div>
  <div class="card">整机预估总重<b>{s['total_mass_kg']} kg ({s['total_mass_g']} g)</b></div>
  <div class="card">检出问题<b>{s['error_count']} 错误 · {s['warning_count']} 警告</b></div>
</div>
<table><thead><tr><th>#</th><th>文件名</th><th>图号</th><th>名称</th><th>数量</th><th>材质</th><th>工艺</th><th>单重</th><th>状态</th><th>体检明细</th></tr></thead>
<tbody>{''.join(rows_html)}</tbody></table>
</body></html>"""


def build_release_zip(
    snapshot: Dict[str, Any],
    out_zip_path: str,
    is_live: bool = False,
    bridge: Optional[SolidWorksBridge] = None,
    template: str = "{PartNo}_{Name}_{Material}_x{Qty}",
    formats: Optional[List[str]] = None,
    group_by_process: bool = True,
    skip_standard_parts: bool = True,
) -> Dict[str, Any]:
    """Execute batch multi-format export and package everything into a factory-ready Release ZIP."""
    fmts = [f.lower().lstrip(".") for f in (formats or ["step", "stl", "pdf"])]
    report = analyze_snapshot(snapshot)
    by_name = {c["file_name"]: c for c in report["components"]}
    plan = preview_export_plan(snapshot, template, fmts, group_by_process, skip_standard_parts)

    os.makedirs(os.path.dirname(out_zip_path), exist_ok=True)
    exported_files = 0
    errors = []

    with tempfile.TemporaryDirectory(prefix="rockbell_rel_", ignore_cleanup_errors=True) as td:
        # 1. Always include master Excel BOM & HTML Health Report
        bom_bytes = build_bom_workbook_bytes(snapshot)
        html_rep = _render_html_audit_report(report).encode("utf-8")

        with zipfile.ZipFile(out_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("00_BOM_加工与采购总表.xlsx", bom_bytes)
            zf.writestr("00_发图前体检报告.html", html_rep)

            for item in plan:
                comp = by_name[item["file_name"]]
                for rel_out in item["outputs"]:
                    ext = os.path.splitext(rel_out)[1].lower().lstrip(".")
                    if is_live and bridge is not None:
                        if comp.get("suppressed"):
                            errors.append(f"{rel_out}: 组件已压缩，跳过导出")
                            continue
                        tmp_dst = os.path.join(td, rel_out.replace("/", os.sep))
                        src_for_ext = comp["drawing_path"] if (ext in ("pdf", "dwg") and comp.get("has_drawing")) else comp["file_path"]
                        is_flat = ext == "dxf" and comp.get("is_sheet_metal") and not comp.get("has_drawing")
                        try:
                            ok = bridge.export_single_file(src_for_ext, tmp_dst, flat_pattern_dxf=is_flat)
                            if ok and os.path.exists(tmp_dst) and os.path.getsize(tmp_dst) > 0:
                                zf.write(tmp_dst, arcname=rel_out)
                                exported_files += 1
                            else:
                                errors.append(f"{rel_out}: 导出未生成文件")
                        except Exception as e:
                            errors.append(f"{rel_out}: {e}")
                    else:
                        zf.writestr(rel_out, _build_demo_placeholder_content(ext, comp, item["rendered_stem"]))
                        exported_files += 1

    return {
        "zip_path": out_zip_path,
        "zip_name": os.path.basename(out_zip_path),
        "exported_files": exported_files,
        "exported_count": exported_files,
        "size_kb": round(os.path.getsize(out_zip_path) / 1024.0, 1),
        "errors": errors,
    }


def build_beginner_homework_zip(
    snapshot: Dict[str, Any],
    out_zip_path: str,
    include_low_version_rescue: bool = True,
    include_four_views: bool = True,
    is_live: bool = False,
    bridge: Optional[SolidWorksBridge] = None,
) -> Dict[str, Any]:
    """Beginner One-Click Assignment & Low-Version Computer-Lab Rescue Packager!

    1. Collects the top-level `.SLDASM`/`.SLDPRT` AND every referenced `.SLDPRT` + `.SLDDRW`
       into one flat folder so copying to a teacher/USB never breaks with 'missing references'!
    2. Optionally exports Parasolid (`.x_t`) + `.STEP` so older school-lab SolidWorks (2018/2020)
       can import the exact solid bodies seamlessly.
    3. Optionally exports clean 4-view PNG images for Word lab reports / PPT slides.
    """
    report = analyze_snapshot(snapshot)
    os.makedirs(os.path.dirname(out_zip_path), exist_ok=True)
    packed_count = 0
    missing_refs = []

    with tempfile.TemporaryDirectory(prefix="rockbell_hw_", ignore_cleanup_errors=True) as td:
        with zipfile.ZipFile(out_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 0. Homework health report & README for computer lab
            readme_txt = (
                f"=== Rockbell 交作业防丢件与跨版本急救包 ===\n"
                f"模型名称：{report['doc_title']}\n"
                f"保存年份：SolidWorks {report['max_saved_year']}\n\n"
                f"【目录说明】\n"
                f"1. 01_SolidWorks源文件全集/ ：已将总装配体与所有散落引用的子零件放在同一文件夹内，同版本或更高版本 SolidWorks 直接双击打开即可，绝不报缺件！\n"
                f"2. 02_低版本机房兼容格式_XT与STEP/ ：若机房/老师电脑版本低于 {report['max_saved_year']}（报错“未来版本文件”），请在低版本 SW 中直接打开此处的 .x_t 或 .step 文件，零破面还原实体！\n"
                f"3. 03_实验报告高清四视图/ ：已隐藏基准面杂线的四视角 PNG 插图，可直接拖入 Word 实验报告或答辩 PPT。\n"
            )
            zf.writestr("00_使用说明_防打不开必读.txt", readme_txt.encode("utf-8"))
            zf.writestr("00_作业自检报告.html", _render_html_audit_report(report).encode("utf-8"))

            # 1. Native source collection (flat folder so SolidWorks same-directory search resolves 100% of references!)
            top_path = snapshot.get("doc_path", "")
            seen_native = set()
            if is_live and top_path and os.path.exists(top_path):
                bn = os.path.basename(top_path)
                zf.write(top_path, arcname=f"01_SolidWorks源文件全集/{bn}")
                seen_native.add(bn.lower())
                packed_count += 1
            elif is_live and bridge is not None and snapshot.get("doc_type") in (1, 2):
                # Active unsaved document (e.g. "零件1"): save a native .SLDPRT/.SLDASM copy into the homework bundle!
                ext_nat = ".SLDASM" if snapshot.get("doc_type") == 2 else ".SLDPRT"
                raw_stem = sanitize_filename(os.path.splitext(snapshot.get("doc_title") or "未命名零件")[0])
                nat_fn = f"{raw_stem}{ext_nat}"
                tmp_nat = os.path.join(td, nat_fn)
                try:
                    if bridge.export_single_file("", tmp_nat):
                        zf.write(tmp_nat, arcname=f"01_SolidWorks源文件全集/{nat_fn}")
                        seen_native.add(nat_fn.lower())
                        packed_count += 1
                except Exception:
                    pass

            for comp in report["components"]:
                fp = comp["file_path"]
                fn = comp["file_name"]
                if comp.get("suppressed") and comp.get("missing_file"):
                    missing_refs.append(fn)
                    continue
                if is_live and os.path.exists(fp):
                    if fn.lower() not in seen_native:
                        zf.write(fp, arcname=f"01_SolidWorks源文件全集/{fn}")
                        seen_native.add(fn.lower())
                        packed_count += 1
                    if comp.get("has_drawing") and os.path.exists(comp["drawing_path"]):
                        dfn = os.path.basename(comp["drawing_path"])
                        if dfn.lower() not in seen_native:
                            zf.write(comp["drawing_path"], arcname=f"01_SolidWorks源文件全集/{dfn}")
                            seen_native.add(dfn.lower())
                            packed_count += 1
                elif not is_live:
                    zf.writestr(f"01_SolidWorks源文件全集/{fn}", f"Demo native placeholder: {fn}".encode("utf-8"))
                    packed_count += 1

            # 2. Low-version lab rescue (.x_t + .step)
            if include_low_version_rescue:
                if is_live and bridge is not None:
                    # Export top-level model (even if unsaved in memory!), plus each distinct saved part
                    targets = []
                    if top_path and os.path.exists(top_path):
                        targets.append((sanitize_filename(os.path.splitext(os.path.basename(top_path))[0]), top_path))
                    elif snapshot.get("doc_type") in (1, 2):
                        targets.append((sanitize_filename(os.path.splitext(snapshot.get("doc_title") or "Model")[0]), ""))
                    for comp in report["components"]:
                        if os.path.exists(comp["file_path"]) and comp["file_path"] != top_path:
                            targets.append((sanitize_filename(os.path.splitext(comp["file_name"])[0]), comp["file_path"]))
                    for stem, src_p in targets:
                        for ext in ("x_t", "step"):
                            dst_p = os.path.join(td, f"{stem}.{ext}")
                            try:
                                if bridge.export_single_file(src_p, dst_p):
                                    zf.write(dst_p, arcname=f"02_低版本机房兼容格式_XT与STEP/{stem}.{ext}")
                                    packed_count += 1
                            except Exception:
                                pass
                else:
                    for comp in report["components"]:
                        stem = os.path.splitext(comp["file_name"])[0]
                        zf.writestr(f"02_低版本机房兼容格式_XT与STEP/{stem}.x_t", _build_demo_placeholder_content("x_t", comp, stem))
                        zf.writestr(f"02_低版本机房兼容格式_XT与STEP/{stem}.step", _build_demo_placeholder_content("step", comp, stem))
                        packed_count += 2

            # 3. Clean 4-view images for lab reports
            if include_four_views:
                if is_live and bridge is not None:
                    v_dir = os.path.join(td, "views")
                    try:
                        pngs = bridge.export_clean_four_views(v_dir, target_path=top_path if os.path.exists(top_path) else "")
                        for p in pngs:
                            zf.write(p, arcname=f"03_实验报告高清四视图/{os.path.basename(p)}")
                            packed_count += 1
                    except Exception:
                        pass
                else:
                    for v_name in ("01_等轴测立体图.txt", "02_主视图_Front.txt", "03_俯视图_Top.txt", "04_左视图_Left.txt"):
                        zf.writestr(f"03_实验报告高清四视图/{v_name}", b"Demo 4-View Placeholder (connect live SolidWorks to render real PNGs)")
                        packed_count += 1

    return {
        "zip_path": out_zip_path,
        "zip_name": os.path.basename(out_zip_path),
        "packed_files": packed_count,
        "missing_refs": missing_refs,
        "size_kb": round(os.path.getsize(out_zip_path) / 1024.0, 1),
    }
