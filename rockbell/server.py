"""Rockbell Local HTTP API Server (pure Python stdlib `http.server`)."""

import base64
import datetime
import json
import mimetypes
import os
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from . import __version__
from .auditor import analyze_snapshot
from .beginner_coach import (
    COMMON_BEARINGS,
    FASTENER_CLEARANCE_TABLE,
    INCREMENTAL_STEP_TEMPLATES,
    PRINT_FIT_GRADES,
    RECIPE_TEMPLATES,
    SW_FEATURE_CATALOG,
    generate_modeling_recipe,
    parse_incremental_step,
    search_sw_features,
)
from .constants import COMMON_MATERIALS, PROCESS_CATEGORIES
from .excel_sync import build_bom_workbook_bytes, parse_and_diff_bom_xlsx
from .exporter import (
    build_beginner_homework_zip,
    build_release_zip,
    preview_export_plan,
    sanitize_filename,
)
from .mock_data import DemoWorkspace
from .poster import render_tech_spec_poster
from .sw_bridge import (
    SWBridgeError,
    SolidWorksBridge,
    detect_installed_versions,
    is_sw_process_running,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
EXPORTS_DIR = ROOT_DIR / "exports"
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


class AppState:
    def __init__(self, force_demo: bool = False):
        self.demo_ws = DemoWorkspace()
        self.bridge = SolidWorksBridge("SldWorks.Application")
        self.mode = "demo" if force_demo else ("live" if is_sw_process_running() else "demo")

    def get_current_snapshot(self) -> Dict[str, Any]:
        if self.mode == "live":
            try:
                return self.bridge.read_active_snapshot()
            except SWBridgeError:
                # Auto-fallback to demo if user closed SolidWorks mid-session
                self.mode = "demo"
        return self.demo_ws.get_snapshot()


_STATE = AppState(force_demo=False)


class RockbellHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send_bytes(self, data: bytes, content_type: str, code: int = 200, extra_headers: Dict[str, str] = None):
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
        except (OSError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def send_json(self, obj: Any, code: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(body, "application/json; charset=utf-8", code=code)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            html_fp = STATIC_DIR / "index.html"
            self._send_bytes(html_fp.read_bytes(), "text/html; charset=utf-8")
            return

        if path == "/api/ping":
            self.send_json({"ok": True, "project": "Rockbell", "version": __version__})
            return

        if path == "/api/status":
            inst = detect_installed_versions()
            self.send_json({
                "ok": True,
                "version": __version__,
                "mode": _STATE.mode,
                "preferred_prog_id": _STATE.bridge.preferred_prog_id,
                "installed": inst,
                "materials": COMMON_MATERIALS,
                "processes": PROCESS_CATEGORIES,
            })
            return

        if path == "/api/report":
            try:
                snap = _STATE.get_current_snapshot()
                rep = analyze_snapshot(snap)
                self.send_json({
                    "ok": True,
                    "mode": _STATE.mode,
                    "no_active_doc": bool(snap.get("no_active_doc")),
                    "installed": detect_installed_versions(),
                    "report": rep,
                })
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/coach_init":
            cat_order = []
            for item in SW_FEATURE_CATALOG:
                if item["category"] not in cat_order:
                    cat_order.append(item["category"])
            self.send_json({
                "ok": True,
                "templates": RECIPE_TEMPLATES,
                "incremental_templates": INCREMENTAL_STEP_TEMPLATES,
                "default_recipe": generate_modeling_recipe(RECIPE_TEMPLATES[0]["prompt"]),
                "feature_categories": ["全部"] + cat_order,
                "features": SW_FEATURE_CATALOG,
                "fasteners": FASTENER_CLEARANCE_TABLE,
                "fit_grades": PRINT_FIT_GRADES,
                "bearings": COMMON_BEARINGS,
            })
            return

        if path == "/api/feature_search":
            q = qs.get("q", [""])[0]
            cat = qs.get("cat", [""])[0]
            self.send_json({"ok": True, "results": search_sw_features(q, cat)})
            return

        if path == "/api/feature_tree":
            try:
                part_id = qs.get("part_id", [""])[0]
                file_path = qs.get("file_path", [""])[0]
                if _STATE.mode == "live":
                    tree = _STATE.bridge.inspect_feature_tree(file_path or part_id)
                else:
                    tree = _STATE.demo_ws.get_feature_tree(part_id or file_path)
                self.send_json({"ok": True, "mode": _STATE.mode, "tree": tree})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/bom.xlsx":
            try:
                snap = _STATE.get_current_snapshot()
                xlsx_bytes = build_bom_workbook_bytes(snap)
                stem = sanitize_filename(os.path.splitext(snap.get("doc_title") or "Model")[0])
                fn_ascii = f"Rockbell_BOM_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
                fn_utf8 = urllib.parse.quote(f"Rockbell_BOM_{stem}.xlsx")
                self._send_bytes(
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    extra_headers={
                        "Content-Disposition": f"attachment; filename=\"{fn_ascii}\"; filename*=UTF-8''{fn_utf8}"
                    },
                )
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/download":
            rel = qs.get("file", [""])[0]
            if not rel or ".." in rel or rel.startswith(("/", "\\")):
                self.send_json({"error": "invalid download path"}, 400)
                return
            target = (EXPORTS_DIR / rel).resolve()
            if not str(target).startswith(str(EXPORTS_DIR.resolve())) or not target.is_file():
                self.send_json({"error": "file not found"}, 404)
                return
            ctype, _ = mimetypes.guess_type(str(target))
            disp_utf8 = urllib.parse.quote(target.name)
            force_dl = qs.get("dl", [""])[0] == "1"
            headers = {}
            if force_dl or not (ctype or "").startswith("image/"):
                headers["Content-Disposition"] = f"attachment; filename=\"rockbell_export{target.suffix}\"; filename*=UTF-8''{disp_utf8}"
            self._send_bytes(target.read_bytes(), ctype or "application/octet-stream", extra_headers=headers)
            return

        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            payload = json.loads(raw_body)
        except Exception:
            self.send_json({"ok": False, "error": "无效的 JSON 请求"}, 400)
            return

        try:
            if path == "/api/set_mode":
                target_mode = payload.get("mode", "demo")
                prog_id = payload.get("prog_id") or _STATE.bridge.preferred_prog_id
                allow_launch = bool(payload.get("allow_launch", False))
                if target_mode == "demo":
                    _STATE.mode = "demo"
                    if payload.get("reset"):
                        _STATE.demo_ws.reset()
                    self.send_json({"ok": True, "mode": "demo", "message": "已切换至内置离线示例模式"})
                    return
                # Switch to live SolidWorks
                _STATE.bridge.preferred_prog_id = prog_id
                if allow_launch:
                    info = _STATE.bridge.launch_or_attach(prog_id)
                    _STATE.mode = "live"
                    self.send_json({"ok": True, "mode": "live", "info": info, "message": f"已连接 {info['version_label']}"})
                else:
                    if not is_sw_process_running():
                        self.send_json({
                            "ok": False,
                            "need_launch": True,
                            "error": "当前未检测到运行中的 SolidWorks。请先打开 SolidWorks，或点击「启动并连接 SolidWorks」。",
                        }, 400)
                        return
                    _STATE.mode = "live"
                    snap = _STATE.bridge.read_active_snapshot()
                    self.send_json({"ok": True, "mode": "live", "message": f"已直连 {snap.get('sw_version_label', 'SolidWorks')}"})
                return

            if path == "/api/create_sample_part":
                sample_dir = str(EXPORTS_DIR / "practice_parts")
                res = _STATE.bridge.create_beginner_practice_part(save_dir=sample_dir)
                _STATE.mode = "live"
                self.send_json({"ok": True, "result": res, "message": f"已在 SolidWorks 中生成练习零件：{res['title']}"})
                return

            if path == "/api/mount_taskpane":
                res = _STATE.bridge.mount_internal_taskpane(str(ROOT_DIR), allow_launch=True)
                _STATE.mode = "live"
                msg = (
                    "Rockbell 右侧任务窗格已在当前 SolidWorks 中处于激活状态！请看 SW 界面最右侧边栏底部的橙色图标。"
                    if res.get("already_loaded")
                    else "✅ 已将 Rockbell 内嵌挂载进 SolidWorks 右侧任务窗格！请点击 SW 窗口最右侧边栏底部的橙色图标展开。"
                )
                self.send_json({"ok": True, "mode": "live", "result": res, "message": msg})
                return

            if path == "/api/recipe":
                desc = payload.get("description", "")
                if payload.get("incremental"):
                    self.send_json({"ok": True, "recipe": parse_incremental_step(desc)})
                else:
                    self.send_json({"ok": True, "recipe": generate_modeling_recipe(desc)})
                return

            if path == "/api/append_feature":
                desc = (payload.get("description") or "").strip()
                allow_defaults = bool(payload.get("allow_defaults", False))
                explicit_ops = payload.get("op_cfgs") or ([payload["op_cfg"]] if payload.get("op_cfg") else None)
                parsed = parse_incremental_step(desc) if (desc or not explicit_ops) else {"is_incremental": True, "steps": [], "order_tips": [], "diagnosis": {"ok": True, "status": "ok"}}
                diag = parsed.get("diagnosis") or {}

                if explicit_ops is None and not allow_defaults and not diag.get("ok", True):
                    err_msg = diag.get("error_title") or "描述信息还不够完整"
                    if diag.get("error_detail"):
                        err_msg = f"{err_msg} —— {diag['error_detail']}"
                    self.send_json({
                        "ok": False,
                        "code": diag.get("status", "incomplete"),
                        "error": err_msg,
                        "diagnosis": diag,
                        "recipe": parsed,
                    }, 400)
                    return

                op_cfgs = explicit_ops or parsed.get("op_cfgs") or ([parsed["op_cfg"]] if parsed.get("op_cfg") else [])
                if not op_cfgs:
                    self.send_json({
                        "ok": False,
                        "code": "unrecognized",
                        "error": (diag.get("error_title") or "未能从该句提取出明确的几何特征与毫米尺寸，请按提示补充"),
                        "diagnosis": diag,
                        "recipe": parsed,
                    }, 400)
                    return

                target = payload.get("target") or ("live" if _STATE.mode == "live" else "demo")
                added_names = []
                res = {"doc_title": "", "feature_name": "", "total_features": 0}
                try:
                    if target == "live":
                        for one_op in op_cfgs:
                            res = _STATE.bridge.append_feature_to_active_part(one_op)
                            added_names.append(res["feature_name"])
                        _STATE.mode = "live"
                        msg = f"已在「{res['doc_title']}」上完成第 {res['total_features']} 步叠加：{'、'.join(added_names)}！"
                    else:
                        for one_op in op_cfgs:
                            res = _STATE.demo_ws.append_demo_feature(one_op)
                            added_names.append(res["feature_name"])
                        msg = f"已在离线零件「{res['doc_title']}」上叠加：{'、'.join(added_names)}！"
                except SWBridgeError as sw_err:
                    err_txt = str(sw_err)
                    is_no_doc = "没有打开任何零件" in err_txt
                    geo_diag = {
                        "ok": False,
                        "status": "no_active_part" if is_no_doc else "geometry_conflict",
                        "stage": "incremental",
                        "redirect_stage": "base" if is_no_doc else "",
                        "recognized_summary": diag.get("recognized_summary") or "叠加三维特征",
                        "error_title": "当前还没有打开零件（请先完成第 1 步新建基体）" if is_no_doc else "尺寸与当前零件冲突，SolidWorks 无法生成该特征",
                        "error_detail": err_txt,
                        "how_to_fix": "请先在【第 1 步】新建一个主基体零件，再来【下一步】继续画。" if is_no_doc else "请对照上方当前零件的实际毫米尺寸，把过大/越界的数字改小后再点执行。",
                        "missing_fields": [],
                        "quick_examples": [],
                    }
                    self.send_json({
                        "ok": False,
                        "code": geo_diag["status"],
                        "error": err_txt,
                        "diagnosis": geo_diag,
                        "recipe": parsed,
                    }, 400)
                    return

                self.send_json({"ok": True, "mode": _STATE.mode, "recipe": parsed, "result": res, "added_features": added_names, "message": msg})
                return

            if path == "/api/undo_last_feature":
                target = payload.get("target") or ("live" if _STATE.mode == "live" else "demo")
                if target == "live":
                    res = _STATE.bridge.undo_last_feature_on_active_part()
                    msg = f"已从「{res['doc_title']}」撤销上一步特征：{res['deleted_feature']}（剩余 {res['remaining_features']} 步）"
                else:
                    res = _STATE.demo_ws.undo_last_demo_feature()
                    msg = f"已撤销示例特征：{res['deleted_feature']}"
                self.send_json({"ok": True, "result": res, "message": msg})
                return

            if path == "/api/close_docs":
                if _STATE.mode == "live" and is_sw_process_running():
                    res = _STATE.bridge.close_documents_low_mem(
                        close_all=bool(payload.get("close_all", True)),
                        title=str(payload.get("title") or ""),
                    )
                    self.send_json({"ok": True, "result": res})
                else:
                    self.send_json({"ok": True, "result": {"before_count": 0, "after_count": 0}})
                return

            if path == "/api/build_recipe_part":
                desc = (payload.get("description") or "").strip()
                allow_defaults = bool(payload.get("allow_defaults", False))
                rec_parsed = None
                if desc:
                    rec_parsed = generate_modeling_recipe(desc)
                    diag = rec_parsed.get("diagnosis") or {}
                    if not allow_defaults and not diag.get("ok", True):
                        err_msg = diag.get("error_title") or "第 1 步描述还缺少关键尺寸"
                        if diag.get("error_detail"):
                            err_msg = f"{err_msg} —— {diag['error_detail']}"
                        self.send_json({
                            "ok": False,
                            "code": diag.get("status", "incomplete"),
                            "error": err_msg,
                            "diagnosis": diag,
                            "recipe": rec_parsed,
                        }, 400)
                        return

                builder_cfg = payload.get("builder") or (rec_parsed.get("live_builder") if rec_parsed else None) or {}
                if not builder_cfg:
                    self.send_json({"ok": False, "error": "当前造型暂不支持自动参数化生成，请按步骤卡片在 SolidWorks 中手动绘制"}, 400)
                    return
                target = payload.get("target") or ("live" if _STATE.mode == "live" else "demo")
                try:
                    if target == "live":
                        recipe_dir = None if payload.get("skip_save") else str(EXPORTS_DIR / "recipe_parts")
                        res = _STATE.bridge.build_parametric_recipe_part(builder_cfg, save_dir=recipe_dir)
                        _STATE.mode = "live"
                        self.send_json({
                            "ok": True,
                            "mode": "live",
                            "recipe": rec_parsed,
                            "result": res,
                            "message": f"已在 SolidWorks 中新建并完成第 1 步基体：{res['title']}（现在可在下方【下一步】继续叠加特征！）",
                        })
                    else:
                        res = _STATE.demo_ws.add_generated_recipe_part(builder_cfg)
                        self.send_json({
                            "ok": True,
                            "mode": _STATE.mode,
                            "recipe": rec_parsed,
                            "result": res,
                            "message": f"已在离线工作区新建零件：{res['title']}（现在可在下方【下一步】继续叠加特征！）",
                        })
                except SWBridgeError as sw_err:
                    err_txt = str(sw_err)
                    geo_diag = {
                        "ok": False,
                        "status": "geometry_conflict",
                        "stage": "base",
                        "redirect_stage": "",
                        "recognized_summary": "新建零件主基体",
                        "error_title": "尺寸冲突导致 SolidWorks 建模未成功",
                        "error_detail": err_txt,
                        "how_to_fix": "请检查各部分尺寸是否相互冲突（如内孔大于外径、圆角大于板厚），修改后再点新建。",
                        "missing_fields": [],
                        "quick_examples": [],
                    }
                    self.send_json({
                        "ok": False,
                        "code": "geometry_conflict",
                        "error": err_txt,
                        "diagnosis": geo_diag,
                    }, 400)
                return

            if path == "/api/feature_tree_apply":
                part_id = payload.get("part_id", "")
                file_path = payload.get("file_path", "")
                renames = payload.get("renames") or {}
                delete_sketches = payload.get("delete_sketches") or []
                if _STATE.mode == "live":
                    res = _STATE.bridge.apply_feature_tree_changes(file_path or part_id, renames, delete_sketches)
                    msg = f"已写回 SolidWorks 特征树：规范重命名 {res['renamed_count']} 项，清理闲置废草图 {res['deleted_count']} 项！"
                else:
                    res = _STATE.demo_ws.apply_feature_tree_changes(part_id or file_path, renames, delete_sketches)
                    msg = f"已在示例零件完成特征树大扫除：规范重命名 {res['renamed_count']} 项，清理闲置废草图 {res['deleted_count']} 项！"
                self.send_json({"ok": True, "message": msg, **res})
                return

            if path == "/api/export_spec_poster":
                snap = _STATE.get_current_snapshot()
                rep = analyze_snapshot(snap)
                comps = rep.get("components") or []
                if not comps:
                    self.send_json({"ok": False, "error": "当前工作区没有可生成规格海报的零件"}, 400)
                    return
                part_id = payload.get("part_id", "")
                file_path = payload.get("file_path", "")
                comp = next(
                    (c for c in comps if part_id and part_id in (c["id"], c["file_path"], c["file_name"])),
                    None,
                )
                if comp is None and file_path:
                    comp = next((c for c in comps if c["file_path"] == file_path or c["file_name"] == file_path), None)
                if comp is None:
                    comp = comps[0]

                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                view_pngs = None
                if _STATE.mode == "live" and not comp.get("suppressed"):
                    v_dir = EXPORTS_DIR / f"poster_views_{ts}"
                    v_dir.mkdir(parents=True, exist_ok=True)
                    view_pngs = _STATE.bridge.export_clean_four_views(str(v_dir), target_path=comp.get("file_path") or file_path)

                posters_dir = EXPORTS_DIR / "posters"
                posters_dir.mkdir(parents=True, exist_ok=True)
                stem = sanitize_filename(os.path.splitext(comp["file_name"])[0])
                poster_fn = f"Rockbell_工程规格海报_{stem}_{ts}.png"
                out_png = str(posters_dir / poster_fn)
                render_tech_spec_poster(
                    comp=comp,
                    doc_title=rep.get("doc_title") or "SolidWorks Model",
                    score=int(rep.get("score", 90)),
                    out_png_path=out_png,
                    view_png_paths=view_pngs,
                )
                if view_pngs:
                    import shutil
                    shutil.rmtree(EXPORTS_DIR / f"poster_views_{ts}", ignore_errors=True)
                rel_q = urllib.parse.quote(f"posters/{poster_fn}")
                self.send_json({
                    "ok": True,
                    "file_name": poster_fn,
                    "part_name": comp["file_name"],
                    "is_live_render": bool(view_pngs),
                    "preview_url": f"/api/download?file={rel_q}",
                    "download_url": f"/api/download?file={rel_q}&dl=1",
                    "message": (
                        f"已基于 SolidWorks 实时四视图合成 1920×1200 高清规格海报：{poster_fn}"
                        if view_pngs
                        else f"已生成 1920×1200 工程蓝图规格海报：{poster_fn}（连接 SolidWorks 后将自动嵌入真实渲染四视图）"
                    ),
                })
                return

            if path == "/api/locate":
                fp = payload.get("file_path", "")
                feat = payload.get("feature_name", "")
                if _STATE.mode == "live":
                    msg = _STATE.bridge.locate_and_highlight(fp, feat)
                else:
                    msg = f"【示例模式模拟定位】连接真实 SolidWorks 后，将自动激活「{os.path.basename(fp)}」" + (f" 并选中特征树中的「{feat}」！" if feat else "！")
                self.send_json({"ok": True, "message": msg})
                return

            if path == "/api/assign_material":
                part_id = payload.get("part_id", "")
                file_path = payload.get("file_path", "")
                mat_id = payload.get("material_id", "")
                preset = next((m for m in COMMON_MATERIALS if m["id"] == mat_id), None)
                if not preset:
                    self.send_json({"ok": False, "error": f"未知的材料预设: {mat_id}"}, 400)
                    return
                if _STATE.mode == "live":
                    msg = _STATE.bridge.assign_material(file_path, preset)
                else:
                    _STATE.demo_ws.assign_material(part_id or file_path, preset)
                    msg = f"已为示例零件赋予材料「{preset['custom_display']}」（密度 {preset['density_g_cm3']} g/cm³），重量已重算！"
                self.send_json({"ok": True, "message": msg})
                return

            if path == "/api/fix_mmgs":
                part_id = payload.get("part_id", "")
                file_path = payload.get("file_path", "")
                if _STATE.mode == "live":
                    msg = _STATE.bridge.fix_unit_to_mmgs(file_path)
                else:
                    _STATE.demo_ws.fix_unit_to_mmgs(part_id or file_path)
                    msg = "已将示例零件单位制从 IPS（英寸）修复为标准 MMGS（毫米·克·秒）！"
                self.send_json({"ok": True, "message": msg})
                return

            if path == "/api/excel_diff":
                b64 = payload.get("data_b64", "")
                if not b64:
                    self.send_json({"ok": False, "error": "未收到 Excel 文件内容"}, 400)
                    return
                xlsx_bytes = base64.b64decode(b64)
                snap = _STATE.get_current_snapshot()
                diff_res = parse_and_diff_bom_xlsx(snap, xlsx_bytes)
                self.send_json({"ok": True, **diff_res})
                return

            if path == "/api/apply_properties":
                updates = payload.get("updates_by_path") or {}
                if not isinstance(updates, dict) or not updates:
                    self.send_json({"ok": False, "error": "没有待写入的属性变更"}, 400)
                    return
                if _STATE.mode == "live":
                    cnt = _STATE.bridge.write_properties_batch(updates)
                    msg = f"已成功向 SolidWorks 模型写入 {cnt} 项自定义属性并自动保存！"
                else:
                    cnt = _STATE.demo_ws.update_properties(updates)
                    msg = f"已在示例工作区批量更新 {cnt} 项自定义属性！"
                self.send_json({"ok": True, "updated_fields": cnt, "message": msg})
                return

            if path == "/api/preview_export":
                snap = _STATE.get_current_snapshot()
                plan = preview_export_plan(
                    snap,
                    template=payload.get("template", "{PartNo}_{Name}_{Material}_x{Qty}"),
                    formats=payload.get("formats", ["step", "stl", "pdf"]),
                    group_by_process=bool(payload.get("group_by_process", True)),
                    skip_standard_parts=bool(payload.get("skip_standard_parts", True)),
                )
                self.send_json({"ok": True, "plan": plan})
                return

            if path == "/api/export_release_zip":
                snap = _STATE.get_current_snapshot()
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                stem = sanitize_filename(os.path.splitext(snap.get("doc_title") or "Release")[0])
                zip_name = f"Rockbell_发厂加工包_{stem}_{ts}.zip"
                out_zip = str(EXPORTS_DIR / zip_name)
                res = build_release_zip(
                    snap,
                    out_zip_path=out_zip,
                    is_live=(_STATE.mode == "live"),
                    bridge=_STATE.bridge if _STATE.mode == "live" else None,
                    template=payload.get("template", "{PartNo}_{Name}_{Material}_x{Qty}"),
                    formats=payload.get("formats", ["step", "stl", "pdf"]),
                    group_by_process=bool(payload.get("group_by_process", True)),
                    skip_standard_parts=bool(payload.get("skip_standard_parts", True)),
                )
                self.send_json({
                    "ok": True,
                    **res,
                    "download_url": "/api/download?file=" + urllib.parse.quote(zip_name),
                })
                return

            if path == "/api/export_homework_zip":
                snap = _STATE.get_current_snapshot()
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                stem = sanitize_filename(os.path.splitext(snap.get("doc_title") or "Homework")[0])
                zip_name = f"Rockbell_交作业与低版本急救包_{stem}_{ts}.zip"
                out_zip = str(EXPORTS_DIR / zip_name)
                res = build_beginner_homework_zip(
                    snap,
                    out_zip_path=out_zip,
                    include_low_version_rescue=bool(payload.get("include_low_version_rescue", True)),
                    include_four_views=bool(payload.get("include_four_views", True)),
                    is_live=(_STATE.mode == "live"),
                    bridge=_STATE.bridge if _STATE.mode == "live" else None,
                )
                self.send_json({
                    "ok": True,
                    **res,
                    "download_url": "/api/download?file=" + urllib.parse.quote(zip_name),
                })
                return

            if path == "/api/export_four_views":
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                sub_name = f"views_{ts}"
                out_dir = EXPORTS_DIR / sub_name
                out_dir.mkdir(parents=True, exist_ok=True)
                if _STATE.mode == "live":
                    pngs = _STATE.bridge.export_clean_four_views(str(out_dir), target_path=payload.get("file_path", ""))
                    zip_name = f"Rockbell_实验报告四视图_{ts}.zip"
                    zip_fp = EXPORTS_DIR / zip_name
                    with zipfile.ZipFile(zip_fp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                        for p in pngs:
                            zf.write(p, arcname=os.path.basename(p))
                    urls = [
                        {
                            "name": os.path.basename(p),
                            "url": "/api/download?file=" + urllib.parse.quote(f"{sub_name}/{os.path.basename(p)}"),
                        }
                        for p in pngs
                    ]
                    self.send_json({
                        "ok": True,
                        "count": len(pngs),
                        "images": urls,
                        "download_url": "/api/download?file=" + urllib.parse.quote(zip_name),
                        "message": f"已导出 {len(pngs)} 张高清实验报告视图（已自动隐藏基准面/原点杂线）",
                    })
                else:
                    self.send_json({
                        "ok": False,
                        "error": "当前为离线示例模式；连接本机 SolidWorks 后即可对真实 3D 模型一键渲染导出四张高清 PNG 视图！",
                    }, 400)
                return

            self.send_json({"ok": False, "error": f"未知接口: {path}"}, 404)
        except Exception as e:
            self.send_json({"ok": False, "error": str(e)}, 500)


def run_server(host: str = "127.0.0.1", port: int = 8788, force_demo: bool = False):
    global _STATE
    _STATE = AppState(force_demo=force_demo)
    server = ThreadingHTTPServer((host, port), RockbellHandler)
    print(f"[Rockbell v{__version__}] Server listening at http://{host}:{port}/ (initial mode: {_STATE.mode})", flush=True)
    server.serve_forever()
