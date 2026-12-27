"""Zero-Subprocess Windows RAM Guard (`SLDWORKS.exe` + System Memory Telemetry),
Crash-Proof Deduplicated Snapshot Time Machine, and Low-RAM Serial Folder Batch Conversion Factory.
"""

import ctypes
import ctypes.wintypes as wt
import datetime
import gc
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .exporter import sanitize_filename


# ============================================================================
# 1. Sub-Millisecond Native Win32 RAM Telemetry (Zero PowerShell/cmd Spawning!)
# ============================================================================
if sys.platform == "win32":
    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", wt.DWORD),
            ("dwMemoryLoad", wt.DWORD),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    class _PROCESSENTRY32W(ctypes.Structure):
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

    class _PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [
            ("cb", wt.DWORD),
            ("PageFaultCount", wt.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]


def read_system_and_sw_memory() -> Dict[str, Any]:
    """Read real-time system RAM and `SLDWORKS.exe` Private/WorkingSet memory in <0.5ms via Win32 API."""
    if sys.platform != "win32":
        return {
            "sys_total_gb": 16.0,
            "sys_used_gb": 7.2,
            "sys_avail_gb": 8.8,
            "sys_used_pct": 45.0,
            "sw_running": False,
            "sw_instance_count": 0,
            "sw_pids": [],
            "sw_priv_mb": 0.0,
            "sw_workset_mb": 0.0,
            "level": "ok",
            "badge": "内存充裕",
            "advice": "非 Windows 离线仿真环境，内存运行平稳。",
        }

    k32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi

    ms = _MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    k32.GlobalMemoryStatusEx(ctypes.byref(ms))
    tot_gb = round(ms.ullTotalPhys / (1024.0 ** 3), 2)
    avail_gb = round(ms.ullAvailPhys / (1024.0 ** 3), 2)
    used_gb = round(max(0.0, tot_gb - avail_gb), 2)
    used_pct = round((used_gb / max(0.1, tot_gb)) * 100.0, 1)

    sw_pids: List[int] = []
    TH32CS_SNAPPROCESS = 0x00000002
    h_snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if h_snap and h_snap != wt.HANDLE(-1).value:
        try:
            pe = _PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            if k32.Process32FirstW(h_snap, ctypes.byref(pe)):
                while True:
                    if pe.szExeFile.lower() == "sldworks.exe":
                        sw_pids.append(int(pe.th32ProcessID))
                    if not k32.Process32NextW(h_snap, ctypes.byref(pe)):
                        break
        finally:
            k32.CloseHandle(h_snap)

    priv_bytes = 0
    ws_bytes = 0
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010
    for pid in sw_pids:
        h_proc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, pid)
        if not h_proc:
            h_proc = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if h_proc:
            try:
                pmc = _PROCESS_MEMORY_COUNTERS_EX()
                pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS_EX)
                if psapi.GetProcessMemoryInfo(h_proc, ctypes.byref(pmc), pmc.cb):
                    priv_bytes += int(pmc.PrivateUsage or pmc.PagefileUsage)
                    ws_bytes += int(pmc.WorkingSetSize)
            finally:
                k32.CloseHandle(h_proc)

    priv_mb = round(priv_bytes / (1024.0 ** 2), 1)
    ws_mb = round(ws_bytes / (1024.0 ** 2), 1)
    inst_cnt = len(sw_pids)

    if inst_cnt > 1:
        level = "critical"
        badge = f"发现 {inst_cnt} 个 SW 进程残留"
        advice = f"后台同时存在 {inst_cnt} 个 SLDWORKS.exe（物理驻留 {ws_mb:.0f} MB），极易引发 COM 冲突与爆内存，建议保存后关闭多余实例！"
    elif used_pct >= 88.0 or ws_mb >= 3800.0:
        level = "critical"
        badge = "高危预警 · 防蓝屏"
        advice = f"整机物理内存已达 {used_pct}%（SW 物理驻留 {ws_mb:.0f} MB / 虚拟提交 {priv_mb:.0f} MB）！请立即点『📸 立即快照』并点『🧹 释放后台非活动文档』！"
    elif used_pct >= 74.0 or ws_mb >= 2600.0:
        level = "warn"
        badge = "负载偏高"
        advice = f"整机物理内存 {used_pct}%（SW 物理驻留 {ws_mb:.0f} MB / 提交 {priv_mb:.0f} MB），建议开启定时快照，及时关闭不用的后台窗口。"
    else:
        level = "ok"
        badge = "内存健康"
        advice = (
            f"SolidWorks 运行平稳（物理驻留 {ws_mb:.0f} MB · 整机 {used_gb}/{tot_gb} GB）。"
            if inst_cnt == 1
            else f"SolidWorks 当前未启动（整机内存 {used_gb}/{tot_gb} GB · {used_pct}%）。"
        )

    return {
        "sys_total_gb": tot_gb,
        "sys_used_gb": used_gb,
        "sys_avail_gb": avail_gb,
        "sys_used_pct": used_pct,
        "sw_running": inst_cnt > 0,
        "sw_instance_count": inst_cnt,
        "sw_pids": sw_pids,
        "sw_priv_mb": priv_mb,
        "sw_workset_mb": ws_mb,
        "level": level,
        "badge": badge,
        "advice": advice,
    }


