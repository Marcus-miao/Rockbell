"""Multi-Version SolidWorks (2018–2026+) Thread-Safe Late-Bound COM Bridge.

Zero proprietary Interop DLLs required. Uses Windows standard IDispatch (`pywin32`)
with runtime signature adaptation across SolidWorks revisions 26 (2018) through 34+ (2026+).
"""

import contextlib
import math
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
import types
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .constants import (
    COMMON_MATERIALS,
    FOUR_VIEW_SPECS,
    SW_CUSTOM_INFO_TEXT,
    SW_DOC_ASSEMBLY,
    SW_DOC_DRAWING,
    SW_DOC_PART,
    SW_KNOWN_PROGIDS,
    SW_OPEN_DOC_READONLY,
    SW_OPEN_DOC_SILENT,
    SW_UNIT_MMGS,
)

try:
    import pythoncom
    import win32com.client
    import winreg

    HAS_WIN32COM = True
except Exception:
    pythoncom = None
    win32com = None
    winreg = None
    HAS_WIN32COM = False

_COM_LOCK = threading.RLock()

# SolidWorks User Preference IDs (verified live on SW 2023 / invariant across 2018-2026)
SW_PREF_DEFAULT_TEMPLATE_PART = 8
SW_PREF_UNIT_SYSTEM = 155
# View display toggle preferences (annotations / planes / axes / origins)
SW_PREF_DISPLAY_PLANES = 5
SW_PREF_DISPLAY_AXES = 6
SW_PREF_DISPLAY_ORIGINS = 8

_SKIP_SYSTEM_FEAT_TYPES = {
    "HistoryFolder", "SensorFolder", "CommentsFolder", "FavoriteFolder",
    "SelectionSetFolder", "DetailCabinet", "DocsFolder", "MaterialFolder",
    "LiveSectionFolder", "SolidBodyFolder", "SurfaceBodyFolder", "CutListFolder",
    "SubWeldFolder", "SubAtomFolder", "Simulation", "EnvFolder",
    "OriginProfileFeature", "RefPlane", "RefAxis", "CoordSys",
    "Lights", "Cameras", "AmbientLight", "DirectionLight", "PointLight", "SpotLight",
    "MateGroup", "Reference", "BomTemplate", "DesignBinder",
}

_SW_TYPE_LABELS = {
    "Extrusion": ("拉伸凸台", "主基体凸台", "局部凸台结构"),
    "Boss": ("拉伸凸台", "主基体凸台", "局部凸台结构"),
    "BaseFlange": ("钣金基体法兰", "钣金主基体", "钣金法兰结构"),
    "SMBaseFlange": ("钣金基体法兰", "钣金主基体", "钣金法兰结构"),
    "EdgeFlange": ("边线法兰", "折弯边线法兰", "折弯边线法兰"),
    "SheetMetal": ("钣金参数", "钣金折弯参数", "钣金折弯参数"),
    "FlatPattern": ("展开平板型式", "钣金展开平板", "钣金展开平板"),
    "ICE": ("拉伸切除", "主轮廓孔槽切除", "局部孔槽切除"),
    "Cut": ("拉伸切除", "主轮廓孔槽切除", "局部孔槽切除"),
    "ExtrudeCut": ("拉伸切除", "主轮廓孔槽切除", "局部孔槽切除"),
    "Revolution": ("旋转凸台", "回转体主基体", "回转凸台特征"),
    "RevBoss": ("旋转凸台", "回转体主基体", "回转凸台特征"),
    "RevCut": ("旋转切除", "回转环槽切除", "回转环槽切除"),
    "Sweep": ("扫描凸台", "路径扫描主体", "路径扫描结构"),
    "SweepCut": ("扫描切除", "路径扫描槽道", "路径扫描槽道"),
    "Loft": ("放样凸台", "变截面放样主体", "变截面放样结构"),
    "Blend": ("放样凸台", "变截面放样主体", "变截面放样结构"),
    "LoftCut": ("放样切除", "变截面放样切除", "变截面放样切除"),
    "HoleWzd": ("异形孔向导", "标准安装孔系", "标准紧固孔系"),
    "SimpleHole": ("简单直孔", "直通安装孔", "直通安装孔"),
    "Fillet": ("圆角", "外缘过渡圆角", "局部过渡圆角"),
    "ConstRadiusFillet": ("圆角", "外缘过渡圆角", "局部过渡圆角"),
    "VarFillet": ("变半径圆角", "变半径过渡圆角", "变半径过渡圆角"),
    "Chamfer": ("倒角", "棱边去毛刺倒角", "孔口导向倒角"),
    "Shell": ("薄壁抽壳", "薄壁抽壳内腔", "薄壁抽壳内腔"),
    "Rib": ("加强筋", "结构补强加强筋", "结构补强加强筋"),
    "CirPattern": ("圆周阵列", "圆周均布阵列", "圆周均布阵列"),
    "LPattern": ("线性阵列", "线性矩阵阵列", "线性矩阵阵列"),
    "MirrorPattern": ("镜像特征", "对称镜像特征", "对称镜像特征"),
    "MirrorSolid": ("镜像实体", "对称镜像实体", "对称镜像实体"),
    "CombineBodies": ("实体布尔组合", "多实体布尔组合", "多实体布尔组合"),
    "Scale": ("缩放比例", "等比缩放补偿", "等比缩放补偿"),
    "MoveCopyBody": ("移动/复制实体", "实体姿态调整", "实体姿态调整"),
    "CosmeticThread": ("装饰螺纹线", "国标装饰螺纹线", "国标装饰螺纹线"),
    "ProfileFeature": ("独立2D草图", "闲置辅助草图", "闲置辅助草图"),
    "3DProfileFeature": ("独立3D草图", "闲置3D空间草图", "闲置3D空间草图"),
}

_DEFAULT_FEAT_NAME_RE = re.compile(
    r"^(凸台-拉伸|拉伸|切除-拉伸|旋转|切除-旋转|旋转切除|圆角|倒角|抽壳|筋|简单直孔|孔|"
    r"圆周阵列|线性阵列|镜像|扫描|切除-扫描|放样|切除-放样|组合|缩放比例|移动/复制实体|"
    r"草图|3D草图|基体-法兰|边线-法兰|钣金|平板型式|"
    r"Boss-Extrude|Cut-Extrude|Extrude|Revolve|Cut-Revolve|Fillet|Chamfer|Shell|Rib|"
    r"CirPattern|LPattern|Mirror|Sweep|Cut-Sweep|Loft|Cut-Loft|Sketch|3DSketch)\s*\d+$",
    re.IGNORECASE,
)


class SWBridgeError(RuntimeError):
    """Raised when SolidWorks is unavailable or an API operation fails."""


def sw_wrap(obj):
    """Ensure a raw PyIDispatch object is wrapped in fast late-bound dynamic.CDispatch (zero ITypeInfo RPC overhead)."""
    if obj is None or not HAS_WIN32COM:
        return obj
    if hasattr(obj, "_olerepr_"):
        return obj
    try:
        return win32com.client.dynamic.DumbDispatch(obj)
    except Exception:
        try:
            return win32com.client.dynamic.Dispatch(obj)
        except Exception:
            return obj


def sw_get(obj, attr_name: str):
    """Safely read a zero-arg SolidWorks COM property or zero-arg method without invoking returned CDispatch objects."""
    if obj is None:
        return None
    d_obj = sw_wrap(obj)
    val = getattr(d_obj, attr_name)
    if isinstance(val, types.MethodType):
        return val()
    return val


class _PersistentSTAWorker:
    """Dedicated long-lived STA thread for all Windows COM calls.

    Prevents cross-thread STA marshaling deadlocks when HTTP servers (like
    ThreadingHTTPServer) handle each request on a short-lived worker thread.
    """

    def __init__(self):
        self._q: "queue.Queue[Tuple[Callable, tuple, dict, queue.Queue]]" = queue.Queue()
        self._started = False
        self._lock = threading.Lock()

    def _ensure_started(self):
        if self._started:
            return
        with self._lock:
            if self._started:
                return
            t = threading.Thread(target=self._loop, name="Rockbell-COM-STA", daemon=True)
            t.start()
            self._started = True

    def _loop(self):
        pythoncom.CoInitialize()
        while True:
            fn, args, kwargs, reply_q = self._q.get()
            try:
                res = fn(*args, **kwargs)
                reply_q.put((True, res))
            except BaseException as exc:
                reply_q.put((False, exc))

    def run(self, fn: Callable, *args, **kwargs):
        if not HAS_WIN32COM:
            raise SWBridgeError("当前系统未安装 pywin32（仅 Windows 支持直连 SolidWorks；可使用离线 Demo 模式）")
        if threading.current_thread().name == "Rockbell-COM-STA":
            return fn(*args, **kwargs)
        self._ensure_started()
        reply_q: "queue.Queue" = queue.Queue(maxsize=1)
        self._q.put((fn, args, kwargs, reply_q))
        ok, payload = reply_q.get()
        if ok:
            return payload
        raise payload


_STA_WORKER = _PersistentSTAWorker()


def run_in_sta(fn: Callable):
    """Decorator routing SolidWorks COM methods onto the persistent STA thread."""
    def wrapper(*args, **kwargs):
        return _STA_WORKER.run(fn, *args, **kwargs)
    return wrapper


@contextlib.contextmanager
def com_sta_guard():
    """No-op guard inside the persistent STA worker (initializes COM if called directly)."""
    if not HAS_WIN32COM:
        raise SWBridgeError("当前系统未安装 pywin32（仅 Windows 支持直连 SolidWorks；可使用离线 Demo 模式）")
    if threading.current_thread().name != "Rockbell-COM-STA":
        pythoncom.CoInitialize()
    yield


def detect_installed_versions() -> Dict[str, Any]:
    """Scan Windows Registry for installed SolidWorks versions (2018–2026+) and executable path."""
    if not HAS_WIN32COM or winreg is None:
        return {"supported_os": False, "versions": [], "exe_path": "", "generic_registered": False}

    versions = []
    generic_ok = False
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Classes\SldWorks.Application"):
            generic_ok = True
    except OSError:
        generic_ok = False

    for major, year_str, prog_id in SW_KNOWN_PROGIDS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Classes\{prog_id}"):
                versions.append({"major": major, "year": year_str, "prog_id": prog_id, "label": f"SolidWorks {year_str}"})
        except OSError:
            continue

    exe_path = ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\SLDWORKS.exe") as k:
            exe_path, _ = winreg.QueryValueEx(k, "")
    except OSError:
        for drv in ("C:", "D:", "E:"):
            cand = rf"{drv}\Program Files\SOLIDWORKS Corp\SOLIDWORKS\SLDWORKS.exe"
            if os.path.exists(cand):
                exe_path = cand
                break

    return {
        "supported_os": True,
        "generic_registered": generic_ok,
        "versions": versions,
        "exe_path": exe_path,
        "process_running": is_sw_process_running(),
    }


_PROC_CACHE = {"ts": 0.0, "running": False}


def is_sw_process_running(max_age: float = 1.5) -> bool:
    """Check if SLDWORKS.exe is currently running without spawning a COM server (cached briefly)."""
    if os.name != "nt":
        return False
    now = time.time()
    if now - _PROC_CACHE["ts"] < max_age:
        return _PROC_CACHE["running"]
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq SLDWORKS.exe", "/NH"],
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="gbk",
            errors="ignore",
        )
        running = "sldworks.exe" in out.lower()
    except Exception:
        running = False
    _PROC_CACHE["ts"] = now
    _PROC_CACHE["running"] = running
    return running


def parse_revision_to_label(rev_str: str) -> Tuple[int, int, str]:
    """Convert SolidWorks RevisionNumber (e.g. '31.5.0') to (major=31, year=2023, 'SolidWorks 2023 (SP5)')."""
    parts = str(rev_str or "").strip().split(".")
    try:
        major = int(parts[0])
    except Exception:
        return 31, 2023, f"SolidWorks ({rev_str})"
    sp = parts[1] if len(parts) > 1 else "0"
    year = (1992 + major) if major >= 11 else major
    return major, year, f"SolidWorks {year} (SP{sp} · Rev {rev_str})"


