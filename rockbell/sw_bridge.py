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
    SW_SKETCH_UNDER_DEFINED,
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

SW_PREF_DEFAULT_TEMPLATE_PART = 8
SW_PREF_UNIT_SYSTEM = 155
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
    """Ensure a raw PyIDispatch object is wrapped in fast late-bound dynamic.CDispatch."""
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
    """Dedicated long-lived STA thread for all Windows COM calls."""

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
_FAST_DISPID_CACHE: Dict[Tuple[str, str], int] = {}


def ole_invoke(obj, iface_tag: str, member: str, *args):
    """Zero-GetTypeInfo direct C-level IDispatch::Invoke with per-interface DISPID caching (50x-200x faster than CDispatch)."""
    if obj is None:
        return None
    ole = getattr(obj, "_oleobj_", obj)
    key = (iface_tag, member)
    did = _FAST_DISPID_CACHE.get(key)
    if did is None:
        did = ole.GetIDsOfNames(member)
        _FAST_DISPID_CACHE[key] = did
    try:
        return ole.Invoke(did, 0, pythoncom.DISPATCH_METHOD | pythoncom.DISPATCH_PROPERTYGET, True, *args)
    except pythoncom.com_error:
        # Re-resolve DISPID once in case a derived COM object uses a distinct dual interface table
        did = ole.GetIDsOfNames(member)
        _FAST_DISPID_CACHE[key] = did
        return ole.Invoke(did, 0, pythoncom.DISPATCH_METHOD | pythoncom.DISPATCH_PROPERTYGET, True, *args)


def run_in_sta(fn: Callable):
    """Decorator routing SolidWorks COM methods onto the persistent STA thread."""
    def wrapper(*args, **kwargs):
        return _STA_WORKER.run(fn, *args, **kwargs)
    return wrapper


@contextlib.contextmanager
def com_sta_guard():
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


def is_sw_process_running(max_age: float = 1.0) -> bool:
    if os.name != "nt":
        return False
    now = time.time()
    if now - _PROC_CACHE["ts"] < max_age:
        return _PROC_CACHE["running"]
    running = False
    try:
        import ctypes
        import ctypes.wintypes as wt

        class _PE32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wt.DWORD),
                ("cntUsage", wt.DWORD),
                ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wt.DWORD),
                ("szExeFile", wt.WCHAR * 260),
            ]

        k32 = ctypes.windll.kernel32
        h_snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
        if h_snap and h_snap != wt.HANDLE(-1).value:
            try:
                pe = _PE32W()
                pe.dwSize = ctypes.sizeof(_PE32W)
                if k32.Process32FirstW(h_snap, ctypes.byref(pe)):
                    while True:
                        if pe.szExeFile.lower() == "sldworks.exe":
                            running = True
                            break
                        if not k32.Process32NextW(h_snap, ctypes.byref(pe)):
                            break
            finally:
                k32.CloseHandle(h_snap)
    except Exception:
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
    parts = str(rev_str or "").strip().split(".")
    try:
        major = int(parts[0])
    except Exception:
        return 31, 2023, f"SolidWorks ({rev_str})"
    sp = parts[1] if len(parts) > 1 else "0"
    year = (1992 + major) if major >= 11 else major
    return major, year, f"SolidWorks {year} (SP{sp} · Rev {rev_str})"


