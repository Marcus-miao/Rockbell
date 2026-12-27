"""Rockbell Local HTTP API Server (pure Python stdlib `http.server` with per-module lazy loading)."""

import base64
import datetime
import json
import mimetypes
import os
import re
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

from . import __version__
from .auditor import analyze_snapshot
from .constants import COMMON_MATERIALS, PROCESS_CATEGORIES
from .mock_data import DemoWorkspace
from .module_registry import ModuleConfigStore, get_disabled_error_payload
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


def _safe_stem(raw: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (raw or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip(" ._")
    return cleaned or "Model"


class AppState:
    def __init__(self, force_demo: bool = False, config_path: Optional[Path] = None):
        self.demo_ws = DemoWorkspace()
        self.bridge = SolidWorksBridge("SldWorks.Application")
        self.mode = "demo" if force_demo else ("live" if is_sw_process_running() else "demo")
        self.mod_store = ModuleConfigStore(config_path or (ROOT_DIR / "user_modules.json"))
        self._snapshots = None
        self._batch_mgr = None
        self.last_clash_names: list = []
        self.last_interferences: list = []
        self.last_3d_html: str = ""
        self.last_3d_title: str = ""

    @property
    def snapshots(self):
        if self._snapshots is None:
            from .guard_and_batch import SnapshotManager
            self._snapshots = SnapshotManager(EXPORTS_DIR / "snapshots", max_keep_per_model=15)
        return self._snapshots

    @property
    def batch_mgr(self):
        if self._batch_mgr is None:
            from .guard_and_batch import BatchConversionManager
            self._batch_mgr = BatchConversionManager(EXPORTS_DIR)
        return self._batch_mgr

    def sync_modules_from_disk(self) -> None:
        prev = list(self.mod_store.enabled_modules)
        prev_cfg = self.mod_store.configured
        if self.mod_store.config_path.is_file() or prev_cfg:
            self.mod_store.reload()
        if self.mod_store.enabled_modules != prev:
            self.on_modules_updated()

    def on_modules_updated(self) -> None:
        if not self.mod_store.is_enabled("guard"):
            if self._snapshots is not None:
                try:
                    self._snapshots.configure_auto_guard(False, 5, self.auto_snapshot_tick)
                except Exception:
                    pass
                self._snapshots = None
            if self._batch_mgr is not None:
                try:
                    self._batch_mgr.request_stop()
                except Exception:
                    pass
                self._batch_mgr = None

    def auto_snapshot_tick(self):
        if not self.mod_store.is_enabled("guard"):
            return
        if self.mode == "live" and is_sw_process_running():
            self.snapshots.create_snapshot(
                is_live=True,
                bridge=self.bridge,
                demo_ws=self.demo_ws,
                note="定时自动防崩快照",
                dedup_if_unchanged=True,
            )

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

    def _require_module(self, module_id: str) -> bool:
        if _STATE.mod_store.is_enabled(module_id):
            return True
        self.send_json(get_disabled_error_payload(module_id), 403)
        return False

    def _require_any_module(self, *module_ids: str) -> bool:
        if _STATE.mod_store.is_any_enabled(*module_ids):
            return True
        primary = module_ids[0] if module_ids else "unknown"
        self.send_json(get_disabled_error_payload(primary), 403)
        return False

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

        if path == "/api/modules":
            _STATE.sync_modules_from_disk()
            self.send_json(_STATE.mod_store.get_payload())
            return

        if path == "/api/status":
            _STATE.sync_modules_from_disk()
            inst = detect_installed_versions()
            self.send_json({
                "ok": True,
                "version": __version__,
                "mode": _STATE.mode,
                "preferred_prog_id": _STATE.bridge.preferred_prog_id,
                "installed": inst,
                "materials": COMMON_MATERIALS,
                "processes": PROCESS_CATEGORIES,
                "modules": _STATE.mod_store.get_payload(),
            })
            return

        if path == "/api/report":
            try:
                snap = _STATE.get_current_snapshot()
                rep = analyze_snapshot(snap)
                ram_payload = None
                if _STATE.mod_store.is_enabled("guard"):
                    from .guard_and_batch import read_system_and_sw_memory
                    ram_payload = read_system_and_sw_memory()
                self.send_json({
                    "ok": True,
                    "mode": _STATE.mode,
                    "no_active_doc": bool(snap.get("no_active_doc")),
                    "installed": detect_installed_versions(),
                    "ram": ram_payload,
                    "modules": _STATE.mod_store.get_payload(),
                    "report": rep,
                })
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/ram_status":
            if not self._require_module("guard"):
                return
            from .guard_and_batch import read_system_and_sw_memory
            self.send_json({
                "ok": True,
                "mode": _STATE.mode,
                "ram": read_system_and_sw_memory(),
                "auto_snapshot_enabled": _STATE.snapshots.auto_enabled,
                "auto_snapshot_interval_min": _STATE.snapshots.interval_min,
            })
            return

        if path == "/api/assembly_doctor":
            if not self._require_module("asmdoctor"):
                return
            try:
                from .assembly_doctor import format_assembly_health_report
                ignore_fast = qs.get("ignore_fasteners", ["0"])[0] == "1"
                snap = _STATE.get_current_snapshot()
                if _STATE.mode == "live":
                    raw_asm = _STATE.bridge.scan_assembly_health(ignore_fasteners=ignore_fast)
                else:
                    raw_asm = copy_asm = dict(_STATE.demo_ws.asm_doctor_state)
                    if ignore_fast:
                        copy_asm["interferences"] = [
                            c for c in (copy_asm.get("interferences") or [])
                            if "轴承" not in (c.get("comp_a", "") + c.get("comp_b", "")) and "std" not in (c.get("comp_a", "") + c.get("comp_b", "")).lower()
                        ]
                formatted = format_assembly_health_report(raw_asm, snap)
                clash_names = []
                for c in formatted.get("interferences") or []:
                    for k in ("comp_a", "comp_b", "part_id_a", "part_id_b", "file_a", "file_b"):
                        if c.get(k):
                            clash_names.append(c[k])
                _STATE.last_clash_names = clash_names
                _STATE.last_interferences = formatted.get("interferences") or []
                self.send_json({"ok": True, "mode": _STATE.mode, "doctor": formatted})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/snapshots":
            if not self._require_module("guard"):
                return
            self.send_json({"ok": True, **_STATE.snapshots.list_snapshots()})
            return

        if path == "/api/batch_status":
            if not self._require_module("guard"):
                return
            from .guard_and_batch import read_system_and_sw_memory
            self.send_json({"ok": True, "job": _STATE.batch_mgr.get_status(), "ram": read_system_and_sw_memory()})
            return

        if path == "/api/coach_init":
            if not self._require_any_module("recipe", "finder"):
                return
            from .beginner_coach import (
                COMMON_BEARINGS,
                FASTENER_CLEARANCE_TABLE,
                INCREMENTAL_STEP_TEMPLATES,
                PRINT_FIT_GRADES,
                RECIPE_TEMPLATES,
                SW_FEATURE_CATALOG,
                generate_modeling_recipe,
            )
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
            if not self._require_module("finder"):
                return
            from .beginner_coach import search_sw_features
            q = qs.get("q", [""])[0]
            cat = qs.get("cat", [""])[0]
            self.send_json({"ok": True, "results": search_sw_features(q, cat)})
            return

        if path == "/api/feature_tree":
            if not self._require_any_module("tree", "recipe"):
                return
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
            if not self._require_module("bom"):
                return
            try:
                from .excel_sync import build_bom_workbook_bytes
                snap = _STATE.get_current_snapshot()
                xlsx_bytes = build_bom_workbook_bytes(snap)
                stem = _safe_stem(os.path.splitext(snap.get("doc_title") or "Model")[0])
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
            if target.suffix.lower() in (".html", ".htm"):
                ctype = "text/html; charset=utf-8"
            disp_utf8 = urllib.parse.quote(target.name)
            force_dl = qs.get("dl", [""])[0] == "1"
            headers = {}
            is_inline_media = (ctype or "").startswith("image/") or target.suffix.lower() in (".html", ".htm")
            if force_dl or not is_inline_media:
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
            if path == "/api/modules":
                persist = bool(payload.get("persist", True))
                preset_id = str(payload.get("preset") or "").strip()
                if preset_id:
                    res = _STATE.mod_store.apply_preset(preset_id, persist=persist)
                else:
                    raw_mods = payload.get("modules")
                    if not isinstance(raw_mods, list):
                        self.send_json({"ok": False, "error": "请传入 modules 列表或 preset 套餐名"}, 400)
                        return
                    res = _STATE.mod_store.save_selection(raw_mods, persist=persist)
                _STATE.on_modules_updated()
                self.send_json({
                    **res,
                    "message": f"✅ 已应用模块配置：{res['active_preset_label']}（共装载 {res['enabled_count']}/{res['total_count']} 项，未选功能已卸除内存占用）",
                })
                return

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
                if not self._require_module("recipe"):
                    return
                from .beginner_coach import generate_modeling_recipe, parse_incremental_step
                desc = payload.get("description", "")
                if payload.get("incremental"):
                    self.send_json({"ok": True, "recipe": parse_incremental_step(desc)})
                else:
                    self.send_json({"ok": True, "recipe": generate_modeling_recipe(desc)})
                return

            if path == "/api/append_feature":
                if not self._require_module("recipe"):
                    return
                from .beginner_coach import parse_incremental_step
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
                    is_no_doc = ("没有打开任何零件" in err_txt) or ("还没有任何三维实体" in err_txt)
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
                if not self._require_module("recipe"):
                    return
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
                if not self._require_module("recipe"):
                    return
                from .beginner_coach import generate_modeling_recipe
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
                if not self._require_module("tree"):
                    return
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
                if not self._require_module("poster"):
                    return
                from .poster import render_tech_spec_poster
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
                stem = _safe_stem(os.path.splitext(comp["file_name"])[0])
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
                if not self._require_any_module("poster", "audit"):
                    return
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
                if not self._require_module("audit"):
                    return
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
                if not self._require_module("bom"):
                    return
                from .excel_sync import parse_and_diff_bom_xlsx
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
                if not self._require_module("bom"):
                    return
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
                if not self._require_module("export"):
                    return
                from .exporter import preview_export_plan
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
                if not self._require_module("export"):
                    return
                from .exporter import build_release_zip, sanitize_filename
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
                if not self._require_module("audit"):
                    return
                from .exporter import build_beginner_homework_zip, sanitize_filename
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
                if not self._require_module("poster"):
                    return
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

            if path == "/api/export_3d_viewer":
                if not self._require_module("viewer3d"):
                    return
                from .mesh_dfm import build_demo_scene_components
                from .viewer3d import build_interactive_3d_html
                highlight_clashes = bool(payload.get("highlight_clashes", True))
                clash_list = _STATE.last_clash_names if highlight_clashes else []
                interferences = _STATE.last_interferences if highlight_clashes else []
                raw_motion_studies = None
                base_xforms_by_inst = None
                has_native_explode = False
                if _STATE.mode == "live":
                    scene_res = _STATE.bridge.export_scene_meshes_for_viewer(
                        target_path=str(payload.get("file_path") or ""),
                        clash_names=clash_list,
                    )
                    doc_title = scene_res["doc_title"]
                    ver_lbl = scene_res["sw_version_label"]
                    scene_items = scene_res["scene_items"]
                    raw_motion_studies = scene_res.get("raw_motion_studies")
                    base_xforms_by_inst = scene_res.get("base_xforms_by_inst")
                    has_native_explode = bool(scene_res.get("has_native_explode", False))
                else:
                    snap = _STATE.demo_ws.get_snapshot()
                    doc_title = snap.get("doc_title") or "RC-2026_四轮巡检小车总装.SLDASM"
                    ver_lbl = snap.get("sw_version_label") or "Demo 离线仿真模式"
                    if highlight_clashes and not clash_list:
                        clash_list = ["part_01", "part_05"]
                        interferences = _STATE.demo_ws.asm_doctor_state.get("interferences") or []
                    scene_items = build_demo_scene_components(snap, clash_part_ids=clash_list)

                if payload.get("custom_title"):
                    doc_title = str(payload["custom_title"])

                built = build_interactive_3d_html(
                    doc_title=doc_title,
                    sw_version_label=ver_lbl,
                    scene_items=scene_items,
                    interferences=interferences,
                    raw_motion_studies=raw_motion_studies,
                    base_xforms_by_inst=base_xforms_by_inst,
                    has_native_explode=has_native_explode,
                )
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                stem = _safe_stem(os.path.splitext(doc_title)[0])
                out_sub = EXPORTS_DIR / "showroom3d"
                out_sub.mkdir(parents=True, exist_ok=True)
                fn_html = f"Rockbell_3D离线交互展厅_{stem}_{ts}.html"
                out_fp = out_sub / fn_html
                html_bytes = built["html"].encode("utf-8")
                out_fp.write_bytes(html_bytes)
                _STATE.last_3d_html = built["html"]
                _STATE.last_3d_title = doc_title
                rel_q = urllib.parse.quote(f"showroom3d/{fn_html}")
                self.send_json({
                    "ok": True,
                    "mode": _STATE.mode,
                    "file_name": fn_html,
                    "size_kb": round(len(html_bytes) / 1024.0, 1),
                    "summary": built["summary"],
                    "preview_url": f"/api/download?file={rel_q}",
                    "download_url": f"/api/download?file={rel_q}&dl=1",
                    "message": f"已生成零外链单文件 3D 交互展厅：{fn_html}（{round(len(html_bytes)/1024.0, 1)} KB · 断网双击即开）",
                })
                return

            if path == "/api/share_3d_mobile":
                if not self._require_module("viewer3d"):
                    return
                from .cloud_share import publish_mobile_3d_share
                from .mesh_dfm import build_demo_scene_components
                from .viewer3d import build_interactive_3d_html

                reuse = bool(payload.get("reuse_last", True))
                if reuse and _STATE.last_3d_html:
                    v_html = _STATE.last_3d_html
                    doc_title = _STATE.last_3d_title or "Rockbell 3D 模型"
                else:
                    if _STATE.mode == "live":
                        scene_res = _STATE.bridge.export_scene_meshes_for_viewer(
                            target_path=str(payload.get("file_path") or ""),
                            clash_names=_STATE.last_clash_names,
                        )
                        doc_title = scene_res["doc_title"]
                        built = build_interactive_3d_html(
                            doc_title=doc_title,
                            sw_version_label=scene_res["sw_version_label"],
                            scene_items=scene_res["scene_items"],
                            interferences=_STATE.last_interferences,
                            raw_motion_studies=scene_res.get("raw_motion_studies"),
                            base_xforms_by_inst=scene_res.get("base_xforms_by_inst"),
                            has_native_explode=bool(scene_res.get("has_native_explode", False)),
                        )
                    else:
                        snap = _STATE.demo_ws.get_snapshot()
                        doc_title = snap.get("doc_title") or "RC-2026_四轮巡检小车总装.SLDASM"
                        built = build_interactive_3d_html(
                            doc_title=doc_title,
                            sw_version_label=snap.get("sw_version_label") or "Demo 离线仿真模式",
                            scene_items=build_demo_scene_components(snap, clash_part_ids=["part_01", "part_05"]),
                            interferences=_STATE.demo_ws.asm_doctor_state.get("interferences") or [],
                        )
                    v_html = built["html"]
                    _STATE.last_3d_html = v_html
                    _STATE.last_3d_title = doc_title

                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                stem = _safe_stem(os.path.splitext(doc_title)[0])
                out_sub = EXPORTS_DIR / "showroom3d"
                out_sub.mkdir(parents=True, exist_ok=True)
                poster_fn = f"Rockbell_手机免VPN扫码卡_{stem}_{ts}.png"
                poster_fp = out_sub / poster_fn

                prefer_git = bool(payload.get("prefer_permanent_git", True))
                res_sh = publish_mobile_3d_share(
                    viewer_html=v_html,
                    doc_title=doc_title,
                    repo_dir=str(ROOT_DIR),
                    prefer_permanent_git=prefer_git,
                    out_poster_path=str(poster_fp),
                )
                rel_p = urllib.parse.quote(f"showroom3d/{poster_fn}")
                self.send_json({
                    **res_sh,
                    "doc_title": doc_title,
                    "poster_file": poster_fn,
                    "poster_url": f"/api/download?file={rel_p}",
                    "poster_download_url": f"/api/download?file={rel_p}&dl=1",
                    "message": f"✅ 已生成手机微信/QQ免VPN直开 3D 交互链接与扫码海报（压缩后仅 {res_sh['compressed_kb']} KB · {res_sh['expiry_label']}）！",
                })
                return

            if path == "/api/export_auto_flat_stl":
                if not self._require_module("viewer3d"):
                    return
                from .mesh_dfm import (
                    build_demo_scene_components,
                    orient_mesh_flat_on_z0,
                    write_binary_stl_bytes,
                )
                ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                out_sub = EXPORTS_DIR / "auto_flat_stl"
                out_sub.mkdir(parents=True, exist_ok=True)
                if _STATE.mode == "live":
                    snap = _STATE.get_current_snapshot()
                    stem = _safe_stem(os.path.splitext(snap.get("doc_title") or "Part")[0])
                    fn_stl = f"Rockbell_自动摆平贴底_{stem}_{ts}.stl"
                    out_fp = out_sub / fn_stl
                    info = _STATE.bridge.export_auto_flat_stl_from_active(
                        str(out_fp),
                        target_path=str(payload.get("file_path") or ""),
                    )
                else:
                    snap = _STATE.demo_ws.get_snapshot()
                    demo_items = build_demo_scene_components(snap)
                    target_item = next((x for x in demo_items if x["part_id"] == "part_03"), demo_items[0])
                    stem = _safe_stem(os.path.splitext(target_item["name"])[0])
                    fn_stl = f"Rockbell_自动摆平贴底_{stem}_{ts}.stl"
                    out_fp = out_sub / fn_stl
                    otris, oinfo = orient_mesh_flat_on_z0(target_item["tris"])
                    raw_b = write_binary_stl_bytes(otris)
                    out_fp.write_bytes(raw_b)
                    info = {
                        "doc_title": target_item["name"],
                        "tri_count": len(otris),
                        "size_kb": round(len(raw_b) / 1024.0, 1),
                        **oinfo,
                    }
                rel_q = urllib.parse.quote(f"auto_flat_stl/{fn_stl}")
                self.send_json({
                    "ok": True,
                    "file_name": fn_stl,
                    "download_url": f"/api/download?file={rel_q}&dl=1",
                    "info": info,
                    "message": (
                        f"已寻找最大平稳贴合底面并自动摆平至 Z=0 导出：{fn_stl} "
                        f"（>45° 悬空率：{info['before_overhang_pct']}% → {info['after_overhang_pct']}%）"
                    ),
                })
                return

            if path == "/api/toggle_mate":
                if not self._require_module("asmdoctor"):
                    return
                mate_nm = str(payload.get("mate_name") or "").strip()
                suppress = bool(payload.get("suppress", True))
                if not mate_nm:
                    self.send_json({"ok": False, "error": "缺少配合名称"}, 400)
                    return
                if _STATE.mode == "live":
                    res = _STATE.bridge.toggle_mate_suppression(mate_nm, suppress)
                else:
                    res = _STATE.demo_ws.toggle_demo_mate_suppression(mate_nm, suppress)
                act_cn = "已临时压缩" if suppress else "已解压恢复"
                msg = f"{act_cn}配合「{mate_nm}」（整机报错配合数：{res['before_errors']} → {res['after_errors']}）"
                self.send_json({"ok": True, "result": res, "message": msg})
                return

            if path == "/api/highlight_clash":
                if not self._require_module("asmdoctor"):
                    return
                ca = str(payload.get("comp_a") or "")
                cb = str(payload.get("comp_b") or "")
                if _STATE.mode == "live":
                    msg = _STATE.bridge.highlight_clash_pair(ca, cb)
                else:
                    msg = f"【示例模式】连接 SolidWorks 后将自动同时高亮并缩放至碰撞零件：{ca} ⇄ {cb}"
                self.send_json({"ok": True, "message": msg})
                return

            if path == "/api/release_inactive_docs":
                if not self._require_module("guard"):
                    return
                from .guard_and_batch import read_system_and_sw_memory
                before_mem = read_system_and_sw_memory()
                if _STATE.mode == "live" and is_sw_process_running():
                    res = _STATE.bridge.close_inactive_documents()
                else:
                    res = {"closed_count": 0, "closed_titles": [], "remaining_open": 0}
                after_mem = read_system_and_sw_memory()
                freed_mb = round(max(0.0, before_mem["sw_priv_mb"] - after_mem["sw_priv_mb"]), 1)
                msg = (
                    f"已安全关闭 {res['closed_count']} 个非当前后台文档，SW 释放约 {freed_mb} MB（当前 SW 内存 {after_mem['sw_priv_mb']} MB）"
                    if res["closed_count"] > 0
                    else f"当前没有多余的后台非活动文档可关闭（SW 内存 {after_mem['sw_priv_mb']} MB · 整机 {after_mem['sys_used_pct']}%）"
                )
                self.send_json({"ok": True, "result": res, "ram": after_mem, "message": msg})
                return

            if path == "/api/snapshot_create":
                if not self._require_module("guard"):
                    return
                note = str(payload.get("note") or "手动防崩安全快照").strip()
                res = _STATE.snapshots.create_snapshot(
                    is_live=(_STATE.mode == "live" and is_sw_process_running()),
                    bridge=_STATE.bridge,
                    demo_ws=_STATE.demo_ws,
                    note=note,
                    dedup_if_unchanged=False,
                )
                self.send_json({
                    "ok": True,
                    **res,
                    "list": _STATE.snapshots.list_snapshots(),
                    "message": f"已保存防崩快照：{res['snapshot']['snap_file']}（{res['snapshot']['size_kb']} KB）",
                })
                return

            if path == "/api/snapshot_restore":
                if not self._require_module("guard"):
                    return
                sid = str(payload.get("snap_id") or "").strip()
                res = _STATE.snapshots.restore_snapshot(sid, _STATE.bridge, _STATE.demo_ws)
                self.send_json({"ok": True, **res})
                return

            if path == "/api/snapshot_auto_config":
                if not self._require_module("guard"):
                    return
                en = bool(payload.get("enabled", False))
                iv = int(payload.get("interval_min") or 5)
                _STATE.snapshots.configure_auto_guard(en, iv, _STATE.auto_snapshot_tick)
                msg = f"已开启每 {iv} 分钟自动去重安全快照守护！" if en else "已关闭定时自动快照守护"
                self.send_json({"ok": True, **_STATE.snapshots.list_snapshots(), "message": msg})
                return

            if path == "/api/batch_scan":
                if not self._require_module("guard"):
                    return
                folder = str(payload.get("folder") or "").strip()
                rec = bool(payload.get("recursive", True))
                scan = _STATE.batch_mgr.scan_folder(folder, recursive=rec)
                self.send_json({"ok": True, "scan": scan})
                return

            if path == "/api/batch_start":
                if not self._require_module("guard"):
                    return
                job = _STATE.batch_mgr.start_job(
                    folder_path=str(payload.get("folder") or ""),
                    formats=payload.get("formats") or ["step", "stl"],
                    recursive=bool(payload.get("recursive", True)),
                    auto_flat_stl=bool(payload.get("auto_flat_stl", False)),
                    ram_limit_pct=float(payload.get("ram_limit_pct") or 93.0),
                    is_live=(_STATE.mode == "live" and is_sw_process_running()),
                    bridge=_STATE.bridge,
                    demo_ws=_STATE.demo_ws,
                    run_sync=bool(payload.get("run_sync", False)),
                )
                self.send_json({"ok": True, "job": job, "message": f"已启动防爆内存逐件转换队列（共 {job['total']} 个模型）！"})
                return

            if path == "/api/batch_stop":
                if not self._require_module("guard"):
                    return
                _STATE.batch_mgr.request_stop()
                self.send_json({"ok": True, "message": "已发送安全停止信号，当前文件导出并关闭后将立即停机。"})
                return

            self.send_json({"ok": False, "error": f"未知接口: {path}"}, 404)
        except Exception as e:
            self.send_json({"ok": False, "error": str(e)}, 500)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8788,
    force_demo: bool = False,
    preset: str = "",
    modules: Optional[list] = None,
):
    global _STATE
    _STATE = AppState(force_demo=force_demo)
    if preset:
        _STATE.mod_store.apply_preset(preset, persist=True)
    elif modules:
        _STATE.mod_store.save_selection(modules, persist=True)
    mod_info = _STATE.mod_store.get_payload()
    server = ThreadingHTTPServer((host, port), RockbellHandler)
    print(
        f"[Rockbell v{__version__}] Server listening at http://{host}:{port}/ "
        f"(mode: {_STATE.mode}, modules: {mod_info['enabled_count']}/{mod_info['total_count']} [{mod_info['active_preset']}])",
        flush=True,
    )
    server.serve_forever()