# ============================================================================
# 2. Crash-Proof Deduplicated Incremental Snapshot Time Machine
# ============================================================================
class SnapshotManager:
    def __init__(self, snapshots_root: Path, max_keep_per_model: int = 15):
        self.root = Path(snapshots_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_keep = max_keep_per_model
        self._lock = threading.Lock()
        self.auto_enabled = False
        self.interval_min = 5
        self._timer_thread: Optional[threading.Thread] = None
        self._auto_callback: Optional[Callable[[], None]] = None
        self.last_auto_time = ""

    def _manifest_path(self) -> Path:
        return self.root / "snapshots_index.json"

    def _load_index(self) -> List[Dict[str, Any]]:
        mp = self._manifest_path()
        if not mp.is_file():
            return []
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
            if isinstance(data, list):
                # Filter out entries whose file was manually deleted
                return [x for x in data if os.path.exists(x.get("snap_path", ""))]
        except Exception:
            pass
        return []

    def _save_index(self, entries: List[Dict[str, Any]]):
        self._manifest_path().write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")

    def list_snapshots(self) -> Dict[str, Any]:
        with self._lock:
            entries = self._load_index()
            entries.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            return {
                "auto_enabled": self.auto_enabled,
                "interval_min": self.interval_min,
                "last_auto_time": self.last_auto_time,
                "count": len(entries),
                "snapshots": entries,
            }

    def create_snapshot(
        self,
        is_live: bool,
        bridge: Any,
        demo_ws: Any,
        note: str = "手动安全快照",
        dedup_if_unchanged: bool = False,
    ) -> Dict[str, Any]:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
        human_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with self._lock:
            entries = self._load_index()

            if is_live and bridge is not None:
                info = bridge.capture_active_doc_snapshot_copy(str(self.root), ts_tag=ts)
                snap_fp = info["snap_path"]
                doc_title = info["doc_title"]
                orig_path = info["orig_path"]
                stem = info["stem"]
                mode_tag = "live"
            else:
                snap_data = json.dumps(demo_ws.get_snapshot(), ensure_ascii=False, indent=2).encode("utf-8")
                doc_title = demo_ws.state.get("doc_title") or "Demo_Model.SLDASM"
                orig_path = demo_ws.state.get("doc_path") or doc_title
                stem = sanitize_filename(os.path.splitext(doc_title)[0])
                model_dir = self.root / stem
                model_dir.mkdir(parents=True, exist_ok=True)
                snap_fp = str(model_dir / f"{stem}__SNAP_{ts}.rockbell_demo.json")
                Path(snap_fp).write_bytes(snap_data)
                mode_tag = "demo"

            raw_bytes = Path(snap_fp).read_bytes()
            sha12 = hashlib.sha256(raw_bytes).hexdigest()[:12]
            size_kb = round(len(raw_bytes) / 1024.0, 1)

            if dedup_if_unchanged:
                same_model = [e for e in entries if e.get("stem") == stem and e.get("mode") == mode_tag]
                if same_model:
                    latest = sorted(same_model, key=lambda x: x.get("created_at", ""), reverse=True)[0]
                    if latest.get("sha12") == sha12:
                        try:
                            os.remove(snap_fp)
                        except OSError:
                            pass
                        return {"created": False, "skipped_unchanged": True, "snapshot": latest}

            rec = {
                "id": f"snap_{ts}_{sha12[:6]}",
                "stem": stem,
                "doc_title": doc_title,
                "orig_path": orig_path,
                "snap_path": snap_fp,
                "snap_file": os.path.basename(snap_fp),
                "mode": mode_tag,
                "size_kb": size_kb,
                "sha12": sha12,
                "note": note or "安全快照",
                "created_at": human_time,
            }
            entries.append(rec)

            # Rotate old snapshots for this model stem beyond self.max_keep
            same_stem = sorted([e for e in entries if e.get("stem") == stem], key=lambda x: x.get("created_at", ""))
            while len(same_stem) > self.max_keep:
                oldest = same_stem.pop(0)
                entries = [e for e in entries if e.get("id") != oldest.get("id")]
                try:
                    if os.path.exists(oldest["snap_path"]):
                        os.remove(oldest["snap_path"])
                except OSError:
                    pass

            self._save_index(entries)
            return {"created": True, "skipped_unchanged": False, "snapshot": rec}

    def restore_snapshot(self, snap_id: str, bridge: Any, demo_ws: Any) -> Dict[str, Any]:
        with self._lock:
            entries = self._load_index()
            rec = next((e for e in entries if e.get("id") == snap_id), None)
            if not rec or not os.path.exists(rec["snap_path"]):
                raise RuntimeError("未找到该快照文件（可能已被清理）")

            if rec.get("mode") == "demo":
                restored_state = json.loads(Path(rec["snap_path"]).read_text(encoding="utf-8"))
                demo_ws.state = restored_state
                return {
                    "restored_mode": "demo",
                    "doc_title": rec["doc_title"],
                    "message": f"已将离线工作区回滚至快照「{rec['created_at']} · {rec['note']}」！",
                }

            res = bridge.restore_doc_from_snapshot(rec["snap_path"], rec.get("orig_path") or "")
            return {
                "restored_mode": "live",
                "doc_title": res["doc_title"],
                "restored_path": res["restored_path"],
                "safety_backup": res.get("safety_backup", ""),
                "message": f"已将「{res['doc_title']}」恢复至 {rec['created_at']} 的快照版本！（原文件已自动留存防误覆盖备份）",
            }

    def configure_auto_guard(self, enabled: bool, interval_min: int, tick_fn: Callable[[], None]):
        self.auto_enabled = bool(enabled)
        self.interval_min = max(1, min(60, int(interval_min or 5)))
        self._auto_callback = tick_fn
        if self.auto_enabled and (self._timer_thread is None or not self._timer_thread.is_alive()):
            self._timer_thread = threading.Thread(target=self._auto_loop, name="RockbellSnapGuard", daemon=True)
            self._timer_thread.start()

    def _auto_loop(self):
        while self.auto_enabled:
            waited = 0
            target_sec = self.interval_min * 60
            while self.auto_enabled and waited < target_sec:
                time.sleep(1.0)
                waited += 1
            if self.auto_enabled and self._auto_callback is not None:
                try:
                    self._auto_callback()
                    self.last_auto_time = datetime.datetime.now().strftime("%H:%M:%S")
                except Exception:
                    pass


# ============================================================================
# 3. Low-RAM Serial Folder Batch Conversion Factory
# ============================================================================
class BatchConversionManager:
    def __init__(self, exports_root: Path):
        self.exports_root = Path(exports_root)
        self._lock = threading.Lock()
        self._stop_flag = False
        self._worker: Optional[threading.Thread] = None
        self.state: Dict[str, Any] = {
            "status": "idle",  # idle | running | paused_ram | completed | stopped
            "folder": "",
            "out_dir": "",
            "formats": [],
            "total": 0,
            "done": 0,
            "succeeded": 0,
            "failed": 0,
            "current_file": "",
            "started_at": "",
            "finished_at": "",
            "ram_peak_sw_mb": 0.0,
            "results": [],
        }

    def scan_folder(self, folder_path: str, recursive: bool = True) -> Dict[str, Any]:
        raw = (folder_path or "").strip().strip('"').strip("'")
        if not raw or not os.path.isdir(raw):
            raise ValueError(f"文件夹路径不存在或无法访问：{raw or '(空)'}")
        root = Path(raw).resolve()
        snap_root_str = str((self.exports_root / "snapshots").resolve()).lower()

        found: List[Dict[str, Any]] = []
        walker = os.walk(root) if recursive else [(str(root), [], os.listdir(root))]
        for dirpath, _, filenames in walker:
            if str(Path(dirpath).resolve()).lower().startswith(snap_root_str):
                continue
            for fn in sorted(filenames):
                if fn.startswith("~$"):
                    continue
                low = fn.lower()
                if not low.endswith((".sldprt", ".sldasm")):
                    continue
                fp = Path(dirpath) / fn
                if not fp.is_file():
                    continue
                try:
                    sz_kb = round(fp.stat().st_size / 1024.0, 1)
                except OSError:
                    sz_kb = 0.0
                found.append({
                    "name": fn,
                    "rel_path": str(fp.relative_to(root)),
                    "full_path": str(fp),
                    "doc_type": "装配体" if low.endswith(".sldasm") else "零件",
                    "size_kb": sz_kb,
                })

        return {
            "folder": str(root),
            "count": len(found),
            "part_count": sum(1 for x in found if x["doc_type"] == "零件"),
            "assembly_count": sum(1 for x in found if x["doc_type"] == "装配体"),
            "total_size_mb": round(sum(x["size_kb"] for x in found) / 1024.0, 2),
            "files": found[:300],
        }

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self.state, ensure_ascii=False))

    def request_stop(self):
        self._stop_flag = True

    def start_job(
        self,
        folder_path: str,
        formats: List[str],
        recursive: bool,
        auto_flat_stl: bool,
        ram_limit_pct: float,
        is_live: bool,
        bridge: Any,
        demo_ws: Any,
        run_sync: bool = False,
    ) -> Dict[str, Any]:
        with self._lock:
            if self.state["status"] == "running":
                raise RuntimeError("当前已有一个批量转换队列正在运行，请等待完成或先点击停止。")

        scan = self.scan_folder(folder_path, recursive=recursive)
        files = scan["files"]
        if not files:
            raise ValueError("该文件夹内未找到任何 .SLDPRT 或 .SLDASM 模型文件。")

        clean_fmts = [f.lower().strip(".") for f in (formats or ["step", "stl"]) if f]
        if not clean_fmts:
            clean_fmts = ["step"]

        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        folder_stem = sanitize_filename(os.path.basename(scan["folder"]) or "Batch")
        out_dir = self.exports_root / "batch_factory" / f"{folder_stem}_{ts}"
        out_dir.mkdir(parents=True, exist_ok=True)

        self._stop_flag = False
        with self._lock:
            self.state = {
                "status": "running",
                "folder": scan["folder"],
                "out_dir": str(out_dir),
                "formats": clean_fmts,
                "total": len(files),
                "done": 0,
                "succeeded": 0,
                "failed": 0,
                "current_file": files[0]["name"],
                "started_at": datetime.datetime.now().strftime("%H:%M:%S"),
                "finished_at": "",
                "ram_peak_sw_mb": 0.0,
                "results": [],
            }

        def _runner():
            for idx, item in enumerate(files, 1):
                if self._stop_flag:
                    with self._lock:
                        self.state["status"] = "stopped"
                        self.state["current_file"] = ""
                        self.state["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")
                    return

                # Pre-file Blue-Screen RAM Guard!
                mem_before = read_system_and_sw_memory()
                if is_live and mem_before["sys_used_pct"] >= ram_limit_pct:
                    try:
                        bridge.close_inactive_documents()
                    except Exception:
                        pass
                    gc.collect()
                    mem_recheck = read_system_and_sw_memory()
                    if mem_recheck["sys_used_pct"] >= ram_limit_pct:
                        with self._lock:
                            self.state["status"] = "paused_ram"
                            self.state["current_file"] = f"已触发 {ram_limit_pct}% 内存红线保护自动暂停"
                            self.state["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")
                        return

                with self._lock:
                    self.state["current_file"] = item["rel_path"]

                t0 = time.time()
                stem = sanitize_filename(os.path.splitext(item["name"])[0])
                sub_rel_dir = os.path.dirname(item["rel_path"])
                item_out_dir = out_dir / sub_rel_dir if sub_rel_dir else out_dir
                item_out_dir.mkdir(parents=True, exist_ok=True)

                ok_item = True
                exported_list: List[str] = []
                err_msg = ""

                try:
                    if is_live and bridge is not None:
                        conv = bridge.batch_convert_one_file_isolated(
                            src_path=item["full_path"],
                            out_dir=str(item_out_dir),
                            stem=stem,
                            formats=clean_fmts,
                            auto_flat_stl=auto_flat_stl,
                        )
                        exported_list = conv.get("exported", [])
                        if conv.get("errors"):
                            err_msg = "；".join(conv["errors"])
                            ok_item = len(exported_list) > 0
                    else:
                        # Offline Demo simulation on real disk folder
                        for ext in clean_fmts:
                            out_fp = item_out_dir / (f"{stem}_3D展厅.html" if ext == "html3d" else f"{stem}.{ext}")
                            out_fp.write_text(f"Rockbell Demo Batch Output for {item['name']} ({ext})\n", encoding="utf-8")
                            exported_list.append(out_fp.name)
                except Exception as exc:
                    ok_item = False
                    err_msg = str(exc)

                elapsed_s = round(time.time() - t0, 2)
                mem_after = read_system_and_sw_memory()

                with self._lock:
                    self.state["done"] = idx
                    if ok_item:
                        self.state["succeeded"] += 1
                    else:
                        self.state["failed"] += 1
                    self.state["ram_peak_sw_mb"] = max(self.state["ram_peak_sw_mb"], mem_after["sw_workset_mb"])
                    self.state["results"].append({
                        "index": idx,
                        "file_name": item["rel_path"],
                        "ok": ok_item,
                        "exported": exported_list,
                        "error": err_msg,
                        "elapsed_s": elapsed_s,
                        "sw_priv_mb": mem_after["sw_workset_mb"],
                        "sw_commit_mb": mem_after["sw_priv_mb"],
                        "sys_used_pct": mem_after["sys_used_pct"],
                    })

            with self._lock:
                self.state["status"] = "completed"
                self.state["current_file"] = ""
                self.state["finished_at"] = datetime.datetime.now().strftime("%H:%M:%S")

        if run_sync:
            _runner()
        else:
            self._worker = threading.Thread(target=_runner, name="RockbellBatchFactory", daemon=True)
            self._worker.start()

        return self.get_status()