class SolidWorksBridge:
    """High-level multi-version SolidWorks operations & Compositional 3D CSG Modeler."""

    def __init__(self, preferred_prog_id: str = "SldWorks.Application"):
        self.preferred_prog_id = preferred_prog_id or "SldWorks.Application"
        self._cached_app = None
        self._cached_prog_id = ""
        self._motion_study_cache: Dict[tuple, Tuple[list, dict]] = {}
        self._part_mesh_cache: Dict[Tuple[str, int], Tuple[list, Dict[str, Any]]] = {}

    def _get_app(self, allow_launch: bool = False):
        running = is_sw_process_running()
        if not running:
            self._cached_app = None
            if not allow_launch:
                raise SWBridgeError("未检测到正在运行的 SolidWorks 窗口。请先打开 SolidWorks，或点击「一键启动并连接 SolidWorks」。")

        if running and self._cached_app is not None and self._cached_prog_id == self.preferred_prog_id:
            try:
                if str(sw_get(self._cached_app, "RevisionNumber") or ""):
                    return self._cached_app
            except Exception:
                self._cached_app = None

        app = None
        if running:
            for pid in (self.preferred_prog_id, "SldWorks.Application"):
                try:
                    app = win32com.client.GetActiveObject(pid)
                    break
                except Exception:
                    continue
        if app is None:
            app = win32com.client.dynamic.Dispatch(self.preferred_prog_id)
            _PROC_CACHE["ts"] = 0.0
            if allow_launch:
                app.Visible = True
                try:
                    app.UserControl = True
                except Exception:
                    pass
        wrapped = sw_wrap(app)
        self._cached_app = wrapped
        self._cached_prog_id = self.preferred_prog_id
        return wrapped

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

        active_cfg_name = ""
        try:
            cfg = sw_wrap(sw_get(doc, "ConfigurationManager"))
            ac = sw_wrap(sw_get(cfg, "ActiveConfiguration"))
            active_cfg_name = str(sw_get(ac, "Name") or "")
        except Exception:
            active_cfg_name = ""

        try:
            unit_sys = int(doc.GetUserPreferenceIntegerValue(SW_PREF_UNIT_SYSTEM))
        except Exception:
            unit_sys = SW_UNIT_MMGS

        material = ""
        try:
            db_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
            material = str(doc.GetMaterialPropertyName2(active_cfg_name, db_var) or "").strip()
            if not material:
                material = str(doc.GetMaterialPropertyName2("", db_var) or "").strip()
        except Exception:
            material = ""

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

        # Exact 3D Solid Body Bounding Box (immune to reference-plane / centerline bloat)
        bbox_mm = [0.0, 0.0, 0.0]
        got_solid_box = False
        solid_body_count = 0
        try:
            bodies = doc.GetBodies2(0, True) or []
            solid_body_count = len(bodies)
            if bodies:
                bx0, by0, bz0 = 1e9, 1e9, 1e9
                bx1, by1, bz1 = -1e9, -1e9, -1e9
                for bd_raw in bodies:
                    bb = sw_get(sw_wrap(bd_raw), "GetBodyBox")
                    if bb and len(bb) == 6:
                        bx0, by0, bz0 = min(bx0, float(bb[0])), min(by0, float(bb[1])), min(bz0, float(bb[2]))
                        bx1, by1, bz1 = max(bx1, float(bb[3])), max(by1, float(bb[4])), max(bz1, float(bb[5]))
                if bx0 < bx1:
                    bbox_mm = [
                        round(abs(bx1 - bx0) * 1000.0, 2),
                        round(abs(by1 - by0) * 1000.0, 2),
                        round(abs(bz1 - bz0) * 1000.0, 2),
                    ]
                    got_solid_box = True
        except Exception:
            got_solid_box = False

        if not got_solid_box:
            try:
                box = doc.GetPartBox(True)
                if box and len(box) == 6:
                    dx = abs(float(box[3]) - float(box[0])) * 1000.0
                    dy = abs(float(box[4]) - float(box[1])) * 1000.0
                    dz = abs(float(box[5]) - float(box[2])) * 1000.0
                    bbox_mm = [round(dx, 2), round(dy, 2), round(dz, 2)]
            except Exception:
                pass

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
        if not material:
            prop_mat = str(props.get("材料") or props.get("Material") or "").strip()
            if prop_mat and prop_mat not in ('"材料"', "“材料”", "材料"):
                material = prop_mat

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
            "solid_body_count": solid_body_count,
            "bbox_mm": bbox_mm,
            "has_drawing": has_drw,
            "drawing_path": drw_path,
            "sketches": sketches,
            "feature_errors": feature_errors,
            "properties": props,
        }

    @run_in_sta
    def read_active_snapshot(self) -> Dict[str, Any]:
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
            if dtype == SW_DOC_DRAWING:
                try:
                    v = sw_get(doc, "GetFirstView")
                    if v is not None:
                        v = sw_wrap(v)
                        v = sw_get(v, "GetNextView")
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

            raw_comps = doc.GetComponents(False) or []
            grouped: Dict[str, Dict[str, Any]] = {}
            for c_raw in raw_comps:
                c = sw_wrap(c_raw)
                try:
                    c_path = str(sw_get(c, "GetPathName") or "")
                    c_name = str(sw_get(c, "Name2") or "")
                    sup_state = int(sw_get(c, "GetSuppression") or 0)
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
        active = sw_get(app, "ActiveDoc")
        if active is not None:
            active_w = sw_wrap(active)
            ap = str(sw_get(active_w, "GetPathName") or "")
            at = str(sw_get(active_w, "GetTitle") or "")
            if not target_path or target_path.lower() in (ap.lower(), at.lower(), os.path.basename(ap).lower()):
                return active_w, False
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
        raise SWBridgeError(
            "SolidWorks 当前未打开任何零件或装配体文档！请先在 SolidWorks 中打开模型（或在『建模步骤向导』第 1 步新建零件）。"
            if not target_path
            else f"无法在 SolidWorks 中找到或打开模型：{target_path}"
        )

    @run_in_sta
    def locate_and_highlight(self, file_path: str, feature_name: str = "") -> str:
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

    def _apply_material_preset_on_doc(self, doc, mat_preset: Dict[str, Any]) -> str:
        """Assign native SolidWorks material when matched verbatim (EN/CN/GB), or apply exact
        custom physical density (kg/m^3 via swMaterialPropertyDensity=7) for 3D-print/CFRP presets."""
        applied_sw_mat = ""
        use_exact_custom_dens = mat_preset.get("id") in ("pla", "petg", "resin", "carbon")
        if not use_exact_custom_dens:
            for db_name in (mat_preset.get("sw_db", "SOLIDWORKS Materials"), "solidworks materials.sldmat", "gb.sldmat", ""):
                for cand in mat_preset.get("sw_names", []):
                    try:
                        doc.SetMaterialPropertyName2("", db_name, cand)
                        db_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
                        got = str(doc.GetMaterialPropertyName2("", db_var) or "").strip()
                        if got and got.lower() == cand.lower():
                            applied_sw_mat = got
                            break
                    except Exception:
                        continue
                if applied_sw_mat:
                    break
        if not applied_sw_mat:
            try:
                doc.SetMaterialPropertyName2("", "", "")
            except Exception:
                pass
            try:
                doc.SetUserPreferenceDoubleValue(7, float(mat_preset.get("density_g_cm3", 1.24)) * 1000.0)
            except Exception:
                pass
        return applied_sw_mat

    @run_in_sta
    def assign_material(self, file_path: str, mat_preset: Dict[str, Any]) -> str:
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, file_path)
            applied_sw_mat = self._apply_material_preset_on_doc(doc, mat_preset)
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
            try:
                doc.SetUserPreferenceIntegerValue(SW_PREF_UNIT_SYSTEM, SW_UNIT_MMGS)
            except Exception:
                sw_wrap(sw_get(doc, "Extension")).SetUserPreferenceInteger(SW_PREF_UNIT_SYSTEM, 0, SW_UNIT_MMGS)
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
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            total_fields = 0
            for fpath, kv_map in updates_by_path.items():
                if not kv_map:
                    continue
                doc, opened_temp = self._resolve_doc_by_path(app, fpath)
                for k, v in kv_map.items():
                    self._set_custom_prop(doc, k, v)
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
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            os.makedirs(os.path.dirname(dst_out_path), exist_ok=True)
            doc, opened_temp = self._resolve_doc_by_path(app, src_model_path)
            ok = False
            old_asm_stl_one = None
            if dst_out_path.lower().endswith(".stl") and int(sw_get(doc, "GetType") or 0) == SW_DOC_ASSEMBLY:
                try:
                    old_asm_stl_one = bool(app.GetUserPreferenceToggle(70))  # swSTLComponentsIntoOneFile
                    app.SetUserPreferenceToggle(70, True)
                except Exception:
                    old_asm_stl_one = None
            try:
                if flat_pattern_dxf and dst_out_path.lower().endswith((".dxf", ".dwg")):
                    src_p = str(sw_get(doc, "GetPathName") or src_model_path)
                    if os.path.exists(src_p):
                        try:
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
                    doc.SaveAs(dst_out_path)
                    ok = os.path.exists(dst_out_path) and os.path.getsize(dst_out_path) > 0
            finally:
                if old_asm_stl_one is not None:
                    try:
                        app.SetUserPreferenceToggle(70, old_asm_stl_one)
                    except Exception:
                        pass
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return os.path.exists(dst_out_path) and os.path.getsize(dst_out_path) > 0

    @run_in_sta
    def export_clean_four_views(self, out_dir: str, target_path: str = "") -> List[str]:
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, target_path)
            os.makedirs(out_dir, exist_ok=True)

            saved_prefs = {}
            for pid in (SW_PREF_DISPLAY_PLANES, SW_PREF_DISPLAY_AXES, SW_PREF_DISPLAY_ORIGINS):
                try:
                    saved_prefs[pid] = bool(doc.GetUserPreferenceToggle(pid))
                    doc.SetUserPreferenceToggle(pid, False)
                except Exception:
                    pass
            doc.ClearSelection2(True)
            old_anim = None
            try:
                old_anim = float(app.GetUserPreferenceDoubleValue(57))
                app.SetUserPreferenceDoubleValue(57, 0.0)
            except Exception:
                old_anim = None
            try:
                doc.ViewDisplayShadedWithEdges()
            except Exception:
                pass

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
                        av = sw_get(doc, "ActiveView")
                        if av is not None:
                            avw = sw_wrap(av)
                            sc = float(sw_get(avw, "Scale2") or 0.0)
                            if sc > 0:
                                avw.Scale2 = sc * 0.80
                        doc.GraphicsRedraw2()
                    except Exception:
                        pass
                    time.sleep(0.18)
                    out_png = os.path.join(out_dir, f"{fname_stem}.png")
                    tmp_bmp = os.path.join(out_dir, f"{fname_stem}_tmp.bmp")
                    for fp_rm in (out_png, tmp_bmp):
                        if os.path.exists(fp_rm):
                            try:
                                os.remove(fp_rm)
                            except OSError:
                                pass
                    # Prefer lightweight viewport SaveBMP (960x720 = ~2MB DIB, <0.1s, zero OpenGL/PNG translator leak!)
                    bmp_ok = False
                    try:
                        bmp_ok = bool(doc.SaveBMP(tmp_bmp, 960, 720)) and os.path.exists(tmp_bmp) and os.path.getsize(tmp_bmp) > 0
                    except Exception:
                        bmp_ok = False
                    if bmp_ok:
                        try:
                            from PIL import Image
                            with Image.open(tmp_bmp) as im:
                                im.save(out_png, format="PNG", optimize=False)
                        finally:
                            if os.path.exists(tmp_bmp):
                                try:
                                    os.remove(tmp_bmp)
                                except OSError:
                                    pass
                    else:
                        errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                        warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                        try:
                            ext.SaveAs3(out_png, 0, 1 | 2, null_disp, null_disp, errs, warns)
                        except Exception:
                            doc.SaveAs(out_png)
                    if os.path.exists(out_png) and os.path.getsize(out_png) > 0:
                        exported.append(out_png)
            finally:
                if old_anim is not None:
                    try:
                        app.SetUserPreferenceDoubleValue(57, old_anim)
                    except Exception:
                        pass
                for pid, old_v in saved_prefs.items():
                    try:
                        doc.SetUserPreferenceToggle(pid, old_v)
                    except Exception:
                        pass
                if opened_temp:
                    app.CloseDoc(str(sw_get(doc, "GetTitle") or ""))
            return exported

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

    @run_in_sta
    def create_beginner_practice_part(self, save_dir: Optional[str] = None) -> Dict[str, Any]:
        """Generate a live parametric practice bracket (intentionally under-defined sketch for audit practice)."""
        with com_sta_guard():
            app = self._get_app(allow_launch=True)
            app.Visible = True
            tpl = self._find_part_template(app)
            doc = sw_wrap(app.NewDocument(tpl, 0, 0, 0))
            self._select_ref_plane(doc, 1)

            sk_mgr = sw_wrap(sw_get(doc, "SketchManager"))
            sk_mgr.InsertSketch(True)
            sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, 0.03, 0.02, 0.0)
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
                saved_path = self._save_new_part_silent(app, doc, save_dir, "RB01_新手练习传感器底座")
            return {"title": str(sw_get(doc, "GetTitle") or ""), "path": saved_path}

    def _save_new_part_silent(self, app, doc, save_dir: str, file_stem: str) -> str:
        os.makedirs(save_dir, exist_ok=True)
        saved_path = os.path.join(save_dir, f"{file_stem}.SLDPRT")
        cur_t = str(sw_get(doc, "GetTitle") or "")
        for old_t in (f"{file_stem}.SLDPRT", file_stem):
            if cur_t != old_t:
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
        return saved_path

    def _select_ref_plane(self, doc, plane_index: int = 0) -> bool:
        """Select standard RefPlane by index (0=Front XY, 1=Top XZ, 2=Right YZ)."""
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

    def _set_ui_freeze(self, doc, freeze: bool):
        try:
            av = sw_get(doc, "ActiveView")
            if av is not None:
                sw_wrap(av).EnableGraphicsUpdate = (not freeze)
        except Exception:
            pass
        try:
            fm = sw_get(doc, "FeatureManager")
            if fm is not None:
                fwm = sw_wrap(fm)
                fwm.EnableFeatureTree = (not freeze)
                fwm.EnableFeatureTreeWindow = (not freeze)
        except Exception:
            pass

    def _begin_sketch(self, doc, sk_mgr, plane_index: int):
        self._set_ui_freeze(doc, True)
        self._select_ref_plane(doc, plane_index)
        sk_mgr.InsertSketch(True)
        sk_mgr.AddToDB = True

    def _finish_sketch_fully_defined(self, doc, sk_mgr, select_mark: int = 0):
        """Lock all sketch entities with sgFIXED so GetConstrainedStatus()==3 (100% Fully Defined),
        exit sketch mode, and re-select the ProfileFeature ready for Extrude/Cut/Revolve/Sweep."""
        try:
            try:
                ext = sw_wrap(sw_get(doc, "Extension"))
                ext.SelectAll()
                doc.SketchAddConstraints("sgFIXED")
            except Exception:
                pass
            sk_mgr.AddToDB = False
            sk_mgr.InsertSketch(True)
        finally:
            self._set_ui_freeze(doc, False)
        last_pf = None
        feat = sw_get(doc, "FirstFeature")
        guard = 0
        while feat is not None and guard < 3000:
            guard += 1
            fw = sw_wrap(feat)
            if str(sw_get(fw, "GetTypeName2") or "") == "ProfileFeature":
                last_pf = fw
            feat = sw_get(fw, "GetNextFeature")
        doc.ClearSelection2(True)
        if last_pf is not None:
            last_pf.Select2(False, select_mark)
        return last_pf

    def _draw_poly(self, sk_mgr, pts: List[Tuple[float, float]]):
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if abs(x1 - x2) > 1e-8 or abs(y1 - y2) > 1e-8:
                sk_mgr.CreateLine(x1, y1, 0.0, x2, y2, 0.0)

    def _draw_obround_2d(self, sk_mgr, u_c: float, v_c: float, total_len: float, slot_w: float, horizontal: bool = True):
        """Draw a closed tangent straight waist slot (2 straight lines + 2 semicircular 3-point arcs)."""
        r = max(0.0008, slot_w / 2.0)
        half_cc = max(0.0005, (total_len - slot_w) / 2.0)
        if horizontal:
            u1, u2 = u_c - half_cc, u_c + half_cc
            sk_mgr.CreateLine(u1, v_c + r, 0.0, u2, v_c + r, 0.0)
            sk_mgr.CreateLine(u2, v_c - r, 0.0, u1, v_c - r, 0.0)
            sk_mgr.Create3PointArc(u2, v_c + r, 0.0, u2, v_c - r, 0.0, u2 + r, v_c, 0.0)
            sk_mgr.Create3PointArc(u1, v_c - r, 0.0, u1, v_c + r, 0.0, u1 - r, v_c, 0.0)
        else:
            v1, v2 = v_c - half_cc, v_c + half_cc
            sk_mgr.CreateLine(u_c - r, v1, 0.0, u_c - r, v2, 0.0)
            sk_mgr.CreateLine(u_c + r, v2, 0.0, u_c + r, v1, 0.0)
            sk_mgr.Create3PointArc(u_c - r, v2, 0.0, u_c + r, v2, 0.0, u_c, v2 + r, 0.0)
            sk_mgr.Create3PointArc(u_c + r, v1, 0.0, u_c - r, v1, 0.0, u_c, v1 - r, 0.0)

    def _extrude_midplane(self, ft_mgr, total_depth_m: float, merge: bool = True):
        res = ft_mgr.FeatureExtrusion2(
            False, False, False, 0, 0, total_depth_m / 2.0, total_depth_m / 2.0,
            False, False, False, False, 0.0, 0.0, False, False, False, False,
            merge, True, True, 0, 0.0, False,
        )
        return sw_wrap(res) if res is not None else None

    def _extrude_blind_from_coord(self, ft_mgr, start_coord_m: float, depth_m: float, go_plus_normal: bool, merge: bool = True):
        """Extrude solid starting at arbitrary coordinate along reference plane normal (+Z for Front, +Y for Top, +X for Right)."""
        if abs(start_coord_m) < 1e-6:
            t0, s_off, flip_s = 0, 0.0, False
        else:
            t0, s_off, flip_s = 3, abs(start_coord_m), bool(start_coord_m < 0.0)
        # FeatureExtrusion2: Dir (arg 3) = False means +Normal; True means -Normal
        dir_flip = not go_plus_normal
        res = ft_mgr.FeatureExtrusion2(
            True, False, dir_flip, 0, 0, depth_m, 0.0,
            False, False, False, False, 0.0, 0.0, False, False, False, False,
            merge, True, True, t0, s_off, flip_s,
        )
        return sw_wrap(res) if res is not None else None

    def _cut_blind_from_coord(self, ft_mgr, start_coord_m: float, depth_m: float, go_plus_normal: bool):
        """Blind cut starting at arbitrary coordinate along reference plane normal (+Z for Front, +Y for Top, +X for Right)."""
        if abs(start_coord_m) < 1e-6:
            t0, s_off, flip_s = 0, 0.0, False
        else:
            t0, s_off, flip_s = 3, abs(start_coord_m), bool(start_coord_m < 0.0)
        # FeatureCut4: Dir (arg 3) = False cuts in -Normal; True cuts in +Normal!
        dir_flip = bool(go_plus_normal)
        for method_name, extra_tail in (("FeatureCut4", (False,)), ("FeatureCut3", ())):
            fn = getattr(ft_mgr, method_name, None)
            if fn is None:
                continue
            try:
                args = (
                    True, False, dir_flip, 0, 0, depth_m, 0.0,
                    False, False, False, False, 0.0, 0.0,
                    False, False, False, False, False,
                    True, True, True, True, False,
                    t0, s_off, flip_s,
                ) + extra_tail
                res = fn(*args)
                if res is not None:
                    return sw_wrap(res)
            except Exception:
                continue
        return None

    def _cut_through_all_both(self, ft_mgr):
        for method_name, extra_tail in (("FeatureCut4", (False,)), ("FeatureCut3", ())):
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

    def _revolve_360(self, ft_mgr, is_cut: bool = False):
        fn2 = getattr(ft_mgr, "FeatureRevolve2", None)
        if fn2 is not None:
            try:
                res = fn2(
                    True, True, False, is_cut, False, False,
                    0, 0, 2.0 * math.pi, 0.0,
                    False, False, 0.0, 0.0,
                    0, 0.0, 0.0,
                    True, False, True,
                )
                if res is not None:
                    return sw_wrap(res)
            except Exception:
                pass
        if not is_cut:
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
    def inspect_feature_tree(self, file_path: str = "") -> Dict[str, Any]:
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, file_path)
            try:
                fpath = str(sw_get(doc, "GetPathName") or "")
                title = str(sw_get(doc, "GetTitle") or "当前零件.SLDPRT")
                fname = os.path.basename(fpath) if fpath else title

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
                    ec_f, iw_f = self._safe_feat_error_code(fw)
                    has_warn = (ec_f != 0) or iw_f

                    label_info = _SW_TYPE_LABELS.get(tn, (tn or "三维特征", "结构特征", "局部特征"))
                    if tn == "ICE" and any(k in nm for k in ("凸台", "轮毂", "底座", "立板", "圆筒", "凸耳", "Boss", "基体")):
                        label_info = _SW_TYPE_LABELS["Extrusion"]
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

    # ========================================================================
    # Compositional 3D Base Solid Builder + Multi-Clause Follow-up Executor
    # ========================================================================
    @run_in_sta
    def build_parametric_recipe_part(self, builder_cfg: Dict[str, Any], save_dir: Optional[str] = None) -> Dict[str, Any]:
        """Construct a 100% fully-defined, single-body 3D parametric part + any follow_up_ops."""
        kind = str(builder_cfg.get("kind") or "plate")
        if kind == "__append_only__":
            ops = builder_cfg.get("op_cfgs") or ([builder_cfg["op_cfg"]] if builder_cfg.get("op_cfg") else [])
            last_res = {"doc_title": "", "feature_name": "", "total_features": 0}
            for op in ops:
                last_res = self.append_feature_to_active_part(op)
            return {"title": last_res["doc_title"], "path": "", "kind": "__append_only__"}

        with com_sta_guard():
            app = self._get_app(allow_launch=True)
            app.Visible = True
            tpl = self._find_part_template(app)
            doc = sw_wrap(app.NewDocument(tpl, 0, 0, 0))
            try:
                doc.SetUserPreferenceIntegerValue(SW_PREF_UNIT_SYSTEM, SW_UNIT_MMGS)
            except Exception:
                pass

            sk_mgr = sw_wrap(sw_get(doc, "SketchManager"))
            ft_mgr = sw_wrap(sw_get(doc, "FeatureManager"))

            if kind == "sphere":
                r_m = max(2.0, float(builder_cfg.get("radius", 30.0))) / 1000.0
                is_hemi = bool(builder_cfg.get("hemisphere", False))
                wall_m = max(0.0, float(builder_cfg.get("wall", 0.0))) / 1000.0
                if wall_m >= r_m * 0.85:
                    wall_m = 0.0

                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateCenterLine(0.0, -r_m, 0.0, 0.0, r_m, 0.0)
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
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    f1.Name = "01_半球体回转基体" if is_hemi else ("01_空心球壳回转基体" if wall_m > 0 else "01_球体回转基体")
                file_stem = "RB_参数化半球体" if is_hemi else ("RB_参数化空心球壳" if wall_m > 0 else "RB_参数化圆球体")
                part_cn_name = "参数化半球体" if is_hemi else ("参数化空心球壳" if wall_m > 0 else "参数化圆球体")
                part_no = "RB-GEN-SPH01"
                mat_id = "pla"

            elif kind == "torus":
                td_m = max(2.0, float(builder_cfg.get("tube_d", 12.0))) / 1000.0
                mr_m = max(td_m * 0.75, float(builder_cfg.get("major_r", 35.0)) / 1000.0)
                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateCenterLine(0.0, -td_m, 0.0, 0.0, td_m, 0.0)
                sk_mgr.CreateCircleByRadius(mr_m, 0.0, 0.0, td_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    f1.Name = "01_圆环回转主基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_参数化圆环体", "参数化圆环体", "RB-GEN-TOR01", "pla"

            elif kind == "funnel":
                r_top = max(12.0, float(builder_cfg.get("top_od", 120.0)) / 2.0) / 1000.0
                r_bot = max(4.0, float(builder_cfg.get("bot_od", 28.0)) / 2.0) / 1000.0
                h_cone = max(10.0, float(builder_cfg.get("cone_h", 65.0))) / 1000.0
                flg_od = float(builder_cfg.get("flange_od", 0.0))
                r_flg = (flg_od / 2.0 / 1000.0) if flg_od > float(builder_cfg.get("top_od", 120.0)) else 0.0
                t_flg = max(2.0, float(builder_cfg.get("flange_t", 4.0))) / 1000.0 if r_flg > 0 else 0.0
                l_spt = max(0.0, float(builder_cfg.get("spout_l", 0.0))) / 1000.0
                w_m = min(r_bot * 0.7, max(1.0, float(builder_cfg.get("wall", 3.0))) / 1000.0)

                # Compute exact horizontal wall offset on cone slope so perpendicular wall thickness == w_m
                slope_len = math.hypot(r_top - r_bot, h_cone)
                dx_cone = w_m * (slope_len / h_cone)
                ri_bot = max(0.001, r_bot - w_m)

                pts_f: List[Tuple[float, float]] = []
                if l_spt > 0.0005:
                    pts_f.append((r_bot, -l_spt))
                pts_f.append((r_bot, 0.0))
                if r_flg > r_top + 0.0005:
                    y_junc = h_cone - t_flg
                    r_at_junc = r_bot + (r_top - r_bot) * (y_junc / h_cone)
                    pts_f.extend([
                        (r_at_junc, y_junc),
                        (r_flg, y_junc),
                        (r_flg, h_cone),
                        (max(ri_bot + 0.001, r_top - dx_cone), h_cone),
                    ])
                else:
                    pts_f.extend([
                        (r_top, h_cone),
                        (max(ri_bot + 0.001, r_top - dx_cone), h_cone),
                    ])
                pts_f.append((ri_bot, 0.0))
                if l_spt > 0.0005:
                    pts_f.append((ri_bot, -l_spt))

                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateCenterLine(0.0, -l_spt, 0.0, 0.0, h_cone, 0.0)
                self._draw_poly(sk_mgr, pts_f)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    f1.Name = "01_带翻边薄壁圆锥漏斗基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_带翻边薄壁圆锥漏斗", "带翻边薄壁圆锥漏斗", "RB-GEN-FUN01", "sus304"

            elif kind == "cone":
                rb_m = max(3.0, float(builder_cfg.get("bottom_r", 25.0))) / 1000.0
                rt_m = max(0.0, float(builder_cfg.get("top_r", 0.0))) / 1000.0
                hc_m = max(5.0, float(builder_cfg.get("height", 45.0))) / 1000.0
                w_m = max(0.0, float(builder_cfg.get("wall", 0.0))) / 1000.0
                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateCenterLine(0.0, 0.0, 0.0, 0.0, hc_m, 0.0)
                if w_m > 0.0005 and rt_m > w_m * 1.2 and rb_m > w_m * 1.2:
                    dx = w_m * math.hypot(rb_m - rt_m, hc_m) / hc_m
                    pts_c = [(rb_m - dx, 0.0), (rb_m, 0.0), (rt_m, hc_m), (max(0.001, rt_m - dx), hc_m)]
                elif rt_m > 0.0005:
                    pts_c = [(0.0, 0.0), (rb_m, 0.0), (rt_m, hc_m), (0.0, hc_m)]
                else:
                    pts_c = [(0.0, 0.0), (rb_m, 0.0), (0.0, hc_m)]
                self._draw_poly(sk_mgr, pts_c)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    f1.Name = "01_圆台回转主基体" if rt_m > 0.0005 else "01_圆锥回转主基体"
                file_stem = "RB_参数化圆台体" if rt_m > 0.0005 else "RB_参数化圆锥体"
                part_cn_name = "参数化圆台" if rt_m > 0.0005 else "参数化圆锥"
                part_no, mat_id = "RB-GEN-CON01", "al6061"

            elif kind == "gear":
                teeth = max(6, min(100, int(builder_cfg.get("teeth", 20))))
                mod_m = max(0.8, float(builder_cfg.get("module", 4.0))) / 1000.0
                hg_m = max(2.0, float(builder_cfg.get("height", 16.0))) / 1000.0
                bd_m = max(0.0, float(builder_cfg.get("bore_d", 0.0))) / 1000.0

                rp = mod_m * teeth / 2.0
                ra = rp + mod_m
                rf = max(mod_m * 1.2, rp - 1.25 * mod_m)
                d_theta = 2.0 * math.pi / teeth

                g_pts: List[Tuple[float, float]] = []
                for i in range(teeth):
                    th_c = i * d_theta
                    for ang, rad in (
                        (th_c - 0.36 * d_theta, rf),
                        (th_c - 0.25 * d_theta, rp),
                        (th_c - 0.13 * d_theta, ra),
                        (th_c + 0.13 * d_theta, ra),
                        (th_c + 0.25 * d_theta, rp),
                        (th_c + 0.36 * d_theta, rf),
                    ):
                        g_pts.append((rad * math.cos(ang), rad * math.sin(ang)))

                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, g_pts)
                if 0.001 < bd_m < rf * 1.6:
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, hg_m, merge=True)
                if f1 is not None:
                    f1.Name = f"01_{teeth}齿直齿轮主基体"
                file_stem, part_cn_name, part_no, mat_id = f"RB_{teeth}齿直齿圆柱齿轮", f"{teeth}齿直齿圆柱齿轮", "RB-GEN-GER01", "steel45"

            elif kind == "dumbbell":
                tl_m = max(30.0, float(builder_cfg.get("total_length", 180.0))) / 1000.0
                ed_m = max(14.0, float(builder_cfg.get("end_d", 80.0))) / 1000.0
                md_m = min(ed_m * 0.85, max(5.0, float(builder_cfg.get("mid_d", 24.0))) / 1000.0)
                el_m = float(builder_cfg.get("end_len", 0.0)) / 1000.0
                if el_m <= 0.001 or el_m * 2.0 >= tl_m * 0.92:
                    el_m = tl_m * 0.22
                re_r, rm_r = ed_m / 2.0, md_m / 2.0
                x0 = -tl_m / 2.0
                x1 = x0 + el_m
                x2 = tl_m / 2.0 - el_m
                x3 = tl_m / 2.0
                db_pts = [
                    (x0, 0.0), (x0, re_r), (x1, re_r), (x1, rm_r),
                    (x2, rm_r), (x2, re_r), (x3, re_r), (x3, 0.0),
                ]
                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateCenterLine(x0, 0.0, 0.0, x3, 0.0, 0.0)
                self._draw_poly(sk_mgr, db_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    f1.Name = "01_一体回转哑铃基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_一体式配重哑铃", "一体式配重哑铃", "RB-GEN-DMB01", "steel45"

            elif kind == "crank_link":
                cc_m = max(25.0, float(builder_cfg.get("center_dist", 90.0))) / 1000.0
                lod_m = max(12.0, float(builder_cfg.get("left_od", 48.0))) / 1000.0
                rod_m = max(10.0, float(builder_cfg.get("right_od", 32.0))) / 1000.0
                bh_m = max(6.0, float(builder_cfg.get("boss_h", 26.0))) / 1000.0
                bw_m = min(min(lod_m, rod_m) * 0.92, max(6.0, float(builder_cfg.get("bar_w", 22.0))) / 1000.0)
                bt_m = min(bh_m, max(3.0, float(builder_cfg.get("bar_t", 12.0))) / 1000.0)
                lid_m = max(0.0, float(builder_cfg.get("left_id", 0.0))) / 1000.0
                rid_m = max(0.0, float(builder_cfg.get("right_id", 0.0))) / 1000.0

                x_l, x_r = -cc_m / 2.0, cc_m / 2.0
                # 1. Left big boss
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(x_l, 0.0, 0.0, lod_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, bh_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_大头圆毂基体"
                # 2. Connecting bar (embedded center-to-center across [x_l .. x_r] so guaranteed 1-body union!)
                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, [(x_l, -bw_m / 2.0), (x_r, -bw_m / 2.0), (x_r, bw_m / 2.0), (x_l, bw_m / 2.0)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f2 = self._extrude_blind_from_coord(ft_mgr, 0.0, bt_m, True, merge=True)
                if f2 is not None:
                    f2.Name = "02_连杆连接腹板"
                # 3. Right small boss
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(x_r, 0.0, 0.0, rod_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f3 = self._extrude_blind_from_coord(ft_mgr, 0.0, bh_m, True, merge=True)
                if f3 is not None:
                    f3.Name = "03_小头圆毂凸台"
                if lid_m > 0.001 or rid_m > 0.001:
                    self._begin_sketch(doc, sk_mgr, 1)
                    if 0.001 < lid_m < lod_m * 0.85:
                        sk_mgr.CreateCircleByRadius(x_l, 0.0, 0.0, lid_m / 2.0)
                    if 0.001 < rid_m < rod_m * 0.85:
                        sk_mgr.CreateCircleByRadius(x_r, 0.0, 0.0, rid_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f4 = self._cut_through_all_both(ft_mgr)
                    if f4 is not None:
                        f4.Name = "04_双端平行轴孔"
                file_stem, part_cn_name, part_no, mat_id = "RB_偏心曲柄摇臂连杆", "偏心曲柄摇臂连杆", "RB-GEN-LNK01", "steel45"

            elif kind == "cross":
                L_m = max(30.0, float(builder_cfg.get("arm_span", 120.0))) / 1000.0
                W_m = min(L_m * 0.75, max(10.0, float(builder_cfg.get("arm_width", 46.0))) / 1000.0)
                H_m = max(3.0, float(builder_cfg.get("height", 10.0))) / 1000.0
                fil_m = max(0.0, float(builder_cfg.get("outer_fillet_r", 0.0))) / 1000.0
                hl, hw = L_m / 2.0, W_m / 2.0
                cr_pts = [
                    (-hw, hl), (hw, hl), (hw, hw), (hl, hw),
                    (hl, -hw), (hw, -hw), (hw, -hl), (-hw, -hl),
                    (-hw, -hw), (-hl, -hw), (-hl, hw), (-hw, hw),
                ]
                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, cr_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, H_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_十字形底盘主基体"

                if 0.0005 < fil_m < hw * 0.9:
                    _, box_c, edges_c = self._get_true_solid_box_and_edges(doc)
                    outer_8 = []
                    for r in edges_c:
                        if r["is_circle"] or r["p1"] is None:
                            continue
                        p1, p2 = r["p1"], r["p2"]
                        if abs(p1[0] - p2[0]) < 1e-4 and abs(p1[2] - p2[2]) < 1e-4:
                            # Outer 8 convex vertical edges lie on |x| ≈ hl or |z| ≈ hl (excludes inner 4 at |x|≈hw, |z|≈hw!)
                            if abs(abs(p1[0]) - hl) < 0.001 or abs(abs(p1[2]) - hl) < 0.001:
                                outer_8.append(r["edge"])
                    if outer_8:
                        f_fil = self._apply_fillet_edges(doc, ft_mgr, outer_8, fil_m)
                        if f_fil is not None:
                            f_fil.Name = "02_十字外角R圆角"
                file_stem, part_cn_name, part_no, mat_id = "RB_十字底盘结构件", "十字底盘结构件", "RB-GEN-CRS01", "steel45"

            elif kind == "h_beam":
                L_m = max(25.0, float(builder_cfg.get("length", 140.0))) / 1000.0
                H_m = max(24.0, float(builder_cfg.get("total_h", 80.0))) / 1000.0
                FW_m = max(16.0, float(builder_cfg.get("flange_w", 60.0))) / 1000.0
                FT_m = min(H_m * 0.35, max(3.0, float(builder_cfg.get("flange_t", 12.0))) / 1000.0)
                WT_m = min(FW_m * 0.65, max(3.0, float(builder_cfg.get("web_t", 10.0))) / 1000.0)

                hw = FW_m / 2.0
                hwt = WT_m / 2.0
                hb_pts = [
                    (-hw, 0.0), (hw, 0.0), (hw, FT_m), (hwt, FT_m),
                    (hwt, H_m - FT_m), (hw, H_m - FT_m), (hw, H_m), (-hw, H_m),
                    (-hw, H_m - FT_m), (-hwt, H_m - FT_m), (-hwt, FT_m), (-hw, FT_m),
                ]
                # Sketch on Right Plane (YZ) and extrude mid-plane along X = [-L/2 .. +L/2]
                self._begin_sketch(doc, sk_mgr, 2)
                self._draw_poly(sk_mgr, hb_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, L_m, merge=True)
                if f1 is not None:
                    f1.Name = "01_工字型钢支撑梁基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_工字型截面支撑梁", "工字型截面支撑梁", "RB-GEN-HBM01", "steel45"

            elif kind == "star":
                pts_n = max(4, min(12, int(builder_cfg.get("points", 5))))
                ro_m = max(10.0, float(builder_cfg.get("outer_r", 35.0))) / 1000.0
                ri_m = ro_m * 0.42
                hs_m = max(2.0, float(builder_cfg.get("height", 10.0))) / 1000.0
                st_pts = []
                for i in range(pts_n * 2):
                    r_cur = ro_m if (i % 2 == 0) else ri_m
                    ang = math.pi / 2.0 + math.pi * i / pts_n
                    st_pts.append((r_cur * math.cos(ang), r_cur * math.sin(ang)))
                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, st_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, hs_m, merge=True)
                if f1 is not None:
                    f1.Name = f"01_{pts_n}角星柱基体"
                file_stem, part_cn_name, part_no, mat_id = f"RB_{pts_n}角星徽章件", f"{pts_n}角星结构件", "RB-GEN-STR01", "pla"

            elif kind == "trapezoid":
                wb_m = max(12.0, float(builder_cfg.get("bottom_w", 70.0))) / 1000.0
                wt_m = max(0.0, float(builder_cfg.get("top_w", 36.0))) / 1000.0
                ht_m = max(8.0, float(builder_cfg.get("height", 35.0))) / 1000.0
                dp_m = max(8.0, float(builder_cfg.get("depth", 45.0))) / 1000.0
                self._begin_sketch(doc, sk_mgr, 0)
                if wt_m > 0.0005:
                    t_pts = [(-wb_m / 2.0, 0.0), (wb_m / 2.0, 0.0), (wt_m / 2.0, ht_m), (-wt_m / 2.0, ht_m)]
                else:
                    t_pts = [(0.0, 0.0), (wb_m, 0.0), (0.0, ht_m)]
                self._draw_poly(sk_mgr, t_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, dp_m, merge=True)
                if f1 is not None:
                    f1.Name = "01_斜面台体主基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_梯形楔块构件", "梯形楔块构件", "RB-GEN-TRP01", "al6061"

            elif kind == "semi_cyl":
                rs_m = max(10.0, float(builder_cfg.get("radius", 30.0))) / 1000.0
                lh_m = max(0.0, float(builder_cfg.get("leg_h", 0.0))) / 1000.0
                dp_m = max(6.0, float(builder_cfg.get("depth", 25.0))) / 1000.0
                is_arch = bool(builder_cfg.get("arch_hollow", False))
                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.Create3PointArc(-rs_m, lh_m, 0.0, rs_m, lh_m, 0.0, 0.0, lh_m + rs_m, 0.0)
                if lh_m > 0.0005:
                    sk_mgr.CreateLine(rs_m, lh_m, 0.0, rs_m, 0.0, 0.0)
                    sk_mgr.CreateLine(-rs_m, 0.0, 0.0, -rs_m, lh_m, 0.0)
                if is_arch:
                    ri = rs_m * 0.6
                    sk_mgr.CreateLine(rs_m, 0.0, 0.0, ri, 0.0, 0.0)
                    sk_mgr.CreateLine(-ri, 0.0, 0.0, -rs_m, 0.0, 0.0)
                    if lh_m > 0.0005:
                        sk_mgr.CreateLine(ri, 0.0, 0.0, ri, lh_m, 0.0)
                        sk_mgr.CreateLine(-ri, lh_m, 0.0, -ri, 0.0, 0.0)
                    sk_mgr.Create3PointArc(ri, lh_m, 0.0, -ri, lh_m, 0.0, 0.0, lh_m + ri, 0.0)
                else:
                    sk_mgr.CreateLine(-rs_m, 0.0, 0.0, rs_m, 0.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, dp_m, merge=True)
                if f1 is not None:
                    f1.Name = "01_半圆拱形主基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_半圆拱形构件", "半圆拱形构件", "RB-GEN-ARC01", "al6061"

            elif kind == "cylinder":
                od_m = max(4.0, float(builder_cfg.get("outer_d", 40.0))) / 1000.0
                id_m = max(0.0, float(builder_cfg.get("inner_d", 0.0))) / 1000.0
                hc_m = max(2.0, float(builder_cfg.get("height", 60.0))) / 1000.0
                if id_m >= od_m * 0.94:
                    id_m = 0.0
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, od_m / 2.0)
                if id_m > 0.0005:
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, id_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, hc_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_空心圆管基体" if id_m > 0.0005 else "01_实心圆柱基体"
                file_stem = "RB_参数化空心圆管" if id_m > 0.0005 else "RB_参数化圆柱体"
                part_cn_name = "参数化空心圆管" if id_m > 0.0005 else "参数化圆柱体"
                part_no, mat_id = "RB-GEN-CYL01", "al6061"

            elif kind == "cube":
                a_m = max(4.0, float(builder_cfg.get("side", 40.0))) / 1000.0
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, a_m / 2.0, a_m / 2.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, a_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_正方体主基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_参数化正方体", "参数化正方体", "RB-GEN-CUB01", "al6061"

            elif kind == "polygon":
                sides = max(3, min(24, int(builder_cfg.get("sides", 6))))
                af_m = max(6.0, float(builder_cfg.get("across_flats", 30.0))) / 1000.0
                hp_m = max(2.0, float(builder_cfg.get("height", 16.0))) / 1000.0
                bd_m = max(0.0, float(builder_cfg.get("bore_d", 0.0))) / 1000.0
                r_circ = (af_m / 2.0) / math.cos(math.pi / sides)
                poly_pts = [
                    (r_circ * math.cos(2.0 * math.pi * i / sides), r_circ * math.sin(2.0 * math.pi * i / sides))
                    for i in range(sides)
                ]
                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, poly_pts)
                if 0.001 < bd_m < af_m * 0.88:
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, hp_m, True, merge=True)
                if f1 is not None:
                    f1.Name = f"01_正{sides}棱柱基体"
                file_stem, part_cn_name, part_no, mat_id = f"RB_参数化正{sides}棱柱", f"参数化正{sides}棱柱", "RB-GEN-HEX01", "steel45"

            elif kind == "step_shaft":
                segs = builder_cfg.get("segments")
                self._begin_sketch(doc, sk_mgr, 0)
                if isinstance(segs, list) and len(segs) >= 2:
                    tot_m = sum(max(4.0, float(sg["length"])) for sg in segs) / 1000.0
                    sk_mgr.CreateCenterLine(0.0, 0.0, 0.0, tot_m, 0.0, 0.0)
                    s_pts = [(0.0, 0.0)]
                    cur_x = 0.0
                    for sg in segs:
                        r_sg = max(2.5, float(sg["diameter"]) / 2.0) / 1000.0
                        l_sg = max(4.0, float(sg["length"])) / 1000.0
                        s_pts.append((cur_x, r_sg))
                        cur_x += l_sg
                        s_pts.append((cur_x, r_sg))
                    s_pts.append((cur_x, 0.0))
                else:
                    tl_m = max(30.0, float(builder_cfg.get("total_length", 85.0))) / 1000.0
                    md_m = max(10.0, float(builder_cfg.get("mid_d", 22.0))) / 1000.0
                    ed_m = min(md_m * 0.85, max(6.0, float(builder_cfg.get("end_d", 14.0))) / 1000.0)
                    s1, s2 = tl_m * 0.28, tl_m * 0.72
                    rm, re_r = md_m / 2.0, ed_m / 2.0
                    sk_mgr.CreateCenterLine(0.0, 0.0, 0.0, tl_m, 0.0, 0.0)
                    s_pts = [
                        (0.0, 0.0), (0.0, re_r), (s1, re_r), (s1, rm),
                        (s2, rm), (s2, re_r), (tl_m, re_r), (tl_m, 0.0),
                    ]
                self._draw_poly(sk_mgr, s_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._revolve_360(ft_mgr)
                if f1 is not None:
                    f1.Name = "01_阶梯轴回转主基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_参数化阶梯传动轴", "参数化阶梯传动轴", "RB-GEN-SHF01", "steel45"

            elif kind == "swept_pipe":
                od_m = max(6.0, float(builder_cfg.get("pipe_od", 24.0))) / 1000.0
                br_m = max(od_m * 1.1, float(builder_cfg.get("bend_r", 40.0)) / 1000.0)
                wall_m = min(od_m * 0.35, max(1.0, float(builder_cfg.get("wall", 2.0))) / 1000.0)
                leg_m = br_m * 0.85
                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateLine(0.0, 0.0, 0.0, 0.0, leg_m, 0.0)
                mid_x = br_m * (1.0 - math.cos(math.pi / 4.0))
                mid_y = leg_m + br_m * math.sin(math.pi / 4.0)
                sk_mgr.Create3PointArc(0.0, leg_m, 0.0, br_m, leg_m + br_m, 0.0, mid_x, mid_y, 0.0)
                sk_mgr.CreateLine(br_m, leg_m + br_m, 0.0, br_m + leg_m, leg_m + br_m, 0.0)
                path_feat = self._finish_sketch_fully_defined(doc, sk_mgr, select_mark=4)
                if path_feat is not None:
                    fn_sw4 = getattr(ft_mgr, "InsertProtrusionSwept4", None)
                    if fn_sw4 is not None:
                        f1 = fn_sw4(
                            False, False, 0, False, False, 0, 0,
                            True, wall_m, 0.0, 0, 0,
                            True, True, True, 0.0, True,
                            True, od_m, 0,
                        )
                        if f1 is not None:
                            sw_wrap(f1).Name = "01_90度弯管扫描基体"
                file_stem, part_cn_name, part_no, mat_id = "RB_90度扫描弯管", "90度扫描弯管", "RB-GEN-SWP01", "sus304"

            elif kind in ("u_channel", "t_bracket"):
                L_m = max(20.0, float(builder_cfg.get("length", 80.0))) / 1000.0
                W_m = max(18.0, float(builder_cfg.get("width", 50.0))) / 1000.0
                H_m = max(16.0, float(builder_cfg.get("height", 40.0))) / 1000.0
                T_m = min(min(W_m, H_m) * 0.35, max(2.5, float(builder_cfg.get("thickness", 6.0))) / 1000.0)
                hw = W_m / 2.0
                if kind == "u_channel":
                    iw = hw - T_m
                    ut_pts = [(-hw, 0.0), (hw, 0.0), (hw, H_m), (iw, H_m), (iw, T_m), (-iw, T_m), (-iw, H_m), (-hw, H_m)]
                else:
                    ht = T_m / 2.0
                    ut_pts = [(-hw, 0.0), (hw, 0.0), (hw, T_m), (ht, T_m), (ht, H_m), (-ht, H_m), (-ht, T_m), (-hw, T_m)]
                self._begin_sketch(doc, sk_mgr, 2)
                self._draw_poly(sk_mgr, ut_pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, L_m, merge=True)
                if f1 is not None:
                    f1.Name = "01_U型槽基体" if kind == "u_channel" else "01_T型支架基体"
                file_stem = "RB_U型凹槽构件" if kind == "u_channel" else "RB_T型结构支架"
                part_cn_name = "U型凹槽构件" if kind == "u_channel" else "T型结构支架"
                part_no, mat_id = "RB-GEN-PRO01", "al6061"

            elif kind == "flange":
                od_m = max(24.0, float(builder_cfg.get("flange_od", 90.0))) / 1000.0
                ft_m = max(3.0, float(builder_cfg.get("flange_t", 8.0))) / 1000.0
                bod_m = min(od_m * 0.85, max(12.0, float(builder_cfg.get("boss_od", 44.0))) / 1000.0)
                th_m = max(ft_m + 0.004, float(builder_cfg.get("total_h", 32.0)) / 1000.0)
                bid_m = float(builder_cfg.get("bore_id", 20.0)) / 1000.0
                hd_m = float(builder_cfg.get("hole_d", 5.5)) / 1000.0
                h_cnt = int(builder_cfg.get("hole_count", 6))

                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, od_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, ft_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_圆形法兰底盘"

                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bod_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f2 = self._extrude_blind_from_coord(ft_mgr, 0.0, th_m, True, merge=True)
                if f2 is not None:
                    f2.Name = "02_中心导向凸台"

                if 0.002 < bid_m < bod_m * 0.88:
                    self._begin_sketch(doc, sk_mgr, 1)
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bid_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f3 = self._cut_through_all_both(ft_mgr)
                    if f3 is not None:
                        f3.Name = "03_中心贯穿内孔"

                pcd_r = (od_m / 2.0 + bod_m / 2.0) / 2.0
                if h_cnt >= 3 and hd_m >= 0.0015 and (pcd_r - hd_m / 2.0 > bod_m / 2.0 + 0.001):
                    self._begin_sketch(doc, sk_mgr, 1)
                    for idx_h in range(h_cnt):
                        ang = 2.0 * math.pi * idx_h / h_cnt
                        sk_mgr.CreateCircleByRadius(pcd_r * math.cos(ang), pcd_r * math.sin(ang), 0.0, hd_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f4 = self._cut_through_all_both(ft_mgr)
                    if f4 is not None:
                        f4.Name = "04_圆周均布安装孔"

                file_stem, part_cn_name, part_no, mat_id = "RB_圆周均布孔法兰轴套", "圆周均布孔法兰轴套", "RB-GEN-FLG01", "al6061"

            elif kind == "l_bracket":
                L_m = max(24.0, float(builder_cfg.get("length", 70.0))) / 1000.0
                W_m = max(20.0, float(builder_cfg.get("width", 50.0))) / 1000.0
                H_m = max(24.0, float(builder_cfg.get("height", 55.0))) / 1000.0
                T_m = min(min(L_m, H_m) * 0.4, max(3.0, float(builder_cfg.get("thickness", 6.0))) / 1000.0)
                rear_wall = bool(builder_cfg.get("rear_vertical_wall", False))

                self._begin_sketch(doc, sk_mgr, 2)
                if rear_wall:
                    # Horizontal base Z in [-L/2 .. +L/2] (u in [-L/2 .. +L/2]), rear vertical wall at Back Z = -L/2 (u = +L/2)!
                    hl = L_m / 2.0
                    pts = [(-hl, 0.0), (hl, 0.0), (hl, H_m), (hl - T_m, H_m), (hl - T_m, T_m), (-hl, T_m)]
                else:
                    pts = [(0.0, 0.0), (L_m, 0.0), (L_m, T_m), (T_m, T_m), (T_m, H_m), (0.0, H_m)]
                self._draw_poly(sk_mgr, pts)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_midplane(ft_mgr, W_m, merge=True)
                if f1 is not None:
                    f1.Name = "01_L型支架主基体"

                if bool(builder_cfg.get("with_rib", True)):
                    rib_t = max(0.003, T_m * 0.8)
                    ov = 0.0005
                    self._begin_sketch(doc, sk_mgr, 2)
                    if rear_wall:
                        hl = L_m / 2.0
                        r_pts = [(hl - T_m + ov, T_m - ov), (hl - T_m - L_m * 0.55, T_m - ov), (hl - T_m + ov, H_m * 0.65)]
                    else:
                        r_pts = [(T_m - ov, T_m - ov), (L_m * 0.62, T_m - ov), (T_m - ov, H_m * 0.62)]
                    self._draw_poly(sk_mgr, r_pts)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f2 = self._extrude_midplane(ft_mgr, rib_t, merge=True)
                    if f2 is not None:
                        f2.Name = "02_中央三角加强筋"

                hd_m = float(builder_cfg.get("hole_d", 0.0)) / 1000.0
                if hd_m >= 0.002 and not rear_wall:
                    # 4 mounting holes on horizontal base leg (-Z in world -> +u in Right Plane, so z in [-L_m .. -T_m])
                    self._begin_sketch(doc, sk_mgr, 1)
                    for sx in (-1.0, 1.0):
                        for uz in (T_m + (L_m - T_m) * 0.3, T_m + (L_m - T_m) * 0.78):
                            sk_mgr.CreateCircleByRadius(sx * (W_m * 0.32), uz, 0.0, hd_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f3 = self._cut_blind_from_coord(ft_mgr, T_m + 0.001, T_m + 0.003, False)
                    if f3 is not None:
                        f3.Name = "03_底板安装孔系"

                file_stem, part_cn_name, part_no, mat_id = "RB_L型带加强筋支架", "L型带加强筋电机支架", "RB-GEN-LBR01", "al6061"

            elif kind == "hollow_box":
                L_m = max(24.0, float(builder_cfg.get("length", 90.0))) / 1000.0
                W_m = max(20.0, float(builder_cfg.get("width", 65.0))) / 1000.0
                H_m = max(12.0, float(builder_cfg.get("height", 35.0))) / 1000.0
                wall_m = min(min(L_m, W_m) * 0.2, max(1.2, float(builder_cfg.get("wall", 2.5))) / 1000.0)
                fil_m = max(0.0, float(builder_cfg.get("fillet_r", 0.0))) / 1000.0

                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, L_m / 2.0, W_m / 2.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, H_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_外壳毛坯主基体"

                if fil_m >= 0.0005:
                    _, box_hb, edges_hb = self._get_true_solid_box_and_edges(doc)
                    v_edges = self._pick_target_edges(edges_hb, box_hb, "vertical_corners", fil_m)
                    if v_edges:
                        ff = self._apply_fillet_edges(doc, ft_mgr, v_edges, fil_m)
                        if ff is not None:
                            ff.Name = f"02_四角外圆角R{fil_m*1000:g}"

                # Shell top face open so inner corners are concentric with outer fillets!
                self._apply_shell_on_doc(doc, wall_m, "top")
                after_s = self._count_user_solid_features(doc)
                if len(after_s) >= 2:
                    try:
                        after_s[-1][2].Name = f"{len(after_s):02d}_顶面开口薄壁抽壳"
                    except Exception:
                        pass

                file_stem, part_cn_name, part_no, mat_id = "RB_薄壁电子外壳盒", "薄壁电子外壳盒", "RB-GEN-BOX01", "petg"

            else:
                # plate / rectangular block
                L_m = max(12.0, float(builder_cfg.get("length", 100.0))) / 1000.0
                W_m = max(10.0, float(builder_cfg.get("width", 60.0))) / 1000.0
                T_m = max(2.0, float(builder_cfg.get("thickness", 8.0))) / 1000.0
                bore_m = max(0.0, float(builder_cfg.get("center_bore", 0.0))) / 1000.0
                hd_m = max(0.0, float(builder_cfg.get("hole_d", 0.0))) / 1000.0

                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCenterRectangle(0.0, 0.0, 0.0, L_m / 2.0, W_m / 2.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f1 = self._extrude_blind_from_coord(ft_mgr, 0.0, T_m, True, merge=True)
                if f1 is not None:
                    f1.Name = "01_矩形主基体"

                if 0.002 < bore_m < min(L_m, W_m) * 0.8:
                    self._begin_sketch(doc, sk_mgr, 1)
                    sk_mgr.CreateCircleByRadius(0.0, 0.0, 0.0, bore_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f2 = self._cut_through_all_both(ft_mgr)
                    if f2 is not None:
                        f2.Name = "02_中心大孔切除"

                if 0.0018 <= hd_m < min(L_m, W_m) * 0.25:
                    margin_m = max(hd_m * 1.8, 0.008)
                    hx = max(hd_m, L_m / 2.0 - margin_m)
                    hy = max(hd_m, W_m / 2.0 - margin_m)
                    self._begin_sketch(doc, sk_mgr, 1)
                    for sx in (-1.0, 1.0):
                        for sy in (-1.0, 1.0):
                            sk_mgr.CreateCircleByRadius(sx * hx, sy * hy, 0.0, hd_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    f3 = self._cut_through_all_both(ft_mgr)
                    if f3 is not None:
                        f3.Name = "03_四角安装孔系"

                file_stem, part_cn_name, part_no, mat_id = "RB_参数化矩形基体", "参数化矩形结构件", "RB-GEN-PLT01", "al6061"

            # Execute sequential follow_up_ops for single-shot multi-clause compound models!
            follow_up_ops = builder_cfg.get("follow_up_ops") or []
            for op_item in follow_up_ops:
                if isinstance(op_item, dict) and op_item.get("op"):
                    self._execute_incremental_op_on_doc(doc, op_item)

            mat_preset = next((m for m in COMMON_MATERIALS if m["id"] == mat_id), COMMON_MATERIALS[3])
            self._apply_material_preset_on_doc(doc, mat_preset)

            self._set_custom_prop(doc, "图号", part_no)
            self._set_custom_prop(doc, "代号", part_no)
            self._set_custom_prop(doc, "名称", part_cn_name)
            self._set_custom_prop(doc, "材料", mat_preset["custom_display"])
            self._set_custom_prop(doc, "工艺", mat_preset["default_process"])
            self._set_custom_prop(doc, "备注", "Rockbell 建模向导参数化生成")

            doc.ClearSelection2(True)
            doc.ForceRebuild3(False)

            saved_path = ""
            if save_dir:
                saved_path = self._save_new_part_silent(app, doc, save_dir, file_stem)

            final_title = str(sw_get(doc, "GetTitle") or f"{file_stem}.SLDPRT")
            try:
                act_errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                app.ActivateDoc3(final_title, False, 0, act_errs)
                doc.ShowNamedView2("", 7)
                doc.ViewZoomtofit2()
            except Exception:
                pass

            return {"title": final_title, "path": saved_path, "kind": kind}

    # ========================================================================
    # Native SolidWorks Task Pane Add-in Compiler & Hot-Mounter
    # ========================================================================
    def _ensure_addin_built_and_hkcu_registered(self, repo_root: str) -> str:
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
        dll_path = self._ensure_addin_built_and_hkcu_registered(repo_root)
        bin_dir = os.path.dirname(dll_path)
        with com_sta_guard():
            app = self._get_app(allow_launch=allow_launch)
            app.Visible = True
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
            return {"loaded": True, "already_loaded": (code == 2), "code": code, "dll_path": dll_path}

    # ========================================================================
    # Topological Body / Edge / Cylindrical-Axis Inspection Helpers
    # ========================================================================
    def _count_user_solid_features(self, doc) -> List[Tuple[str, str, Any]]:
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

    def _get_true_solid_box_and_edges(self, doc, need_edges: bool = True):
        """Extract exact Parasolid GetBodyBox bounds and (when needed) classified IEdge records."""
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

            if not need_edges and b_xmin < b_xmax:
                continue

            for ed_raw in (sw_get(bd, "GetEdges") or []):
                ed = sw_wrap(ed_raw)
                c_center = None
                c_axis = None
                c_rad = 0.0
                try:
                    curve = sw_wrap(sw_get(ed, "GetCurve"))
                    if curve is not None and bool(sw_get(curve, "IsCircle")):
                        cp = sw_get(curve, "CircleParams")
                        if cp and len(cp) >= 7:
                            c_center = (float(cp[0]), float(cp[1]), float(cp[2]))
                            c_axis = (float(cp[3]), float(cp[4]), float(cp[5]))
                            c_rad = abs(float(cp[6]))
                except Exception:
                    pass

                v1 = sw_get(ed, "GetStartVertex")
                v2 = sw_get(ed, "GetEndVertex")
                if v1 is not None and v2 is not None:
                    try:
                        p1 = tuple(float(c) for c in sw_get(sw_wrap(v1), "GetPoint"))
                        p2 = tuple(float(c) for c in sw_get(sw_wrap(v2), "GetPoint"))
                        v_xs.extend([p1[0], p2[0]])
                        v_ys.extend([p1[1], p2[1]])
                        v_zs.extend([p1[2], p2[2]])
                        edge_records.append({
                            "edge": ed,
                            "is_circle": False,
                            "is_arc": (c_rad > 1e-6),
                            "p1": p1,
                            "p2": p2,
                            "center": c_center,
                            "axis": c_axis,
                            "radius": c_rad,
                        })
                        continue
                    except Exception:
                        pass

                edge_records.append({
                    "edge": ed,
                    "is_circle": True,
                    "is_arc": True,
                    "p1": None,
                    "p2": None,
                    "center": c_center,
                    "axis": c_axis,
                    "radius": c_rad,
                })

        if b_xmin < b_xmax:
            box6 = (b_xmin, b_ymin, b_zmin, b_xmax, b_ymax, b_zmax)
        elif v_xs:
            box6 = (min(v_xs), min(v_ys), min(v_zs), max(v_xs), max(v_ys), max(v_zs))
        else:
            box6 = (-0.03, -0.03, -0.03, 0.03, 0.03, 0.03)
        return bodies, box6, edge_records

    def _probe_local_surface_coord(self, bodies: list, axis: str, c1: float, c2: float, want_max: bool, fallback: float) -> float:
        """Find the true local solid surface coordinate along `axis` ('x'|'y'|'z') at cross-section point `(c1, c2)`.
        Prevents blind holes/counterbores on stepped L/U/T/flanged parts from starting in empty air at global `ymax`!"""
        planar_hits = []
        any_hits = []
        tol = 0.00025
        for bd_raw in (bodies or []):
            bd = sw_wrap(bd_raw)
            for fc_raw in (sw_get(bd, "GetFaces") or []):
                fc = sw_wrap(fc_raw)
                fb = sw_get(fc, "GetBox")
                if not fb or len(fb) < 6:
                    continue
                fx0, fy0, fz0, fx1, fy1, fz1 = [float(v) for v in fb[:6]]
                if axis == "y":
                    if (fx0 - tol <= c1 <= fx1 + tol) and (fz0 - tol <= c2 <= fz1 + tol):
                        any_hits.extend([fy0, fy1])
                        if abs(fy1 - fy0) < 0.0006:
                            planar_hits.append(0.5 * (fy0 + fy1))
                elif axis == "x":
                    if (fy0 - tol <= c1 <= fy1 + tol) and (fz0 - tol <= c2 <= fz1 + tol):
                        any_hits.extend([fx0, fx1])
                        if abs(fx1 - fx0) < 0.0006:
                            planar_hits.append(0.5 * (fx0 + fx1))
                else:
                    if (fx0 - tol <= c1 <= fx1 + tol) and (fy0 - tol <= c2 <= fy1 + tol):
                        any_hits.extend([fz0, fz1])
                        if abs(fz1 - fz0) < 0.0006:
                            planar_hits.append(0.5 * (fz0 + fz1))
        hits = planar_hits if len(planar_hits) >= 2 else any_hits
        if not hits:
            return fallback
        return max(hits) if want_max else min(hits)

    def _detect_primary_cylinder_axis(self, edge_records: list) -> str:
        """Detect dominant rotational axis ('x', 'y', or 'z') of a cylindrical/revolved part."""
        votes = {"x": 0.0, "y": 0.0, "z": 0.0}
        for r in edge_records:
            if r["is_circle"] and r["axis"] is not None and r["radius"] > 0.001:
                ax, ay, az = abs(r["axis"][0]), abs(r["axis"][1]), abs(r["axis"][2])
                if ax > 0.85:
                    votes["x"] += r["radius"]
                elif ay > 0.85:
                    votes["y"] += r["radius"]
                elif az > 0.85:
                    votes["z"] += r["radius"]
        best = max(votes.items(), key=lambda kv: kv[1])
        return best[0] if best[1] > 0 else "y"

    def _find_cylindrical_segment_bounds(self, edge_records: list, box6: tuple, target_d_mm: float, rot_ax: str) -> Tuple[float, float, float]:
        """Locate axial [seg_min, seg_max] and radius (m) of a shaft segment matching target_d_mm."""
        ax_idx = {"x": 0, "y": 1, "z": 2}[rot_ax]
        mins = [box6[0], box6[1], box6[2]]
        maxs = [box6[3], box6[4], box6[5]]
        target_r = (target_d_mm / 2.0) / 1000.0 if target_d_mm > 0 else 0.0

        coords = []
        matched_r = target_r
        if target_r > 0:
            for r in edge_records:
                if (r["is_circle"] or r.get("is_arc")) and r["center"] is not None and abs(r["radius"] - target_r) < 0.0015:
                    coords.append(r["center"][ax_idx])
                    matched_r = r["radius"]
        if len(coords) >= 2:
            return min(coords), max(coords), matched_r
        if len(coords) == 1:
            c0 = coords[0]
            # Match to nearer extreme end if it's an end segment
            if abs(c0 - mins[ax_idx]) < abs(c0 - maxs[ax_idx]):
                return mins[ax_idx], c0, matched_r
            return c0, maxs[ax_idx], matched_r
        return mins[ax_idx], maxs[ax_idx], (matched_r if matched_r > 0 else (maxs[(ax_idx + 1) % 3] - mins[(ax_idx + 1) % 3]) / 2.0)

    def _pick_target_edges(self, edge_records: list, box6: tuple, edge_target: str, size_m: float, target_seg_d_mm: float = 0.0) -> list:
        """Select geometric IEdge objects matching fine-grained colloquial Chinese edge descriptions."""
        xmin, ymin, zmin, xmax, ymax, zmax = box6
        spans = [max(1e-4, xmax - xmin), max(1e-4, ymax - ymin), max(1e-4, zmax - zmin)]
        mins = [xmin, ymin, zmin]
        maxs = [xmax, ymax, zmax]
        tol = max(0.0008, min(spans) * 0.04)

        rot_ax = self._detect_primary_cylinder_axis(edge_records)
        rot_idx = {"x": 0, "y": 1, "z": 2}[rot_ax]

        def linear_edges():
            return [r for r in edge_records if not r["is_circle"] and not r.get("is_arc") and r["p1"] is not None]

        def circle_edges():
            return [r for r in edge_records if r["is_circle"] and r["center"] is not None and r["radius"] > 0.0004]

        # 1. Vertical corners (parallel to Y)
        def find_vertical_corners(outer_only: bool = True):
            out = []
            for r in linear_edges():
                p1, p2 = r["p1"], r["p2"]
                if abs(p1[0] - p2[0]) < 1e-4 and abs(p1[2] - p2[2]) < 1e-4 and abs(p1[1] - p2[1]) > 0.0015:
                    if not outer_only:
                        out.append(r["edge"])
                    else:
                        on_x = abs(p1[0] - xmin) < tol or abs(p1[0] - xmax) < tol
                        on_z = abs(p1[2] - zmin) < tol or abs(p1[2] - zmax) < tol
                        if on_x and on_z:
                            out.append(r["edge"])
            return out

        # 2. Four corners along thinnest/extrusion axis
        def find_four_corners():
            vc = find_vertical_corners(outer_only=True)
            if len(vc) >= 4:
                return vc
            thin_ax = min((0, 1, 2), key=lambda a: spans[a] * (0.92 if a == 1 else 1.0))
            u_ax, v_ax = [a for a in (0, 1, 2) if a != thin_ax]
            out = []
            for r in linear_edges():
                p1, p2 = r["p1"], r["p2"]
                if abs(p1[u_ax] - p2[u_ax]) < 1e-4 and abs(p1[v_ax] - p2[v_ax]) < 1e-4:
                    on_u = abs(p1[u_ax] - mins[u_ax]) < tol or abs(p1[u_ax] - maxs[u_ax]) < tol
                    on_v = abs(p1[v_ax] - mins[v_ax]) < tol or abs(p1[v_ax] - maxs[v_ax]) < tol
                    if on_u and on_v:
                        out.append(r["edge"])
            return out

        # 3. Top horizontal shoulder edges: left/right (parallel to Z) vs front/back (parallel to X)
        if edge_target == "top_left_right_edges":
            cands = []
            for r in linear_edges():
                p1, p2 = r["p1"], r["p2"]
                if abs(p1[1] - ymax) < tol and abs(p2[1] - ymax) < tol and abs(p1[0] - p2[0]) < 1e-4 and abs(p1[2] - p2[2]) > 0.002:
                    cands.append((p1[0], r["edge"]))
            if cands:
                xs = [c[0] for c in cands]
                min_x, max_x = min(xs), max(xs)
                return [ed for x_v, ed in cands if abs(x_v - min_x) < tol or abs(x_v - max_x) < tol]

        if edge_target == "top_front_back_edges":
            out = []
            for r in linear_edges():
                p1, p2 = r["p1"], r["p2"]
                if abs(p1[1] - ymax) < tol and abs(p2[1] - ymax) < tol and abs(p1[2] - p2[2]) < 1e-4 and abs(p1[0] - p2[0]) > 0.002:
                    if abs(p1[2] - zmin) < tol or abs(p1[2] - zmax) < tol:
                        out.append(r["edge"])
            if out:
                return out

        # 4. Neck / Shoulder root junction edges (circular OR linear interior step intersections!)
        if edge_target == "neck_junction":
            circs = circle_edges()
            out_c = []
            if circs:
                max_r = max(r["radius"] for r in circs)
                for r in circs:
                    c_pos = r["center"][rot_idx]
                    at_end = abs(c_pos - mins[rot_idx]) < tol or abs(c_pos - maxs[rot_idx]) < tol
                    if not at_end and r["radius"] < max_r - 0.0008:
                        out_c.append(r["edge"])
                if out_c:
                    return out_c
            # Linear interior step root edges (e.g. upright pillar meeting base plate top face at y ∈ (ymin+tol, ymax-tol))
            out_l = []
            for r in linear_edges():
                p1, p2 = r["p1"], r["p2"]
                if abs(p1[1] - p2[1]) < 1e-4 and (ymin + tol < p1[1] < ymax - tol):
                    in_x = xmin + tol < (p1[0] + p2[0]) / 2.0 < xmax - tol
                    in_z = zmin + tol < (p1[2] + p2[2]) / 2.0 < zmax - tol
                    if in_x or in_z:
                        out_l.append(r["edge"])
            if out_l:
                return out_l

        # 5. End cap by specific shaft diameter ("直径36那头最外面的圆端面")
        if edge_target == "end_cap_by_diam" and target_seg_d_mm > 0:
            tr = (target_seg_d_mm / 2.0) / 1000.0
            out = []
            for r in circle_edges():
                c_pos = r["center"][rot_idx]
                at_end = abs(c_pos - mins[rot_idx]) < tol or abs(c_pos - maxs[rot_idx]) < tol
                if at_end and abs(r["radius"] - tr) < 0.0015:
                    out.append(r["edge"])
            if out:
                return out

        # 6. Max-radius circular rims (e.g. dumbbell 4 outer weight rims or pulley/disc outer rims)
        if edge_target in ("max_radius_circles", "max_radius_top_circle"):
            circs = circle_edges()
            if circs:
                max_r = max(r["radius"] for r in circs)
                max_pool = [r for r in circs if abs(r["radius"] - max_r) < 0.0015]
                if edge_target == "max_radius_top_circle" and max_pool:
                    top_y = max(r["center"][1] for r in max_pool)
                    return [r["edge"] for r in max_pool if abs(r["center"][1] - top_y) < tol]
                out = [r["edge"] for r in max_pool]
                if out:
                    return out

        # 7. Top/bottom inner hole rim vs all inner hole rims
        if edge_target in ("top_hole_edges", "bottom_hole_edges", "hole_edges"):
            circs = circle_edges()
            if circs:
                max_outer_r = max(spans) * 0.44
                holes = [r for r in circs if r["radius"] < max_outer_r]
                if target_seg_d_mm > 0:
                    tr_m = (target_seg_d_mm / 2.0) / 1000.0
                    matched_h = [r for r in holes if abs(r["radius"] - tr_m) < 0.0015]
                    if matched_h:
                        holes = matched_h
                if edge_target == "top_hole_edges":
                    top_h = [r["edge"] for r in holes if abs(r["center"][1] - ymax) < tol]
                    if top_h:
                        return top_h
                if edge_target == "bottom_hole_edges":
                    bot_h = [r["edge"] for r in holes if abs(r["center"][1] - ymin) < tol]
                    if bot_h:
                        return bot_h
                if holes:
                    cx_b, cz_b = (xmin + xmax) / 2.0, (zmin + zmax) / 2.0
                    coax = [r for r in holes if math.hypot(r["center"][0] - cx_b, r["center"][2] - cz_b) < 0.002]
                    if coax:
                        min_cr = min(r["radius"] for r in coax)
                        coax = [r for r in coax if abs(r["radius"] - min_cr) < 0.0015]
                    pool = coax if coax else holes
                    ext_mouths = [r["edge"] for r in pool if abs(r["center"][1] - ymin) < tol or abs(r["center"][1] - ymax) < tol]
                    return ext_mouths if ext_mouths else [r["edge"] for r in pool]

        def find_face_perimeter(target_y: float):
            plane_circs = [
                r for r in edge_records
                if r["is_circle"] and r["center"] is not None and abs(r["center"][1] - target_y) < tol and r["radius"] > 0.001
            ]
            plane_lins = [
                r for r in edge_records
                if not r["is_circle"] and r["p1"] is not None
                and abs(r["p1"][1] - target_y) < tol and abs(r["p2"][1] - target_y) < tol
            ]
            if plane_circs and not plane_lins:
                local_max_r = max(r["radius"] for r in plane_circs)
                return [r["edge"] for r in plane_circs if abs(r["radius"] - local_max_r) < 0.0015]
            if plane_lins:
                pxs = [p[0] for r in plane_lins for p in (r["p1"], r["p2"])]
                pzs = [p[2] for r in plane_lins for p in (r["p1"], r["p2"])]
                lx0, lx1, lz0, lz1 = min(pxs), max(pxs), min(pzs), max(pzs)
                out = []
                for r in plane_lins:
                    p1, p2 = r["p1"], r["p2"]
                    p1_on_box = abs(p1[0] - lx0) < tol or abs(p1[0] - lx1) < tol or abs(p1[2] - lz0) < tol or abs(p1[2] - lz1) < tol
                    p2_on_box = abs(p2[0] - lx0) < tol or abs(p2[0] - lx1) < tol or abs(p2[2] - lz0) < tol or abs(p2[2] - lz1) < tol
                    on_p = (
                        (abs(p1[0] - lx0) < tol and abs(p2[0] - lx0) < tol)
                        or (abs(p1[0] - lx1) < tol and abs(p2[0] - lx1) < tol)
                        or (abs(p1[2] - lz0) < tol and abs(p2[2] - lz0) < tol)
                        or (abs(p1[2] - lz1) < tol and abs(p2[2] - lz1) < tol)
                        or (bool(r.get("is_arc")) and p1_on_box and p2_on_box)
                    )
                    if on_p:
                        out.append(r["edge"])
                if out:
                    return out
            if plane_circs:
                local_max_r = max(r["radius"] for r in plane_circs)
                return [r["edge"] for r in plane_circs if abs(r["radius"] - local_max_r) < 0.0015]
            return []

        if edge_target == "vertical_corners":
            picked = find_vertical_corners(outer_only=True)
            if picked:
                return picked
        if edge_target == "four_corners":
            picked = find_four_corners()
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
        if edge_target == "all_outer":
            out_all = []
            for r in linear_edges():
                p1, p2 = r["p1"], r["p2"]
                on_b1 = sum([abs(p1[0] - xmin) < tol or abs(p1[0] - xmax) < tol, abs(p1[1] - ymin) < tol or abs(p1[1] - ymax) < tol, abs(p1[2] - zmin) < tol or abs(p1[2] - zmax) < tol])
                on_b2 = sum([abs(p2[0] - xmin) < tol or abs(p2[0] - xmax) < tol, abs(p2[1] - ymin) < tol or abs(p2[1] - ymax) < tol, abs(p2[2] - zmin) < tol or abs(p2[2] - zmax) < tol])
                if on_b1 >= 2 and on_b2 >= 2:
                    out_all.append(r["edge"])
            if out_all:
                return out_all
        if edge_target == "smart_outer" and (size_m * 2.0 >= min(spans) * 0.85):
            picked = find_four_corners()
            if picked:
                return picked

        combined = find_face_perimeter(ymax) + find_face_perimeter(ymin)
        if combined:
            return combined
        corners = find_four_corners()
        if corners:
            return corners
        return [r["edge"] for r in edge_records[:12]]

    def _apply_fillet_edges(self, doc, ft_mgr, target_edges: list, r_m: float):
        before = len(self._count_user_solid_features(doc))
        doc.ClearSelection2(True)
        for idx_e, ed in enumerate(target_edges):
            ed.Select2(idx_e > 0, 1)
        empty_arr = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [])
        fn_fil3 = getattr(ft_mgr, "FeatureFillet3", None)
        created = None
        if fn_fil3 is not None:
            try:
                created = fn_fil3(
                    195, r_m, r_m, 0.0, 0, 0, 0,
                    empty_arr, empty_arr, empty_arr, empty_arr, empty_arr, empty_arr, empty_arr,
                )
            except Exception:
                created = None
        if created is None:
            doc.ClearSelection2(True)
            for idx_e, ed in enumerate(target_edges):
                ed.Select2(idx_e > 0, 0)
            try:
                doc.FeatureFillet(r_m, False, False, False, 0)
            except Exception:
                pass
            after_f = self._count_user_solid_features(doc)
            if len(after_f) > before:
                created = after_f[-1][2]
        return sw_wrap(created) if created is not None else None

    def _apply_chamfer_edges(self, doc, ft_mgr, target_edges: list, w_m: float):
        before = len(self._count_user_solid_features(doc))
        doc.ClearSelection2(True)
        for idx_e, ed in enumerate(target_edges):
            ed.Select2(idx_e > 0, 4)
        fn_ch = getattr(ft_mgr, "InsertFeatureChamfer", None)
        created = None
        if fn_ch is not None:
            for ch_opts, ch_type in ((1, 1), (0, 1), (1, 2)):
                try:
                    created = fn_ch(ch_opts, ch_type, w_m, math.pi / 4.0, w_m, 0.0, 0.0, 0.0)
                    if created is not None:
                        break
                except Exception:
                    created = None
        if created is None:
            doc.ClearSelection2(True)
            for idx_e, ed in enumerate(target_edges):
                ed.Select2(idx_e > 0, 0)
            try:
                doc.FeatureChamfer(w_m, math.pi / 4.0, False)
            except Exception:
                pass
            after_f = self._count_user_solid_features(doc)
            if len(after_f) > before:
                created = after_f[-1][2]
        return sw_wrap(created) if created is not None else None

    def _apply_shell_on_doc(self, doc, w_m: float, open_face: str):
        bodies = doc.GetBodies2(0, True) or []
        before = len(self._count_user_solid_features(doc))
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
                        f_cx = (float(fb[0]) + float(fb[3])) / 2.0
                        f_cy = (float(fb[1]) + float(fb[4])) / 2.0
                        f_cz = (float(fb[2]) + float(fb[5])) / 2.0
                        area = float(sw_get(fc, "GetArea") or 0.0)
                        coord_score = {
                            "top": f_cy,
                            "bottom": -f_cy,
                            "right": f_cx,
                            "left": -f_cx,
                            "front": f_cz,
                            "back": -f_cz,
                        }.get(open_face, f_cy)
                        sc = coord_score * 100.0 + area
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
        return after_f[-1][2] if len(after_f) > before else None

    def _resolve_anchor_xyz(self, anchors: dict, box6: tuple, off_x_m: float = 0.0, off_y_m: float = 0.0, edge_records: Optional[list] = None) -> Tuple[float, float, float]:
        """Resolve human relative coordinates ('离左边30', '离底面高42', '左边大头圆筒正中心') into exact meters."""
        xmin, ymin, zmin, xmax, ymax, zmax = box6
        cx, cy, cz = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0, (zmin + zmax) / 2.0

        boss_xs = sorted({
            round(r["center"][0], 5) for r in (edge_records or [])
            if (r["is_circle"] or r.get("is_arc")) and r["center"] is not None and r["axis"] is not None and abs(r["axis"][1]) > 0.85
        })
        left_boss_x = boss_xs[0] if boss_xs else xmin
        right_boss_x = boss_xs[-1] if boss_xs else xmax

        x = cx + off_x_m
        if anchors.get("boss_center") == "left_boss":
            x = left_boss_x
        elif anchors.get("boss_center") == "right_boss":
            x = right_boss_x
        elif "x_from_left_boss" in anchors:
            x = left_boss_x + float(anchors["x_from_left_boss"]) / 1000.0
        elif "x_offset_center" in anchors:
            x = cx + float(anchors["x_offset_center"]) / 1000.0
        elif "x_from_left" in anchors:
            x = xmin + float(anchors["x_from_left"]) / 1000.0
        elif "x_from_right" in anchors:
            x = xmax - float(anchors["x_from_right"]) / 1000.0

        y = cy + off_y_m
        if "y_from_bottom" in anchors:
            y = ymin + float(anchors["y_from_bottom"]) / 1000.0
        elif "y_from_top" in anchors:
            y = ymax - float(anchors["y_from_top"]) / 1000.0

        z = cz + off_y_m
        if "z_from_front" in anchors:
            z = zmax - float(anchors["z_from_front"]) / 1000.0
        elif "z_from_back" in anchors:
            z = zmin + float(anchors["z_from_back"]) / 1000.0
        else:
            z = cz

        return x, y, z

    # ========================================================================
    # Universal Compositional Incremental Feature Executor (24+ Operations)
    # ========================================================================
    def _execute_incremental_op_on_doc(self, doc, op_cfg: Dict[str, Any]) -> Dict[str, Any]:
        sk_mgr = sw_wrap(sw_get(doc, "SketchManager"))
        try:
            if sw_get(sk_mgr, "ActiveSketch") is not None:
                sk_mgr.InsertSketch(True)
        except Exception:
            pass
        doc.ClearSelection2(True)

        op = str(op_cfg.get("op") or "cut_hole")
        anchors = op_cfg.get("anchors") or {}
        need_edges = (
            op in ("add_fillet", "add_chamfer", "cut_wrench_flats", "cut_keyway", "cut_outer_groove", "add_symmetric_ribs")
            or ("boss_center" in anchors)
            or ("x_from_left_boss" in anchors)
            or (op == "cut_corner_holes" and (float(op_cfg.get("cbore_d", 0.0)) > 0 or float(op_cfg.get("pitch_u", 0.0)) > 0))
            or (op == "cut_obround_slot" and float(op_cfg.get("depth", 0.0)) > 0)
            or (op not in (
                "add_fillet", "add_chamfer", "add_shell", "cut_hole", "cut_bolt_circle", "cut_corner_holes",
                "cut_obround_slot", "cut_linear_holes", "cut_rect_slot", "cut_dovetail_slot", "cut_t_slot",
                "add_corner_bosses", "cut_wrench_flats", "cut_keyway", "cut_slope_wedge", "cut_hemisphere_dimple",
                "cut_outer_groove", "cut_annular_pocket", "add_transverse_barrel", "add_symmetric_ribs",
                "add_twin_ears", "add_radial_lugs", "cut_slice", "add_box_boss", "add_polygon_boss", "add_sphere_boss",
            ) and str(op_cfg.get("position") or "") in ("end_a", "end_b"))
            or (op == "add_cylinder_boss" and str(op_cfg.get("position") or "") in ("end_a", "end_b"))
        )
        bodies, box6, edge_records = self._get_true_solid_box_and_edges(doc, need_edges=need_edges)
        if not bodies:
            raise SWBridgeError("当前打开的是空白零件（还没有任何三维实体）！请先在【第 1 步】生成主基体，再来【下一步】叠加特征。")
        xmin, ymin, zmin, xmax, ymax, zmax = box6
        cx, cy, cz = (xmin + xmax) / 2.0, (ymin + ymax) / 2.0, (zmin + zmax) / 2.0
        span_x, span_y, span_z = max(0.004, xmax - xmin), max(0.004, ymax - ymin), max(0.004, zmax - zmin)

        existing_feats = self._count_user_solid_features(doc)
        next_idx = len(existing_feats) + 1
        ft_mgr = sw_wrap(sw_get(doc, "FeatureManager"))
        created_feat = None
        extra_created: List[Tuple[str, Any]] = []
        feat_label = "追加结构特征"

        if op == "add_fillet":
            r_mm = max(0.3, float(op_cfg.get("radius", 5.0)))
            r_m = r_mm / 1000.0
            target_kind = str(op_cfg.get("edge_target") or "smart_outer")
            seg_d = float(op_cfg.get("target_segment_d", 0.0))
            if target_kind in ("top_outer", "bottom_outer", "all_outer") and r_mm > (span_y * 1000.0) + 0.15:
                sy_mm = span_y * 1000.0
                sug_r = max(0.5, round(sy_mm * 0.75, 1))
                raise SWBridgeError(
                    f"倒顶/底面水平边圆角 R{r_mm:g} mm 超出零件厚度：当前零件高度/厚度总共只有 {sy_mm:.1f} mm，"
                    f"顶/底面边线的圆角半径不能大于板厚（建议 ≤ R{sug_r:g} mm）！"
                    f"如果你其实是想把板子外周四个直角拐弯磨圆，请改写『把外边四个竖角倒半径 {r_mm:g} 的圆角』。"
                )
            target_edges = self._pick_target_edges(edge_records, box6, target_kind, r_m, seg_d)
            if not target_edges:
                raise SWBridgeError("当前零件上未找到可倒圆角的对应棱边。")
            created_feat = self._apply_fillet_edges(doc, ft_mgr, target_edges, r_m)
            feat_label = f"圆角R{r_mm:g}"

        elif op == "add_chamfer":
            w_mm = max(0.2, float(op_cfg.get("width", 2.0)))
            w_m = w_mm / 1000.0
            target_kind = str(op_cfg.get("edge_target") or "smart_outer")
            seg_d = float(op_cfg.get("target_segment_d", 0.0))
            if target_kind in ("top_outer", "bottom_outer", "all_outer") and w_mm > (span_y * 1000.0) + 0.15:
                sy_mm = span_y * 1000.0
                sug_c = max(0.3, round(sy_mm * 0.7, 1))
                raise SWBridgeError(
                    f"倒顶/底面边斜角 C{w_mm:g} mm 超出零件厚度：当前零件高度/厚度总共只有 {sy_mm:.1f} mm，"
                    f"顶/底面边线的 45° 斜角宽度不能大于板厚（建议 ≤ C{sug_c:g} mm）！"
                )
            target_edges = self._pick_target_edges(edge_records, box6, target_kind, w_m, seg_d)
            if not target_edges:
                raise SWBridgeError("当前零件上未找到可倒斜角的对应棱边。")
            created_feat = self._apply_chamfer_edges(doc, ft_mgr, target_edges, w_m)
            feat_label = f"倒角C{w_mm:g}"

        elif op == "add_shell":
            w_mm = max(0.5, float(op_cfg.get("wall", 2.5)))
            min_span_mm = min(span_x, span_y, span_z) * 1000.0
            if w_mm * 2.0 >= min_span_mm - 0.25:
                sug_w = max(0.5, round(min_span_mm * 0.22, 1))
                raise SWBridgeError(
                    f"抽壳壁厚超出零件尺寸：当前零件最薄方向总共只有 {min_span_mm:.1f} mm，"
                    f"而你输入的单边壁厚为 {w_mm:g} mm（两侧壁厚合计 {w_mm * 2.0:g} mm 已超过零件厚度），无法掏空！"
                    f"请将壁厚改小到 {sug_w:g} mm 以内。"
                )
            open_face = str(op_cfg.get("open_face") or "top")
            created_feat = self._apply_shell_on_doc(doc, w_mm / 1000.0, open_face)
            feat_label = f"薄壁抽壳{w_mm:g}mm"

        elif op == "cut_hole":
            hd_m = max(1.0, float(op_cfg.get("hole_d", 16.0))) / 1000.0
            hd_mm = hd_m * 1000.0
            depth_m = max(0.0, float(op_cfg.get("depth", 0.0))) / 1000.0
            axis = str(op_cfg.get("axis") or "y")
            entry = str(op_cfg.get("entry_side") or ("bottom" if axis == "y" and op_cfg.get("position") == "bottom" else "top"))
            ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
            oy_m = float(op_cfg.get("off_y", 0.0)) / 1000.0
            cb_d_m = max(0.0, float(op_cfg.get("cbore_d", 0.0))) / 1000.0
            cb_h_m = max(0.0, float(op_cfg.get("cbore_h", 0.0))) / 1000.0
            only_wall = bool(op_cfg.get("only_wall", False))
            sym_lr = bool(op_cfg.get("symmetric_lr", False))

            if axis == "y":
                fw1, fw2, max_dp_mm = span_x * 1000.0, span_z * 1000.0, span_y * 1000.0
            elif axis == "x":
                fw1, fw2, max_dp_mm = span_z * 1000.0, span_y * 1000.0, span_x * 1000.0
            else:
                fw1, fw2, max_dp_mm = span_x * 1000.0, span_y * 1000.0, span_z * 1000.0

            if hd_mm >= max(fw1, fw2) - 0.2:
                sug_hd = max(1.5, round(min(fw1, fw2) * 0.65, 1))
                raise SWBridgeError(
                    f"孔径过大超出当前零件：当前零件该面总尺寸仅为 {fw1:.1f} × {fw2:.1f} mm，"
                    f"你输入的孔直径 Ø{hd_mm:g} mm 比零件还大，会把整个零件切没！请改小到 Ø{sug_hd:g} mm 以内。"
                )
            if depth_m > 0.0003 and (depth_m * 1000.0) > max_dp_mm + 0.5:
                sug_dp = max(1.0, round(max_dp_mm - 2.0, 1))
                raise SWBridgeError(
                    f"盲孔深度超出零件厚度：当前零件沿钻孔方向总厚只有 {max_dp_mm:.1f} mm，"
                    f"而你输入的盲孔深度为 {depth_m * 1000.0:g} mm（已直接穿透零件）！"
                    f"若要打穿请改写『通孔』；若要留底盲孔请把深度改到 {sug_dp:g} mm 以内。"
                )

            px, py, pz = self._resolve_anchor_xyz(anchors, box6, ox_m, oy_m, edge_records)
            if axis == "y" and not (sym_lr or "sym_x_margin" in anchors or "sym_x_spacing" in anchors):
                if (px + hd_m / 2.0 <= xmin + 0.0003) or (px - hd_m / 2.0 >= xmax - 0.0003) or (pz + hd_m / 2.0 <= zmin + 0.0003) or (pz - hd_m / 2.0 >= zmax - 0.0003):
                    raise SWBridgeError(
                        f"打孔位置跑出零件外面了：当前零件水平尺寸只有 {span_x * 1000.0:.1f} × {span_z * 1000.0:.1f} mm，"
                        f"你指定的距边缘/中心偏移量已超出零件范围（打在空气里）！请减小偏移距离。"
                    )

            if axis == "y":
                pts_xz = []
                if sym_lr or "sym_x_margin" in anchors:
                    mg = float(anchors.get("sym_x_margin", 20.0)) / 1000.0
                    pts_xz = [(xmin + mg, pz), (xmax - mg, pz)]
                elif "sym_x_spacing" in anchors:
                    sp = float(anchors["sym_x_spacing"]) / 1000.0
                    pts_xz = [(cx - sp / 2.0, pz), (cx + sp / 2.0, pz)]
                else:
                    pts_xz = [(px, pz)]

                self._begin_sketch(doc, sk_mgr, 1)
                for hx, hz in pts_xz:
                    sk_mgr.CreateCircleByRadius(hx, -hz, 0.0, hd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)

                hx0, hz0 = pts_xz[0]
                local_top_y = self._probe_local_surface_coord(bodies, "y", hx0, hz0, True, ymax)
                local_bot_y = self._probe_local_surface_coord(bodies, "y", hx0, hz0, False, ymin)

                if depth_m > 0.0003:
                    local_thick_mm = max(0.5, (local_top_y - local_bot_y) * 1000.0)
                    if (depth_m * 1000.0) > local_thick_mm + 0.35:
                        # Clean up unconsumed sketch before raising friendly millimeter error!
                        doc.ClearSelection2(True)
                        raise SWBridgeError(
                            f"盲孔深度超出该位置实际板厚：打孔位置处实体厚度为 {local_thick_mm:.1f} mm，"
                            f"而盲孔深度为 {depth_m * 1000.0:g} mm（会直接打穿底面）！若要打穿请写『通孔』，留底盲孔请改小深度。"
                        )
                    if entry == "bottom":
                        created_feat = self._cut_blind_from_coord(ft_mgr, local_bot_y, depth_m, True)
                        feat_label = f"底面盲孔或止口Ø{hd_m*1000:g}"
                    else:
                        created_feat = self._cut_blind_from_coord(ft_mgr, local_top_y, depth_m, False)
                        feat_label = f"顶面盲孔Ø{hd_m*1000:g}"
                elif only_wall:
                    wall_cut = min(span_y * 0.45, 0.012)
                    created_feat = self._cut_blind_from_coord(ft_mgr, local_top_y, wall_cut, False)
                    feat_label = f"顶盖通孔Ø{hd_m*1000:g}"
                else:
                    created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = f"竖向通孔Ø{hd_m*1000:g}"

                if cb_d_m > hd_m + 0.0005 and cb_h_m > 0.0003:
                    self._begin_sketch(doc, sk_mgr, 1)
                    for hx, hz in pts_xz:
                        sk_mgr.CreateCircleByRadius(hx, -hz, 0.0, cb_d_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    fcb = (
                        self._cut_blind_from_coord(ft_mgr, local_bot_y, cb_h_m, True)
                        if entry == "bottom"
                        else self._cut_blind_from_coord(ft_mgr, local_top_y, cb_h_m, False)
                    )
                    if fcb is not None:
                        extra_created.append((f"台阶沉头孔Ø{cb_d_m*1000:g}", fcb))

            elif axis == "x":
                self._begin_sketch(doc, sk_mgr, 2)
                sk_mgr.CreateCircleByRadius(-pz, py, 0.0, hd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                if depth_m > 0.0003:
                    if entry == "left":
                        created_feat = self._cut_blind_from_coord(ft_mgr, xmin, depth_m, True)
                    else:
                        created_feat = self._cut_blind_from_coord(ft_mgr, xmax, depth_m, False)
                    feat_label = f"侧向盲孔Ø{hd_m*1000:g}"
                else:
                    created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = f"横向通孔Ø{hd_m*1000:g}"

                if cb_d_m > hd_m + 0.0005 and cb_h_m > 0.0003:
                    self._begin_sketch(doc, sk_mgr, 2)
                    sk_mgr.CreateCircleByRadius(-pz, py, 0.0, cb_d_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    fcb = (
                        self._cut_blind_from_coord(ft_mgr, xmin, cb_h_m, True)
                        if entry == "left"
                        else self._cut_blind_from_coord(ft_mgr, xmax, cb_h_m, False)
                    )
                    if fcb is not None:
                        extra_created.append((f"侧沉头坑Ø{cb_d_m*1000:g}", fcb))

            else:
                # axis == "z" (Front Plane XY)
                pts_xy = []
                if "sym_x_spacing" in anchors:
                    sp = float(anchors["sym_x_spacing"]) / 1000.0
                    pts_xy = [(cx - sp / 2.0, py), (cx + sp / 2.0, py)]
                elif "sym_x_margin" in anchors:
                    mg = float(anchors["sym_x_margin"]) / 1000.0
                    pts_xy = [(xmin + mg, py), (xmax - mg, py)]
                else:
                    pts_xy = [(px, py)]
                self._begin_sketch(doc, sk_mgr, 0)
                for hx, hy in pts_xy:
                    sk_mgr.CreateCircleByRadius(hx, hy, 0.0, hd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                if depth_m > 0.0003:
                    if entry == "back":
                        created_feat = self._cut_blind_from_coord(ft_mgr, zmin, depth_m, True)
                    else:
                        created_feat = self._cut_blind_from_coord(ft_mgr, zmax, depth_m, False)
                    feat_label = f"前后向盲孔Ø{hd_m*1000:g}"
                else:
                    created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = f"前后通孔Ø{hd_m*1000:g}"

        elif op == "cut_bolt_circle":
            hd_m = max(1.2, float(op_cfg.get("hole_d", 8.0))) / 1000.0
            cnt = max(3, min(24, int(op_cfg.get("count", 6))))
            pcd_in = float(op_cfg.get("pcd", 0.0)) / 1000.0
            bc_dp_m = max(0.0, float(op_cfg.get("depth", 0.0))) / 1000.0
            pcd_r = (pcd_in / 2.0) if pcd_in > hd_m * 1.3 else (min(span_x, span_z) * 0.34)
            ang0 = math.radians(float(op_cfg.get("start_angle_deg", 0.0)))
            self._begin_sketch(doc, sk_mgr, 1)
            for i in range(cnt):
                ang = ang0 + 2.0 * math.pi * i / cnt
                sk_mgr.CreateCircleByRadius(cx + pcd_r * math.cos(ang), -cz + pcd_r * math.sin(ang), 0.0, hd_m / 2.0)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            if bc_dp_m > 0.0003:
                sample_x = cx + pcd_r * math.cos(ang0)
                sample_z = cz - pcd_r * math.sin(ang0)
                surf_y = self._probe_local_surface_coord(bodies, "y", sample_x, sample_z, want_max=True, fallback=ymax)
                created_feat = self._cut_blind_from_coord(ft_mgr, surf_y, bc_dp_m, False)
                feat_label = f"圆周均布{cnt}盲孔切除"
            else:
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = f"圆周均布{cnt}孔切除"

        elif op == "cut_corner_holes":
            hd_m = max(1.2, float(op_cfg.get("hole_d", 6.5))) / 1000.0
            cb_d_m = max(0.0, float(op_cfg.get("cbore_d", 0.0))) / 1000.0
            cb_h_m = max(0.0, float(op_cfg.get("cbore_h", 0.0))) / 1000.0
            only_bot = bool(op_cfg.get("only_bottom_flange", False))
            c_axis = str(op_cfg.get("axis") or "y")
            pu_m = float(op_cfg.get("pitch_u", 0.0)) / 1000.0
            pv_m = float(op_cfg.get("pitch_v", 0.0)) / 1000.0

            if c_axis == "z" and pu_m > 0 and pv_m > 0:
                _, py_c, _ = self._resolve_anchor_xyz(anchors, box6, 0.0, 0.0, edge_records)
                if "y_from_bottom" not in anchors and "y_from_top" not in anchors:
                    z_holes = [r["center"][1] for r in edge_records if r["is_circle"] and r["center"] is not None and r["axis"] is not None and abs(r["axis"][2]) > 0.85]
                    if z_holes:
                        py_c = sum(z_holes) / len(z_holes)
                self._begin_sketch(doc, sk_mgr, 0)
                for sx in (-1.0, 1.0):
                    for sy in (-1.0, 1.0):
                        sk_mgr.CreateCircleByRadius(cx + sx * (pu_m / 2.0), py_c + sy * (pv_m / 2.0), 0.0, hd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "电机四角固定孔系"
            else:
                mx_in = float(anchors.get("sym_x_margin", 0.0)) / 1000.0
                mz_in = float(anchors.get("sym_z_margin", 0.0)) / 1000.0
                if mx_in > 0 and mz_in > 0:
                    if span_x > span_z * 1.45 and mz_in > mx_in:
                        mx_in, mz_in = mz_in, mx_in
                    dx = max(hd_m, span_x / 2.0 - mx_in)
                    dz = max(hd_m, span_z / 2.0 - mz_in)
                elif mx_in > 0:
                    dx = max(hd_m, span_x / 2.0 - mx_in)
                    dz = max(hd_m, span_z / 2.0 - mx_in)
                else:
                    margin = max(hd_m * 1.8, min(span_x, span_z) * 0.16)
                    dx = max(hd_m, span_x / 2.0 - margin)
                    dz = max(hd_m, span_z / 2.0 - margin)

                self._begin_sketch(doc, sk_mgr, 1)
                for sx in (-1.0, 1.0):
                    for sz in (-1.0, 1.0):
                        sk_mgr.CreateCircleByRadius(cx + sx * dx, -cz + sz * dz, 0.0, hd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                if only_bot:
                    created_feat = self._cut_blind_from_coord(ft_mgr, ymin, min(span_y * 0.35, 0.022), True)
                    feat_label = "底翼板四角孔切除"
                else:
                    created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = "四角安装孔切除"

                if cb_d_m > hd_m + 0.0005 and cb_h_m > 0.0003:
                    plat_ys = [
                        r["p1"][1] for r in edge_records if not r["is_circle"] and r["p1"] is not None
                        and abs(r["p1"][1] - r["p2"][1]) < 1e-4 and r["p1"][1] > ymin + 0.002
                        and (abs(r["p1"][0] - xmax) < 0.002 or abs(r["p2"][0] - xmax) < 0.002)
                    ]
                    cb_start_y = max(plat_ys) if plat_ys else ymax
                    self._begin_sketch(doc, sk_mgr, 1)
                    for sx in (-1.0, 1.0):
                        for sz in (-1.0, 1.0):
                            sk_mgr.CreateCircleByRadius(cx + sx * dx, -cz + sz * dz, 0.0, cb_d_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    fcb = self._cut_blind_from_coord(ft_mgr, cb_start_y, cb_h_m, False)
                    if fcb is not None:
                        extra_created.append(("四角沉头坑切除", fcb))

        elif op == "cut_obround_slot":
            sl_m = max(6.0, float(op_cfg.get("slot_len", 40.0))) / 1000.0
            sw_m = max(2.0, float(op_cfg.get("slot_w", 10.0))) / 1000.0
            if sw_m >= sl_m:
                sl_m = sw_m * 2.2
            dp_m = max(0.0, float(op_cfg.get("depth", 0.0))) / 1000.0
            along = str(op_cfg.get("along") or "x")
            twin = bool(op_cfg.get("twin", False))
            ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
            oy_m = float(op_cfg.get("off_y", 0.0)) / 1000.0

            px, _, pz = self._resolve_anchor_xyz(anchors, box6, ox_m, oy_m, edge_records)
            horiz = (along != "z")

            centers_uv: List[Tuple[float, float]] = []
            if twin:
                if horiz:
                    z_sp = float(anchors.get("sym_z_spacing", span_z * 500.0)) / 1000.0
                    centers_uv = [(px, -(cz - z_sp / 2.0)), (px, -(cz + z_sp / 2.0))]
                else:
                    x_sp = float(anchors.get("sym_x_spacing", span_x * 500.0)) / 1000.0
                    centers_uv = [(cx - x_sp / 2.0, -pz), (cx + x_sp / 2.0, -pz)]
            else:
                centers_uv = [(px, -pz)]

            self._begin_sketch(doc, sk_mgr, 1)
            for uc, vc in centers_uv:
                self._draw_obround_2d(sk_mgr, uc, vc, sl_m, sw_m, horizontal=horiz)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            if dp_m > 0.0003:
                span_ys = [
                    r["p1"][1] for r in edge_records
                    if not r["is_circle"] and r["p1"] is not None
                    and abs(r["p1"][1] - r["p2"][1]) < 1e-4 and r["p1"][1] > ymin + 0.002
                    and (min(r["p1"][0], r["p2"][0]) - 0.001 <= px <= max(r["p1"][0], r["p2"][0]) + 0.001)
                ]
                start_y = max(span_ys) if span_ys else ymax
                created_feat = self._cut_blind_from_coord(ft_mgr, start_y, dp_m, False)
                feat_label = "腰型盲槽切除"
            else:
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "双腰型长圆通孔" if twin else "腰型长圆通孔"

        elif op == "cut_linear_holes":
            cnt = max(2, min(25, int(op_cfg.get("count", 5))))
            hd_m = max(1.2, float(op_cfg.get("hole_d", 8.0))) / 1000.0
            sl_m = max(0.0, float(op_cfg.get("slot_len", 0.0))) / 1000.0
            dp_m = max(0.0, float(op_cfg.get("depth", 0.0))) / 1000.0
            sp_in = float(op_cfg.get("spacing", 0.0)) / 1000.0
            axis = str(op_cfg.get("axis") or "y")
            only_top_wall = bool(op_cfg.get("only_top_wall", False))
            through_channel = bool(op_cfg.get("through_channel", False))
            side_wall_vent = bool(op_cfg.get("side_wall_vent", False))
            cb_d_m = max(0.0, float(op_cfg.get("cbore_d", 0.0))) / 1000.0
            cb_h_m = max(0.0, float(op_cfg.get("cbore_h", 0.0))) / 1000.0

            px, py, pz = self._resolve_anchor_xyz(anchors, box6, 0.0, 0.0, edge_records)
            pitch = sp_in if sp_in > hd_m * 1.05 else ((span_z if side_wall_vent else span_x) * 0.72 / max(1, cnt - 1))

            if side_wall_vent and sl_m > 0.0005:
                self._begin_sketch(doc, sk_mgr, 2)
                for i in range(cnt):
                    uc_i = -cz + (i - (cnt - 1) / 2.0) * pitch
                    self._draw_obround_2d(sk_mgr, uc_i, cy, sl_m, hd_m, horizontal=False)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = f"双侧壁{cnt}条百叶散热通槽"
            elif sl_m > 0.0005:
                if through_channel and dp_m > 0.0005:
                    self._begin_sketch(doc, sk_mgr, 0)
                    for i in range(cnt):
                        xc_i = px + (i - (cnt - 1) / 2.0) * pitch
                        self._draw_poly(sk_mgr, [
                            (xc_i - hd_m / 2.0, ymax - dp_m),
                            (xc_i + hd_m / 2.0, ymax - dp_m),
                            (xc_i + hd_m / 2.0, ymax + 0.001),
                            (xc_i - hd_m / 2.0, ymax + 0.001),
                        ])
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = f"线性{cnt}道散热鳍片槽"
                else:
                    self._begin_sketch(doc, sk_mgr, 1)
                    for i in range(cnt):
                        xc_i = px + (i - (cnt - 1) / 2.0) * pitch
                        self._draw_poly(sk_mgr, [
                            (xc_i - hd_m / 2.0, -pz - sl_m / 2.0),
                            (xc_i + hd_m / 2.0, -pz - sl_m / 2.0),
                            (xc_i + hd_m / 2.0, -pz + sl_m / 2.0),
                            (xc_i - hd_m / 2.0, -pz + sl_m / 2.0),
                        ])
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    if only_top_wall:
                        created_feat = self._cut_blind_from_coord(ft_mgr, ymax, min(span_y * 0.45, 0.012), False)
                    elif dp_m > 0.0003:
                        created_feat = self._cut_blind_from_coord(ft_mgr, ymax, dp_m, False)
                    else:
                        created_feat = self._cut_through_all_both(ft_mgr)
                    feat_label = f"线性{cnt}条平行散热缝"
            else:
                if axis == "z":
                    self._begin_sketch(doc, sk_mgr, 0)
                    for i in range(cnt):
                        xc_i = px + (i - (cnt - 1) / 2.0) * pitch
                        sk_mgr.CreateCircleByRadius(xc_i, py, 0.0, hd_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    created_feat = self._cut_through_all_both(ft_mgr)
                else:
                    self._begin_sketch(doc, sk_mgr, 1)
                    for i in range(cnt):
                        xc_i = px + (i - (cnt - 1) / 2.0) * pitch
                        sk_mgr.CreateCircleByRadius(xc_i, -pz, 0.0, hd_m / 2.0)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    if dp_m > 0.0003:
                        created_feat = self._cut_blind_from_coord(ft_mgr, ymax, dp_m, False)
                    else:
                        created_feat = self._cut_through_all_both(ft_mgr)
                    if cb_d_m > hd_m + 0.0005 and cb_h_m > 0.0003:
                        self._begin_sketch(doc, sk_mgr, 1)
                        for i in range(cnt):
                            xc_i = px + (i - (cnt - 1) / 2.0) * pitch
                            sk_mgr.CreateCircleByRadius(xc_i, -pz, 0.0, cb_d_m / 2.0)
                        self._finish_sketch_fully_defined(doc, sk_mgr)
                        fcb_l = self._cut_blind_from_coord(ft_mgr, ymax, cb_h_m, False)
                        if fcb_l is not None:
                            extra_created.append((f"线性{cnt}孔口沉坑", fcb_l))
                feat_label = f"一字排开{cnt}圆孔切除"

        elif op == "cut_rect_slot":
            rl_m = max(1.0, float(op_cfg.get("length", 26.0))) / 1000.0
            rw_m = max(1.0, float(op_cfg.get("width", 14.0))) / 1000.0
            rh_m = max(1.0, float(op_cfg.get("height", 12.0))) / 1000.0
            dp_m = max(0.0, float(op_cfg.get("depth", 0.0))) / 1000.0
            mode = str(op_cfg.get("open_mode") or "through")
            side = str(op_cfg.get("side") or "right")
            ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
            oy_m = float(op_cfg.get("off_y", 0.0)) / 1000.0

            if mode == "top_through_z":
                # U-fork slot cut from ymax downward by dp_m along Z (Front Plane XY)
                self._begin_sketch(doc, sk_mgr, 0)
                self._draw_poly(sk_mgr, [
                    (cx - rl_m / 2.0, ymax - dp_m),
                    (cx + rl_m / 2.0, ymax - dp_m),
                    (cx + rl_m / 2.0, ymax + 0.002),
                    (cx - rl_m / 2.0, ymax + 0.002),
                ])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "顶部U型贯通槽切除"

            elif mode == "bottom_through_z":
                # Bottom relief channel cut from ymin upward by dp_m along Z (Front Plane XY)
                self._begin_sketch(doc, sk_mgr, 0)
                self._draw_poly(sk_mgr, [
                    (cx - rl_m / 2.0, ymin - 0.002),
                    (cx + rl_m / 2.0, ymin - 0.002),
                    (cx + rl_m / 2.0, ymin + dp_m),
                    (cx - rl_m / 2.0, ymin + dp_m),
                ])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "底部减重避空通槽"

            elif mode == "side_bottom_notch":
                arch_top = bool(op_cfg.get("arch_top", False))
                cut_in = min(max(span_x, span_z) * 0.35, 0.018)

                def draw_notch_2d(u_c: float):
                    rn = rw_m / 2.0
                    y0 = ymin - 0.001
                    if arch_top and rh_m > rn + 0.0005:
                        ys = ymin + rh_m - rn
                        sk_mgr.CreateLine(u_c - rn, y0, 0.0, u_c + rn, y0, 0.0)
                        sk_mgr.CreateLine(u_c + rn, y0, 0.0, u_c + rn, ys, 0.0)
                        sk_mgr.Create3PointArc(u_c + rn, ys, 0.0, u_c - rn, ys, 0.0, u_c, ymin + rh_m, 0.0)
                        sk_mgr.CreateLine(u_c - rn, ys, 0.0, u_c - rn, y0, 0.0)
                    else:
                        self._draw_poly(sk_mgr, [(u_c - rn, y0), (u_c + rn, y0), (u_c + rn, ymin + rh_m), (u_c - rn, ymin + rh_m)])

                if side in ("front", "back"):
                    self._begin_sketch(doc, sk_mgr, 0)
                    draw_notch_2d(cx)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    created_feat = (
                        self._cut_blind_from_coord(ft_mgr, zmin - 0.001, cut_in, True)
                        if side == "back"
                        else self._cut_blind_from_coord(ft_mgr, zmax + 0.001, cut_in, False)
                    )
                else:
                    self._begin_sketch(doc, sk_mgr, 2)
                    draw_notch_2d(-cz)
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    created_feat = (
                        self._cut_blind_from_coord(ft_mgr, xmin - 0.001, cut_in, True)
                        if side == "left"
                        else self._cut_blind_from_coord(ft_mgr, xmax + 0.001, cut_in, False)
                    )
                feat_label = "侧壁底部走线缺口"

            elif mode == "split_clamp_slit":
                # Narrow clamping slit cut from top (or side) into the clamping bore
                slit_dp = dp_m if dp_m > 0.001 else (span_y * 0.48)
                self._begin_sketch(doc, sk_mgr, 0)
                self._draw_poly(sk_mgr, [
                    (cx - rw_m / 2.0, ymax - slit_dp),
                    (cx + rw_m / 2.0, ymax - slit_dp),
                    (cx + rw_m / 2.0, ymax + 0.002),
                    (cx - rw_m / 2.0, ymax + 0.002),
                ])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "开口抱紧夹持缝"

            elif mode == "cross_top_slots":
                # Orthogonal 90-degree cross channels cut into top face down by dp_m
                hw = rw_m / 2.0
                arm = max(span_x, span_z) * 0.65
                cr_pts = [
                    (-hw, arm), (hw, arm), (hw, hw), (arm, hw),
                    (arm, -hw), (hw, -hw), (hw, -arm), (-hw, -arm),
                    (-hw, -hw), (-arm, -hw), (-arm, hw), (-hw, hw),
                ]
                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, [(cx + ux, -cz + vz) for ux, vz in cr_pts])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_blind_from_coord(ft_mgr, ymax, dp_m, False)
                feat_label = "顶面十字正交卡槽"

            elif mode == "top_pocket":
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCenterRectangle(cx + ox_m, -cz + oy_m, 0.0, cx + ox_m + rl_m / 2.0, -cz + oy_m + rw_m / 2.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_blind_from_coord(ft_mgr, ymax, dp_m, False)
                feat_label = "顶面矩形盲槽"

            elif mode == "bottom_pocket":
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCenterRectangle(cx + ox_m, -cz + oy_m, 0.0, cx + ox_m + rl_m / 2.0, -cz + oy_m + rw_m / 2.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_blind_from_coord(ft_mgr, ymin, dp_m, True)
                feat_label = "底面矩形浅凹坑"

            else:
                axis = str(op_cfg.get("axis") or "y")
                plane_idx = 0 if axis == "z" else (2 if axis == "x" else 1)
                self._begin_sketch(doc, sk_mgr, plane_idx)
                sk_mgr.CreateCenterRectangle(ox_m, oy_m, 0.0, ox_m + rl_m / 2.0, oy_m + rw_m / 2.0, 0.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = "矩形方孔切除"

        elif op == "cut_dovetail_slot":
            ow_m = max(4.0, float(op_cfg.get("open_w", 30.0))) / 1000.0
            ww_m = max(ow_m + 0.002, float(op_cfg.get("wide_w", 44.0)) / 1000.0)
            dp_m = max(2.0, float(op_cfg.get("depth", 12.0))) / 1000.0
            face = str(op_cfg.get("face") or "bottom")
            self._begin_sketch(doc, sk_mgr, 0)
            if face == "bottom":
                dt_pts = [
                    (cx - ow_m / 2.0, ymin - 0.0005),
                    (cx + ow_m / 2.0, ymin - 0.0005),
                    (cx + ww_m / 2.0, ymin + dp_m),
                    (cx - ww_m / 2.0, ymin + dp_m),
                ]
            else:
                dt_pts = [
                    (cx - ow_m / 2.0, ymax + 0.0005),
                    (cx + ow_m / 2.0, ymax + 0.0005),
                    (cx + ww_m / 2.0, ymax - dp_m),
                    (cx - ww_m / 2.0, ymax - dp_m),
                ]
            self._draw_poly(sk_mgr, dt_pts)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._cut_through_all_both(ft_mgr)
            feat_label = "梯形燕尾导轨槽切除"

        elif op == "cut_t_slot":
            nw_m = max(3.0, float(op_cfg.get("neck_w", 10.0))) / 1000.0
            nh_m = max(2.0, float(op_cfg.get("neck_h", 6.0))) / 1000.0
            hw_m = max(nw_m + 0.002, float(op_cfg.get("head_w", 18.0))) / 1000.0
            hh_m = max(2.0, float(op_cfg.get("head_h", 8.0))) / 1000.0
            cross_90 = bool(op_cfg.get("cross_90", False))

            def make_inv_t_pts(u_c: float):
                hn, hh = nw_m / 2.0, hw_m / 2.0
                yt = ymax + 0.0005
                ym = ymax - nh_m
                yb = ymax - nh_m - hh_m
                return [
                    (u_c - hn, yt), (u_c + hn, yt), (u_c + hn, ym), (u_c + hh, ym),
                    (u_c + hh, yb), (u_c - hh, yb), (u_c - hh, ym), (u_c - hn, ym),
                ]

            self._begin_sketch(doc, sk_mgr, 0)
            self._draw_poly(sk_mgr, make_inv_t_pts(cx))
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._cut_through_all_both(ft_mgr)
            feat_label = "纵向倒T型卡槽"

            if cross_90:
                self._begin_sketch(doc, sk_mgr, 2)
                self._draw_poly(sk_mgr, make_inv_t_pts(-cz))
                self._finish_sketch_fully_defined(doc, sk_mgr)
                ft2 = self._cut_through_all_both(ft_mgr)
                if ft2 is not None:
                    extra_created.append(("横向正交倒T型卡槽", ft2))

        elif op == "add_corner_bosses":
            od_m = max(4.0, float(op_cfg.get("outer_d", 11.0))) / 1000.0
            bd_m = max(0.0, float(op_cfg.get("bore_d", 3.2))) / 1000.0
            bh_m = max(0.0, float(op_cfg.get("bore_depth", 18.0))) / 1000.0
            mx = float(anchors.get("sym_x_margin", 8.0)) / 1000.0
            mz = float(anchors.get("sym_z_margin", mx * 1000.0)) / 1000.0
            dx = max(od_m / 2.0, span_x / 2.0 - mx)
            dz = max(od_m / 2.0, span_z / 2.0 - mz)

            self._begin_sketch(doc, sk_mgr, 1)
            for sx in (-1.0, 1.0):
                for sz in (-1.0, 1.0):
                    sk_mgr.CreateCircleByRadius(cx + sx * dx, -cz + sz * dz, 0.0, od_m / 2.0)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._extrude_blind_from_coord(ft_mgr, ymin, max(0.004, span_y - 0.001), True, merge=True)
            feat_label = "内腔四角圆柱螺丝柱"

            if 0.001 < bd_m < od_m * 0.85 and bh_m > 0.001:
                self._begin_sketch(doc, sk_mgr, 1)
                for sx in (-1.0, 1.0):
                    for sz in (-1.0, 1.0):
                        sk_mgr.CreateCircleByRadius(cx + sx * dx, -cz + sz * dz, 0.0, bd_m / 2.0)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                fb_c = self._cut_blind_from_coord(ft_mgr, ymin, min(bh_m, span_y - 0.002), True)
                if fb_c is not None:
                    extra_created.append(("四角自攻螺丝盲孔", fb_c))

        elif op == "cut_wrench_flats":
            af_m = max(2.0, float(op_cfg.get("across_flats", 22.0))) / 1000.0
            fl_m = max(2.0, float(op_cfg.get("flat_len", 20.0))) / 1000.0
            seg_d = float(op_cfg.get("target_segment_d", 0.0))
            rot_ax = self._detect_primary_cylinder_axis(edge_records)
            seg_a, seg_b, seg_r = self._find_cylindrical_segment_bounds(edge_records, box6, seg_d, rot_ax)
            pad = max(seg_r * 1.5, 0.025)
            half_af = af_m / 2.0

            if rot_ax == "y":
                # Determine which outer tip of the segment lies on ymin or ymax
                at_bot = abs(seg_a - ymin) <= abs(seg_b - ymax)
                ya, yb = (ymin - 0.001, ymin + fl_m) if at_bot else (ymax - fl_m, ymax + 0.001)
                self._begin_sketch(doc, sk_mgr, 0)
                self._draw_poly(sk_mgr, [(cx + half_af, ya), (cx + pad, ya), (cx + pad, yb), (cx + half_af, yb)])
                self._draw_poly(sk_mgr, [(cx - pad, ya), (cx - half_af, ya), (cx - half_af, yb), (cx - pad, yb)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
            else:
                at_left = abs(seg_a - xmin) <= abs(seg_b - xmax)
                xa, xb = (xmin - 0.001, xmin + fl_m) if at_left else (xmax - fl_m, xmax + 0.001)
                self._begin_sketch(doc, sk_mgr, 0)
                self._draw_poly(sk_mgr, [(xa, cy + half_af), (xb, cy + half_af), (xb, cy + pad), (xa, cy + pad)])
                self._draw_poly(sk_mgr, [(xa, cy - pad), (xb, cy - pad), (xb, cy - half_af), (xa, cy - half_af)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
            feat_label = f"双面扳手夹持扁位{af_m*1000:g}mm"

        elif op == "cut_keyway":
            kw_m = max(1.5, float(op_cfg.get("width", 6.0))) / 1000.0
            kd_m = max(0.8, float(op_cfg.get("depth", 3.0))) / 1000.0
            kl_m = max(0.0, float(op_cfg.get("length", 0.0))) / 1000.0
            is_ext = bool(op_cfg.get("external_shaft", False))
            seg_d = float(op_cfg.get("target_segment_d", 0.0))
            rot_ax = self._detect_primary_cylinder_axis(edge_records)

            if is_ext:
                seg_a, seg_b, seg_r = self._find_cylindrical_segment_bounds(edge_records, box6, seg_d, rot_ax)
                eff_len = min(abs(seg_b - seg_a) * 0.92, kl_m if kl_m > 0.002 else abs(seg_b - seg_a) * 0.65)
                mid_s = (seg_a + seg_b) / 2.0
                if rot_ax == "y":
                    # Sketch vertical obround/rect slot on Front Plane (XY) at x=cx, y centered at mid_s, cut blind from z = cz + seg_r + 1mm inward by kd_m + 1mm!
                    self._begin_sketch(doc, sk_mgr, 0)
                    if eff_len > kw_m * 1.3:
                        self._draw_obround_2d(sk_mgr, cx, mid_s, eff_len, kw_m, horizontal=False)
                    else:
                        self._draw_poly(sk_mgr, [
                            (cx - kw_m / 2.0, mid_s - eff_len / 2.0),
                            (cx + kw_m / 2.0, mid_s - eff_len / 2.0),
                            (cx + kw_m / 2.0, mid_s + eff_len / 2.0),
                            (cx - kw_m / 2.0, mid_s + eff_len / 2.0),
                        ])
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    created_feat = self._cut_blind_from_coord(ft_mgr, cz + seg_r + 0.001, kd_m + 0.001, False)
                else:
                    self._begin_sketch(doc, sk_mgr, 1)
                    if eff_len > kw_m * 1.3:
                        self._draw_obround_2d(sk_mgr, mid_s, -cz, eff_len, kw_m, horizontal=True)
                    else:
                        self._draw_poly(sk_mgr, [
                            (mid_s - eff_len / 2.0, -cz - kw_m / 2.0),
                            (mid_s + eff_len / 2.0, -cz - kw_m / 2.0),
                            (mid_s + eff_len / 2.0, -cz + kw_m / 2.0),
                            (mid_s - eff_len / 2.0, -cz + kw_m / 2.0),
                        ])
                    self._finish_sketch_fully_defined(doc, sk_mgr)
                    created_feat = self._cut_blind_from_coord(ft_mgr, cy + seg_r + 0.001, kd_m + 0.001, False)
                feat_label = f"轴侧平键槽{kw_m*1000:g}x{kd_m*1000:g}"
            else:
                # Internal bore through-keyway
                max_outer_r = max(span_x, span_z) * 0.42
                bore_circles = [
                    r["radius"] for r in edge_records
                    if r["is_circle"] and r["center"] is not None
                    and math.hypot(r["center"][0] - cx, r["center"][2] - cz) < 0.002
                    and 0.001 < r["radius"] < max_outer_r
                ]
                if not bore_circles:
                    raise SWBridgeError(
                        "无法开内孔平键槽：当前零件中心还没有轴孔！请先执行一步『在正中间打一个贯穿圆孔（如直径20）』，有了轴孔才能在孔壁上挖键槽。"
                    )
                r_bore = min(bore_circles)
                self._begin_sketch(doc, sk_mgr, 1)
                self._draw_poly(sk_mgr, [
                    (cx, -cz - kw_m / 2.0),
                    (cx + r_bore + kd_m, -cz - kw_m / 2.0),
                    (cx + r_bore + kd_m, -cz + kw_m / 2.0),
                    (cx, -cz + kw_m / 2.0),
                ])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._cut_through_all_both(ft_mgr)
                feat_label = f"内孔平键槽{kw_m*1000:g}x{kd_m*1000:g}"

        elif op == "cut_slope_wedge":
            sx_m = max(2.0, float(op_cfg.get("width", 16.0))) / 1000.0
            sy_m = max(2.0, float(op_cfg.get("height", 16.0))) / 1000.0
            side = str(op_cfg.get("side") or "left")
            pad = 0.005
            self._begin_sketch(doc, sk_mgr, 0)
            if side == "right":
                w_pts = [
                    (xmax - sx_m, ymax),
                    (xmax, ymax - sy_m),
                    (xmax + pad, ymax - sy_m),
                    (xmax + pad, ymax + pad),
                    (xmax - sx_m, ymax + pad),
                ]
            else:
                w_pts = [
                    (xmin, ymax - sy_m),
                    (xmin + sx_m, ymax),
                    (xmin + sx_m, ymax + pad),
                    (xmin - pad, ymax + pad),
                    (xmin - pad, ymax - sy_m),
                ]
            self._draw_poly(sk_mgr, w_pts)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._cut_through_all_both(ft_mgr)
            feat_label = f"顶边斜坡切削{sx_m*1000:g}x{sy_m*1000:g}"

        elif op == "cut_hemisphere_dimple":
            rd_m = max(2.0, float(op_cfg.get("radius", 18.0))) / 1000.0
            ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
            xc = cx + ox_m
            self._begin_sketch(doc, sk_mgr, 0)
            sk_mgr.CreateCenterLine(xc, ymin, 0.0, xc, ymax, 0.0)
            mid_x = xc + rd_m * math.cos(math.pi / 4.0)
            mid_y = ymax - rd_m * math.sin(math.pi / 4.0)
            sk_mgr.Create3PointArc(xc, ymax - rd_m, 0.0, xc + rd_m, ymax, 0.0, mid_x, mid_y, 0.0)
            sk_mgr.CreateLine(xc + rd_m, ymax, 0.0, xc, ymax, 0.0)
            sk_mgr.CreateLine(xc, ymax, 0.0, xc, ymax - rd_m, 0.0)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._revolve_360(ft_mgr, is_cut=True)
            feat_label = f"顶面半球窝R{rd_m*1000:g}"

        elif op == "cut_outer_groove":
            gw_m = max(1.0, float(op_cfg.get("width", 6.0))) / 1000.0
            gd_m = max(0.8, float(op_cfg.get("depth", 3.0))) / 1000.0
            is_v = bool(op_cfg.get("v_shape", False))
            y_top_off = float(op_cfg.get("y_from_top", 0.0)) / 1000.0
            y_bot_off = float(op_cfg.get("y_from_bottom", 0.0)) / 1000.0

            gy = (ymax - y_top_off) if y_top_off > 0 else ((ymin + y_bot_off) if y_bot_off > 0 else cy)
            # Determine outer cylinder radius near gy!
            cand_r = [
                r["radius"] for r in edge_records
                if r["is_circle"] and r["center"] is not None and r["radius"] > gd_m * 1.4
            ]
            if (y_top_off > 0 or y_bot_off > 0) and cand_r:
                by_dist = sorted(
                    [r for r in edge_records if r["is_circle"] and r["center"] is not None and r["radius"] > gd_m * 1.4],
                    key=lambda r: abs(r["center"][1] - gy),
                )
                r_out = by_dist[0]["radius"] if by_dist else max(cand_r)
            else:
                r_out = max(cand_r) if cand_r else (span_x / 2.0)

            self._begin_sketch(doc, sk_mgr, 0)
            sk_mgr.CreateCenterLine(cx, ymin, 0.0, cx, ymax, 0.0)
            if is_v:
                bw = gw_m * 0.34
                g_pts = [
                    (cx + r_out - gd_m, gy - bw / 2.0),
                    (cx + r_out + 0.0005, gy - gw_m / 2.0),
                    (cx + r_out + 0.0005, gy + gw_m / 2.0),
                    (cx + r_out - gd_m, gy + bw / 2.0),
                ]
            else:
                g_pts = [
                    (cx + r_out - gd_m, gy - gw_m / 2.0),
                    (cx + r_out + 0.0005, gy - gw_m / 2.0),
                    (cx + r_out + 0.0005, gy + gw_m / 2.0),
                    (cx + r_out - gd_m, gy + gw_m / 2.0),
                ]
            self._draw_poly(sk_mgr, g_pts)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._revolve_360(ft_mgr, is_cut=True)
            feat_label = "外圆V型皮带槽" if is_v else "外圆环形油槽"

        elif op == "cut_annular_pocket":
            ro_m = max(8.0, float(op_cfg.get("outer_d", 86.0)) / 2.0) / 1000.0
            ri_m = max(3.0, float(op_cfg.get("inner_d", 42.0)) / 2.0) / 1000.0
            dp_m = max(1.0, float(op_cfg.get("depth", 6.0))) / 1000.0
            both = bool(op_cfg.get("both_sides", False))
            self._begin_sketch(doc, sk_mgr, 0)
            sk_mgr.CreateCenterLine(cx, ymin, 0.0, cx, ymax, 0.0)
            self._draw_poly(sk_mgr, [
                (cx + ri_m, ymax - dp_m),
                (cx + ro_m, ymax - dp_m),
                (cx + ro_m, ymax + 0.0005),
                (cx + ri_m, ymax + 0.0005),
            ])
            if both:
                self._draw_poly(sk_mgr, [
                    (cx + ri_m, ymin - 0.0005),
                    (cx + ro_m, ymin - 0.0005),
                    (cx + ro_m, ymin + dp_m),
                    (cx + ri_m, ymin + dp_m),
                ])
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._revolve_360(ft_mgr, is_cut=True)
            feat_label = "双面环形腹板凹腔" if both else "环形减重凹槽"

        elif op == "add_transverse_barrel":
            ch_m = max(15.0, float(op_cfg.get("center_h", 46.0))) / 1000.0
            od_m = max(12.0, float(op_cfg.get("outer_d", 52.0))) / 1000.0
            bl_m = max(10.0, float(op_cfg.get("length", 56.0))) / 1000.0
            ww_m = min(od_m * 0.92, max(8.0, float(op_cfg.get("web_w", 34.0))) / 1000.0)
            rb = od_m / 2.0
            yc = ymin + ch_m
            hw = ww_m / 2.0
            y_join = yc - math.sqrt(max(1e-6, rb * rb - hw * hw))
            y_base = ymin + min(span_y * 0.5, 0.004)
            # Single clean outer contour: bottom base -> right vertical leg -> major circular arc over top -> left vertical leg!
            self._begin_sketch(doc, sk_mgr, 0)
            sk_mgr.CreateLine(cx - hw, y_base, 0.0, cx + hw, y_base, 0.0)
            sk_mgr.CreateLine(cx + hw, y_base, 0.0, cx + hw, y_join, 0.0)
            sk_mgr.Create3PointArc(cx + hw, y_join, 0.0, cx - hw, y_join, 0.0, cx, yc + rb, 0.0)
            sk_mgr.CreateLine(cx - hw, y_join, 0.0, cx - hw, y_base, 0.0)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._extrude_midplane(ft_mgr, bl_m, merge=True)
            feat_label = "横向轴承圆筒立柱"

        elif op == "add_symmetric_ribs":
            rt_m = max(2.0, float(op_cfg.get("thickness", 8.0))) / 1000.0
            sym = bool(op_cfg.get("symmetric", True))
            flush_outer = bool(op_cfg.get("flush_outer_x", False))
            front_back = bool(op_cfg.get("front_back", False))
            run_m = float(op_cfg.get("run_len", 0.0)) / 1000.0
            rise_m = float(op_cfg.get("rise_h", 0.0)) / 1000.0

            low_ys = [
                r["p1"][1] for r in edge_records if not r["is_circle"] and r["p1"] is not None
                and abs(r["p1"][1] - r["p2"][1]) < 1e-4 and (ymin + 0.002 < r["p1"][1] < ymin + span_y * 0.45)
            ]
            plate_top = max(low_ys) if low_ys else (ymin + span_y * 0.2)
            ov = 0.0015

            if front_back:
                base_y = ymin + span_y * 0.3
                mid_zs = [
                    p[2] for r in edge_records if not r["is_circle"] and r["p1"] is not None
                    for p in (r["p1"], r["p2"]) if p[1] > base_y
                ]
                pz_min = min(mid_zs) if mid_zs else -0.007
                pz_max = max(mid_zs) if mid_zs else 0.007
                eff_run = run_m if run_m > 0.004 else min((zmax - pz_max) * 0.85, 0.020)
                eff_rise = rise_m if rise_m > 0.004 else (ymax - plate_top) * 0.72
                self._begin_sketch(doc, sk_mgr, 2)
                self._draw_poly(sk_mgr, [(-pz_max + ov, plate_top - ov), (-(pz_max + eff_run), plate_top - ov), (-pz_max + ov, plate_top + eff_rise)])
                self._draw_poly(sk_mgr, [(-pz_min - ov, plate_top - ov), (-(pz_min - eff_run), plate_top - ov), (-pz_min - ov, plate_top + eff_rise)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._extrude_midplane(ft_mgr, rt_m, merge=True)
                feat_label = "前后双面对称加强筋"
            elif flush_outer:
                base_y = ymin + span_y * 0.35
                up_zs = [
                    p[2] for r in edge_records if not r["is_circle"] and r["p1"] is not None
                    for p in (r["p1"], r["p2"]) if p[1] > base_y
                ]
                at_back = (min(up_zs) - zmin) <= (zmax - max(up_zs)) if up_zs else True
                wall_inner_z = (max(up_zs) if at_back else min(up_zs)) if up_zs else (zmin + 0.010)
                eff_run = run_m if run_m > 0.004 else span_z * 0.58
                eff_rise = rise_m if rise_m > 0.004 else (ymax - plate_top) * 0.75
                z_tip = (wall_inner_z + eff_run) if at_back else (wall_inner_z - eff_run)
                z_root = (wall_inner_z - ov) if at_back else (wall_inner_z + ov)

                self._begin_sketch(doc, sk_mgr, 2)
                self._draw_poly(sk_mgr, [(-z_root, plate_top - ov), (-z_tip, plate_top - ov), (-z_root, plate_top + eff_rise)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._extrude_blind_from_coord(ft_mgr, xmin, rt_m, True, merge=True)

                self._begin_sketch(doc, sk_mgr, 2)
                self._draw_poly(sk_mgr, [(-z_root, plate_top - ov), (-z_tip, plate_top - ov), (-z_root, plate_top + eff_rise)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                fr2 = self._extrude_blind_from_coord(ft_mgr, xmax, rt_m, False, merge=True)
                if fr2 is not None:
                    extra_created.append(("右侧贴边三角加强筋", fr2))
                feat_label = "左侧贴边三角加强筋"
            else:
                base_y = ymin + span_y * 0.25
                mid_xs = [
                    p[0] for r in edge_records if not r["is_circle"] and r["p1"] is not None
                    for p in (r["p1"], r["p2"]) if p[1] > base_y + 0.003
                ]
                px_min = min(mid_xs) if mid_xs else (cx - span_x * 0.2)
                px_max = max(mid_xs) if mid_xs else (cx + span_x * 0.2)
                rib_top = (plate_top + rise_m) if rise_m > 0.004 else (ymax - span_y * 0.16)

                self._begin_sketch(doc, sk_mgr, 0)
                if sym and (xmax - px_max > 0.006) and (px_min - xmin > 0.006):
                    x_r_tip = min(xmax - 0.002, px_max + run_m) if run_m > 0.004 else (xmax - 0.004)
                    x_l_tip = max(xmin + 0.002, px_min - run_m) if run_m > 0.004 else (xmin + 0.004)
                    self._draw_poly(sk_mgr, [(px_max - ov, plate_top - ov), (x_r_tip, plate_top - ov), (px_max - ov, rib_top)])
                    self._draw_poly(sk_mgr, [(px_min + ov, plate_top - ov), (x_l_tip, plate_top - ov), (px_min + ov, rib_top)])
                else:
                    self._draw_poly(sk_mgr, [(cx - span_x * 0.35, plate_top - ov), (cx + span_x * 0.35, plate_top - ov), (cx, rib_top)])
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._extrude_midplane(ft_mgr, rt_m, merge=True)
                feat_label = "对称三角加强筋" if sym else "中央加强筋"

        elif op == "add_twin_ears":
            ew_m = max(10.0, float(op_cfg.get("ear_w", 32.0))) / 1000.0
            eh_m = max(10.0, float(op_cfg.get("ear_h", 36.0))) / 1000.0
            et_m = max(2.5, float(op_cfg.get("ear_t", 8.0))) / 1000.0
            gap_m = max(4.0, float(op_cfg.get("gap", 20.0))) / 1000.0
            embed = min(span_y * 0.3, 0.003)
            self._begin_sketch(doc, sk_mgr, 1)
            for sgn in (-1.0, 1.0):
                x_in = cx + sgn * (gap_m / 2.0)
                x_out = cx + sgn * (gap_m / 2.0 + et_m)
                xa, xb = min(x_in, x_out), max(x_in, x_out)
                self._draw_poly(sk_mgr, [(xa, -cz - ew_m / 2.0), (xb, -cz - ew_m / 2.0), (xb, -cz + ew_m / 2.0), (xa, -cz + ew_m / 2.0)])
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._extrude_blind_from_coord(ft_mgr, ymax - embed, eh_m + embed, True, merge=True)
            feat_label = "双耳对称立板"

        elif op == "add_radial_lugs":
            cnt = max(2, min(24, int(op_cfg.get("count", 4))))
            lw_m = max(3.0, float(op_cfg.get("lug_w", 12.0))) / 1000.0
            ll_m = max(4.0, float(op_cfg.get("lug_len", 18.0))) / 1000.0
            lt_m = min(span_y, max(2.0, float(op_cfg.get("lug_t", 8.0))) / 1000.0)
            r_base = max(span_x, span_z) / 2.0
            r_in = max(0.002, r_base * 0.75)
            r_out = r_base + ll_m
            self._begin_sketch(doc, sk_mgr, 1)
            for i in range(cnt):
                ang = 2.0 * math.pi * i / cnt
                ca, sa = math.cos(ang), math.sin(ang)
                nx, nz = -sa * (lw_m / 2.0), ca * (lw_m / 2.0)
                l_pts = [
                    (cx + r_in * ca - nx, -cz + r_in * sa - nz),
                    (cx + r_out * ca - nx, -cz + r_out * sa - nz),
                    (cx + r_out * ca + nx, -cz + r_out * sa + nz),
                    (cx + r_in * ca + nx, -cz + r_in * sa + nz),
                ]
                self._draw_poly(sk_mgr, l_pts)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._extrude_blind_from_coord(ft_mgr, ymin, lt_m, True, merge=True)
            feat_label = f"外周均布{cnt}凸耳"

        elif op == "cut_slice":
            side = str(op_cfg.get("side") or "bottom")
            trim_m = max(0.0, float(op_cfg.get("trim_mm", 0.0))) / 1000.0
            pad = 0.02
            self._begin_sketch(doc, sk_mgr, 0)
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
            self._draw_poly(sk_mgr, [(x1, y1), (x2, y1), (x2, y2), (x1, y2)])
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._cut_through_all_both(ft_mgr)

        elif op == "add_box_boss":
            bl_m = max(4.0, float(op_cfg.get("length", 56.0))) / 1000.0
            bw_m = max(4.0, float(op_cfg.get("width", 50.0))) / 1000.0
            bh_m = max(2.0, float(op_cfg.get("height", 20.0))) / 1000.0
            pos = str(op_cfg.get("position") or "top")
            embed = min(span_y * 0.28, max(0.002, min(bl_m, bw_m) * 0.10))
            self._begin_sketch(doc, sk_mgr, 1)
            sk_mgr.CreateCenterRectangle(cx, -cz, 0.0, cx + bl_m / 2.0, -cz + bw_m / 2.0, 0.0)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            if pos == "bottom":
                created_feat = self._extrude_blind_from_coord(ft_mgr, ymin + embed, bh_m + embed, False, merge=True)
                feat_label = "底部方形底座"
            else:
                created_feat = self._extrude_blind_from_coord(ft_mgr, ymax - embed, bh_m + embed, True, merge=True)
                feat_label = "顶部方柱凸台"

        elif op == "add_polygon_boss":
            sides = max(3, min(24, int(op_cfg.get("sides", 6))))
            af_m = max(6.0, float(op_cfg.get("across_flats", 36.0))) / 1000.0
            bh_m = max(2.0, float(op_cfg.get("height", 16.0))) / 1000.0
            r_circ = (af_m / 2.0) / math.cos(math.pi / sides)
            embed = min(span_y * 0.25, 0.002)
            p_pts = [
                (cx + r_circ * math.cos(2.0 * math.pi * i / sides), -cz + r_circ * math.sin(2.0 * math.pi * i / sides))
                for i in range(sides)
            ]
            self._begin_sketch(doc, sk_mgr, 1)
            self._draw_poly(sk_mgr, p_pts)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._extrude_blind_from_coord(ft_mgr, ymax - embed, bh_m + embed, True, merge=True)
            feat_label = f"正{sides}边形凸台"

        elif op == "add_sphere_boss":
            rs_m = max(3.0, float(op_cfg.get("radius", 16.0))) / 1000.0
            pos = str(op_cfg.get("position") or "top")
            sph_cy = (ymin - rs_m * 0.65) if pos == "bottom" else (ymax + rs_m * 0.65)
            self._begin_sketch(doc, sk_mgr, 0)
            sk_mgr.CreateCenterLine(cx, sph_cy - rs_m, 0.0, cx, sph_cy + rs_m, 0.0)
            sk_mgr.Create3PointArc(cx, sph_cy + rs_m, 0.0, cx, sph_cy - rs_m, 0.0, cx + rs_m, sph_cy, 0.0)
            sk_mgr.CreateLine(cx, sph_cy - rs_m, 0.0, cx, sph_cy + rs_m, 0.0)
            self._finish_sketch_fully_defined(doc, sk_mgr)
            created_feat = self._revolve_360(ft_mgr)
            feat_label = "叠加圆球头"

        else:
            # add_cylinder_boss: supports top / bottom / left / right / front / back / end_a / end_b / both_sides!
            od_m = max(3.0, float(op_cfg.get("outer_d", 24.0))) / 1000.0
            ch_m = max(2.0, float(op_cfg.get("height", 30.0))) / 1000.0
            pos = str(op_cfg.get("position") or "top")
            both = bool(op_cfg.get("both_sides", False))
            ox_m = float(op_cfg.get("off_x", 0.0)) / 1000.0
            oz_m = float(op_cfg.get("off_z", 0.0)) / 1000.0
            rc = od_m / 2.0

            if pos in ("end_a", "end_b"):
                rot_ax = self._detect_primary_cylinder_axis(edge_records)
                if rot_ax == "x":
                    pos = "right" if pos == "end_a" else "left"
                elif rot_ax == "z":
                    pos = "front" if pos == "end_a" else "back"
                else:
                    pos = "top" if pos == "end_a" else "bottom"

            if both:
                embed = min(span_y * 0.35, 0.002)
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(cx + ox_m, -cz + oz_m, 0.0, rc)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                created_feat = self._extrude_blind_from_coord(ft_mgr, ymax - embed, ch_m + embed, True, merge=True)

                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(cx + ox_m, -cz + oz_m, 0.0, rc)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                f_bot = self._extrude_blind_from_coord(ft_mgr, ymin + embed, ch_m + embed, False, merge=True)
                if f_bot is not None:
                    extra_created.append(("底面圆台轮毂", f_bot))
                feat_label = "顶面圆台轮毂"
            elif pos in ("right", "left"):
                embed_x = min(span_x * 0.35, max(0.002, rc * 0.4))
                self._begin_sketch(doc, sk_mgr, 2)
                sk_mgr.CreateCircleByRadius(-cz, cy, 0.0, rc)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                if pos == "right":
                    created_feat = self._extrude_blind_from_coord(ft_mgr, xmax - embed_x, ch_m + embed_x, True, merge=True)
                    feat_label = "右侧圆柱凸台"
                else:
                    created_feat = self._extrude_blind_from_coord(ft_mgr, xmin + embed_x, ch_m + embed_x, False, merge=True)
                    feat_label = "左侧圆柱凸台"
            elif pos in ("front", "back"):
                embed_z = min(span_z * 0.35, max(0.002, rc * 0.4))
                self._begin_sketch(doc, sk_mgr, 0)
                sk_mgr.CreateCircleByRadius(cx, cy, 0.0, rc)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                if pos == "front":
                    created_feat = self._extrude_blind_from_coord(ft_mgr, zmax - embed_z, ch_m + embed_z, True, merge=True)
                    feat_label = "前侧圆柱凸台"
                else:
                    created_feat = self._extrude_blind_from_coord(ft_mgr, zmin + embed_z, ch_m + embed_z, False, merge=True)
                    feat_label = "后侧圆柱凸台"
            else:
                embed_y = min(span_y * 0.35, max(0.002, rc * 0.4))
                self._begin_sketch(doc, sk_mgr, 1)
                sk_mgr.CreateCircleByRadius(cx + ox_m, -cz + oz_m, 0.0, rc)
                self._finish_sketch_fully_defined(doc, sk_mgr)
                if pos == "bottom":
                    created_feat = self._extrude_blind_from_coord(ft_mgr, ymin + embed_y, ch_m + embed_y, False, merge=True)
                    feat_label = "底部圆柱杆凸台"
                else:
                    created_feat = self._extrude_blind_from_coord(ft_mgr, ymax - embed_y, ch_m + embed_y, True, merge=True)
                    feat_label = "顶部圆柱凸台"

        if created_feat is None:
            sx_mm, sz_mm, sy_mm = span_x * 1000.0, span_z * 1000.0, span_y * 1000.0
            min_mm = min(sx_mm, sz_mm, sy_mm)
            if op == "add_fillet":
                r_req = float(op_cfg.get("radius", 5.0))
                sug_r = max(0.5, round(min_mm * 0.35, 1))
                raise SWBridgeError(
                    f"倒圆角 R{r_req:g} mm 超出当前零件可容纳范围：当前零件外包络为 {sx_mm:.1f} × {sz_mm:.1f} × 高{sy_mm:.1f} mm，"
                    f"圆角半径 R{r_req:g} 大于目标棱边相邻面的可用厚度/宽度，导致圆角曲面自相交！"
                    f"请将半径改小（建议 ≤ R{sug_r:g} mm），或若只想倒竖直四角请明确写『四个竖角倒 R{r_req:g} 圆角』。"
                )
            if op == "add_chamfer":
                w_req = float(op_cfg.get("width", 2.0))
                sug_c = max(0.5, round(min_mm * 0.30, 1))
                raise SWBridgeError(
                    f"倒斜角 C{w_req:g} mm 超出当前零件棱边宽度：当前零件尺寸为 {sx_mm:.1f} × {sz_mm:.1f} × 高{sy_mm:.1f} mm，"
                    f"倒角宽度 C{w_req:g} 过大无法切削！请改小到 C{sug_c:g} mm 以内。"
                )
            if op == "add_shell":
                w_req = float(op_cfg.get("wall", 2.5))
                raise SWBridgeError(
                    f"抽壳（壁厚 {w_req:g} mm）失败：当前零件尺寸为 {sx_mm:.1f} × {sz_mm:.1f} × 高{sy_mm:.1f} mm。"
                    f"常见原因：① 零件已经被抽壳掏空过；② 壁厚 {w_req:g} mm 大于零件外表面已有的小圆角半径导致内壁破面（建议减小壁厚，或先抽壳再倒小圆角）。"
                )
            raise SWBridgeError(
                f"工序『{feat_label}』未能成功生成：当前零件尺寸为 {sx_mm:.1f} × {sz_mm:.1f} × 高{sy_mm:.1f} mm，"
                f"请检查所填尺寸或定位距离是否超出了当前零件实体边界。"
            )

        fw_new = sw_wrap(created_feat)
        # Guard against SolidWorks creating a Red-X rebuild-error feature in the tree!
        ec_new, iw_new = self._safe_feat_error_code(fw_new)
        err_code = 0 if iw_new else ec_new
        if err_code != 0:
            try:
                doc.ClearSelection2(True)
                if fw_new.Select2(False, 0):
                    sw_wrap(sw_get(doc, "Extension")).DeleteSelection2(1)
            except Exception:
                pass
            sx_mm, sz_mm, sy_mm = span_x * 1000.0, span_z * 1000.0, span_y * 1000.0
            raise SWBridgeError(
                f"工序『{feat_label}』触发几何重建冲突（已自动为您清理报错红叉）："
                f"当前零件尺寸为 {sx_mm:.1f} × {sz_mm:.1f} × 高{sy_mm:.1f} mm，请检查输入的毫米数值是否过大或穿过相邻特征边界。"
            )

        clean_nm = f"{next_idx:02d}_{feat_label}"
        try:
            fw_new.Name = clean_nm
            clean_nm = str(sw_get(fw_new, "Name") or clean_nm)
        except Exception:
            pass

        cur_idx = next_idx
        for ex_lbl, ex_fw in extra_created:
            cur_idx += 1
            try:
                sw_wrap(ex_fw).Name = f"{cur_idx:02d}_{ex_lbl}"
                clean_nm = str(sw_get(sw_wrap(ex_fw), "Name") or clean_nm)
            except Exception:
                pass

        doc.ClearSelection2(True)
        doc.ForceRebuild3(False)
        return {
            "doc_title": str(sw_get(doc, "GetTitle") or ""),
            "feature_name": clean_nm,
            "total_features": cur_idx,
        }

    @run_in_sta
    def append_feature_to_active_part(self, op_cfg: Dict[str, Any]) -> Dict[str, Any]:
        """Stack 1 incremental feature onto the currently active SolidWorks Part."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            app.Visible = True
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                raise SWBridgeError("当前 SolidWorks 没有打开任何零件！请先点『新建画出』完成第 1 步基体，再点『叠加此步』。")
            doc = sw_wrap(raw_doc)
            if int(sw_get(doc, "GetType") or SW_DOC_PART) != SW_DOC_PART:
                raise SWBridgeError("连续叠加特征仅支持在单个『零件 (.SLDPRT)』窗口中进行，请先激活零件窗口。")

            res = self._execute_incremental_op_on_doc(doc, op_cfg)
            try:
                doc.ShowNamedView2("", 7)
                doc.ViewZoomtofit2()
            except Exception:
                pass
            if os.path.exists(str(sw_get(doc, "GetPathName") or "")):
                self._save_doc_silent(doc)
            return res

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
            absorbed_sk_names = set()
            try:
                sub = sw_get(last_fw, "GetFirstSubFeature")
                sg = 0
                while sub is not None and sg < 50:
                    sg += 1
                    sfw = sw_wrap(sub)
                    if str(sw_get(sfw, "GetTypeName2") or "") in ("ProfileFeature", "3DProfileFeature"):
                        snm = str(sw_get(sfw, "Name") or "")
                        if snm:
                            absorbed_sk_names.add(snm)
                    sub = sw_get(sfw, "GetNextSubFeature")
            except Exception:
                pass
            try:
                for p_raw in (sw_get(last_fw, "GetParents") or []):
                    pw = sw_wrap(p_raw)
                    if str(sw_get(pw, "GetTypeName2") or "") in ("ProfileFeature", "3DProfileFeature"):
                        pnm = str(sw_get(pw, "Name") or "")
                        if pnm:
                            absorbed_sk_names.add(pnm)
            except Exception:
                pass

            doc.ClearSelection2(True)
            ext = sw_wrap(sw_get(doc, "Extension"))
            ok = False
            if last_fw.Select2(False, 0):
                try:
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

            # Always sweep and delete any unabsorbed parent/sub sketch left behind in SolidWorks feature tree!
            if absorbed_sk_names:
                feat = sw_get(doc, "FirstFeature")
                guard = 0
                while feat is not None and guard < 2000:
                    guard += 1
                    fw = sw_wrap(feat)
                    nm = str(sw_get(fw, "Name") or "")
                    tn = str(sw_get(fw, "GetTypeName2") or "")
                    feat = sw_get(fw, "GetNextFeature")
                    if nm in absorbed_sk_names and tn in ("ProfileFeature", "3DProfileFeature"):
                        has_ch = False
                        try:
                            ch = sw_get(fw, "GetChildren")
                            if ch and len(ch) > 0:
                                has_ch = True
                        except Exception:
                            pass
                        if not has_ch:
                            doc.ClearSelection2(True)
                            if fw.Select2(False, 0):
                                try:
                                    ext.DeleteSelection2(0)
                                except Exception:
                                    pass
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

    @run_in_sta
    def close_documents_low_mem(self, close_all: bool = True, title: str = "") -> Dict[str, Any]:
        """Close generated test documents without Save dialogs and run GC to release COM/GDI memory."""
        import gc
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            before_cnt = int(sw_get(app, "GetDocumentCount") or 0)
            if close_all:
                try:
                    app.CloseAllDocuments(True)
                except Exception:
                    pass
            elif title:
                try:
                    app.CloseDoc(title)
                except Exception:
                    pass
            after_cnt = int(sw_get(app, "GetDocumentCount") or 0)
        gc.collect()
        return {"before_count": before_cnt, "after_count": after_cnt}

    # ========================================================================
    # 3D Mesh Scene Extraction, Auto-Flat STL, Assembly Doctor & RAM/Batch Ops
    # ========================================================================
    @run_in_sta
    def close_inactive_documents(self) -> Dict[str, Any]:
        """Close all open background documents EXCEPT the currently active window (and its sub-components if assembly)
        to relieve SolidWorks memory pressure on 16GB laptops."""
        import gc
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            active = sw_get(app, "ActiveDoc")
            keep_paths = set()
            keep_titles = set()
            if active is not None:
                aw = sw_wrap(active)
                keep_titles.add(str(sw_get(aw, "GetTitle") or "").lower())
                ap = str(sw_get(aw, "GetPathName") or "").lower()
                if ap:
                    keep_paths.add(ap)
                if int(sw_get(aw, "GetType") or 0) == SW_DOC_ASSEMBLY:
                    for cr in (aw.GetComponents(False) or []):
                        cw = sw_wrap(cr)
                        cp = str(sw_get(cw, "GetPathName") or "").lower()
                        if cp:
                            keep_paths.add(cp)

            to_close = []
            d = sw_get(app, "GetFirstDocument")
            guard = 0
            while d is not None and guard < 300:
                guard += 1
                dw = sw_wrap(d)
                d = sw_get(dw, "GetNext")
                dt_title = str(sw_get(dw, "GetTitle") or "")
                dt_path = str(sw_get(dw, "GetPathName") or "")
                if dt_title.lower() in keep_titles or (dt_path and dt_path.lower() in keep_paths):
                    continue
                # Skip unsaved modified background docs so user never loses unsaved edits!
                is_dirty = False
                try:
                    is_dirty = bool(sw_get(dw, "GetSaveFlag"))
                except Exception:
                    pass
                if not dt_path and is_dirty:
                    continue
                if dt_title:
                    to_close.append(dt_title)

            closed = []
            for t in to_close:
                try:
                    app.CloseDoc(t)
                    closed.append(t)
                except Exception:
                    pass
            rem_cnt = int(sw_get(app, "GetDocumentCount") or 0)
        gc.collect()
        return {"closed_count": len(closed), "closed_titles": closed, "remaining_open": rem_cnt}

    @staticmethod
    def _tris_from_flat_meters(flat_floats) -> list:
        """Convert flat GetTessTriangles(True) array (9 floats/tri in meters) into outward-wound mm triangles."""
        if not flat_floats:
            return []
        from .mesh_dfm import _HAS_NP, _np

        if _HAS_NP:
            arr = _np.asarray(flat_floats, dtype=_np.float64)
            n_tri = int(arr.size) // 9
            if n_tri <= 0:
                return []
            t_np = arr[: n_tri * 9].reshape(n_tri, 3, 3) * 1000.0
            svol6 = float(_np.einsum("ij,ij->i", t_np[:, 0], _np.cross(t_np[:, 1], t_np[:, 2])).sum())
            if svol6 < -1e-3:
                t_np = t_np[:, [0, 2, 1], :]
            return t_np.tolist()

        vals = [float(x) * 1000.0 for x in flat_floats]
        n_tri = len(vals) // 9
        if n_tri <= 0:
            return []
        tris = []
        svol6 = 0.0
        for i in range(n_tri):
            b = i * 9
            a = (vals[b], vals[b + 1], vals[b + 2])
            p = (vals[b + 3], vals[b + 4], vals[b + 5])
            q = (vals[b + 6], vals[b + 7], vals[b + 8])
            tris.append((a, p, q))
            svol6 += (
                a[0] * (p[1] * q[2] - p[2] * q[1])
                + a[1] * (p[2] * q[0] - p[0] * q[2])
                + a[2] * (p[0] * q[1] - p[1] * q[0])
            )
        if svol6 < -1e-3:
            tris = [(a, q, p) for a, p, q in tris]
        return tris

    def _export_part_doc_local_tris(self, app, part_doc, tmp_stl_path: str, comp_obj=None):
        """Extract exact part-origin millimeter triangles.
        Prefers zero-I/O, zero-window-switch in-memory `GetTessTriangles(True)` (prevents SW 2023 OpenGL/STL crash on large assemblies!),
        falling back to SaveAs3 STL only for standalone single-part docs if needed."""
        from .mesh_dfm import compute_mesh_bounds, parse_stl_bytes

        bodies, box6, _ = self._get_true_solid_box_and_edges(part_doc, need_edges=False)
        if not bodies:
            return [], box6
        lx0, ly0, lz0, lx1, ly1, lz1 = [v * 1000.0 for v in box6]
        expected_span = max(lx1 - lx0, ly1 - ly0, lz1 - lz0, 1.0)

        tris = []
        # 1. Fast, zero-crash in-memory tessellation via IPartDoc.GetTessTriangles(True) / IComponent2.GetTessTriangles(True)
        for src in (part_doc, comp_obj):
            if src is None or tris:
                continue
            try:
                dyn = win32com.client.dynamic.Dispatch(getattr(src, "_oleobj_", src))
                dyn._FlagAsMethod("GetTessTriangles")
                raw_arr = dyn.GetTessTriangles(True)
                tris = self._tris_from_flat_meters(raw_arr)
            except Exception:
                tris = []

        # 2. Fallback to SaveAs3 STL ONLY for standalone active single-part documents (never switch windows inside an assembly!)
        if not tris and comp_obj is None:
            old_pos_toggle = None
            old_bin_toggle = None
            try:
                old_pos_toggle = bool(app.GetUserPreferenceToggle(71))
                app.SetUserPreferenceToggle(71, True)
            except Exception:
                old_pos_toggle = None
            try:
                old_bin_toggle = bool(app.GetUserPreferenceToggle(50))
                app.SetUserPreferenceToggle(50, True)
            except Exception:
                old_bin_toggle = None

            try:
                if os.path.exists(tmp_stl_path):
                    try:
                        os.remove(tmp_stl_path)
                    except OSError:
                        pass
                ext = sw_wrap(sw_get(part_doc, "Extension"))
                errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
                ok = False
                try:
                    ok = bool(ext.SaveAs3(tmp_stl_path, 0, 1 | 2, null_disp, null_disp, errs, warns))
                except Exception:
                    ok = False
                if not ok or not os.path.exists(tmp_stl_path):
                    part_doc.SaveAs(tmp_stl_path)
                if os.path.exists(tmp_stl_path) and os.path.getsize(tmp_stl_path) > 0:
                    with open(tmp_stl_path, "rb") as f:
                        raw_stl = f.read()
                    tris = parse_stl_bytes(raw_stl, expected_max_span_mm=expected_span)
            finally:
                if os.path.exists(tmp_stl_path):
                    try:
                        os.remove(tmp_stl_path)
                    except OSError:
                        pass
                if old_pos_toggle is not None:
                    try:
                        app.SetUserPreferenceToggle(71, old_pos_toggle)
                    except Exception:
                        pass
                if old_bin_toggle is not None:
                    try:
                        app.SetUserPreferenceToggle(50, old_bin_toggle)
                    except Exception:
                        pass

        if not tris:
            return [], box6

        # Belt-and-suspenders origin alignment against exact Parasolid GetBodyBox (0.001mm exact!)
        m_min, m_max = compute_mesh_bounds(tris)
        dx = 0.5 * ((lx0 + lx1) - (m_min[0] + m_max[0]))
        dy = 0.5 * ((ly0 + ly1) - (m_min[1] + m_max[1]))
        dz = 0.5 * ((lz0 + lz1) - (m_min[2] + m_max[2]))
        if abs(dx) > 0.02 or abs(dy) > 0.02 or abs(dz) > 0.02:
            tris = [
                ((a[0] + dx, a[1] + dy, a[2] + dz), (b[0] + dx, b[1] + dy, b[2] + dz), (c[0] + dx, c[1] + dy, c[2] + dz))
                for a, b, c in tris
            ]
        return tris, box6

    @staticmethod
    def _pick_semantic_part_color(part_name: str, fallback_idx: int) -> str:
        """Assign clear, high-contrast engineering subsystem colors for multi-part assemblies."""
        low = (part_name or "").lower()
        if any(k in low for k in ("底板", "底座", "base")):
            return "#1e293b"
        if any(k in low for k in ("立柱", "column", "机架")):
            return "#334155"
        if any(k in low for k in ("j1", "回转座", "云台", "turret")):
            return "#ea580c"
        if any(k in low for k in ("j2", "肩")):
            return "#d97706"
        if "大臂" in low or "upper" in low:
            return "#0284c7"
        if any(k in low for k in ("j3", "肘", "标记环")):
            return "#4f46e5"
        if "小臂" in low or "forearm" in low:
            return "#475569"
        if any(k in low for k in ("j4", "腕壳")):
            return "#0891b2"
        if any(k in low for k in ("j5", "腕摆", "摆叉")):
            return "#059669"
        if any(k in low for k in ("夹指", "卡爪", "jaw", "finger")):
            return "#e11d48"
        if any(k in low for k in ("丝杠", "螺杆", "screw", "齿轮", "gear")):
            return "#ca8a04"
        if any(k in low for k in ("法兰", "夹爪基座", "压板", "flange")):
            return "#27272a"
        if any(k in low for k in ("轴承", "销轴", "隔套", "隔垫", "轴环", "端盖", "卡箍", "挡块", "螺", "gb", "std")):
            return "#94a3b8"
        palette = ["#334155", "#ea580c", "#0284c7", "#059669", "#eab308", "#7c3aed", "#475569", "#0891b2"]
        return palette[fallback_idx % len(palette)]

    def _sample_assembly_motion_studies(self, app, doc) -> Tuple[List[Dict[str, Any]], Dict[str, List[float]]]:
        """Extract all non-empty SolidWorks Motion Studies (`duration > 0.05s`) in seconds by caching
        component COM handles once and avoiding synchronous `ms.Calculate()` solver hangs."""
        def pump_sta(sec: float):
            t_end = time.perf_counter() + sec
            while True:
                try:
                    pythoncom.PumpWaitingMessages()
                except Exception:
                    pass
                rem = t_end - time.perf_counter()
                if rem <= 0.0:
                    break
                time.sleep(min(0.008, rem))

        doc_ole = getattr(doc, "_oleobj_", doc)

        # Cache unsuppressed raw PyIDispatch component handles ONCE (zero GetTypeInfo overhead!)
        cached_comps: List[Tuple[str, Any]] = []
        for c_raw in (ole_invoke(doc_ole, "IAssemblyDoc", "GetComponents", False) or ()):
            c_ole = getattr(c_raw, "_oleobj_", c_raw)
            try:
                if int(ole_invoke(c_ole, "IComponent2", "GetSuppression") or 0) == 0:
                    continue
            except Exception:
                pass
            try:
                nm = str(ole_invoke(c_ole, "IComponent2", "Name2") or "")
            except Exception:
                nm = ""
            if nm:
                cached_comps.append((nm, c_ole))

        def read_all_total_poses() -> Dict[str, List[float]]:
            poses: Dict[str, List[float]] = {}
            for nm, c_ole in cached_comps:
                xf = None
                try:
                    xf = ole_invoke(c_ole, "IComponent2", "GetTotalTransform", True)
                except Exception:
                    xf = None
                if xf is None:
                    try:
                        xf = ole_invoke(c_ole, "IComponent2", "Transform2")
                    except Exception:
                        xf = None
                if xf is not None:
                    try:
                        raw_t = ole_invoke(xf, "IMathTransform", "ArrayData")
                        if raw_t and len(raw_t) >= 12:
                            poses[nm] = [float(v) for v in raw_t]
                    except Exception:
                        pass
            return poses

        def poses_have_delta(fa: Dict[str, List[float]], fb: Dict[str, List[float]]) -> bool:
            for nm, a in fa.items():
                b = fb.get(nm)
                if not b:
                    continue
                if sum(((b[9 + k] - a[9 + k]) * 1000.0) ** 2 for k in range(3)) > 0.20:
                    return True
                tr = a[0]*b[0]+a[1]*b[1]+a[2]*b[2] + a[3]*b[3]+a[4]*b[4]+a[5]*b[5] + a[6]*b[6]+a[7]*b[7]+a[8]*b[8]
                if tr < 2.9994:
                    return True
            return False

        def max_rot_between(fa: Dict[str, List[float]], fb: Dict[str, List[float]]) -> float:
            m_deg = 0.0
            for nm, a in fa.items():
                b = fb.get(nm)
                if not b:
                    continue
                tr = a[0]*b[0]+a[1]*b[1]+a[2]*b[2] + a[3]*b[3]+a[4]*b[4]+a[5]*b[5] + a[6]*b[6]+a[7]*b[7]+a[8]*b[8]
                deg = math.degrees(math.acos(max(-1.0, min(1.0, (tr - 1.0) * 0.5))))
                if deg > m_deg:
                    m_deg = deg
            return m_deg

        base_poses = read_all_total_poses()
        studies_out: List[Dict[str, Any]] = []

        try:
            ext_ole = ole_invoke(doc_ole, "IModelDoc2", "Extension")
            mm_ole = ole_invoke(ext_ole, "IModelDocExtension", "GetMotionStudyManager")
            if mm_ole is None:
                return [], base_poses
            ms_names = list(ole_invoke(mm_ole, "IMotionStudyManager", "GetMotionStudyNames") or ())
        except Exception:
            return [], base_poses

        if not ms_names:
            return [], base_poses

        # Check session motion cache keyed by (doc_path_or_title, comp_count, [(study_name, duration), ...], file_mtime)
        doc_path_k = ""
        try:
            doc_path_k = str(ole_invoke(doc_ole, "IModelDoc2", "GetPathName") or ole_invoke(doc_ole, "IModelDoc2", "GetTitle") or "")
        except Exception:
            doc_path_k = ""
        mtime_k = 0
        if doc_path_k and os.path.isfile(doc_path_k):
            try:
                mtime_k = int(os.path.getmtime(doc_path_k))
            except Exception:
                mtime_k = 0
        study_sig = []
        for sn in ms_names:
            try:
                m_o = ole_invoke(mm_ole, "IMotionStudyManager", "GetMotionStudy", sn)
                d_v = round(float(ole_invoke(m_o, "IMotionStudy", "GetDuration") or 0.0), 3) if m_o is not None else 0.0
                if d_v > 0.05:
                    study_sig.append((str(sn), d_v))
            except Exception:
                pass
        if not study_sig:
            return [], base_poses
        cache_sig = (doc_path_k.lower(), len(cached_comps), tuple(study_sig), mtime_k)
        cached_hit = self._motion_study_cache.get(cache_sig)
        if cached_hit is not None:
            return cached_hit[0], dict(cached_hit[1])

        old_cip = False
        try:
            old_cip = bool(app.CommandInProgress)
            app.CommandInProgress = True
        except Exception:
            pass

        act_view = None
        try:
            v_raw = ole_invoke(doc_ole, "IModelDoc2", "ActiveView")
            if v_raw is not None:
                act_view = sw_wrap(v_raw)
                act_view.EnableGraphicsUpdate = False
        except Exception:
            act_view = None

        try:
            for sname in ms_names:
                try:
                    ms_ole = ole_invoke(mm_ole, "IMotionStudyManager", "GetMotionStudy", sname)
                    if ms_ole is None:
                        continue
                    dur = float(ole_invoke(ms_ole, "IMotionStudy", "GetDuration") or 0.0)
                    if dur <= 0.05:
                        continue
                    ole_invoke(ms_ole, "IMotionStudy", "Activate")
                    pump_sta(0.22)
                    ole_invoke(ms_ole, "IMotionStudy", "Stop")
                    pump_sta(0.015)

                    if "爆炸" in str(sname) and abs(dur - round(dur)) < 0.05 and dur >= 8.0:
                        half = round(dur * 0.5, 4)
                        step_dt = max(1.0, round(half / 8.0, 4))
                        n_half = max(4, int(round(half / step_dt)))
                        first_half = sorted({0.0, half} | {round(min(half, i * step_dt), 4) for i in range(n_half + 1)})
                        grid_ts = sorted(set(first_half) | {round(dur * 0.75, 4), round(dur, 4)})
                        is_sym_explode = True
                    else:
                        is_sym_explode = False
                        mono_set = {0.0, round(dur, 4)}
                        t_cur = 0.0
                        while t_cur <= dur + 1e-4:
                            mono_set.add(round(min(dur, t_cur), 4))
                            t_cur += (0.85 if dur >= 10.0 else 0.5) if t_cur < dur * 0.8 else 0.35
                        grid_ts = sorted(mono_set)

                    sampled_map: Dict[float, Dict[str, List[float]]] = {}
                    need_redraw = False
                    probed_redraw = False
                    for t_val in grid_ts:
                        ole_invoke(ms_ole, "IMotionStudy", "SetTime", float(t_val))
                        if need_redraw:
                            ole_invoke(doc_ole, "IModelDoc2", "GraphicsRedraw2")
                        pump_sta(0.016)
                        cur_p = read_all_total_poses()
                        if (not probed_redraw) and t_val >= min(1.5, dur * 0.35) and (0.0 in sampled_map):
                            if not poses_have_delta(sampled_map[0.0], cur_p):
                                probed_redraw = True
                                if act_view is not None:
                                    try:
                                        act_view.EnableGraphicsUpdate = True
                                    except Exception:
                                        pass
                                ole_invoke(doc_ole, "IModelDoc2", "GraphicsRedraw2")
                                pump_sta(0.04)
                                cur_p2 = read_all_total_poses()
                                if poses_have_delta(sampled_map[0.0], cur_p2):
                                    need_redraw = True
                                    cur_p = cur_p2
                                elif act_view is not None:
                                    try:
                                        act_view.EnableGraphicsUpdate = False
                                    except Exception:
                                        pass
                            else:
                                probed_redraw = True
                        sampled_map[t_val] = cur_p

                    if is_sym_explode:
                        half = round(dur * 0.5, 4)
                        q_t = round(dur * 0.75, 4)
                        mirror_t = round(dur - q_t, 4)
                        if mirror_t in sampled_map and q_t in sampled_map:
                            sym_ok = True
                            for nm, a1 in sampled_map[mirror_t].items():
                                a2 = sampled_map[q_t].get(nm)
                                if a2 and sum(((a1[9+k] - a2[9+k]) * 1000.0) ** 2 for k in range(3)) > 2.0:
                                    sym_ok = False
                                    break
                            if sym_ok:
                                for tf in first_half:
                                    tm = round(dur - tf, 4)
                                    if tm not in sampled_map:
                                        sampled_map[tm] = sampled_map[tf]

                    ole_invoke(ms_ole, "IMotionStudy", "Stop")
                    ole_invoke(ms_ole, "IMotionStudy", "SetTime", 0.0)
                    pump_sta(0.02)

                    sorted_ts = sorted(sampled_map.keys())
                    frames_list = [sampled_map[t] for t in sorted_ts]

                    stages = []
                    if "爆炸" in str(sname):
                        half = round(dur * 0.5, 2)
                        stages = [
                            {"t0": 0.0, "t1": half, "label": f"0~{half:g}s · 逐级爆炸拆解展开"},
                            {"t0": half, "t1": dur, "label": f"{half:g}~{dur:g}s · 逆序精准组装归位"},
                        ]
                    else:
                        cur_lbl = ""
                        seg_t0 = 0.0
                        for i in range(len(sorted_ts) - 1):
                            ta, tb = sorted_ts[i], sorted_ts[i + 1]
                            fa, fb = sampled_map[ta], sampled_map[tb]
                            best_nm, best_score = "", 0.0
                            for nm, a in fa.items():
                                b = fb.get(nm)
                                if not b:
                                    continue
                                tr = a[0]*b[0]+a[1]*b[1]+a[2]*b[2] + a[3]*b[3]+a[4]*b[4]+a[5]*b[5] + a[6]*b[6]+a[7]*b[7]+a[8]*b[8]
                                deg = math.degrees(math.acos(max(-1.0, min(1.0, (tr - 1.0) * 0.5))))
                                dmm = math.sqrt(sum(((b[9+k] - a[9+k]) * 1000.0) ** 2 for k in range(3)))
                                sc = deg * 2.5 + (dmm if deg < 0.2 else 0.0)
                                if sc > best_score and sc > 0.35:
                                    best_score = sc
                                    best_nm = nm.split("-")[0]
                            lbl = f"{best_nm} 关节驱动中" if best_nm else "姿态保持过渡"
                            if lbl != cur_lbl:
                                if cur_lbl and tb > seg_t0:
                                    stages.append({"t0": round(seg_t0, 2), "t1": round(ta, 2), "label": cur_lbl})
                                cur_lbl = lbl
                                seg_t0 = ta
                        if cur_lbl:
                            stages.append({"t0": round(seg_t0, 2), "t1": round(dur, 2), "label": cur_lbl})

                    has_any_motion = False
                    f0 = frames_list[0]
                    for fr in frames_list[1:]:
                        if max_rot_between(f0, fr) > 0.1:
                            has_any_motion = True
                            break
                        for nm, a0 in f0.items():
                            af = fr.get(nm)
                            if af and sum(((af[9+k] - a0[9+k]) * 1000.0) ** 2 for k in range(3)) > 0.25:
                                has_any_motion = True
                                break
                        if has_any_motion:
                            break

                    if has_any_motion:
                        if f0:
                            base_poses = f0
                        studies_out.append({
                            "name": str(sname),
                            "duration": dur,
                            "times": sorted_ts,
                            "frames": frames_list,
                            "stages": stages,
                        })
                except Exception:
                    continue
        finally:
            if act_view is not None:
                try:
                    act_view.EnableGraphicsUpdate = True
                except Exception:
                    pass
            try:
                ole_invoke(doc_ole, "IModelDoc2", "GraphicsRedraw2")
            except Exception:
                pass
            try:
                app.CommandInProgress = old_cip
            except Exception:
                pass

        if studies_out:
            if len(self._motion_study_cache) >= 6:
                self._motion_study_cache.clear()
            self._motion_study_cache[cache_sig] = (studies_out, dict(base_poses))
        return studies_out, base_poses

    @run_in_sta
    def export_scene_meshes_for_viewer(self, target_path: str = "", clash_names: Optional[List[str]] = None) -> Dict[str, Any]:
        """Extract exact world-space 3D triangle meshes, Native Exploded View vectors, and Native Motion Studies."""
        import shutil
        import tempfile
        from .mesh_dfm import transform_triangles_sw

        clash_low = {str(x).lower() for x in (clash_names or []) if x}

        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            rev = str(sw_get(app, "RevisionNumber") or "")
            _, cur_year, ver_label = parse_revision_to_label(rev)

            # When target_path is an assembly file on disk and not currently active/dirty,
            # open a temporary scratch copy non-readonly so MotionStudy.SetTime() can seek freely with 0 risk to user's disk file!
            use_scratch_asm = False
            scratch_dir = None
            doc = None
            opened_temp = False
            if target_path and os.path.isfile(target_path) and target_path.lower().endswith(".sldasm"):
                if app.GetOpenDocumentByName(target_path) is None:
                    scratch_dir = tempfile.mkdtemp(prefix="rb_ms_asm_")
                    # Configure SW search folder to include original assembly directory so relative child parts resolve 100%
                    orig_dir = os.path.dirname(os.path.abspath(target_path))
                    try:
                        cur_sf = str(app.GetSearchFolders(0) or "")
                        if orig_dir.lower() not in cur_sf.lower():
                            app.SetSearchFolders(0, orig_dir + (";" + cur_sf if cur_sf else ""))
                        app.SetUserPreferenceToggle(86, True)
                    except Exception:
                        pass
                    scratch_asm = os.path.join(scratch_dir, os.path.basename(target_path))
                    shutil.copy2(target_path, scratch_asm)
                    errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    o_raw = app.OpenDoc6(scratch_asm, SW_DOC_ASSEMBLY, SW_OPEN_DOC_SILENT, "", errs, warns)
                    if o_raw is not None:
                        doc = sw_wrap(o_raw)
                        opened_temp = True
                        use_scratch_asm = True
                        try:
                            app.ActivateDoc3(str(sw_get(doc, "GetTitle") or ""), False, 1, errs)
                        except Exception:
                            pass

            if doc is None:
                doc, opened_temp = self._resolve_doc_by_path(app, target_path)

            raw_title = str(sw_get(doc, "GetTitle") or "SolidWorks_Model")
            doc_title = os.path.basename(target_path) if (use_scratch_asm and target_path) else raw_title
            dtype = int(sw_get(doc, "GetType") or SW_DOC_PART)

            scene_items: List[Dict[str, Any]] = []
            raw_motion_studies: List[Dict[str, Any]] = []
            base_xforms_by_inst: Dict[str, List[float]] = {}
            explode_vecs_by_inst: Dict[str, List[float]] = {}
            has_native_explode = False

            try:
                with tempfile.TemporaryDirectory(prefix="rb_stl_") as td:
                    if dtype == SW_DOC_PART:
                        comp_meta = self._inspect_part_doc(doc, "part_01", qty=1, suppressed=False, default_year=cur_year)
                        tris, _ = self._export_part_doc_local_tris(app, doc, os.path.join(td, "part_01.stl"))
                        if not tris:
                            raise SWBridgeError("当前零件尚未生成任何三维实体网格，请先完成拉伸/旋转建模后再生成 3D 展厅。")
                        scene_items.append({
                            "instance_id": f"{doc_title}#1",
                            "part_id": "part_01",
                            "name": comp_meta["file_name"],
                            "color": "#ea580c",
                            "clash": False,
                            "tris": tris,
                            "comp": comp_meta,
                        })
                    elif dtype == SW_DOC_ASSEMBLY:
                        # 1. Sample native SolidWorks Motion Studies VERY FIRST before ANY call touches child docs or IsExploded!
                        #    (Touching child ModelDoc2 / CreateMassProperty2 / ShowExploded first dirties SW Motion's in-memory cache!)
                        raw_motion_studies, base_xforms_by_inst = self._sample_assembly_motion_studies(app, doc)
                        exp_st = next((s for s in raw_motion_studies if "爆炸" in s.get("name", "")), None)
                        if exp_st and exp_st.get("frames"):
                            # Find frame closest to dur * 0.5 (peak exploded state)
                            half_t = exp_st["duration"] * 0.5
                            peak_idx = min(range(len(exp_st["times"])), key=lambda i: abs(exp_st["times"][i] - half_t))
                            peak_fr = exp_st["frames"][peak_idx]
                            f0_ref = exp_st["frames"][0]
                            for nm, arr_e in peak_fr.items():
                                arr_0 = f0_ref.get(nm) or base_xforms_by_inst.get(nm)
                                if arr_0 and len(arr_e) >= 12 and len(arr_0) >= 12:
                                    dv = [round((arr_e[9 + k] - arr_0[9 + k]) * 1000.0, 2) for k in range(3)]
                                    explode_vecs_by_inst[nm] = dv
                                    if math.hypot(dv[0], dv[1], dv[2]) > 0.5:
                                        has_native_explode = True

                        # 2. Extract all child part meshes via zero-GetTypeInfo raw PyIDispatch + in-memory GetTessTriangles(True)
                        from .mesh_dfm import compute_mesh_bounds

                        doc_ole_asm = getattr(doc, "_oleobj_", doc)
                        raw_comps = ole_invoke(doc_ole_asm, "IAssemblyDoc", "GetComponents", False) or ()
                        is_large_asm = len(raw_comps) > 8
                        part_cache: Dict[str, Tuple[list, Dict[str, Any]]] = {}
                        color_idx = 0

                        for idx_c, c_raw in enumerate(raw_comps, 1):
                            c_ole = getattr(c_raw, "_oleobj_", c_raw)
                            try:
                                sup_st = int(ole_invoke(c_ole, "IComponent2", "GetSuppression") or 0)
                            except Exception:
                                continue
                            if sup_st == 0:
                                continue
                            try:
                                if bool(ole_invoke(c_ole, "IComponent2", "IsHidden", False)):
                                    continue
                            except Exception:
                                pass

                            try:
                                c_path = str(ole_invoke(c_ole, "IComponent2", "GetPathName") or "")
                            except Exception:
                                c_path = ""
                            c_path_low = c_path.lower()
                            if c_path_low.endswith(".sldasm"):
                                continue

                            try:
                                c_name2 = str(ole_invoke(c_ole, "IComponent2", "Name2") or os.path.basename(c_path))
                            except Exception:
                                c_name2 = os.path.basename(c_path)

                            part_mtime = 0
                            if c_path and c_path_low.endswith(".sldprt") and os.path.isfile(c_path):
                                try:
                                    part_mtime = int(os.path.getmtime(c_path))
                                except Exception:
                                    part_mtime = 0

                            cache_key = c_path_low
                            persist_key = (cache_key, part_mtime)
                            if cache_key and cache_key not in part_cache and part_mtime > 0 and persist_key in self._part_mesh_cache:
                                cached_tris, cached_meta = self._part_mesh_cache[persist_key]
                                pid_reuse = f"part_{len(part_cache) + 1:02d}"
                                part_cache[cache_key] = (cached_tris, {**cached_meta, "id": pid_reuse})

                            c_doc_ole = None
                            if not cache_key or cache_key not in part_cache:
                                try:
                                    cd_tmp = ole_invoke(c_ole, "IComponent2", "GetModelDoc2")
                                    if cd_tmp is not None:
                                        c_doc_ole = getattr(cd_tmp, "_oleobj_", cd_tmp)
                                except Exception:
                                    c_doc_ole = None

                                if c_doc_ole is not None:
                                    try:
                                        if int(ole_invoke(c_doc_ole, "IModelDoc2", "GetType") or 0) != SW_DOC_PART:
                                            continue
                                    except Exception:
                                        continue

                                if not c_path and c_doc_ole is not None:
                                    try:
                                        c_path = str(ole_invoke(c_doc_ole, "IModelDoc2", "GetTitle") or "")
                                    except Exception:
                                        c_path = ""
                                if not c_path:
                                    c_path = f"comp_{idx_c}"
                                if c_doc_ole is None and c_path.lower().endswith(".sldasm"):
                                    continue
                                if not c_name2:
                                    c_name2 = os.path.basename(c_path)
                                cache_key = c_path.lower()
                                persist_key = (cache_key, part_mtime)
                                if cache_key not in part_cache and part_mtime > 0 and persist_key in self._part_mesh_cache:
                                    cached_tris, cached_meta = self._part_mesh_cache[persist_key]
                                    pid_reuse = f"part_{len(part_cache) + 1:02d}"
                                    part_cache[cache_key] = (cached_tris, {**cached_meta, "id": pid_reuse})

                            if cache_key not in part_cache:
                                pid = f"part_{len(part_cache) + 1:02d}"
                                fn_only = os.path.basename(c_path) if c_path else f"{pid}.SLDPRT"
                                mat_nm = ""
                                props_fast: Dict[str, str] = {}
                                mass_g_fast = 0.0
                                local_tris = []

                                if c_doc_ole is not None:
                                    # Fast zero-BYREF material read via MaterialIdName ("db|mat_name")
                                    try:
                                        mid_str = str(ole_invoke(c_doc_ole, "IModelDoc2", "MaterialIdName") or "").strip()
                                        if mid_str:
                                            mat_nm = mid_str.split("|")[1].strip() if "|" in mid_str else mid_str
                                    except Exception:
                                        mat_nm = ""
                                    # Skip slow $PRP expression evaluation across large assemblies (>8 parts saves ~17s!)
                                    if not is_large_asm:
                                        try:
                                            pnames = ole_invoke(c_doc_ole, "IModelDoc2", "GetCustomInfoNames2", "") or ()
                                            for pnm in pnames:
                                                if pnm:
                                                    pval = str(ole_invoke(c_doc_ole, "IModelDoc2", "CustomInfo2", "", str(pnm)) or "").strip()
                                                    if pval and not (pval.startswith('"SW-') and pval.endswith('"')):
                                                        props_fast[str(pnm)] = pval
                                        except Exception:
                                            pass
                                        if not mat_nm:
                                            mat_nm = str(props_fast.get("材料") or props_fast.get("Material") or "").strip()
                                    # Fast raw-Invoke MassProperty
                                    try:
                                        cext = ole_invoke(c_doc_ole, "IModelDoc2", "Extension")
                                        if cext is not None:
                                            mp_o = ole_invoke(cext, "IModelDocExtension", "CreateMassProperty2")
                                            if mp_o is not None:
                                                mass_g_fast = round(float(ole_invoke(mp_o, "IMassProperty", "Mass") or 0.0) * 1000.0, 2)
                                    except Exception:
                                        mass_g_fast = 0.0
                                    # Fast raw-Invoke GetTessTriangles + GetPartBox origin check (0 GetTypeInfo calls!)
                                    try:
                                        raw_tess = ole_invoke(c_doc_ole, "IPartDoc", "GetTessTriangles", True)
                                        local_tris = self._tris_from_flat_meters(raw_tess)
                                    except Exception:
                                        local_tris = []
                                    if local_tris:
                                        try:
                                            pbox = ole_invoke(c_doc_ole, "IPartDoc", "GetPartBox", True)
                                            if pbox and len(pbox) >= 6:
                                                lx0, ly0, lz0, lx1, ly1, lz1 = [float(v) * 1000.0 for v in pbox[:6]]
                                                m_min, m_max = compute_mesh_bounds(local_tris)
                                                dx = 0.5 * ((lx0 + lx1) - (m_min[0] + m_max[0]))
                                                dy = 0.5 * ((ly0 + ly1) - (m_min[1] + m_max[1]))
                                                dz = 0.5 * ((lz0 + lz1) - (m_min[2] + m_max[2]))
                                                if abs(dx) > 0.05 or abs(dy) > 0.05 or abs(dz) > 0.05:
                                                    from .mesh_dfm import _HAS_NP, _np
                                                    if _HAS_NP:
                                                        local_tris = (_np.asarray(local_tris, dtype=_np.float64) + _np.array([dx, dy, dz])).tolist()
                                                    else:
                                                        local_tris = [
                                                            ((a[0]+dx, a[1]+dy, a[2]+dz), (b[0]+dx, b[1]+dy, b[2]+dz), (c[0]+dx, c[1]+dy, c[2]+dz))
                                                            for a, b, c in local_tris
                                                        ]
                                        except Exception:
                                            pass
                                else:
                                    # Lightweight component (swComponentLightweight) direct tessellation with 0 extra RAM!
                                    try:
                                        raw_tess = ole_invoke(c_ole, "IComponent2", "GetTessTriangles", True)
                                        local_tris = self._tris_from_flat_meters(raw_tess)
                                    except Exception:
                                        local_tris = []

                                p_meta = {
                                    "id": pid,
                                    "file_name": fn_only,
                                    "file_path": c_path,
                                    "qty": 1,
                                    "is_sheet_metal": False,
                                    "material": mat_nm or "精密结构合金",
                                    "mass_g": mass_g_fast,
                                    "properties": props_fast,
                                }
                                part_cache[cache_key] = (local_tris, p_meta)
                                if local_tris and part_mtime > 0:
                                    if len(self._part_mesh_cache) >= 160:
                                        self._part_mesh_cache.clear()
                                    self._part_mesh_cache[persist_key] = (local_tris, p_meta)

                            local_tris, p_meta = part_cache[cache_key]
                            if not local_tris:
                                continue

                            col = self._pick_semantic_part_color(c_name2, color_idx)
                            color_idx += 1

                            arr = base_xforms_by_inst.get(c_name2)
                            if not arr:
                                try:
                                    xf = ole_invoke(c_ole, "IComponent2", "Transform2")
                                    if xf is not None:
                                        raw_t = ole_invoke(xf, "IMathTransform", "ArrayData")
                                        if raw_t and len(raw_t) >= 12:
                                            arr = [float(v) for v in raw_t]
                                            base_xforms_by_inst[c_name2] = arr
                                except Exception:
                                    arr = None

                            world_tris = transform_triangles_sw(local_tris, arr) if (arr and len(arr) >= 13) else local_tris
                            is_cl = (
                                c_name2.lower() in clash_low
                                or os.path.basename(c_path).lower() in clash_low
                                or p_meta["file_name"].lower() in clash_low
                            )
                            scene_items.append({
                                "instance_id": c_name2,
                                "part_id": p_meta["id"],
                                "name": c_name2,
                                "color": col,
                                "clash": is_cl,
                                "explode_vec": explode_vecs_by_inst.get(c_name2),
                                "tris": world_tris,
                                "comp": p_meta,
                            })

                        if not scene_items:
                            raise SWBridgeError("当前装配体中没有可见的三维实体零件。")

                        # 3. Fallback: if no Explode Motion Study existed, check static Exploded View on Model tab
                        if not explode_vecs_by_inst:
                            try:
                                cfg_mgr = sw_wrap(sw_get(doc, "ConfigurationManager"))
                                act_cfg = sw_wrap(sw_get(cfg_mgr, "ActiveConfiguration"))
                                n_exp = int(sw_get(act_cfg, "GetNumberOfExplodeSteps") or 0)
                                if n_exp > 0 and bool(doc.ShowExploded(True)):
                                    for c_raw in (doc.GetComponents(False) or []):
                                        cw = sw_wrap(c_raw)
                                        nm = str(sw_get(cw, "Name2") or "")
                                        xf_e = sw_get(cw, "Transform2")
                                        if nm and xf_e is not None and nm in base_xforms_by_inst:
                                            arr_e = [float(v) for v in (sw_get(sw_wrap(xf_e), "ArrayData") or [])]
                                            arr_0 = base_xforms_by_inst[nm]
                                            if len(arr_e) >= 12 and len(arr_0) >= 12:
                                                dv = [round((arr_e[9 + k] - arr_0[9 + k]) * 1000.0, 2) for k in range(3)]
                                                explode_vecs_by_inst[nm] = dv
                                                if math.hypot(dv[0], dv[1], dv[2]) > 0.5:
                                                    has_native_explode = True
                                    doc.ShowExploded(False)
                                    for it in scene_items:
                                        ev = explode_vecs_by_inst.get(it["instance_id"])
                                        if ev is not None:
                                            it["explode_vec"] = ev
                            except Exception:
                                try:
                                    doc.ShowExploded(False)
                                except Exception:
                                    pass
                    else:
                        raise SWBridgeError("3D 交互展厅仅支持零件 (.SLDPRT) 或装配体 (.SLDASM)，请切换到三维模型窗口。")
            finally:
                if opened_temp:
                    try:
                        app.CloseDoc(raw_title)
                    except Exception:
                        pass
                if scratch_dir and os.path.isdir(scratch_dir):
                    shutil.rmtree(scratch_dir, ignore_errors=True)

            return {
                "doc_title": doc_title,
                "sw_version_label": ver_label,
                "scene_items": scene_items,
                "raw_motion_studies": raw_motion_studies,
                "base_xforms_by_inst": base_xforms_by_inst,
                "has_native_explode": has_native_explode,
            }

    @run_in_sta
    def export_auto_flat_stl_from_active(self, out_stl_path: str, target_path: str = "") -> Dict[str, Any]:
        """Auto-orient the active SolidWorks Part onto its flattest, lowest-overhang build face at Z=0 and write binary STL."""
        import tempfile
        from .mesh_dfm import orient_mesh_flat_on_z0, write_binary_stl_bytes

        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            doc, opened_temp = self._resolve_doc_by_path(app, target_path)
            doc_title = str(sw_get(doc, "GetTitle") or "Part")
            try:
                if int(sw_get(doc, "GetType") or 0) != SW_DOC_PART:
                    raise SWBridgeError("一键自动摆平贴底导 STL 仅针对单个零件 (.SLDPRT)，请先激活要 3D 打印的零件。")
                with tempfile.TemporaryDirectory(prefix="rb_flat_") as td:
                    tris, _ = self._export_part_doc_local_tris(app, doc, os.path.join(td, "raw.stl"))
                if not tris:
                    raise SWBridgeError("当前零件没有任何三维实体，无法导出 STL。")
                oriented_tris, info = orient_mesh_flat_on_z0(tris)
                os.makedirs(os.path.dirname(out_stl_path), exist_ok=True)
                stl_bytes = write_binary_stl_bytes(oriented_tris)
                with open(out_stl_path, "wb") as f:
                    f.write(stl_bytes)
                return {
                    "doc_title": doc_title,
                    "out_stl_path": out_stl_path,
                    "tri_count": len(oriented_tris),
                    "size_kb": round(len(stl_bytes) / 1024.0, 1),
                    **info,
                }
            finally:
                if opened_temp:
                    app.CloseDoc(doc_title)

    def _safe_feat_error_code(self, fw) -> Tuple[int, bool]:
        """Read IFeature.GetErrorCode2 safely across pywin32 tuple vs BYREF scalar returns."""
        try:
            warn_var = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
            ret = fw.GetErrorCode2(warn_var)
            if isinstance(ret, tuple):
                ec = int(ret[0] or 0)
                iw = bool(ret[1]) if len(ret) > 1 else False
                return ec, iw
            return int(ret or 0), bool(getattr(warn_var, "value", False))
        except Exception:
            return 0, False

    @run_in_sta
    def scan_assembly_health(self, ignore_fasteners: bool = False) -> Dict[str, Any]:
        """Run native SolidWorks InterferenceDetectionManager + MateGroup Error Doctor + Floating Part Scanner."""
        from .assembly_doctor import FASTENER_KEYWORDS, classify_clash_severity

        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                return {"is_assembly": False}
            doc = sw_wrap(raw_doc)
            if int(sw_get(doc, "GetType") or 0) != SW_DOC_ASSEMBLY:
                return {"is_assembly": False}

            try:
                doc.ForceRebuild3(False)
            except Exception:
                pass

            # 1. Interference Detection via IInterferenceDetectionMgr (clean IDispatch, always call Done()!)
            interferences: List[Dict[str, Any]] = []
            imgr_raw = None
            try:
                imgr_raw = sw_get(doc, "InterferenceDetectionManager")
                if imgr_raw is not None:
                    imgr = sw_wrap(imgr_raw)
                    try:
                        imgr.TreatCoincidenceAsInterference = False
                        imgr.TreatSubAssembliesAsComponents = False
                        imgr.IncludeMultibodyPartInterferences = True
                        imgr.MakeInterferingPartsTransparent = False
                    except Exception:
                        pass
                    raw_list = sw_get(imgr, "GetInterferences") or []
                    for idx_i, intf_raw in enumerate(raw_list, 1):
                        intf = sw_wrap(intf_raw)
                        vol_m3 = float(sw_get(intf, "Volume") or 0.0)
                        vol_mm3 = round(vol_m3 * 1e9, 2)
                        if vol_mm3 <= 0.005:
                            continue
                        pair = sw_get(intf, "Components") or []
                        if len(pair) < 2:
                            continue
                        ca, cb = sw_wrap(pair[0]), sw_wrap(pair[1])
                        na = str(sw_get(ca, "Name2") or "组件A")
                        nb = str(sw_get(cb, "Name2") or "组件B")
                        fa = os.path.basename(str(sw_get(ca, "GetPathName") or na))
                        fb = os.path.basename(str(sw_get(cb, "GetPathName") or nb))
                        if ignore_fasteners:
                            low_ab = f"{na} {nb} {fa} {fb}".lower()
                            if any(k in low_ab for k in FASTENER_KEYWORDS):
                                continue
                        interferences.append({
                            "id": f"clash_{idx_i:02d}",
                            "comp_a": na,
                            "comp_b": nb,
                            "file_a": fa,
                            "file_b": fb,
                            "volume_mm3": vol_mm3,
                            **classify_clash_severity(vol_mm3, na, nb),
                        })
            finally:
                if imgr_raw is not None:
                    try:
                        sw_get(sw_wrap(imgr_raw), "Done")
                    except Exception:
                        pass

            interferences.sort(key=lambda x: -x["volume_mm3"])

            # 2. MateGroup & Mate sub-feature error/warning/suppression scan
            mates: List[Dict[str, Any]] = []
            feat = sw_get(doc, "FirstFeature")
            guard = 0
            while feat is not None and guard < 2500:
                guard += 1
                fw = sw_wrap(feat)
                tn = str(sw_get(fw, "GetTypeName2") or "")
                feat = sw_get(fw, "GetNextFeature")
                if tn == "MateGroup" or "Mate" in tn:
                    sub = sw_get(fw, "GetFirstSubFeature")
                    sg = 0
                    while sub is not None and sg < 1000:
                        sg += 1
                        sfw = sw_wrap(sub)
                        sub = sw_get(sfw, "GetNextSubFeature")
                        stn = str(sw_get(sfw, "GetTypeName2") or "")
                        snm = str(sw_get(sfw, "Name") or "")
                        if not snm or "Mate" not in stn and stn not in ("Coincident", "Concentric", "Distance", "Angle", "Parallel", "Perpendicular"):
                            continue
                        is_sup = False
                        try:
                            is_sup = bool(sw_get(sfw, "IsSuppressed"))
                        except Exception:
                            pass
                        ec, iw = (0, False) if is_sup else self._safe_feat_error_code(sfw)
                        mates.append({
                            "name": snm,
                            "sw_type": stn,
                            "err_code": ec,
                            "is_warning": iw,
                            "suppressed": is_sup,
                        })

            # 3. Floating / Under-defined components & Fixed base check
            floating: List[Dict[str, Any]] = []
            has_fixed_base = False
            fixed_base_name = ""
            for cr in (doc.GetComponents(True) or []):
                cw = sw_wrap(cr)
                try:
                    if int(sw_get(cw, "GetSuppression") or 0) == 0:
                        continue
                except Exception:
                    continue
                cnm = str(sw_get(cw, "Name2") or "")
                cpath = str(sw_get(cw, "GetPathName") or "")
                is_fix = False
                try:
                    is_fix = bool(sw_get(cw, "IsFixed"))
                except Exception:
                    is_fix = False
                if is_fix:
                    if not has_fixed_base:
                        has_fixed_base = True
                        fixed_base_name = cnm
                    continue

                # Check GetConstrainedStatus (swConstrainedStatus_e: 2=UnderDefined, 3=FullyDefined, 4=OverDefined)
                c_stat = 2
                try:
                    c_stat = int(sw_get(cw, "GetConstrainedStatus") or 2)
                except Exception:
                    c_stat = 2
                if c_stat == 2:  # swConstrainedStatus_e.swUnderDefined = 2
                    floating.append({
                        "comp_name": cnm,
                        "file_name": os.path.basename(cpath) if cpath else cnm,
                        "file_path": cpath,
                        "is_fixed": False,
                        "reason": "欠定义 (-) · 仍有未锁死的平移或旋转自由度，拖动易跑位",
                    })

            return {
                "is_assembly": True,
                "interferences": interferences,
                "mates": mates,
                "floating_components": floating,
                "has_fixed_base": has_fixed_base,
                "fixed_base_name": fixed_base_name,
            }

    @run_in_sta
    def toggle_mate_suppression(self, mate_name: str, suppress: bool) -> Dict[str, Any]:
        """Temporarily suppress or unsuppress a conflicting mate in the active Assembly and report before/after mate errors."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                raise SWBridgeError("当前未打开任何装配体文档。")
            doc = sw_wrap(raw_doc)
            if int(sw_get(doc, "GetType") or 0) != SW_DOC_ASSEMBLY:
                raise SWBridgeError("当前激活窗口不是装配体 (.SLDASM)。")

            target_sfw = None
            mate_sfws = []
            feat = sw_get(doc, "FirstFeature")
            guard = 0
            while feat is not None and guard < 2500:
                guard += 1
                fw = sw_wrap(feat)
                tn = str(sw_get(fw, "GetTypeName2") or "")
                feat = sw_get(fw, "GetNextFeature")
                if tn == "MateGroup" or "Mate" in tn:
                    sub = sw_get(fw, "GetFirstSubFeature")
                    sg = 0
                    while sub is not None and sg < 1000:
                        sg += 1
                        sfw = sw_wrap(sub)
                        sub = sw_get(sfw, "GetNextSubFeature")
                        snm = str(sw_get(sfw, "Name") or "")
                        if snm:
                            mate_sfws.append(sfw)
                            if snm == mate_name:
                                target_sfw = sfw

            if target_sfw is None:
                raise SWBridgeError(f"未在当前装配体配合树中找到「{mate_name}」。")

            def count_mate_errs() -> int:
                cnt = 0
                for m_fw in mate_sfws:
                    try:
                        if bool(sw_get(m_fw, "IsSuppressed")):
                            continue
                    except Exception:
                        pass
                    ec, iw = self._safe_feat_error_code(m_fw)
                    if ec != 0 and not iw:
                        cnt += 1
                return cnt

            before_err = count_mate_errs()
            doc.ClearSelection2(True)
            if not target_sfw.Select2(False, 0):
                raise SWBridgeError(f"无法选中配合「{mate_name}」。")
            if suppress:
                sw_get(doc, "EditSuppress2")
            else:
                sw_get(doc, "EditUnsuppress2")
            doc.ClearSelection2(True)
            doc.ForceRebuild3(False)
            after_err = count_mate_errs()
            return {
                "mate_name": mate_name,
                "suppressed": suppress,
                "before_errors": before_err,
                "after_errors": after_err,
            }

    @run_in_sta
    def highlight_clash_pair(self, comp_a_name: str, comp_b_name: str) -> str:
        """Select and zoom to a colliding component pair inside the active SolidWorks Assembly."""
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            app.Visible = True
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                raise SWBridgeError("当前未打开任何装配体。")
            doc = sw_wrap(raw_doc)
            doc.ClearSelection2(True)
            targets = {comp_a_name.lower(), comp_b_name.lower()}
            picked = 0
            for cr in (doc.GetComponents(False) or []):
                cw = sw_wrap(cr)
                nm = str(sw_get(cw, "Name2") or "")
                if nm.lower() in targets:
                    try:
                        if cw.Select2(picked > 0, 0):
                            picked += 1
                    except Exception:
                        pass
            try:
                if picked > 0:
                    sw_get(doc, "ViewZoomToSelection")
                else:
                    sw_get(doc, "ViewZoomtofit2")
            except Exception:
                pass
            return f"已在 SolidWorks 视口同时高亮定位碰撞对：{comp_a_name} ⇄ {comp_b_name}"

    @run_in_sta
    def capture_active_doc_snapshot_copy(self, snapshots_root_dir: str, ts_tag: str) -> Dict[str, Any]:
        """Save a silent side-copy (`SW_SAVE_AS_OPTIONS_COPY`) of the active Part/Assembly without changing its active path!"""
        from .exporter import sanitize_filename

        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            raw_doc = sw_get(app, "ActiveDoc")
            if raw_doc is None:
                raise SWBridgeError("当前 SolidWorks 未打开任何模型文档，无法创建快照。")
            doc = sw_wrap(raw_doc)
            dtype = int(sw_get(doc, "GetType") or SW_DOC_PART)
            doc_title = str(sw_get(doc, "GetTitle") or "Model")
            orig_path = str(sw_get(doc, "GetPathName") or "")
            ext_str = os.path.splitext(orig_path)[1] if orig_path else (".SLDASM" if dtype == SW_DOC_ASSEMBLY else ".SLDPRT")
            stem = sanitize_filename(os.path.splitext(os.path.basename(orig_path) if orig_path else doc_title)[0])

            model_dir = os.path.join(snapshots_root_dir, stem)
            os.makedirs(model_dir, exist_ok=True)
            snap_fp = os.path.join(model_dir, f"{stem}__SNAP_{ts_tag}{ext_str}")

            # If already saved on disk, flush latest edits silently first, then SaveAs COPY
            if orig_path and os.path.exists(orig_path):
                self._save_doc_silent(doc)

            ext = sw_wrap(sw_get(doc, "Extension"))
            errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)
            ok = False
            try:
                # 1 | 2 = swSaveAsOptions_Silent | swSaveAsOptions_Copy (NEVER hijacks active doc path!)
                ok = bool(ext.SaveAs3(snap_fp, 0, 1 | 2, null_disp, null_disp, errs, warns))
            except Exception:
                ok = False
            if (not ok or not os.path.exists(snap_fp)) and orig_path and os.path.exists(orig_path):
                import shutil
                shutil.copy2(orig_path, snap_fp)
            if not os.path.exists(snap_fp) or os.path.getsize(snap_fp) == 0:
                raise SWBridgeError("快照副本写入失败，请先在 SolidWorks 中手动保存一次当前文件。")

            return {
                "doc_title": doc_title,
                "orig_path": orig_path,
                "stem": stem,
                "snap_path": snap_fp,
            }

    @run_in_sta
    def restore_doc_from_snapshot(self, snap_path: str, orig_path: str = "") -> Dict[str, Any]:
        """Safely back up current disk file (if present), close open window in SW, restore snapshot bytes, and reopen!"""
        import shutil
        with com_sta_guard():
            app = self._get_app(allow_launch=False)
            ext_low = os.path.splitext(snap_path)[1].lower()
            dt = SW_DOC_ASSEMBLY if ext_low == ".sldasm" else SW_DOC_PART

            restore_dst = orig_path if (orig_path and os.path.isdir(os.path.dirname(orig_path))) else os.path.join(
                os.path.dirname(snap_path), "Restored_" + os.path.basename(snap_path)
            )

            # Close target doc in SW first so Windows file lock is released cleanly!
            target_names = {os.path.basename(restore_dst).lower(), os.path.splitext(os.path.basename(restore_dst))[0].lower()}
            d = sw_get(app, "GetFirstDocument")
            guard = 0
            while d is not None and guard < 200:
                guard += 1
                dw = sw_wrap(d)
                d = sw_get(dw, "GetNext")
                t = str(sw_get(dw, "GetTitle") or "")
                p = str(sw_get(dw, "GetPathName") or "")
                if t.lower() in target_names or (p and os.path.abspath(p).lower() == os.path.abspath(restore_dst).lower()):
                    try:
                        app.CloseDoc(t)
                    except Exception:
                        pass

            safety_bak = ""
            if os.path.exists(restore_dst):
                ts_b = time.strftime("%H%M%S")
                safety_bak = f"{restore_dst}.before_restore_{ts_b}.bak"
                shutil.copy2(restore_dst, safety_bak)

            shutil.copy2(snap_path, restore_dst)

            errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
            opened = app.OpenDoc6(restore_dst, dt, SW_OPEN_DOC_SILENT, "", errs, warns)
            if opened is None:
                raise SWBridgeError(f"快照文件已恢复至 {restore_dst}，但在 SolidWorks 中重新打开失败。")
            ow = sw_wrap(opened)
            new_title = str(sw_get(ow, "GetTitle") or os.path.basename(restore_dst))
            try:
                app.ActivateDoc3(new_title, False, 0, errs)
                ow.ViewZoomtofit2()
            except Exception:
                pass
            return {
                "doc_title": new_title,
                "restored_path": restore_dst,
                "safety_backup": safety_bak,
            }

    def batch_convert_one_file_isolated(
        self,
        src_path: str,
        out_dir: str,
        stem: str,
        formats: List[str],
        auto_flat_stl: bool = False,
    ) -> Dict[str, Any]:
        """Strictly isolated Open -> Multi-Format Export -> Immediate CloseDoc + GC for 1 file!
        Survives corrupt/future-version files cleanly without leaking SolidWorks RAM."""
        import gc
        import tempfile
        from .mesh_dfm import orient_mesh_flat_on_z0, write_binary_stl_bytes
        from .viewer3d import build_interactive_3d_html

        @run_in_sta
        def _do_one():
            with com_sta_guard():
                app = self._get_app(allow_launch=False)
                if not os.path.isfile(src_path) or os.path.getsize(src_path) < 128:
                    raise SWBridgeError("文件损坏或为空文件（体积过小）")
                with open(src_path, "rb") as fh:
                    hdr64 = fh.read(64)
                if all(32 <= b < 127 or b in (9, 10, 13) for b in hdr64):
                    raise SWBridgeError("文件已损坏（内容为纯文本而非二进制 SolidWorks 模型）")

                ext_low = os.path.splitext(src_path)[1].lower()
                dt = SW_DOC_ASSEMBLY if ext_low == ".sldasm" else SW_DOC_PART

                # Snapshot all currently open document titles BEFORE opening this batch item
                open_before = set()
                d_cur = sw_get(app, "GetFirstDocument")
                g_cur = 0
                while d_cur is not None and g_cur < 300:
                    g_cur += 1
                    dw_c = sw_wrap(d_cur)
                    d_cur = sw_get(dw_c, "GetNext")
                    t_c = str(sw_get(dw_c, "GetTitle") or "")
                    if t_c:
                        open_before.add(t_c.lower())

                was_open = False
                doc = None
                try:
                    existing = app.GetOpenDocumentByName(src_path)
                    if existing is not None:
                        doc = sw_wrap(existing)
                        was_open = True
                except Exception:
                    doc = None

                if doc is None:
                    errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    raw_opened = app.OpenDoc6(src_path, dt, SW_OPEN_DOC_SILENT | SW_OPEN_DOC_READONLY, "", errs, warns)
                    if raw_opened is None:
                        ec = getattr(errs, "value", errs)
                        raise SWBridgeError(f"SolidWorks 无法打开此文件（可能损坏或由更高版本保存，err={ec}）")
                    doc = sw_wrap(raw_opened)

                doc_title = str(sw_get(doc, "GetTitle") or os.path.basename(src_path))
                exported: List[str] = []
                errors: List[str] = []
                shared_part_tris = None

                try:
                    ext_obj = sw_wrap(sw_get(doc, "Extension"))
                    errs = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    warns = win32com.client.VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
                    null_disp = win32com.client.VARIANT(pythoncom.VT_DISPATCH, None)

                    need_local_tris = (dt == SW_DOC_PART) and (("html3d" in formats) or ("stl" in formats and auto_flat_stl))
                    if need_local_tris:
                        with tempfile.TemporaryDirectory(prefix="rb_bmesh_") as td_m:
                            shared_part_tris, _ = self._export_part_doc_local_tris(app, doc, os.path.join(td_m, "m.stl"))

                    for fmt in formats:
                        try:
                            if fmt in ("step", "x_t"):
                                dst = os.path.join(out_dir, f"{stem}.{fmt}")
                                ok = False
                                try:
                                    ok = bool(ext_obj.SaveAs3(dst, 0, 1 | 2, null_disp, null_disp, errs, warns))
                                except Exception:
                                    ok = False
                                if not ok or not os.path.exists(dst):
                                    doc.SaveAs(dst)
                                if os.path.exists(dst) and os.path.getsize(dst) > 0:
                                    exported.append(os.path.basename(dst))
                                else:
                                    errors.append(f"{fmt}: 未生成文件")
                            elif fmt == "stl":
                                dst = os.path.join(out_dir, f"{stem}.stl")
                                old_one_f = None
                                if dt == SW_DOC_ASSEMBLY:
                                    try:
                                        old_one_f = bool(app.GetUserPreferenceToggle(70))
                                        app.SetUserPreferenceToggle(70, True)
                                    except Exception:
                                        old_one_f = None
                                try:
                                    if auto_flat_stl and dt == SW_DOC_PART and shared_part_tris:
                                        otris, _ = orient_mesh_flat_on_z0(shared_part_tris)
                                        with open(dst, "wb") as f_out:
                                            f_out.write(write_binary_stl_bytes(otris))
                                    else:
                                        try:
                                            ext_obj.SaveAs3(dst, 0, 1 | 2, null_disp, null_disp, errs, warns)
                                        except Exception:
                                            doc.SaveAs(dst)
                                finally:
                                    if old_one_f is not None:
                                        try:
                                            app.SetUserPreferenceToggle(70, old_one_f)
                                        except Exception:
                                            pass
                                if os.path.exists(dst) and os.path.getsize(dst) > 0:
                                    exported.append(os.path.basename(dst))
                                else:
                                    errors.append("stl: 未生成文件")
                            elif fmt == "html3d" and dt == SW_DOC_PART:
                                rev = str(sw_get(app, "RevisionNumber") or "")
                                _, cur_year, ver_label = parse_revision_to_label(rev)
                                p_meta = self._inspect_part_doc(doc, "part_01", qty=1, suppressed=False, default_year=cur_year)
                                if shared_part_tris:
                                    built = build_interactive_3d_html(
                                        doc_title,
                                        ver_label,
                                        [{"instance_id": f"{stem}#1", "part_id": "part_01", "name": p_meta["file_name"], "color": "#ea580c", "clash": False, "tris": shared_part_tris, "comp": p_meta}],
                                    )
                                    dst_h = os.path.join(out_dir, f"{stem}_3D展厅.html")
                                    with open(dst_h, "w", encoding="utf-8") as fh:
                                        fh.write(built["html"])
                                    exported.append(os.path.basename(dst_h))
                        except Exception as sub_e:
                            errors.append(f"{fmt}: {sub_e}")
                finally:
                    if not was_open:
                        # Close main doc + any newly loaded child sub-docs so 0 background docs accumulate!
                        newly_opened = []
                        d_aft = sw_get(app, "GetFirstDocument")
                        g_aft = 0
                        while d_aft is not None and g_aft < 300:
                            g_aft += 1
                            dw_a = sw_wrap(d_aft)
                            d_aft = sw_get(dw_a, "GetNext")
                            t_a = str(sw_get(dw_a, "GetTitle") or "")
                            if t_a and t_a.lower() not in open_before:
                                newly_opened.append(t_a)
                        if doc_title and doc_title not in newly_opened:
                            newly_opened.insert(0, doc_title)
                        for close_t in newly_opened:
                            try:
                                app.QuitDoc(close_t)
                            except Exception:
                                pass
                            try:
                                app.CloseDoc(close_t)
                            except Exception:
                                pass
                return {"exported": exported, "errors": errors}

        res = _do_one()
        gc.collect()
        return res
