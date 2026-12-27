"""Rockbell Modular Feature Registry & User Component Selection Store.

Allows users to install/enable a lightweight preset or cherry-pick any subset
of Rockbell's 10 engineering modules. Disabled modules are hidden from both the
Web Studio and the SolidWorks Task Pane, and their backend Python packages are
never imported into memory until enabled.
"""

import datetime
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ALL_MODULES: List[Dict[str, Any]] = [
    {
        "id": "recipe",
        "group": "01 / 新手建模与急救室",
        "group_key": "g1",
        "group_short": "01 · 新手建模与急救",
        "icon": "🧭",
        "title": "口语化建模步骤向导",
        "nav_label": "🧭 建模步骤向导",
        "ram_hint": "极轻 ~2 MB",
        "summary": "大白话双阶段新建零件基体 + 连续叠加打孔/圆角/倒角/抽壳/阵列，附分步菜单路径与一键自动画出",
    },
    {
        "id": "finder",
        "group": "01 / 新手建模与急救室",
        "group_key": "g1",
        "group_short": "01 · 新手建模与急救",
        "icon": "🔎",
        "title": "功能秒找 & 孔径公差表",
        "nav_label": "🔎 功能秒找 & 公差表",
        "ram_hint": "极轻 ~1 MB",
        "summary": "用新手大白话反查 SolidWorks 菜单位置 + M2–M12 通孔/沉头孔、常用轴承与 3D 打印配合间隙表",
    },
    {
        "id": "tree",
        "group": "01 / 新手建模与急救室",
        "group_key": "g1",
        "group_short": "01 · 新手建模与急救",
        "icon": "🌳",
        "title": "特征树大扫除",
        "nav_label": "🌳 特征树大扫除",
        "ram_hint": "轻量 ~1 MB",
        "summary": "自动将「拉伸1 / 切除2」重命名为标准工序名，并一键安全删除未引用的闲置废草图",
    },
    {
        "id": "poster",
        "group": "01 / 新手建模与急救室",
        "group_key": "g1",
        "group_short": "01 · 新手建模与急救",
        "icon": "🖼️",
        "title": "规格海报 & 纯净四视图",
        "nav_label": "🖼️ 规格海报 & 四视图",
        "ram_hint": "按需 ~4 MB",
        "summary": "直出 1920×1200 工程蓝图规格海报、隐藏基准面杂线的实验报告四视图、常用材质秒赋与 3D 打印估价",
    },
    {
        "id": "audit",
        "group": "02 / 体检、BOM 与发厂交付",
        "group_key": "g2",
        "group_short": "02 · 体检、BOM 与发厂",
        "icon": "🩺",
        "title": "扣分体检 & 交作业急救包",
        "nav_label": "🩺 扣分体检 & 作业包",
        "ram_hint": "轻量 ~2 MB",
        "summary": "自动检查欠定义草图/英制单位/漏赋材质/特征红叉，一键打包防丢件交作业与低版本 .x_t 兼容急救包",
    },
    {
        "id": "bom",
        "group": "02 / 体检、BOM 与发厂交付",
        "group_key": "g2",
        "group_short": "02 · 体检、BOM 与发厂",
        "icon": "📊",
        "title": "BOM 与 Excel 双向同步",
        "nav_label": "📊 BOM 与 Excel 同步",
        "ram_hint": "按需 ~2 MB",
        "summary": "一键导出结构化 .xlsx BOM 清单，在 Excel/WPS 批量改代号/名称/工艺后差异对比并批量写回 SW",
    },
    {
        "id": "export",
        "group": "02 / 体检、BOM 与发厂交付",
        "group_key": "g2",
        "group_short": "02 · 体检、BOM 与发厂",
        "icon": "🚀",
        "title": "模板命名 & 发厂加工包",
        "nav_label": "🚀 模板命名 & 发厂包",
        "ram_hint": "按需 ~2 MB",
        "summary": "按 {PartNo}_{Name}_{Material}_x{Qty} 自动规范重命名，按 CNC/钣金/3D打印/激光切割分文件夹打包",
    },
    {
        "id": "viewer3d",
        "group": "03 / 3D 展厅、装配与守护",
        "group_key": "g3",
        "group_short": "03 · 3D 展厅、装配与守护",
        "icon": "🌐",
        "title": "3D 展厅 & 制造几何热力图",
        "nav_label": "🌐 3D 展厅 & 几何热力",
        "ram_hint": "按需 ~6 MB",
        "summary": "导出零外链单文件 WebGL 3D 交互展厅（悬空/射线薄壁/CNC内直角热力图、剖切爆炸）与自动摆平 Z=0 STL",
    },
    {
        "id": "asmdoctor",
        "group": "03 / 3D 展厅、装配与守护",
        "group_key": "g3",
        "group_short": "03 · 3D 展厅、装配与守护",
        "icon": "🧩",
        "title": "装配干涉雷达 & 配合急救",
        "nav_label": "🧩 装配干涉 & 配合医生",
        "ram_hint": "按需 ~3 MB",
        "summary": "装配体毫米级穿模体积扫描、红叉过定义配合一键临时压缩试错、漏约束浮动件排查与紧固件采购汇总",
    },
    {
        "id": "guard",
        "group": "03 / 3D 展厅、装配与守护",
        "group_key": "g3",
        "group_short": "03 · 3D 展厅、装配与守护",
        "icon": "🛡️",
        "title": "防蓝屏内存哨兵 & 批量转图厂",
        "nav_label": "🛡️ 防崩守护 & 批量工厂",
        "ram_hint": "常驻 ~2 MB",
        "summary": "16GB 电脑 SW 内存实时监控与一键释压、去重防崩快照时光机、防爆内存文件夹逐件批量转 STEP/STL",
    },
]

