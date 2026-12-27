"""Excel (.xlsx) BOM Exporter and Round-Trip Property Diff & Sync Engine."""

import io
import os
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .auditor import analyze_snapshot
from .constants import DEFAULT_WRITE_PROP_NAMES, PROCESS_CATEGORIES

EDITABLE_COLUMNS = [
    ("part_no", "图号", DEFAULT_WRITE_PROP_NAMES["part_no"]),
    ("name", "名称", DEFAULT_WRITE_PROP_NAMES["name"]),
    ("process", "工艺", DEFAULT_WRITE_PROP_NAMES["process"]),
    ("finish", "表面处理", DEFAULT_WRITE_PROP_NAMES["finish"]),
    ("remark", "备注", DEFAULT_WRITE_PROP_NAMES["remark"]),
]


def build_bom_workbook_bytes(snapshot: Dict[str, Any]) -> bytes:
    """Generate a styled, dropdown-enabled Excel BOM & Property sheet in memory."""
    report = analyze_snapshot(snapshot)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BOM与属性同步清单"

    # Title banner
    ws.merge_cells("A1:N1")
    ws["A1"] = f"Rockbell 装配体 BOM 与属性批量同步表 — {report['doc_title']}"
    ws["A1"].font = Font(name="Microsoft YaHei", size=13, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="0F172A")
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    ws.merge_cells("A2:N2")
    ws["A2"] = "提示：浅黄底色列（图号 / 名称 / 工艺 / 表面处理 / 备注）可直接批量修改，保存后拖回 Rockbell 网页即可预览 Diff 并一键写回全部 SolidWorks 零件！"
    ws["A2"].font = Font(name="Microsoft YaHei", size=9.5, color="334155")
    ws["A2"].fill = PatternFill("solid", fgColor="E2E8F0")
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 22

    headers = [
        "序号",
        "零件文件名 (勿改)",
        "图号 (可改)",
        "名称 (可改)",
        "数量",
        "材质 (参考)",
        "工艺 (下拉可改)",
        "表面处理 (可改)",
        "单重 (g)",
        "小计重 (g)",
        "外包络长×宽×高 (mm)",
        "2D工程图",
        "备注 (可改)",
        "文件路径 (同步锚点·勿改)",
    ]
    editable_col_indices = {3, 4, 7, 8, 13}

    hdr_fill_ro = PatternFill("solid", fgColor="1E293B")
    hdr_fill_ed = PatternFill("solid", fgColor="92400E")
    hdr_font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.row_dimensions[3].height = 25
    for col_i, h_txt in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col_i, value=h_txt)
        cell.font = hdr_font
        cell.fill = hdr_fill_ed if col_i in editable_col_indices else hdr_fill_ro
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    ed_cell_fill = PatternFill("solid", fgColor="FEF9C3")
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    body_font = Font(name="Microsoft YaHei", size=10, color="0F172A")

    comps = report["components"]
    start_row = 4
    for offset, comp in enumerate(comps):
        r = start_row + offset
        ws.row_dimensions[r].height = 21
        c = comp["canonical"]
        bbox = comp.get("bbox_mm") or [0, 0, 0]
        bbox_s = f"{bbox[0]:.1f}×{bbox[1]:.1f}×{bbox[2]:.1f}"
        vals = [
            comp["index"],
            comp["file_name"],
            c["part_no"],
            c["name"],
            comp["qty"],
            comp.get("material") or "(未设材质)",
            c["process"] or comp["effective_process"],
            c["finish"],
            round(float(comp.get("mass_g") or 0.0), 2),
            f"=E{r}*I{r}",
            bbox_s,
            "有" if comp.get("has_drawing") else "无",
            c["remark"],
            comp["file_path"],
        ]
        for col_i, val in enumerate(vals, 1):
            cell = ws.cell(row=r, column=col_i, value=val)
            cell.font = body_font
            cell.border = border
            if col_i in editable_col_indices:
                cell.fill = ed_cell_fill
            elif offset % 2 == 1:
                cell.fill = zebra_fill
            cell.alignment = Alignment(
                horizontal="center" if col_i in (1, 5, 7, 12) else ("right" if col_i in (9, 10) else "left"),
                vertical="center",
            )

    end_row = start_row + max(0, len(comps) - 1)
    if comps:
        # Process dropdown validation on column G (7)
        dv = DataValidation(
            type="list",
            formula1='"' + ",".join(PROCESS_CATEGORIES) + '"',
            allow_blank=True,
        )
        ws.add_data_validation(dv)
        dv.add(f"G{start_row}:G{end_row}")

        # Summary footer row
        sum_r = end_row + 1
        ws.row_dimensions[sum_r].height = 24
        sum_fill = PatternFill("solid", fgColor="E2E8F0")
        sum_font = Font(name="Microsoft YaHei", size=10, bold=True, color="0F172A")
        for col_i in range(1, 15):
            c_sum = ws.cell(row=sum_r, column=col_i, value="")
            c_sum.fill = sum_fill
            c_sum.font = sum_font
            c_sum.border = border
        ws.cell(row=sum_r, column=2, value=f"合计（共 {len(comps)} 种零件）")
        ws.cell(row=sum_r, column=5, value=f"=SUM(E{start_row}:E{end_row})").alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(row=sum_r, column=10, value=f"=ROUND(SUM(J{start_row}:J{end_row}), 2)").alignment = Alignment(horizontal="right", vertical="center")

    ws.freeze_panes = "C4"
    col_widths = [7, 28, 16, 22, 8, 16, 15, 16, 11, 13, 20, 10, 26, 44]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _clean_excel_cell_str(raw_cell: Any) -> str:
    """Normalize Excel / WPS cell values: strip integer '.0' float artifacts, control chars, and reject formula errors."""
    if raw_cell is None:
        return ""
    if isinstance(raw_cell, bool):
        return str(raw_cell)
    if isinstance(raw_cell, int):
        return str(raw_cell)
    if isinstance(raw_cell, float):
        if raw_cell.is_integer():
            return str(int(raw_cell))
        return f"{raw_cell:g}"
    s = str(raw_cell).replace("\r", " ").replace("\n", " ").replace("\t", " ").strip()
    if s.upper() in ("#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!", "#NULL!"):
        raise ValueError(f"上传的 Excel 中存在公式报错单元格「{s}」，请修正后再导入")
    return s