class SolidWorksBridge:
    """High-level multi-version SolidWorks operations."""

    def __init__(self, preferred_prog_id: str = "SldWorks.Application"):
        self.preferred_prog_id = preferred_prog_id or "SldWorks.Application"

    def _get_app(self, allow_launch: bool = False):
        running = is_sw_process_running()
        if not running and not allow_launch:
            raise SWBridgeError("未检测到正在运行的 SolidWorks 窗口。请先打开 SolidWorks，或点击「一键启动并连接 SolidWorks」。")

        app = None
        if running:
            for pid in (self.preferred_prog_id, "SldWorks.Application"):
                try:
                    app = win32com.client.GetActiveObject(pid)
                    break
                except Exception:
                    continue
        if app is None:
            # Either allow_launch=True or running process didn't register in ROT under current integrity level
            app = win32com.client.dynamic.Dispatch(self.preferred_prog_id)
            if allow_launch:
                app.Visible = True
                try:
                    app.UserControl = True
                except Exception:
                    pass
        return sw_wrap(app)

    @run_in_sta
    def launch_or_attach(self, prog_id: Optional[str] = None) -> Dict[str, Any]:
        if prog_id:
            self.preferred_prog_id = prog_id
        with com_sta_guard():
            app = self._get_app(allow_launch=True)
            app.Visible = True
            rev = str(sw_get(app, "RevisionNumber") or "")
            major, year, label = parse_revision_to_label(rev)
            doc = sw_get(app, "ActiveDoc")
            doc_title = str(sw_get(doc, "GetTitle") or "") if doc is not None else ""
            return {"connected": True, "major": major, "year": year, "version_label": label, "active_doc": doc_title}

    def _read_custom_props(self, doc, config_name: str = "") -> Dict[str, str]:
        props: Dict[str, str] = {}
        cfgs = [""]
        if config_name and config_name not in cfgs:
            cfgs.append(config_name)
        for cfg in cfgs:
            try:
                names = doc.GetCustomInfoNames2(cfg)
            except Exception:
                names = None
            if not names:
                continue
            for nm in names:
                if not nm:
                    continue
                try:
                    val = str(doc.CustomInfo2(cfg, nm) or "").strip()
                except Exception:
                    val = ""
                if val.startswith('"SW-') and val.endswith('"'):
                    continue
                if val or nm not in props:
                    props[str(nm)] = val
        return props

    def _inspect_part_doc(self, doc, part_id: str, qty: int = 1, suppressed: bool = False, default_year: int = 2023) -> Dict[str, Any]:
        doc = sw_wrap(doc)
        fpath = str(sw_get(doc, "GetPathName") or "")
        title = str(sw_get(doc, "GetTitle") or "未命名零件.SLDPRT")
        fname = os.path.basename(fpath) if fpath else (title if title.lower().endswith((".sldprt", ".sldasm")) else title + ".SLDPRT")

        # Active config name
        active_cfg_name = ""
        try:
            cfg = sw_wrap(sw_get(doc, "ConfigurationManager"))
            ac = sw_wrap(sw_get(cfg, "ActiveConfiguration"))
            active_cfg_name = str(sw_get(ac, "Name") or "")
        except Exception:
            active_cfg_name = ""

        # Unit system
        try:
            unit_sys = int(doc.GetUserPreferenceIntegerValue(SW_PREF_UNIT_SYSTEM))
        except Exception:
            unit_sys = SW_UNIT_MMGS

        # Material
        material = ""
        try:
            db_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
            material = str(doc.GetMaterialPropertyName2(active_cfg_name, db_var) or "").strip()
            if not material:
                material = str(doc.GetMaterialPropertyName2("", db_var) or "").strip()
        except Exception:
            material = ""

        # Traverse features + subfeatures (deduplicated) for sketches, sheet metal, and feature errors
        sketches = []
        seen_sketches = set()
        feature_errors = []
        is_sheet_metal = False

        def inspect_one_feat(f_obj):
            nonlocal is_sheet_metal
            try:
                tn = str(sw_get(f_obj, "GetTypeName2") or "")
                nm = str(sw_get(f_obj, "Name") or "")
            except Exception:
                return
            if tn in ("SheetMetal", "FlatPattern", "SMBaseFlange"):
                is_sheet_metal = True
            if tn in _SKIP_SYSTEM_FEAT_TYPES or tn.endswith("Folder"):
                return False
            # Check error/warning code
            try:
                warn_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
                err_code = int(f_obj.GetErrorCode2(warn_var) or 0)
                if err_code != 0:
                    feature_errors.append({
                        "feature": nm,
                        "kind": "warning" if bool(warn_var.value) else "error",
                        "detail": f"特征状态码 {err_code}",
                    })
            except Exception:
                pass
            if tn in ("ProfileFeature", "3DProfileFeature") and nm and nm not in seen_sketches:
                seen_sketches.add(nm)
                st_code = 3
                try:
                    sk = sw_wrap(sw_get(f_obj, "GetSpecificFeature2"))
                    if sk is not None:
                        st_code = int(sw_get(sk, "GetConstrainedStatus"))
                except Exception:
                    st_code = 3
                sketches.append({"name": nm, "status": st_code})
            return True

        try:
            feat = sw_get(doc, "FirstFeature")
            guard = 0
            while feat is not None and guard < 2000:
                guard += 1
                f_w = sw_wrap(feat)
                should_check_sub = inspect_one_feat(f_w)
                if should_check_sub is not False:
                    try:
                        sub = sw_get(f_w, "GetFirstSubFeature")
                        s_guard = 0
                        while sub is not None and s_guard < 200:
                            s_guard += 1
                            sf_w = sw_wrap(sub)
                            inspect_one_feat(sf_w)
                            sub = sw_get(sf_w, "GetNextSubFeature")
                    except Exception:
                        pass
                feat = sw_get(f_w, "GetNextFeature")
        except Exception:
            pass

        # Mass, Volume, Density
        mass_g = 0.0
        vol_cm3 = 0.0
        density_g_cm3 = 1.0
        try:
            ext = sw_wrap(sw_get(doc, "Extension"))
            mp = None
            for m_api in ("CreateMassProperty2", "CreateMassProperty"):
                try:
                    raw_mp = sw_get(ext, m_api)
                    if raw_mp is not None:
                        mp = sw_wrap(raw_mp)
                        break
                except Exception:
                    continue
            if mp is not None:
                mass_kg = float(sw_get(mp, "Mass") or 0.0)
                vol_m3 = float(sw_get(mp, "Volume") or 0.0)
                dens_kg_m3 = float(sw_get(mp, "Density") or 1000.0)
                mass_g = round(mass_kg * 1000.0, 2)
                vol_cm3 = round(vol_m3 * 1e6, 2)
                density_g_cm3 = round(dens_kg_m3 / 1000.0, 3)
        except Exception:
            pass

        # Bounding Box (meters -> mm)
        bbox_mm = [0.0, 0.0, 0.0]
        try:
            box = doc.GetPartBox(True)
            if box and len(box) == 6:
                dx = abs(float(box[3]) - float(box[0])) * 1000.0
                dy = abs(float(box[4]) - float(box[1])) * 1000.0
                dz = abs(float(box[5]) - float(box[2])) * 1000.0
                bbox_mm = [round(dx, 2), round(dy, 2), round(dz, 2)]
        except Exception:
            pass

        # Check sibling 2D Drawing (.SLDDRW)
        has_drw = False
        drw_path = ""
        if fpath and os.path.exists(fpath):
            stem = os.path.splitext(fpath)[0]
            for ext_d in (".SLDDRW", ".slddrw"):
                cand_d = stem + ext_d
                if os.path.exists(cand_d):
                    has_drw = True
                    drw_path = cand_d
                    break

        props = self._read_custom_props(doc, active_cfg_name)

        return {
            "id": part_id,
            "file_name": fname,
            "file_path": fpath or fname,
            "doc_type": int(sw_get(doc, "GetType") or SW_DOC_PART),
            "is_sheet_metal": is_sheet_metal,
            "suppressed": suppressed,
            "saved_year": default_year,
            "unit_system": unit_sys,
            "qty": qty,
            "material": material,
            "density_g_cm3": density_g_cm3,
            "volume_cm3": vol_cm3,
            "mass_g": mass_g,
            "bbox_mm": bbox_mm,
            "has_drawing": has_drw,
            "drawing_path": drw_path,
            "sketches": sketches,
            "feature_errors": feature_errors,
            "properties": props,
        }

    @run_in_sta
    def read_active_snapshot(self) -> Dict[str, Any]:
        """Read full health/BOM snapshot from the currently active SolidWorks Part or Assembly."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            rev = str(sw_get(app, "RevisionNumber") or "")
            _, cur_year, ver_label = parse_revision_to_label(rev)

            doc = sw_get(app, "ActiveDoc")
            if doc is None:
                return {
                    "no_active_doc": True,
                    "doc_title": "(SolidWorks 当前未打开任何零件或装配体)",
                    "doc_path": "",
                    "doc_type": 0,
                    "sw_version_label": ver_label,
                    "saved_year": cur_year,
                    "unit_system": SW_UNIT_MMGS,
                    "components": [],
                }

            doc = sw_wrap(doc)
            dtype = int(sw_get(doc, "GetType") or SW_DOC_PART)
            # If user is viewing a 2D Drawing, resolve its referenced 3D Part/Assembly automatically!
            if dtype == SW_DOC_DRAWING:
                try:
                    v = sw_get(doc, "GetFirstView")
                    if v is not None:
                        v = sw_wrap(v)
                        v = sw_get(v, "GetNextView")  # First view is sheet, second is model view
                        if v is not None:
                            ref_doc = sw_get(sw_wrap(v), "ReferencedDocument")
                            if ref_doc is not None:
                                doc = sw_wrap(ref_doc)
                                dtype = int(sw_get(doc, "GetType") or SW_DOC_PART)
                except Exception:
                    pass

            doc_title = str(sw_get(doc, "GetTitle") or "未命名模型")
            doc_path = str(sw_get(doc, "GetPathName") or doc_title)

            if dtype == SW_DOC_PART:
                comp = self._inspect_part_doc(doc, "part_01", qty=1, suppressed=False, default_year=cur_year)
                return {
                    "doc_title": doc_title,
                    "doc_path": doc_path,
                    "doc_type": SW_DOC_PART,
                    "sw_version_label": ver_label,
                    "saved_year": cur_year,
                    "unit_system": comp["unit_system"],
                    "components": [comp],
                }

            # Assembly traversal: aggregate unique leaf parts & count instances
            raw_comps = doc.GetComponents(False) or []
            grouped: Dict[str, Dict[str, Any]] = {}
            for c_raw in raw_comps:
                c = sw_wrap(c_raw)
                try:
                    c_path = str(sw_get(c, "GetPathName") or "")
                    c_name = str(sw_get(c, "Name2") or "")
                    sup_state = int(sw_get(c, "GetSuppression") or 0)  # 0 = suppressed
                except Exception:
                    continue
                is_sup = sup_state == 0
                c_doc = None
                if not is_sup:
                    try:
                        c_doc = sw_get(c, "GetModelDoc2")
                    except Exception:
                        c_doc = None
                if c_doc is not None:
                    c_doc = sw_wrap(c_doc)
                    sub_type = int(sw_get(c_doc, "GetType") or SW_DOC_PART)
                    # Skip intermediate sub-assembly nodes when leaf parts are already included by GetComponents(False)
                    if sub_type == SW_DOC_ASSEMBLY:
                        continue
                elif c_path.lower().endswith(".sldasm"):
                    continue

                key = (c_path or c_name).lower()
                if key not in grouped:
                    grouped[key] = {"path": c_path, "name": c_name, "doc": c_doc, "qty": 1, "suppressed": is_sup}
                else:
                    grouped[key]["qty"] += 1
                    if c_doc is not None and grouped[key]["doc"] is None:
                        grouped[key]["doc"] = c_doc
                        grouped[key]["suppressed"] = False

            components: List[Dict[str, Any]] = []
            for idx, item in enumerate(grouped.values(), 1):
                pid = f"part_{idx:02d}"
                if item["doc"] is not None:
                    components.append(self._inspect_part_doc(item["doc"], pid, qty=item["qty"], suppressed=False, default_year=cur_year))
                else:
                    fn = os.path.basename(item["path"]) if item["path"] else (item["name"] + ".SLDPRT")
                    components.append({
                        "id": pid,
                        "file_name": fn,
                        "file_path": item["path"] or fn,
                        "doc_type": SW_DOC_PART,
                        "is_sheet_metal": False,
                        "suppressed": True,
                        "missing_file": bool(item["path"] and not os.path.exists(item["path"])),
                        "saved_year": cur_year,
                        "unit_system": SW_UNIT_MMGS,
                        "qty": item["qty"],
                        "material": "",
                        "density_g_cm3": 0.0,
                        "volume_cm3": 0.0,
                        "mass_g": 0.0,
                        "bbox_mm": [0.0, 0.0, 0.0],
                        "has_drawing": False,
                        "drawing_path": "",
                        "sketches": [],
                        "feature_errors": [],
                        "properties": {},
                    })

            # Fallback if empty assembly
            if not components:
                components.append(self._inspect_part_doc(doc, "part_01", qty=1, suppressed=False, default_year=cur_year))

            return {
                "doc_title": doc_title,
                "doc_path": doc_path,
                "doc_type": SW_DOC_ASSEMBLY,
                "sw_version_label": ver_label,
                "saved_year": cur_year,
                "unit_system": SW_UNIT_MMGS,
                "components": components,
            }

    def _resolve_doc_by_path(self, app, target_path: str):
        """Find an already-open document by path/title, or open it from disk if needed."""
        active = sw_get(app, "ActiveDoc")
        if active is not None:
            active_w = sw_wrap(active)
            ap = str(sw_get(active_w, "GetPathName") or "")
            at = str(sw_get(active_w, "GetTitle") or "")
            if not target_path or target_path.lower() in (ap.lower(), at.lower(), os.path.basename(ap).lower()):
                return active_w, False
            # Also check loaded docs via GetOpenDocumentByName
            if os.path.exists(target_path):
                try:
                    od = app.GetOpenDocumentByName(target_path)
                    if od is not None:
                        return sw_wrap(od), False
                except Exception:
                    pass
        if target_path and os.path.exists(target_path):
            ext_low = os.path.splitext(target_path)[1].lower()
            dt = SW_DOC_DRAWING if ext_low == ".slddrw" else (SW_DOC_ASSEMBLY if ext_low == ".sldasm" else SW_DOC_PART)
            errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            opened = app.OpenDoc6(target_path, dt, SW_OPEN_DOC_SILENT, "", errs, warns)
            if opened is not None:
                return sw_wrap(opened), True
        if active is not None:
            return sw_wrap(active), False
        raise SWBridgeError(f"无法在 SolidWorks 中找到或打开模型：{target_path}")

    @run_in_sta
    def locate_and_highlight(self, file_path: str, feature_name: str = "") -> str:
        """Activate part and highlight the target sketch/feature inside SolidWorks."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            app.Visible = True
            doc, _ = self._resolve_doc_by_path(app, file_path)
            title = str(sw_get(doc, "GetTitle") or "")
            try:
                errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                app.ActivateDoc3(title, False, 0, errs)
            except Exception:
                pass
            doc.ClearSelection2(True)
            selected = False
            if feature_name:
                feat = sw_get(doc, "FirstFeature")
                guard = 0
                while feat is not None and guard < 2000 and not selected:
                    guard += 1
                    fw = sw_wrap(feat)
                    if str(sw_get(fw, "Name") or "") == feature_name:
                        fw.Select2(False, 0)
                        selected = True
                        break
                    sub = sw_get(fw, "GetFirstSubFeature")
                    sg = 0
                    while sub is not None and sg < 200:
                        sg += 1
                        sfw = sw_wrap(sub)
                        if str(sw_get(sfw, "Name") or "") == feature_name:
                            sfw.Select2(False, 0)
                            selected = True
                            break
                        sub = sw_get(sfw, "GetNextSubFeature")
                    feat = sw_get(fw, "GetNextFeature")
            try:
                doc.ViewZoomtofit2()
            except Exception:
                pass
            return f"已在 SolidWorks 中激活「{title}」" + (f" 并高亮「{feature_name}」" if selected else "")

    @run_in_sta
    def assign_material(self, file_path: str, mat_preset: Dict[str, Any]) -> str:
        """Assign beginner material preset to a live SolidWorks part."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, file_path)
            applied_sw_mat = ""
            for cand in mat_preset.get("sw_names", []):
                try:
                    doc.SetMaterialPropertyName2("", mat_preset["sw_db"], cand)
                    db_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
                    got = str(doc.GetMaterialPropertyName2("", db_var) or "").strip()
                    if got:
                        applied_sw_mat = got
                        break
                except Exception:
                    continue
            # Also write explicit material & default process custom properties
            self._set_custom_prop(doc, "材料", mat_preset["custom_display"])
            if not str(doc.CustomInfo2("", "工艺") or "").strip():
                self._set_custom_prop(doc, "工艺", mat_preset["default_process"])
            doc.ForceRebuild3(False)
            if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                self._save_doc_silent(doc)
            if opened_temp:
                app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return f"已赋予材料「{mat_preset['custom_display']}」（SW材质库匹配：{applied_sw_mat or '自定义属性'}）"

    @run_in_sta
    def fix_unit_to_mmgs(self, file_path: str) -> str:
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, file_path)
            doc.SetUserPreferenceIntegerValue(SW_PREF_UNIT_SYSTEM, 0, SW_UNIT_MMGS)
            doc.ForceRebuild3(False)
            if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                self._save_doc_silent(doc)
            if opened_temp:
                app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return "已将模型单位制切换为标准毫米·克·秒（MMGS）"

    def _set_custom_prop(self, doc, key: str, val: str):
        for cfg in ("",):
            try:
                doc.DeleteCustomInfo2(cfg, key)
            except Exception:
                pass
            try:
                doc.AddCustomInfo3(cfg, key, SW_CUSTOM_INFO_TEXT, str(val))
            except Exception:
                try:
                    doc.CustomInfo2(cfg, key)
                except Exception:
                    pass

    def _save_doc_silent(self, doc):
        try:
            errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            doc.Save3(1, errs, warns)
        except Exception:
            try:
                doc.Save()
            except Exception:
                pass

    @run_in_sta
    def write_properties_batch(self, updates_by_path: Dict[str, Dict[str, str]]) -> int:
        """Batch write custom properties back into live/disk SolidWorks files."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            total_fields = 0
            for fpath, kv_map in updates_by_path.items():
                if not kv_map:
                    continue
                doc, opened_temp = self._resolve_doc_by_path(app, fpath)
                for k, v in kv_map.items():
                    self._set_custom_prop(doc, k, v)
                    # Also sync GB standard drawing title-block alias ("代号" <-> "图号")
                    if k == "图号":
                        self._set_custom_prop(doc, "代号", v)
                    total_fields += 1
                if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                    self._save_doc_silent(doc)
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return total_fields

    @run_in_sta
    def export_single_file(self, src_model_path: str, dst_out_path: str, flat_pattern_dxf: bool = False) -> bool:
        """Export a SolidWorks model/drawing to STEP/STL/x_t/PDF/DWG/DXF/PNG across SW 2018–2026+."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            os.makedirs(os.path.dirname(dst_out_path), exist_ok=True)
            doc, opened_temp = self._resolve_doc_by_path(app, src_model_path)
            ok = False
            try:
                if flat_pattern_dxf and dst_out_path.lower().endswith((".dxf", ".dwg")):
                    src_p = str(sw_get(doc, "GetPathName") or src_model_path)
                    if os.path.exists(src_p):
                        try:
                            # bit 1 = sheet metal flat pattern geometry
                            ok = bool(doc.ExportToDWG2(dst_out_path, src_p, 1, True, None, False, False, 1, None))
                        except Exception:
                            ok = False
                if not ok:
                    ext = sw_wrap(sw_get(doc, "Extension"))
                    errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
                    try:
                        ok = bool(ext.SaveAs3(dst_out_path, 0, 1 | 2, null_disp, null_disp, errs, warns))
                    except Exception:
                        ok = False
                if not ok or not os.path.exists(dst_out_path):
                    res = doc.SaveAs(dst_out_path)
                    ok = os.path.exists(dst_out_path) and os.path.getsize(dst_out_path) > 0
            finally:
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return os.path.exists(dst_out_path) and os.path.getsize(dst_out_path) > 0

    @run_in_sta
    def export_clean_four_views(self, out_dir: str, target_path: str = "") -> List[str]:
        """Export 4 lab-report-ready PNG views (Isometric, Front, Top, Left) with planes/origins hidden."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, target_path)
            os.makedirs(out_dir, exist_ok=True)

            # Save original display flags and temporarily hide reference clutter
            saved_prefs = {}
            for pid in (SW_PREF_DISPLAY_PLANES, SW_PREF_DISPLAY_AXES, SW_PREF_DISPLAY_ORIGINS):
                try:
                    saved_prefs[pid] = bool(doc.GetUserPreferenceToggle(pid))
                    doc.SetUserPreferenceToggle(pid, False)
                except Exception:
                    pass
            doc.ClearSelection2(True)

            exported = []
            ext = sw_wrap(sw_get(doc, "Extension"))
            null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
            try:
                for fname_stem, cn_view, en_view, view_id in FOUR_VIEW_SPECS:
                    try:
                        doc.ShowNamedView2("", view_id)
                    except Exception:
                        try:
                            doc.ShowNamedView2(cn_view, -1)
                        except Exception:
                            try:
                                doc.ShowNamedView2(en_view, -1)
                            except Exception:
                                pass
                    try:
                        doc.ViewZoomtofit2()
                    except Exception:
                        pass
                    out_png = os.path.join(out_dir, f"{fname_stem}.png")
                    if os.path.exists(out_png):
                        try:
                            os.remove(out_png)
                        except OSError:
                            pass
                    errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    try:
                        ext.SaveAs3(out_png, 0, 1 | 2, null_disp, null_disp, errs, warns)
                    except Exception:
                        doc.SaveAs(out_png)
                    if os.path.exists(out_png) and os.path.getsize(out_png) > 0:
                        exported.append(out_png)
            finally:
                for pid, old_v in saved_prefs.items():
                    try:
                        doc.SetUserPreferenceToggle(pid, old_v)
                    except Exception:
                        pass
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return exported

    @run_in_sta
    def create_beginner_practice_part(self, save_dir: Optional[str] = None) -> Dict[str, Any]:
        """Generate a live parametric bracket inside SolidWorks so beginners can test Rockbell immediately."""
        with com_sta_guard():
            app = self._get_app(allow_launch=True)
            app.Visible = True
            tpl = ""
            try:
                tpl = str(app.GetUserPreferenceStringValue(SW_PREF_DEFAULT_TEMPLATE_PART) or "")
            except Exception:
                tpl = ""
            if not tpl or not os.path.exists(tpl):
                for root_d in (r"C:\ProgramData\SOLIDWORKS", r"C:\ProgramData\SolidWorks"):
                    if not os.path.isdir(root_d):
                        continue
                    for r, _, fs in os.walk(root_d):
                        for f in fs:
                            if f.lower().endswith(".prtdot"):
                                tpl = os.path.join(r, f)
                                break
                        if tpl and os.path.exists(tpl):
                            break
                    if tpl and os.path.exists(tpl):
                        break
            if not tpl or not os.path.exists(tpl):
                raise SWBridgeError("未找到 SolidWorks 零件模板 (.prtdot)，请先在 SolidWorks 中手动新建一个零件。")

            doc = sw_wrap(app.NewDocument(tpl, 0, 0, 0))
            # Select first RefPlane and extrude a 60x40x12mm mounting block
            feat = sw_get(doc, "FirstFeature")
            while feat is not None:
                fw = sw_wrap(feat)
                if str(sw_get(fw, "GetTypeName2") or "") == "RefPlane":
                    fw.Select2(False, 0)
                    break
                feat = sw_get(fw, "GetNextFeature")

            sk_mgr = sw_wrap(sw_get(doc, "SketchManager"))
            sk_mgr.InsertSketch(True)
            sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, 0.03, 0.02, 0.0)  # 60x40mm (under-defined demo sketch!)
            sk_mgr.InsertSketch(True)

            ft_mgr = sw_wrap(sw_get(doc, "FeatureManager"))
            ft_mgr.FeatureExtrusion2(
                True, False, False, 0, 0, 0.012, 0.0, False, False, False, False,
                0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
            )
            self._set_custom_prop(doc, "名称", "新手练习传感器底座")
            self._set_custom_prop(doc, "工艺", "CNC机加")
            doc.ForceRebuild3(False)
            try:
                doc.ViewZoomtofit2()
            except Exception:
                pass

            saved_path = ""
            if save_dir:
                os.makedirs(save_dir, exist_ok=True)
                saved_path = os.path.join(save_dir, "RB01_新手练习传感器底座.SLDPRT")
                # Close any stale open copy of the practice file & remove old disk copy so SaveAs3 is 100% silent
                for old_title in ("RB01_新手练习传感器底座.SLDPRT", "RB01_新手练习传感器底座"):
                    try:
                        app.CloseDoc(old_title)
                    except Exception:
                        pass
                if os.path.exists(saved_path):
                    try:
                        os.remove(saved_path)
                    except OSError:
                        pass
                ext = sw_wrap(sw_get(doc, "Extension"))
                null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
                errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                try:
                    ext.SaveAs3(saved_path, 0, 1, null_disp, null_disp, errs, warns)
                except Exception:
                    doc.SaveAs(saved_path)

            return {"title": str(sw_get(doc, "GetTitle") or ""), "path": saved_path}

    def _find_part_template(self, app) -> str:
        tpl = ""
        try:
            tpl = str(app.GetUserPreferenceStringValue(SW_PREF_DEFAULT_TEMPLATE_PART) or "")
        except Exception:
            tpl = ""
        if not tpl or not os.path.exists(tpl):
            for root_d in (r"C:\ProgramData\SOLIDWORKS", r"C:\ProgramData\SolidWorks"):
                if not os.path.isdir(root_d):
                    continue
                for r, _, fs in os.walk(root_d):
                    for f in fs:
                        if f.lower().endswith(".prtdot"):
                            tpl = os.path.join(r, f)
                            break
                    if tpl and os.path.exists(tpl):
                        break
                if tpl and os.path.exists(tpl):
                    break
        if not tpl or not os.path.exists(tpl):
            raise SWBridgeError("未找到 SolidWorks 零件模板 (.prtdot)，请先在 SolidWorks 中手动新建一个零件。")
        return tpl

    def _select_ref_plane(self, doc, plane_index: int = 0) -> bool:
        """Select standard RefPlane by index (0=Front/前视, 1=Top/上视, 2=Right/右视)."""
        doc.ClearSelection2(True)
        feat = sw_get(doc, "FirstFeature")
        seen = 0
        guard = 0
        first_plane = None
        while feat is not None and guard < 200:
            guard += 1
            fw = sw_wrap(feat)
            if str(sw_get(fw, "GetTypeName2") or "") == "RefPlane":
                if first_plane is None:
                    first_plane = fw
                if seen == plane_index:
                    fw.Select2(False, 0)
                    return True
                seen += 1
            feat = sw_get(fw, "GetNextFeature")
        if first_plane is not None:
            first_plane.Select2(False, 0)
            return True
        return False

    def _cut_through_all_both(self, ft_mgr):
        """Execute a double-sided Through-All cut across SolidWorks 2018–2026+."""
        for method_name, extra_tail in (
            ("FeatureCut4", (False,)),
            ("FeatureCut3", ()),
        ):
            fn = getattr(ft_mgr, method_name, None)
            if fn is None:
                continue
            try:
                args = (
                    False, False, False, 1, 1, 0.05, 0.05,
                    False, False, False, False, 0.0, 0.0,
                    False, False, False, False, False,
                    False, True, False, False, False,
                    0, 0.0, False,
                ) + extra_tail
                res = fn(*args)
                if res is not None:
                    return sw_wrap(res)
            except Exception:
                continue
        return None

    @run_in_sta
    def inspect_feature_tree(self, file_path: str = "") -> Dict[str, Any]:
        """Inspect a part's FeatureManager tree, flagging generic default names and unabsorbed orphan sketches."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, file_path)
            try:
                fpath = str(sw_get(doc, "GetPathName") or "")
                title = str(sw_get(doc, "GetTitle") or "当前零件.SLDPRT")
                fname = os.path.basename(fpath) if fpath else title

                # Pass 1: Collect sketches absorbed as subfeatures of 3D features
                absorbed_sketches = set()
                feat = sw_get(doc, "FirstFeature")
                guard = 0
                while feat is not None and guard < 2000:
                    guard += 1
                    fw = sw_wrap(feat)
                    tn = str(sw_get(fw, "GetTypeName2") or "")
                    if tn not in ("ProfileFeature", "3DProfileFeature"):
                        try:
                            sub = sw_get(fw, "GetFirstSubFeature")
                            sg = 0
                            while sub is not None and sg < 200:
                                sg += 1
                                sfw = sw_wrap(sub)
                                stn = str(sw_get(sfw, "GetTypeName2") or "")
                                snm = str(sw_get(sfw, "Name") or "")
                                if stn in ("ProfileFeature", "3DProfileFeature") and snm:
                                    absorbed_sketches.add(snm)
                                sub = sw_get(sfw, "GetNextSubFeature")
                        except Exception:
                            pass
                    feat = sw_get(fw, "GetNextFeature")

                # Pass 2: Build user-visible FeatureManager sequence & smart naming suggestions
                items: List[Dict[str, Any]] = []
                used_suggestions = set()
                solid_step_no = 0
                orphan_no = 0
                seen_first_boss = False
                seen_first_cut = False

                feat = sw_get(doc, "FirstFeature")
                guard = 0
                while feat is not None and guard < 2000:
                    guard += 1
                    fw = sw_wrap(feat)
                    tn = str(sw_get(fw, "GetTypeName2") or "")
                    nm = str(sw_get(fw, "Name") or "")
                    feat = sw_get(fw, "GetNextFeature")

                    if not nm or tn in _SKIP_SYSTEM_FEAT_TYPES or tn.endswith("Folder"):
                        continue

                    is_sketch = tn in ("ProfileFeature", "3DProfileFeature")
                    has_children = False
                    if is_sketch:
                        if nm in absorbed_sketches:
                            continue
                        try:
                            ch = sw_get(fw, "GetChildren")
                            if ch and len(ch) > 0:
                                has_children = True
                        except Exception:
                            pass
                        if has_children:
                            continue

                    is_orphan = is_sketch and not has_children
                    has_warn = False
                    try:
                        warn_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
                        err_code = int(fw.GetErrorCode2(warn_var) or 0)
                        has_warn = err_code != 0
                    except Exception:
                        pass

                    label_info = _SW_TYPE_LABELS.get(tn, (tn or "三维特征", "结构特征", "局部特征"))
                    type_label, first_role, next_role = label_info
                    is_def = bool(_DEFAULT_FEAT_NAME_RE.match(nm.strip()))

                    if is_orphan:
                        orphan_no += 1
                        sug = f"待清理_闲置草图_{orphan_no}"
                    else:
                        solid_step_no += 1
                        if tn in ("Extrusion", "Boss", "Revolution", "RevBoss", "BaseFlange", "SMBaseFlange", "Sweep", "Loft"):
                            role = first_role if not seen_first_boss else next_role
                            seen_first_boss = True
                        elif tn in ("ICE", "Cut", "ExtrudeCut", "RevCut"):
                            role = first_role if not seen_first_cut else next_role
                            seen_first_cut = True
                        else:
                            role = first_role
                        sug = f"{solid_step_no:02d}_{role}" if is_def else nm

                    if sug in used_suggestions and sug != nm:
                        suffix = 2
                        while f"{sug}_{suffix}" in used_suggestions:
                            suffix += 1
                        sug = f"{sug}_{suffix}"
                    used_suggestions.add(sug)
                    used_suggestions.add(nm)

                    items.append({
                        "index": len(items) + 1,
                        "name": nm,
                        "sw_type": tn,
                        "type_label": type_label,
                        "is_default_name": is_def,
                        "suggested_name": sug,
                        "is_orphan_sketch": is_orphan,
                        "has_warning": has_warn,
                    })

                return {
                    "part_id": file_path or fname,
                    "file_name": fname,
                    "file_path": fpath or fname,
                    "features": items,
                    "default_name_count": sum(1 for f in items if f["is_default_name"] and not f["is_orphan_sketch"]),
                    "orphan_sketch_count": sum(1 for f in items if f["is_orphan_sketch"]),
                }
            finally:
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))

    @run_in_sta
    def apply_feature_tree_changes(
        self,
        file_path: str,
        renames: Dict[str, str],
        delete_sketches: List[str],
    ) -> Dict[str, Any]:
        """Batch rename features and safely remove unabsorbed orphan sketches inside SolidWorks."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, file_path)
            renamed_cnt = 0
            deleted_cnt = 0
            try:
                del_targets = set(delete_sketches or [])
                ren_map = {}
                for old_k, new_v in (renames or {}).items():
                    cleaned = re.sub(r'[\\/:*?"<>|@\r\n\t]+', "_", str(new_v or "").strip())
                    if cleaned and cleaned != old_k:
                        ren_map[str(old_k)] = cleaned

                feat_objs = []
                existing_names = set()
                feat = sw_get(doc, "FirstFeature")
                guard = 0
                while feat is not None and guard < 2000:
                    guard += 1
                    fw = sw_wrap(feat)
                    nm = str(sw_get(fw, "Name") or "")
                    tn = str(sw_get(fw, "GetTypeName2") or "")
                    if nm:
                        existing_names.add(nm)
                        feat_objs.append((nm, tn, fw))
                    feat = sw_get(fw, "GetNextFeature")

                # 1. Safely delete verified orphan sketches first
                ext = sw_wrap(sw_get(doc, "Extension"))
                for nm, tn, fw in feat_objs:
                    if nm not in del_targets or tn not in ("ProfileFeature", "3DProfileFeature"):
                        continue
                    has_children = False
                    try:
                        ch = sw_get(fw, "GetChildren")
                        if ch and len(ch) > 0:
                            has_children = True
                    except Exception:
                        pass
                    if has_children:
                        continue
                    doc.ClearSelection2(True)
                    if fw.Select2(False, 0):
                        ok_del = False
                        try:
                            ok_del = bool(ext.DeleteSelection2(0))
                        except Exception:
                            ok_del = False
                        if ok_del:
                            deleted_cnt += 1
                            existing_names.discard(nm)

                # 2. Batch rename features avoiding transient name collisions
                for nm, tn, fw in feat_objs:
                    if nm in del_targets or nm not in ren_map:
                        continue
                    target_nm = ren_map[nm]
                    if target_nm in existing_names and target_nm != nm:
                        sfx = 2
                        while f"{target_nm}_{sfx}" in existing_names:
                            sfx += 1
                        target_nm = f"{target_nm}_{sfx}"
                    try:
                        fw.Name = target_nm
                        actual = str(sw_get(fw, "Name") or "")
                        if actual == target_nm:
                            existing_names.discard(nm)
                            existing_names.add(target_nm)
                            renamed_cnt += 1
                    except Exception:
                        continue

                doc.ClearSelection2(True)
                doc.ForceRebuild3(False)
                if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                    self._save_doc_silent(doc)
            finally:
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))

            updated_tree = self.inspect_feature_tree(file_path)
            return {
                "renamed_count": renamed_cnt,
                "deleted_count": deleted_cnt,
                "tree": updated_tree,
            }

    def _revolve_360(self, ft_mgr):
        """Revolve active single-centerline sketch 360 degrees into a solid across SolidWorks 2018-2026+."""
        fn2 = getattr(ft_mgr, "FeatureRevolve2", None)
        if fn2 is not None:
            try:
                res = fn2(
                    True, True, False, False, False, False,
                    0, 0, 2.0 * math.pi, 0.0,
                    False, False, 0.0, 0.0,
                    0, 0.0, 0.0,
                    True, False, True,
                )
                if res is not None:
                    return sw_wrap(res)
            except Exception:
                pass
        fn1 = getattr(ft_mgr, "FeatureRevolve", None)
        if fn1 is not None:
            try:
                res = fn1(2.0 * math.pi, False, 0.0, 0, 0, True, False, True)
                if res is not None:
                    return sw_wrap(res)
            except Exception:
                pass
        return None

    @run_in_sta
    def build_parametric_recipe_part(self, builder_cfg: Dict[str, Any], save_dir: Optional[str] = None) -> Dict[str, Any]:
        """Automatically construct a cleanly-named 3D parametric part in SolidWorks from recipe specs."""
        with com_sta_guard():
            app = self._get_app(allow_launch=True)
            app.Visible = True
            tpl = self._find_part_template(app)
            doc = sw_wrap(app.NewDocument(tpl, 0, 0, 0))
            try:
                doc.SetUserPreferenceIntegerValue(SW_PREF_UNIT_SYSTEM, 0, SW_UNIT_MMGS)
            except Exception:
                pass

            sk_mgr = sw_wrap(sw_get(doc, "SketchManager"))
            ft_mgr = sw_wrap(sw_get(doc, "FeatureManager"))
            kind = str(builder_cfg.get("kind") or "plate")

            if kind == "sphere":
                r_m = max(2.0, float(builder_cfg.get("radius", 30.0))) / 1000.0
                is_hemi = bool(builder_cfg.get("hemisphere", False))
                wall_m = max(0.0, float(builder_cfg.get("wall", 0.0))) / 1000.0
                if wall_m >= r_m * 0.85:
                    wall_m = 0.0

                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterLine(0.0, -r_m * 1.25, 0.0, 0.0, r_m * 1.25, 0.0)
                if is_hemi:
                    mid = r_m * math.cos(math.pi / 4.0)
                    sk_mgr.Create3PointArc(0.0, r_m, 0.0, r_m, 0.0, 0.0, mid, mid, 0.0)
                    if wall_m > 0.0005:
                        ri = r_m - wall_m
                        midi = ri * math.cos(math.pi / 4.0)
                        sk_mgr.Create3PointArc(0.0, ri, 0.0, ri, 0.0, 0.0, midi, midi, 0.0)
                        sk_mgr.CreateLine(0.0, ri, 0.0, 0.0, r_m, 0.0)
                        sk_mgr.CreateLine(ri, 0.0, 0.0, r_m, 0.0, 0.0)
                    else:
                        sk_mgr.CreateLine(0.0, 0.0, 0.0, 0.0, r_m, 0.0)
                        sk_mgr.CreateLine(0.0, 0.0, 0.0, r_m, 0.0, 0.0)
                else:
                    sk_mgr.Create3PointArc(0.0, r_m, 0.0, 0.0, -r_m, 0.0, r_m, 0.0, 0.0)
                    if wall_m > 0.0005:
                        ri = r_m - wall_m
                        sk_mgr.Create3PointArc(0.0, ri, 0.0, 0.0, -ri, 0.0, ri, 0.0, 0.0)
                        sk_mgr.CreateLine(0.0, ri, 0.0, 0.0, r_m, 0.0)
                        sk_mgr.CreateLine(0.0, -r_m, 0.0, 0.0, -ri, 0.0)
                    else:
                        sk_mgr.CreateLine(0.0, -r_m, 0.0, 0.0, r_m, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    try:
                        f1.Name = "01_半球体回转基体" if is_hemi else ("01_空心球壳回转基体" if wall_m > 0 else "01_球体回转基体")
                    except Exception:
                        pass
                file_stem = "RB_参数化半球体" if is_hemi else ("RB_参数化空心球壳" if wall_m > 0 else "RB_参数化圆球体")
                part_cn_name = "参数化半球体" if is_hemi else ("参数化空心球壳" if wall_m > 0 else "参数化圆球体")
                part_no = "RB-GEN-SPH01"
                mat_id = "pla_3dp"

            elif kind == "torus":
                td_m = max(2.0, float(builder_cfg.get("tube_d", 12.0))) / 1000.0
                mr_m = max(td_m * 0.75, float(builder_cfg.get("major_r", 35.0)) / 1000.0)
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterLine(0.0, -mr_m, 0.0, 0.0, mr_m, 0.0)
                sk_mgr.CreateCircleByRadius(mr_m, 0.0, 0.0, td_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    try:
                        f1.Name = "01_圆环回转主基体"
                    except Exception:
                        pass
                file_stem = "RB_参数化圆环体"
                part_cn_name = "参数化圆环体"
                part_no = "RB-GEN-TOR01"
                mat_id = "pla_3dp"

            elif kind == "cone":
                rb_m = max(3.0, float(builder_cfg.get("bottom_r", 25.0))) / 1000.0
                rt_m = max(0.0, float(builder_cfg.get("top_r", 0.0))) / 1000.0
                hc_m = max(5.0, float(builder_cfg.get("height", 45.0))) / 1000.0
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterLine(0.0, -0.005, 0.0, 0.0, hc_m * 1.2, 0.0)
                if rt_m > 0.0005:
                    pts_c = [(0.0, 0.0), (rb_m, 0.0), (rt_m, hc_m), (0.0, hc_m)]
                else:
                    pts_c = [(0.0, 0.0), (rb_m, 0.0), (0.0, hc_m)]
                for i in range(len(pts_c)):
                    x1, y1 = pts_c[i]
                    x2, y2 = pts_c[(i + 1) % len(pts_c)]
                    sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    try:
                        f1.Name = "01_圆台回转主基体" if rt_m > 0.0005 else "01_圆锥回转主基体"
                    except Exception:
                        pass
                file_stem = "RB_参数化圆台体" if rt_m > 0.0005 else "RB_参数化圆锥体"
                part_cn_name = "参数化圆台" if rt_m > 0.0005 else "参数化圆锥"
                part_no = "RB-GEN-CON01"
                mat_id = "al_6061"

            elif kind == "cylinder":
                od_m = max(4.0, float(builder_cfg.get("outer_d", 40.0))) / 1000.0
                id_m = max(0.0, float(builder_cfg.get("inner_d", 0.0))) / 1000.0
                hc_m = max(2.0, float(builder_cfg.get("height", 60.0))) / 1000.0
                if id_m >= od_m * 0.94:
                    id_m = 0.0
                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, od_m / 2.0)
                if id_m > 0.0005:
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, id_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, hc_m / 2.0, hc_m / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_空心圆管基体" if id_m > 0.0005 else "01_实心圆柱基体"
                    except Exception:
                        pass
                file_stem = "RB_参数化空心圆管" if id_m > 0.0005 else "RB_参数化圆柱体"
                part_cn_name = "参数化空心圆管" if id_m > 0.0005 else "参数化圆柱体"
                part_no = "RB-GEN-CYL01"
                mat_id = "al_6061"

            elif kind == "cube":
                a_m = max(4.0, float(builder_cfg.get("side", 40.0))) / 1000.0
                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, a_m / 2.0, a_m / 2.0, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, a_m / 2.0, a_m / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_正方体主基体"
                    except Exception:
                        pass
                file_stem = "RB_参数化正方体"
                part_cn_name = "参数化正方体"
                part_no = "RB-GEN-CUB01"
                mat_id = "al_6061"

            elif kind == "polygon":
                sides = max(3, min(24, int(builder_cfg.get("sides", 6))))
                af_m = max(6.0, float(builder_cfg.get("across_flats", 30.0))) / 1000.0
                hp_m = max(2.0, float(builder_cfg.get("height", 16.0))) / 1000.0
                bd_m = max(0.0, float(builder_cfg.get("bore_d", 0.0))) / 1000.0
                r_circ = (af_m / 2.0) / math.cos(math.pi / sides)
                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                poly_pts = [
                    (r_circ * math.cos(2.0 * math.pi * i / sides), r_circ * math.sin(2.0 * math.pi * i / sides))
                    for i in range(sides)
                ]
                for i in range(sides):
                    x1, y1 = poly_pts[i]
                    x2, y2 = poly_pts[(i + 1) % sides]
                    sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)
                if 0.001 < bd_m < af_m * 0.88:
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bd_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, hp_m / 2.0, hp_m / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = f"01_正{sides}棱柱基体"
                    except Exception:
                        pass
                file_stem = f"RB_参数化正{sides}棱柱"
                part_cn_name = f"参数化正{sides}棱柱"
                part_no = "RB-GEN-HEX01"
                mat_id = "steel_45"

            elif kind == "step_shaft":
                tl_m = max(30.0, float(builder_cfg.get("total_length", 85.0))) / 1000.0
                md_m = max(10.0, float(builder_cfg.get("mid_d", 22.0))) / 1000.0
                ed_m = min(md_m * 0.82, max(6.0, float(builder_cfg.get("end_d", 14.0))) / 1000.0)
                s1 = tl_m * 0.28
                s2 = tl_m * 0.72
                rm, re_r = md_m / 2.0, ed_m / 2.0
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterLine(-0.005, 0.0, 0.0, tl_m + 0.005, 0.0, 0.0)
                s_pts = [
                    (0.0, 0.0), (0.0, re_r), (s1, re_r), (s1, rm),
                    (s2, rm), (s2, re_r), (tl_m, re_r), (tl_m, 0.0),
                ]
                for i in range(len(s_pts)):
                    x1, y1 = s_pts[i]
                    x2, y2 = s_pts[(i + 1) % len(s_pts)]
                    sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    try:
                        f1.Name = "01_阶梯轴回转主基体"
                    except Exception:
                        pass
                file_stem = "RB_参数化阶梯传动轴"
                part_cn_name = "参数化阶梯传动轴"
                part_no = "RB-GEN-SHF01"
                mat_id = "steel_45"

            elif kind == "swept_pipe":
                od_m = max(6.0, float(builder_cfg.get("pipe_od", 24.0))) / 1000.0
                br_m = max(od_m * 1.1, float(builder_cfg.get("bend_r", 40.0)) / 1000.0)
                wall_m = min(od_m * 0.35, max(1.0, float(builder_cfg.get("wall", 2.0))) / 1000.0)
                leg_m = br_m * 0.85
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateLine(0.0, 0.0, 0.0, 0.0, leg_m, 0.0)
                mid_x = br_m * (1.0 - math.cos(math.pi / 4.0))
                mid_y = leg_m + br_m * math.sin(math.pi / 4.0)
                sk_mgr.Create3PointArc(0.0, leg_m, 0.0, br_m, leg_m + br_m, 0.0, mid_x, mid_y, 0.0)
                sk_mgr.CreateLine(br_m, leg_m + br_m, 0.0, br_m + leg_m, leg_m + br_m, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                # Last feature is the path sketch; select with Mark=4 for sweep path
                path_feat = None
                feat = sw_get(doc, "FirstFeature")
                while feat is not None:
                    fw = sw_wrap(feat)
                    if str(sw_get(fw, "GetTypeName2") or "") == "ProfileFeature":
                        path_feat = fw
                    feat = sw_get(fw, "GetNextFeature")
                if path_feat is not None:
                    doc.ClearSelection2(True)
                    path_feat.Select2(False, 4)
                    fn_sw4 = getattr(ft_mgr, "InsertProtrusionSwept4", None)
                    if fn_sw4 is not None:
                        f1 = fn_sw4(
                            False, False, 0, False, False, 0, 0,
                            True, wall_m, 0.0, 0, 0,
                            True, True, True, 0.0, True,
                            True, od_m, 0,
                        )
                        if f1 is not None:
                            try:
                                sw_wrap(f1).Name = "01_90度弯管扫描基体"
                            except Exception:
                                pass
                file_stem = "RB_90度扫描弯管"
                part_cn_name = "90度扫描弯管"
                part_no = "RB-GEN-SWP01"
                mat_id = "sus_304"

            elif kind in ("u_channel", "t_bracket"):
                L_m = max(25.0, float(builder_cfg.get("length", 80.0))) / 1000.0
                W_m = max(20.0, float(builder_cfg.get("width", 50.0))) / 1000.0
                H_m = max(20.0, float(builder_cfg.get("height", 40.0))) / 1000.0
                T_m = min(min(W_m, H_m) * 0.32, max(2.5, float(builder_cfg.get("thickness", 6.0))) / 1000.0)
                self._select_ref_plane(doc, 2)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                if kind == "u_channel":
                    hw = W_m / 2.0
                    iw = hw - T_m
                    ut_pts = [
                        (-hw, 0.0), (hw, 0.0), (hw, H_m), (iw, H_m),
                        (iw, T_m), (-iw, T_m), (-iw, H_m), (-hw, H_m),
                    ]
                else:
                    hw = W_m / 2.0
                    ht = T_m / 2.0
                    ut_pts = [
                        (-hw, 0.0), (hw, 0.0), (hw, T_m), (ht, T_m),
                        (ht, H_m), (-ht, H_m), (-ht, T_m), (-hw, T_m),
                    ]
                for i in range(len(ut_pts)):
                    x1, y1 = ut_pts[i]
                    x2, y2 = ut_pts[(i + 1) % len(ut_pts)]
                    sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, L_m / 2.0, L_m / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_U型槽基体" if kind == "u_channel" else "01_T型支架基体"
                    except Exception:
                        pass
                file_stem = "RB_U型凹槽构件" if kind == "u_channel" else "RB_T型结构支架"
                part_cn_name = "U型凹槽构件" if kind == "u_channel" else "T型结构支架"
                part_no = "RB-GEN-PRO01"
                mat_id = "al_6061"

            elif kind == "flange":
                od_m = max(24.0, float(builder_cfg.get("flange_od", 90.0))) / 1000.0
                ft_m = max(3.0, float(builder_cfg.get("flange_t", 8.0))) / 1000.0
                bod_m = min(od_m * 0.72, max(14.0, float(builder_cfg.get("boss_od", 44.0))) / 1000.0)
                th_m = max(ft_m + 0.006, float(builder_cfg.get("total_h", 32.0)) / 1000.0)
                bid_m = min(bod_m * 0.72, max(6.0, float(builder_cfg.get("bore_id", 20.0))) / 1000.0)
                hd_m = max(2.2, float(builder_cfg.get("hole_d", 5.5))) / 1000.0
                h_cnt = max(3, min(12, int(builder_cfg.get("hole_count", 6))))

                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, od_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    True, False, False, 0, 0, ft_m, 0.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_圆形法兰底盘"
                    except Exception:
                        pass

                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bod_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f2 = ft_mgr.FeatureExtrusion2(
                    True, False, False, 0, 0, th_m, 0.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f2 is not None:
                    try:
                        sw_wrap(f2).Name = "02_中心导向凸台"
                    except Exception:
                        pass

                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bid_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f3 = self._cut_through_all_both(ft_mgr)
                if f3 is not None:
                    try:
                        f3.Name = "03_中心贯穿内孔"
                    except Exception:
                        pass

                pcd_r = (od_m / 2.0 + bod_m / 2.0) / 2.0
                if pcd_r - hd_m / 2.0 > bod_m / 2.0 + 0.001:
                    self._select_ref_plane(doc, 1)
                    sk_mgr.InsertSketch(True)
                    sk_mgr.AddToDB = True
                    for idx_h in range(h_cnt):
                        ang = 2.0 * math.pi * idx_h / h_cnt
                        sk_mgr.CreateCircleByRadius(pcd_r * math.cos(ang), pcd_r * math.sin(ang), 0.0, hd_m / 2.0)
                    sk_mgr.AddToDB = False
                    sk_mgr.InsertSketch(True)
                    f4 = self._cut_through_all_both(ft_mgr)
                    if f4 is not None:
                        try:
                            f4.Name = "04_圆周均布安装孔"
                        except Exception:
                            pass

                file_stem = "RB_圆周均布孔法兰轴套"
                part_cn_name = "圆周均布孔法兰轴套"
                part_no = "RB-GEN-FLG01"
                mat_id = "al_6061"

            elif kind == "l_bracket":
                L_m = max(30.0, float(builder_cfg.get("length", 70.0))) / 1000.0
                W_m = max(24.0, float(builder_cfg.get("width", 50.0))) / 1000.0
                H_m = max(25.0, float(builder_cfg.get("height", 55.0))) / 1000.0
                T_m = min(min(L_m, H_m) * 0.35, max(3.0, float(builder_cfg.get("thickness", 6.0))) / 1000.0)

                self._select_ref_plane(doc, 2)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                pts = [
                    (0.0, 0.0), (L_m, 0.0), (L_m, T_m),
                    (T_m, T_m), (T_m, H_m), (0.0, H_m),
                ]
                for i in range(len(pts)):
                    x1, y1 = pts[i]
                    x2, y2 = pts[(i + 1) % len(pts)]
                    sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, W_m / 2.0, W_m / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_L型支架主基体"
                    except Exception:
                        pass

                rib_t = max(0.003, T_m * 0.8)
                ov = 0.0005
                self._select_ref_plane(doc, 2)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                r_pts = [
                    (T_m - ov, T_m - ov),
                    (L_m * 0.62, T_m - ov),
                    (T_m - ov, H_m * 0.62),
                ]
                for i in range(3):
                    x1, y1 = r_pts[i]
                    x2, y2 = r_pts[(i + 1) % 3]
                    sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f2 = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, rib_t / 2.0, rib_t / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f2 is not None:
                    try:
                        sw_wrap(f2).Name = "02_中央三角加强筋"
                    except Exception:
                        pass

                file_stem = "RB_L型带加强筋支架"
                part_cn_name = "L型带加强筋电机支架"
                part_no = "RB-GEN-LBR01"
                mat_id = "al_6061"

            elif kind == "hollow_box":
                L_m = max(30.0, float(builder_cfg.get("length", 90.0))) / 1000.0
                W_m = max(24.0, float(builder_cfg.get("width", 65.0))) / 1000.0
                H_m = max(15.0, float(builder_cfg.get("height", 35.0))) / 1000.0
                wall_m = min(min(L_m, W_m) * 0.2, max(1.5, float(builder_cfg.get("wall", 2.5))) / 1000.0)

                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, L_m / 2.0, W_m / 2.0, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    True, False, False, 0, 0, wall_m, 0.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_外壳底板基体"
                    except Exception:
                        pass

                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, L_m / 2.0, W_m / 2.0, 0.0)
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, L_m / 2.0 - wall_m, W_m / 2.0 - wall_m, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f2 = ft_mgr.FeatureExtrusion2(
                    True, False, False, 0, 0, H_m, 0.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f2 is not None:
                    try:
                        sw_wrap(f2).Name = "02_四周薄壁侧墙"
                    except Exception:
                        pass

                file_stem = "RB_薄壁电子外壳盒"
                part_cn_name = "薄壁电子外壳盒"
                part_no = "RB-GEN-BOX01"
                mat_id = "petg_3dp"

            else:
                L_m = max(30.0, float(builder_cfg.get("length", 100.0))) / 1000.0
                W_m = max(24.0, float(builder_cfg.get("width", 60.0))) / 1000.0
                T_m = max(2.0, float(builder_cfg.get("thickness", 8.0))) / 1000.0
                bore_m = max(0.0, float(builder_cfg.get("center_bore", 28.0))) / 1000.0
                hd_m = max(0.0, float(builder_cfg.get("hole_d", 4.5))) / 1000.0

                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, L_m / 2.0, W_m / 2.0, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                f1 = ft_mgr.FeatureExtrusion2(
                    True, False, False, 0, 0, T_m, 0.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )
                if f1 is not None:
                    try:
                        sw_wrap(f1).Name = "01_安装底板基体"
                    except Exception:
                        pass

                if 0.003 < bore_m < min(L_m, W_m) * 0.72:
                    self._select_ref_plane(doc, 1)
                    sk_mgr.InsertSketch(True)
                    sk_mgr.AddToDB = True
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bore_m / 2.0)
                    sk_mgr.AddToDB = False
                    sk_mgr.InsertSketch(True)
                    f2 = self._cut_through_all_both(ft_mgr)
                    if f2 is not None:
                        try:
                            f2.Name = "02_中心大孔切除"
                        except Exception:
                            pass

                if 0.0018 <= hd_m < min(L_m, W_m) * 0.25:
                    margin_m = max(hd_m * 1.8, 0.008)
                    hx = max(hd_m, L_m / 2.0 - margin_m)
                    hy = max(hd_m, W_m / 2.0 - margin_m)
                    self._select_ref_plane(doc, 1)
                    sk_mgr.InsertSketch(True)
                    sk_mgr.AddToDB = True
                    for sx in (-1.0, 1.0):
                        for sy in (-1.0, 1.0):
                            sk_mgr.CreateCircleByRadius(sx * hx, sy * hy, 0.0, hd_m / 2.0)
                    sk_mgr.AddToDB = False
                    sk_mgr.InsertSketch(True)
                    f3 = self._cut_through_all_both(ft_mgr)
                    if f3 is not None:
                        try:
                            f3.Name = "03_四角安装孔系"
                        except Exception:
                            pass

                file_stem = "RB_四角孔安装底板"
                part_cn_name = "四角孔安装底板"
                part_no = "RB-GEN-PLT01"
                mat_id = "al_6061"

            mat_preset = next((m for m in COMMON_MATERIALS if m["id"] == mat_id), COMMON_MATERIALS[0])
            for cand in mat_preset.get("sw_names", []):
                try:
                    doc.SetMaterialPropertyName2("", mat_preset["sw_db"], cand)
                    db_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
                    if str(doc.GetMaterialPropertyName2("", db_var) or "").strip():
                        break
                except Exception:
                    continue

            self._set_custom_prop(doc, "图号", part_no)
            self._set_custom_prop(doc, "代号", part_no)
            self._set_custom_prop(doc, "名称", part_cn_name)
            self._set_custom_prop(doc, "材料", mat_preset["custom_display"])
            self._set_custom_prop(doc, "工艺", mat_preset["default_process"])
            self._set_custom_prop(doc, "备注", "Rockbell 建模向导自动生成")

            doc.ClearSelection2(True)
            doc.ForceRebuild3(False)
            try:
                doc.ShowNamedView2("", 7)
            except Exception:
                pass
            try:
                doc.ViewZoomtofit2()
            except Exception:
                pass

            saved_path = ""
            if save_dir:
                os.makedirs(save_dir, exist_ok=True)
                saved_path = os.path.join(save_dir, f"{file_stem}.SLDPRT")
                for old_t in (f"{file_stem}.SLDPRT", file_stem):
                    if str(sw_get(doc, "GetTitle") or "") != old_t:
                        try:
                            app.CloseDoc(old_t)
                        except Exception:
                            pass
                if os.path.exists(saved_path):
                    try:
                        os.remove(saved_path)
                    except OSError:
                        pass
                ext = sw_wrap(sw_get(doc, "Extension"))
                null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
                errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                try:
                    ext.SaveAs3(saved_path, 0, 1, null_disp, null_disp, errs, warns)
                except Exception:
                    doc.SaveAs(saved_path)

            final_title = str(sw_get(doc, "GetTitle") or f"{file_stem}.SLDPRT")
            try:
                act_errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                app.ActivateDoc3(final_title, False, 0, act_errs)
                doc.ShowNamedView2("", 7)
                doc.ViewZoomtofit2()
            except Exception:
                pass

            return {
                "title": final_title,
                "path": saved_path,
                "kind": kind,
            }

    def _ensure_addin_built_and_hkcu_registered(self, repo_root: str) -> str:
        """Compile C# Task Pane add-in offline with built-in .NET csc.exe and register in HKCU (no admin required)."""
        if os.name != "nt":
            raise SWBridgeError("SolidWorks 内嵌任务窗格插件仅支持 Windows 系统。")
        addin_dir = os.path.join(repo_root, "addin")
        ps_script = os.path.join(addin_dir, "manage_addin.ps1")
        cur_dll_txt = os.path.join(addin_dir, "bin", "current_dll.txt")

        subprocess.check_call(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_script, "-Action", "Build", "-NoPause"],
            cwd=repo_root,
        )
        dll_path = ""
        if os.path.exists(cur_dll_txt):
            with open(cur_dll_txt, "r", encoding="utf-8", errors="ignore") as f_ptr:
                dll_path = f_ptr.read().strip()
        if not dll_path or not os.path.exists(dll_path):
            raise SWBridgeError("离线编译内嵌插件失败，未找到生成的任务窗格 DLL")

        regasm = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\RegAsm.exe"
        if not os.path.exists(regasm):
            raise SWBridgeError(f"未找到系统自带 .NET RegAsm 工具：{regasm}")

        with tempfile.NamedTemporaryFile(suffix=".reg", delete=False) as tf:
            raw_reg = tf.name
        hkcu_reg = raw_reg + ".hkcu.reg"
        try:
            subprocess.check_call([regasm, dll_path, "/codebase", f"/regfile:{raw_reg}", "/nologo"])
            with open(raw_reg, "r", encoding="utf-8", errors="ignore") as f_in:
                reg_txt = f_in.read()
            hkcu_txt = reg_txt.replace("HKEY_CLASSES_ROOT\\", "HKEY_CURRENT_USER\\Software\\Classes\\")
            with open(hkcu_reg, "w", encoding="utf-8") as f_out:
                f_out.write(hkcu_txt)
            subprocess.check_call(["reg.exe", "import", hkcu_reg])
        finally:
            for tmp_p in (raw_reg, hkcu_reg):
                if os.path.exists(tmp_p):
                    try:
                        os.remove(tmp_p)
                    except OSError:
                        pass
        return dll_path

    @run_in_sta
    def mount_internal_taskpane(self, repo_root: str, allow_launch: bool = True) -> Dict[str, Any]:
        """Hot-load Rockbell native Task Pane right inside SolidWorks without requiring Admin or SW restart."""
        dll_path = self._ensure_addin_built_and_hkcu_registered(repo_root)
        bin_dir = os.path.dirname(dll_path)
        with com_sta_guard():
            app = self._get_app(allow_launch=allow_launch)
            app.Visible = True
            # Unload any older RockbellTaskpane*.dll first so hot-reloads replace the tab cleanly without duplicate icons
            if os.path.isdir(bin_dir):
                for fn in os.listdir(bin_dir):
                    if fn.lower().endswith(".dll") and os.path.abspath(os.path.join(bin_dir, fn)) != os.path.abspath(dll_path):
                        try:
                            app.UnloadAddIn(os.path.join(bin_dir, fn))
                        except Exception:
                            pass
            code = int(app.LoadAddIn(dll_path) or 0)
            if code not in (0, 2):
                raise SWBridgeError(f"SolidWorks LoadAddIn 返回状态码 {code}")
            return {
                "loaded": True,
                "already_loaded": (code == 2),
                "code": code,
                "dll_path": dll_path,
            }

    def _count_user_solid_features(self, doc) -> List[Tuple[str, str, Any]]:
        """Return list of (name, sw_type, wrapped_feat) for non-system 3D solid/cut features in chronological order."""
        out = []
        feat = sw_get(doc, "FirstFeature")
        guard = 0
        while feat is not None and guard < 2000:
            guard += 1
            fw = sw_wrap(feat)
            tn = str(sw_get(fw, "GetTypeName2") or "")
            nm = str(sw_get(fw, "Name") or "")
            feat = sw_get(fw, "GetNextFeature")
            if not nm or tn in _SKIP_SYSTEM_FEAT_TYPES or tn.endswith("Folder"):
                continue
            if tn in ("ProfileFeature", "3DProfileFeature"):
                continue
            out.append((nm, tn, fw))
        return out

    def _get_true_solid_box_and_edges(self, doc):
        """Extract exact 3D solid bounding box (ignoring sketch/plane bloat) and classified IEdge list."""
        bodies = []
        try:
            bodies = doc.GetBodies2(0, True) or []
        except Exception:
            bodies = []

        b_xmin, b_ymin, b_zmin = 1e9, 1e9, 1e9
        b_xmax, b_ymax, b_zmax = -1e9, -1e9, -1e9
        v_xs, v_ys, v_zs = [], [], []
        edge_records = []

        for bd_raw in bodies:
            bd = sw_wrap(bd_raw)
            try:
                bb = sw_get(bd, "GetBodyBox")
                if bb and len(bb) == 6:
                    b_xmin = min(b_xmin, float(bb[0]))
                    b_ymin = min(b_ymin, float(bb[1]))
                    b_zmin = min(b_zmin, float(bb[2]))
                    b_xmax = max(b_xmax, float(bb[3]))
                    b_ymax = max(b_ymax, float(bb[4]))
                    b_zmax = max(b_zmax, float(bb[5]))
            except Exception:
                pass

            for ed_raw in (sw_get(bd, "GetEdges") or []):
                ed = sw_wrap(ed_raw)
                v1 = sw_get(ed, "GetStartVertex")
                v2 = sw_get(ed, "GetEndVertex")
                if v1 is not None and v2 is not None:
                    try:
                        p1 = tuple(float(c) for c in sw_get(sw_wrap(v1), "GetPoint"))
                        p2 = tuple(float(c) for c in sw_get(sw_wrap(v2), "GetPoint"))
                        v_xs.extend([p1[0], p2[0]])
                        v_ys.extend([p1[1], p2[1]])
                        v_zs.extend([p1[2], p2[2]])
                        edge_records.append({"edge": ed, "is_circle": False, "p1": p1, "p2": p2, "center": None, "radius": 0.0})
                        continue
                    except Exception:
                        pass
                # Closed circular/periodic edge (e.g. hole rim or cylinder cap)
                c_center = None
                c_rad = 0.0
                try:
                    curve = sw_wrap(sw_get(ed, "GetCurve"))
                    cp = sw_get(curve, "CircleParams")
                    if cp and len(cp) >= 7:
                        c_center = (float(cp[0]), float(cp[1]), float(cp[2]))
                        c_rad = abs(float(cp[6]))
                except Exception:
                    pass
                edge_records.append({"edge": ed, "is_circle": True, "p1": None, "p2": None, "center": c_center, "radius": c_rad})

        if b_xmin < b_xmax:
            # Prefer GetBodyBox when available, refined by exact vertex bounds if pure polyhedral
            if v_xs and not any(r["is_circle"] for r in edge_records):
                box6 = (min(v_xs), min(v_ys), min(v_zs), max(v_xs), max(v_ys), max(v_zs))
            else:
                box6 = (b_xmin, b_ymin, b_zmin, b_xmax, b_ymax, b_zmax)
        elif v_xs:
            box6 = (min(v_xs), min(v_ys), min(v_zs), max(v_xs), max(v_ys), max(v_zs))
        else:
            box6 = (-0.03, -0.03, -0.03, 0.03, 0.03, 0.03)
        return bodies, box6, edge_records

    def _pick_target_edges(self, edge_records: list, box6: tuple, edge_target: str, size_m: float) -> list:
        """Select geometric IEdge objects matching 'four_corners', 'hole_edges', 'top_outer', 'bottom_outer', or 'smart_outer'."""
        xmin, ymin, zmin, xmax, ymax, zmax = box6
        spans = [max(1e-4, xmax - xmin), max(1e-4, ymax - ymin), max(1e-4, zmax - zmin)]
        mins = [xmin, ymin, zmin]
        maxs = [xmax, ymax, zmax]
        tol = max(0.0008, min(spans) * 0.05)

        # Determine thickness axis vs planform axes (prefer Y=1 unless X or Z is clearly thinner)
        thin_ax = min((0, 1, 2), key=lambda a: spans[a] * (0.92 if a == 1 else 1.0))
        u_ax, v_ax = [a for a in (0, 1, 2) if a != thin_ax]

        def find_four_corners():
            out = []
            for r in edge_records:
                if r["is_circle"] or r["p1"] is None:
                    continue
                p1, p2 = r["p1"], r["p2"]
                if abs(p1[u_ax] - p2[u_ax]) < 1e-4 and abs(p1[v_ax] - p2[v_ax]) < 1e-4:
                    on_u = abs(p1[u_ax] - mins[u_ax]) < tol or abs(p1[u_ax] - maxs[u_ax]) < tol
                    on_v = abs(p1[v_ax] - mins[v_ax]) < tol or abs(p1[v_ax] - maxs[v_ax]) < tol
                    if on_u and on_v:
                        out.append(r["edge"])
            return out

        def find_hole_edges():
            max_outer_r = max(spans) * 0.42
            out = []
            for r in edge_records:
                if r["is_circle"] and 0.0004 < r["radius"] < max_outer_r:
                    out.append(r["edge"])
            return out

        def find_face_perimeter(target_y: float):
            out = []
            max_outer_r = max(spans[0], spans[2]) * 0.42
            for r in edge_records:
                if r["is_circle"]:
                    c = r["center"]
                    if c and abs(c[1] - target_y) < tol and r["radius"] >= max_outer_r * 0.8:
                        out.append(r["edge"])
                elif r["p1"] is not None:
                    p1, p2 = r["p1"], r["p2"]
                    if abs(p1[1] - target_y) < tol and abs(p2[1] - target_y) < tol:
                        on_perim = (
                            abs(p1[0] - xmin) < tol or abs(p1[0] - xmax) < tol
                            or abs(p1[2] - zmin) < tol or abs(p1[2] - zmax) < tol
                        )
                        if on_perim:
                            out.append(r["edge"])
            return out

        if edge_target == "four_corners":
            picked = find_four_corners()
            if picked:
                return picked
        if edge_target == "hole_edges":
            picked = find_hole_edges()
            if picked:
                return picked
        if edge_target == "top_outer":
            picked = find_face_perimeter(ymax)
            if picked:
                return picked
        if edge_target == "bottom_outer":
            picked = find_face_perimeter(ymin)
            if picked:
                return picked
        if edge_target == "smart_outer" and (size_m * 2.0 >= min(spans) * 0.85):
            # Large radius on a thin plate -> round the 4 outer corners so 2*R > thickness never fails!
            picked = find_four_corners()
            if picked:
                return picked

        # Fallback: top + bottom outer perimeter edges, or all non-hole edges
        combined = find_face_perimeter(ymax) + find_face_perimeter(ymin)
        if combined:
            return combined
        corners = find_four_corners()
        if corners:
            return corners
        return [r["edge"] for r in edge_records[:12]]

    @run_in_sta
    def append_feature_to_active_part(self, op_cfg: Dict[str, Any]) -> Dict[str, Any]:
        """Stack an incremental Step 2 / Step 3 feature directly onto the currently open SolidWorks Part!"""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            app.Visible = True
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                raise SWBridgeError("当前 SolidWorks 没有打开任何零件！请先点『新建零件画出』完成第 1 步基体，再点『在当前模型上叠加』。")
            doc = sw_wrap(raw_doc)
            if int(sw_get(doc, "GetType") or SW_DOC_PART) != SW_DOC_PART:
                raise SWBridgeError("连续叠加特征仅支持在单个『零件 (.SLDPRT)』窗口中进行，请先激活零件窗口。")

            # Exit any open interactive sketch first so programmatic sketching starts cleanly
            sk_mgr = sw_wrap(sw_get(doc, "SketchManager"))
            try:
                if sw_get(sk_mgr, "ActiveSketch") is not None:
                    sk_mgr.InsertSketch(True)
            except Exception:
                pass
            doc.ClearSelection2(True)

            # Read exact 3D solid body bounding box & edges (immune to sketch/plane box inflation)
            bodies, box6, edge_records = self._get_true_solid_box_and_edges(doc)
            xmin, ymin, zmin, xmax, ymax, zmax = box6
            cx, cy, cz = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0, (zmin + zmax) / 2.0
            span_x, span_y, span_z = max(0.004, xmax - xmin), max(0.004, ymax - ymin), max(0.004, zmax - zmin)

            existing_feats = self._count_user_solid_features(doc)
            next_idx = len(existing_feats) + 1
            ft_mgr = sw_wrap(sw_get(doc, "FeatureManager"))
            op = str(op_cfg.get("op") or "cut_hole")
            created_feat = None
            feat_label = "追加结构特征"

            if op == "add_fillet":
                r_mm = max(0.3, float(op_cfg.get("radius", 5.0)))
                r_m = r_mm / 1000.0
                target_kind = str(op_cfg.get("edge_target") or "smart_outer")
                target_edges = self._pick_target_edges(edge_records, box6, target_kind, r_m)
                if not target_edges:
                    raise SWBridgeError("当前零件上没有找到可倒圆角的棱边（如纯圆球体无棱边）。")
                doc.ClearSelection2(True)
                for idx_e, ed in enumerate(target_edges):
                    ed.Select2(idx_e > 0, 1)
                empty_arr = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [])
                fn_fil3 = getattr(ft_mgr, "FeatureFillet3", None)
                if fn_fil3 is not None:
                    try:
                        created_feat = fn_fil3(
                            195, r_m, r_m, 0.0, 0, 0, 0,
                            empty_arr, empty_arr, empty_arr, empty_arr, empty_arr, empty_arr, empty_arr,
                        )
                    except Exception:
                        created_feat = None
                if created_feat is None:
                    doc.ClearSelection2(True)
                    for idx_e, ed in enumerate(target_edges):
                        ed.Select2(idx_e > 0, 0)
                    try:
                        doc.FeatureFillet(r_m, False, False, False, 0)
                    except Exception:
                        pass
                    after_f = self._count_user_solid_features(doc)
                    if len(after_f) > len(existing_feats):
                        created_feat = after_f[-1][2]
                feat_label = f"四角圆角R{r_mm:g}" if target_kind == "four_corners" else f"边缘圆角R{r_mm:g}"

            elif op == "add_chamfer":
                w_mm = max(0.2, float(op_cfg.get("width", 2.0)))
                w_m = w_mm / 1000.0
                target_kind = str(op_cfg.get("edge_target") or "smart_outer")
                target_edges = self._pick_target_edges(edge_records, box6, target_kind, w_m)
                if not target_edges:
                    raise SWBridgeError("当前零件上没有找到可倒角的棱边。")
                doc.ClearSelection2(True)
                for idx_e, ed in enumerate(target_edges):
                    ed.Select2(idx_e > 0, 4)
                fn_ch = getattr(ft_mgr, "InsertFeatureChamfer", None)
                if fn_ch is not None:
                    for ch_opts, ch_type in ((1, 1), (1, 2), (0, 1)):
                        try:
                            created_feat = fn_ch(ch_opts, ch_type, w_m, math.pi / 4.0, w_m, 0.0, 0.0, 0.0)
                            if created_feat is not None:
                                break
                        except Exception:
                            created_feat = None
                if created_feat is None:
                    doc.ClearSelection2(True)
                    for idx_e, ed in enumerate(target_edges):
                        ed.Select2(idx_e > 0, 0)
                    try:
                        doc.FeatureChamfer(w_m, math.pi / 4.0, False)
                    except Exception:
                        pass
                    after_f = self._count_user_solid_features(doc)
                    if len(after_f) > len(existing_feats):
                        created_feat = after_f[-1][2]
                feat_label = f"棱边倒角C{w_mm:g}"

            elif op == "add_shell":
                w_mm = max(0.5, float(op_cfg.get("wall", 2.5)))
                w_m = w_mm / 1000.0
                open_face = str(op_cfg.get("open_face") or "top")
                doc.ClearSelection2(True)
                if open_face != "none" and bodies:
                    best_face = None
                    best_score = -1e9
                    for bd_raw in bodies:
                        for fc_raw in (sw_get(sw_wrap(bd_raw), "GetFaces") or []):
                            fc = sw_wrap(fc_raw)
                            try:
                                fb = sw_get(fc, "GetBox")
                                if not fb or len(fb) != 6:
                                    continue
                                f_cy = (float(fb[1]) + float(fb[4])) / 2.0
                                area = float(sw_get(fc, "GetArea") or 0.0)
                                sc = (-f_cy if open_face == "bottom" else f_cy) * 100.0 + area
                                if sc > best_score:
                                    best_score = sc
                                    best_face = fc
                            except Exception:
                                continue
                    if best_face is not None:
                        best_face.Select2(False, 1)
                try:
                    doc.InsertFeatureShell(w_m, False)
                except Exception:
                    pass
                after_f = self._count_user_solid_features(doc)
                if len(after_f) > len(existing_feats):
                    created_feat = after_f[-1][2]
                feat_label = f"薄壁抽壳{w_mm:g}mm"

            elif op == "cut_hole":
                hd_m = max(1.0, float(op_cfg.get("hole_d", 16.0))) / 1000.0
                depth_m = max(0.0, float(op_cfg.get("depth", 0.0))) / 1000.0
                axis = str(op_cfg.get("axis") or "y")
                ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
                oy_m = float(op_cfg.get("off_y", 0.0)) / 1000.0

                if depth_m > 0.0005 and axis == "y" and abs(ox_m) < 1e-5 and abs(oy_m) < 1e-5:
                    # Coaxial blind top bore via Front-plane revolved cut from ymax downward by depth_m
                    self._select_ref_plane(doc, 0)
                    sk_mgr.InsertSketch(True)
                    sk_mgr.AddToDB = True
                    sk_mgr.CreateCenterLine(cx, ymin - 0.01, 0.0, cx, ymax + 0.01, 0.0)
                    r_h = hd_m / 2.0
                    y_bot = max(ymin + 0.001, ymax - depth_m)
                    y_top = ymax + 0.002
                    pts_bh = [(cx, y_bot), (cx + r_h, y_bot), (cx + r_h, y_top), (cx, y_top)]
                    for i in range(4):
                        sk_mgr.CreateLine(pts_bh[i][0], pts_bh[i][1], 0.0, pts_bh[(i + 1) % 4][0], pts_bh[(i + 1) % 4][1], 0.0)
                    sk_mgr.AddToDB = False
                    sk_mgr.InsertSketch(True)
                    fn_rc = getattr(ft_mgr, "FeatureRevolve2", None)
                    if fn_rc is not None:
                        created_feat = fn_rc(
                            True, True, False, True, False, False,
                            0, 0, 2.0 * math.pi, 0.0,
                            False, False, 0.0, 0.0,
                            0, 0.0, 0.0,
                            True, False, True,
                        )
                    feat_label = "顶部盲孔切除"
                else:
                    plane_idx = 0 if axis == "z" else (2 if axis == "x" else 1)
                    self._select_ref_plane(doc, plane_idx)
                    sk_mgr.InsertSketch(True)
                    sk_mgr.AddToDB = True
                    sk_mgr.CreateCircleByRadius(ox_m, oy_m, 0.0, hd_m / 2.0)
                    sk_mgr.AddToDB = False
                    sk_mgr.InsertSketch(True)
                    created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = "贯穿圆孔切除"

            elif op == "cut_bolt_circle":
                hd_m = max(1.2, float(op_cfg.get("hole_d", 5.0))) / 1000.0
                cnt = max(3, min(24, int(op_cfg.get("count", 6))))
                pcd_in = float(op_cfg.get("pcd", 0.0)) / 1000.0
                pcd_r = (pcd_in / 2.0) if pcd_in > hd_m * 1.5 else (min(span_x, span_z) * 0.32)
                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                for i in range(cnt):
                    ang = 2.0 * math.pi * i / cnt
                    sk_mgr.CreateCircleByRadius(cx + pcd_r * math.cos(ang), -cz + pcd_r * math.sin(ang), 0.0, hd_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = f"圆周{cnt}孔切除"

            elif op == "cut_corner_holes":
                hd_m = max(1.2, float(op_cfg.get("hole_d", 4.5))) / 1000.0
                margin = max(hd_m * 1.8, min(span_x, span_z) * 0.16)
                dx = max(hd_m, span_x / 2.0 - margin)
                dz = max(hd_m, span_z / 2.0 - margin)
                self._select_ref_plane(doc, 1)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                for sx in (-1.0, 1.0):
                    for sz in (-1.0, 1.0):
                        sk_mgr.CreateCircleByRadius(cx + sx * dx, -cz + sz * dz, 0.0, hd_m / 2.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "四角对称孔切除"

            elif op == "cut_rect_slot":
                rl_m = max(2.0, float(op_cfg.get("length", 26.0))) / 1000.0
                rw_m = max(2.0, float(op_cfg.get("width", 14.0))) / 1000.0
                axis = str(op_cfg.get("axis") or "y")
                ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
                oy_m = float(op_cfg.get("off_y", 0.0)) / 1000.0
                plane_idx = 0 if axis == "z" else (2 if axis == "x" else 1)
                self._select_ref_plane(doc, plane_idx)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterRectangle(ox_m, oy_m, 0.0, ox_m + rl_m / 2.0, oy_m + rw_m / 2.0, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "矩形方孔槽切除"

            elif op == "cut_slice":
                side = str(op_cfg.get("side") or "bottom")
                trim_m = max(0.0, float(op_cfg.get("trim_mm", 0.0))) / 1000.0
                pad = 0.02
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                if side == "top":
                    cut_y = (ymax - trim_m) if (0 < trim_m < span_y) else cy
                    x1, y1, x2, y2 = xmin - pad, cut_y, xmax + pad, ymax + pad
                    feat_label = "上半部切平切除"
                elif side == "left":
                    cut_x = (xmin + trim_m) if (0 < trim_m < span_x) else cx
                    x1, y1, x2, y2 = xmin - pad, ymin - pad, cut_x, ymax + pad
                    feat_label = "左半部切平切除"
                elif side == "right":
                    cut_x = (xmax - trim_m) if (0 < trim_m < span_x) else cx
                    x1, y1, x2, y2 = cut_x, ymin - pad, xmax + pad, ymax + pad
                    feat_label = "右半部切平切除"
                else:
                    cut_y = (ymin + trim_m) if (0 < trim_m < span_y) else cy
                    x1, y1, x2, y2 = xmin - pad, ymin - pad, xmax + pad, cut_y
                    feat_label = "底部切平切除"
                r_pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                for i in range(4):
                    sk_mgr.CreateLine(r_pts[i][0], r_pts[i][1], 0.0, r_pts[(i + 1) % 4][0], r_pts[(i + 1) % 4][1], 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = self._cut_through_all_both(ft_mgr)

            elif op == "add_box_boss":
                bl_m = max(6.0, float(op_cfg.get("length", 70.0))) / 1000.0
                bw_m = max(6.0, float(op_cfg.get("width", 70.0))) / 1000.0
                bh_m = max(2.0, float(op_cfg.get("height", 8.0))) / 1000.0
                pos = str(op_cfg.get("position") or "bottom")
                # Embed slightly into existing curved/flat body so Merge=True creates 1 manifold solid (zero-thickness proof!)
                embed = min(span_y * 0.28, max(0.002, min(bl_m, bw_m) * 0.12))
                if pos == "bottom":
                    y1, y2 = ymin - bh_m, ymin + embed
                    feat_label = "底部方形底座"
                else:
                    y1, y2 = ymax - embed, ymax + bh_m
                    feat_label = "顶部方形凸台"
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                b_pts = [(cx - bl_m / 2.0, y1), (cx + bl_m / 2.0, y1), (cx + bl_m / 2.0, y2), (cx - bl_m / 2.0, y2)]
                for i in range(4):
                    sk_mgr.CreateLine(b_pts[i][0], b_pts[i][1], 0.0, b_pts[(i + 1) % 4][0], b_pts[(i + 1) % 4][1], 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = ft_mgr.FeatureExtrusion2(
                    False, False, False, 0, 0, bw_m / 2.0, bw_m / 2.0, False, False, False, False,
                    0.0, 0.0, False, False, False, False, True, True, True, 0, 0.0, False,
                )

            elif op == "add_sphere_boss":
                rs_m = max(3.0, float(op_cfg.get("radius", 16.0))) / 1000.0
                pos = str(op_cfg.get("position") or "top")
                sph_cy = (ymin - rs_m * 0.65) if pos == "bottom" else (ymax + rs_m * 0.65)
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                sk_mgr.CreateCenterLine(cx, sph_cy - rs_m * 1.3, 0.0, cx, sph_cy + rs_m * 1.3, 0.0)
                sk_mgr.Create3PointArc(cx, sph_cy + rs_m, 0.0, cx, sph_cy - rs_m, 0.0, cx + rs_m, sph_cy, 0.0)
                sk_mgr.CreateLine(cx, sph_cy - rs_m, 0.0, cx, sph_cy + rs_m, 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = self._revolve_360(ft_mgr)
                feat_label = "叠加圆球头"

            else:
                # add_cylinder_boss (top / bottom / right / left)
                od_m = max(3.0, float(op_cfg.get("outer_d", 20.0))) / 1000.0
                ch_m = max(3.0, float(op_cfg.get("height", 30.0))) / 1000.0
                pos = str(op_cfg.get("position") or "top")
                rc = od_m / 2.0
                self._select_ref_plane(doc, 0)
                sk_mgr.InsertSketch(True)
                sk_mgr.AddToDB = True
                if pos in ("right", "left"):
                    embed_x = min(span_x * 0.35, max(0.002, rc * 0.6))
                    sk_mgr.CreateCenterLine(xmin - ch_m - 0.01, cy, 0.0, xmax + ch_m + 0.01, cy, 0.0)
                    if pos == "right":
                        x_a, x_b = xmax - embed_x, xmax + ch_m
                        feat_label = "右侧圆柱凸台"
                    else:
                        x_a, x_b = xmin - ch_m, xmin + embed_x
                        feat_label = "左侧圆柱凸台"
                    c_pts = [(x_a, cy), (x_b, cy), (x_b, cy + rc), (x_a, cy + rc)]
                else:
                    embed_y = min(span_y * 0.35, max(0.002, rc * 0.6))
                    sk_mgr.CreateCenterLine(cx, ymin - ch_m - 0.01, 0.0, cx, ymax + ch_m + 0.01, 0.0)
                    if pos == "bottom":
                        y_a, y_b = ymin - ch_m, ymin + embed_y
                        feat_label = "底部圆柱底座"
                    else:
                        y_a, y_b = ymax - embed_y, ymax + ch_m
                        feat_label = "顶部圆柱凸台"
                    c_pts = [(cx, y_a), (cx + rc, y_a), (cx + rc, y_b), (cx, y_b)]
                for i in range(4):
                    sk_mgr.CreateLine(c_pts[i][0], c_pts[i][1], 0.0, c_pts[(i + 1) % 4][0], c_pts[(i + 1) % 4][1], 0.0)
                sk_mgr.AddToDB = False
                sk_mgr.InsertSketch(True)
                created_feat = self._revolve_360(ft_mgr)

            if created_feat is None:
                raise SWBridgeError("未能成功叠加该特征（可能是特征尺寸超出了当前模型范围或未产生有效相交），请调整尺寸参数再试。")

            fw_new = sw_wrap(created_feat)
            clean_nm = f"{next_idx:02d}_{feat_label}"
            try:
                fw_new.Name = clean_nm
                clean_nm = str(sw_get(fw_new, "Name") or clean_nm)
            except Exception:
                pass

            doc.ClearSelection2(True)
            doc.ForceRebuild3(False)
            try:
                doc.ShowNamedView2("", 7)
                doc.ViewZoomtofit2()
            except Exception:
                pass
            if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                self._save_doc_silent(doc)

            return {
                "doc_title": str(sw_get(doc, "GetTitle") or ""),
                "feature_name": clean_nm,
                "total_features": next_idx,
            }

    @run_in_sta
    def undo_last_feature_on_active_part(self) -> Dict[str, Any]:
        """Safely remove the most recently stacked 3D feature (and its absorbed sketch) on the active SolidWorks Part."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                raise SWBridgeError("当前 SolidWorks 未打开任何零件。")
            doc = sw_wrap(raw_doc)
            feats = self._count_user_solid_features(doc)
            if not feats:
                raise SWBridgeError("当前零件没有任何可撤销的特征。")
            last_nm, _, last_fw = feats[-1]
            doc.ClearSelection2(True)
            ext = sw_wrap(sw_get(doc, "Extension"))
            ok = False
            if last_fw.Select2(False, 0):
                try:
                    # 1 = swDelete_Absorbed (removes both the 3D feature and its absorbed sketch cleanly!)
                    ok = bool(ext.DeleteSelection2(1))
                except Exception:
                    ok = False
                if not ok:
                    try:
                        ok = bool(ext.DeleteSelection2(0))
                    except Exception:
                        ok = False
            if not ok:
                raise SWBridgeError(f"无法撤销特征「{last_nm}」（可能被后续子特征依赖）。")
            doc.ClearSelection2(True)
            doc.ForceRebuild3(False)
            try:
                doc.ViewZoomtofit2()
            except Exception:
                pass
            if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                self._save_doc_silent(doc)
            return {
                "doc_title": str(sw_get(doc, "GetTitle") or ""),
                "deleted_feature": last_nm,
                "remaining_features": len(feats) - 1,
            }