ALL_MODULE_IDS: List[str] = [m["id"] for m in ALL_MODULES]
MODULE_BY_ID: Dict[str, Dict[str, Any]] = {m["id"]: m for m in ALL_MODULES}

MODULE_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "starter",
        "label": "🎓 新手学习轻量版",
        "badge": "极简入门 · 4 项",
        "description": "只装口语化建模向导、菜单秒找/孔径表、特征树大扫除与交作业体检，界面清爽零干扰",
        "modules": ["recipe", "finder", "tree", "audit"],
    },
    {
        "id": "factory",
        "label": "🏭 出图与发厂交付版",
        "badge": "课设/打样 · 5 项",
        "description": "专注规格海报/纯净四视图、发图前体检、Excel BOM 同步、按工艺发厂打包与离线 3D 展厅",
        "modules": ["poster", "audit", "bom", "export", "viewer3d"],
    },
    {
        "id": "guardian",
        "label": "🛡️ 防蓝屏守护与装配版",
        "badge": "16G电脑推荐 · 4 项",
        "description": "专注 SW 内存哨兵释压、防崩快照时光机、低内存批量转图、装配干涉急救与 3D 制造热力检查",
        "modules": ["audit", "viewer3d", "asmdoctor", "guard"],
    },
    {
        "id": "full",
        "label": "✨ 全功能旗舰版",
        "badge": "完整全家桶 · 10 项",
        "description": "装载全部 10 项建模教学、体检、BOM、发厂打包、3D 几何热力展厅、装配医生与防蓝屏守护模块",
        "modules": list(ALL_MODULE_IDS),
    },
]

PRESET_BY_ID: Dict[str, Dict[str, Any]] = {p["id"]: p for p in MODULE_PRESETS}


def normalize_module_ids(raw_ids: Iterable[str]) -> List[str]:
    wanted = {str(x).strip().lower() for x in (raw_ids or []) if str(x).strip()}
    return [mid for mid in ALL_MODULE_IDS if mid in wanted]


def detect_matching_preset(enabled_ids: Iterable[str]) -> str:
    norm = normalize_module_ids(enabled_ids)
    for p in MODULE_PRESETS:
        if normalize_module_ids(p["modules"]) == norm:
            return p["id"]
    return "custom"


class ModuleConfigStore:
    """Persists user-selected feature modules to `user_modules.json`."""

    def __init__(self, config_path: Path):
        self.config_path = Path(config_path)
        self.configured: bool = False
        self.enabled_modules: List[str] = list(ALL_MODULE_IDS)
        self.updated_at: str = ""
        self.reload()

    def reload(self) -> None:
        if not self.config_path.is_file():
            self.configured = False
            self.enabled_modules = list(ALL_MODULE_IDS)
            self.updated_at = ""
            return
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            cleaned = normalize_module_ids(data.get("enabled_modules") or [])
            if cleaned:
                self.enabled_modules = cleaned
                self.configured = bool(data.get("configured", True))
                self.updated_at = str(data.get("updated_at") or "")
                return
        except Exception:
            pass
        self.configured = False
        self.enabled_modules = list(ALL_MODULE_IDS)
        self.updated_at = ""

    def is_enabled(self, module_id: str) -> bool:
        return module_id in self.enabled_modules

    def is_any_enabled(self, *module_ids: str) -> bool:
        return any(mid in self.enabled_modules for mid in module_ids)

    def apply_preset(self, preset_id: str, persist: bool = True) -> Dict[str, Any]:
        pid = str(preset_id or "").strip().lower()
        if pid not in PRESET_BY_ID:
            raise ValueError(f"未知的功能预设套餐: {preset_id}")
        return self.save_selection(PRESET_BY_ID[pid]["modules"], persist=persist)

    def save_selection(self, module_ids: Iterable[str], persist: bool = True) -> Dict[str, Any]:
        cleaned = normalize_module_ids(module_ids)
        if not cleaned:
            raise ValueError("请至少勾选 1 个需要保留的功能模块")
        self.enabled_modules = cleaned
        self.configured = True
        self.updated_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if persist:
            payload = {
                "configured": True,
                "active_preset": detect_matching_preset(cleaned),
                "enabled_modules": cleaned,
                "updated_at": self.updated_at,
            }
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_fp = self.config_path.with_suffix(".json.tmp")
            tmp_fp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp_fp.replace(self.config_path)
        return self.get_payload()

    def get_payload(self) -> Dict[str, Any]:
        active_preset = detect_matching_preset(self.enabled_modules)
        preset_obj = PRESET_BY_ID.get(active_preset)
        return {
            "ok": True,
            "configured": self.configured,
            "active_preset": active_preset,
            "active_preset_label": preset_obj["label"] if preset_obj else f"🧩 自定义组合 ({len(self.enabled_modules)} 项)",
            "enabled_modules": list(self.enabled_modules),
            "enabled_count": len(self.enabled_modules),
            "total_count": len(ALL_MODULE_IDS),
            "updated_at": self.updated_at,
            "catalog": ALL_MODULES,
            "presets": MODULE_PRESETS,
        }


def get_disabled_error_payload(module_id: str) -> Dict[str, Any]:
    meta = MODULE_BY_ID.get(module_id) or {"title": module_id}
    return {
        "ok": False,
        "code": "module_disabled",
        "module_id": module_id,
        "error": f"功能模块「{meta['title']}」当前未安装/启用，可在左侧边栏底部「🧩 模块管理」中一键勾选开启。",
    }