def parse_and_diff_bom_xlsx(snapshot: Dict[str, Any], xlsx_bytes: bytes) -> Dict[str, Any]:
    """Compare an edited Excel BOM file against the current snapshot and return a safe Diff preview."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    ws = None
    header_row_idx = None
    col_map: Dict[str, int] = {}

    # Search across all worksheets (survives WPS/user adding or reordering sheets!)
    for cand_ws in wb.worksheets:
        for r in range(1, min(15, cand_ws.max_row + 1)):
            row_vals = [str(cand_ws.cell(row=r, column=c).value or "").strip() for c in range(1, min(30, cand_ws.max_column + 1))]
            if any("文件名" in v for v in row_vals) and any("图号" in v for v in row_vals):
                ws = cand_ws
                header_row_idx = r
                for c_idx, v in enumerate(row_vals, 1):
                    if "文件路径" in v:
                        col_map["file_path"] = c_idx
                    elif "文件名" in v:
                        col_map["file_name"] = c_idx
                    elif v.startswith("图号"):
                        col_map["part_no"] = c_idx
                    elif v.startswith("名称"):
                        col_map["name"] = c_idx
                    elif v.startswith("工艺"):
                        col_map["process"] = c_idx
                    elif v.startswith("表面处理"):
                        col_map["finish"] = c_idx
                    elif v.startswith("备注"):
                        col_map["remark"] = c_idx
                break
        if ws is not None:
            break

    if ws is None or header_row_idx is None:
        raise ValueError("未能识别 Excel 表头（请确保保留『零件文件名』与『图号』列，推荐直接修改从 Rockbell 导出的 BOM 模板）")

    report = analyze_snapshot(snapshot)
    by_path = {c["file_path"]: c for c in report["components"]}
    by_name = {c["file_name"]: c for c in report["components"]}

    diffs: List[Dict[str, Any]] = []
    updates_by_path: Dict[str, Dict[str, str]] = {}
    matched_rows = 0

    for r in range(header_row_idx + 1, ws.max_row + 1):
        fp_val = str(ws.cell(row=r, column=col_map["file_path"]).value or "").strip() if "file_path" in col_map else ""
        fn_val = str(ws.cell(row=r, column=col_map["file_name"]).value or "").strip() if "file_name" in col_map else ""
        if not fp_val and (not fn_val or fn_val.startswith("合计")):
            continue
        comp = by_path.get(fp_val) or by_name.get(fn_val)
        if not comp:
            continue
        matched_rows += 1
        cur_canon = comp["canonical"]

        for canon_k, label, write_prop_key in EDITABLE_COLUMNS:
            if canon_k not in col_map:
                continue
            raw_cell = ws.cell(row=r, column=col_map[canon_k]).value
            new_val = _clean_excel_cell_str(raw_cell)
            old_val = cur_canon.get(canon_k, "")
            # For process, ignore unchanged effective fallback if raw property was empty & user didn't change dropdown
            if canon_k == "process" and not old_val and new_val == comp["effective_process"]:
                # Still helpful to explicitly write the inferred process into the part file!
                pass
            if new_val != old_val:
                diffs.append({
                    "file_name": comp["file_name"],
                    "file_path": comp["file_path"],
                    "field": label,
                    "field_label": label,
                    "prop_key": write_prop_key,
                    "old_value": old_val,
                    "new_value": new_val,
                })
                updates_by_path.setdefault(comp["file_path"], {})[write_prop_key] = new_val

    return {
        "matched_parts": matched_rows,
        "changed_parts": len(updates_by_path),
        "total_field_changes": len(diffs),
        "diffs": diffs,
        "updates_by_path": updates_by_path,
    }
