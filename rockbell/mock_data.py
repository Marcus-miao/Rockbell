"""100% original built-in Demo Assembly (`RC-2026 四轮巡检小车底盘`) for offline evaluation.

Allows anyone who clones Rockbell on a machine without SolidWorks (or on macOS/Linux)
to test every single feature: Beginner Deduction Audit, 3D Print Cost/Bed Estimator,
BOM Aggregation, Excel Round-Trip Diff & Writeback, Templated Naming Preview, and ZIP Packaging.
"""

import copy
import os
from typing import Dict, Any


INITIAL_DEMO_ASSEMBLY: Dict[str, Any] = {
    "doc_title": "RC-2026_四轮巡检小车总装.SLDASM",
    "doc_path": "demo://RC-2026_Rover_Chassis/RC-2026_四轮巡检小车总装.SLDASM",
    "doc_type": 2,
    "sw_version_label": "Demo 离线仿真模式 (兼容 SW 2018–2026+)",
    "saved_year": 2023,
    "unit_system": 4,  # MMGS
    "components": [
        {
            "id": "part_01",
            "file_name": "RC01_主底板.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/RC01_主底板.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 1,
            "material": "碳纤维板",
            "density_g_cm3": 1.75,
            "volume_cm3": 98.4,
            "mass_g": 172.2,
            "bbox_mm": [240.0, 165.0, 3.0],
            "has_drawing": True,
            "drawing_path": "demo://RC-2026_Rover_Chassis/parts/RC01_主底板.SLDDRW",
            "sketches": [
                {"name": "草图1_外轮廓", "status": 3},
                {"name": "草图2_电机孔位", "status": 3},
            ],
            "feature_errors": [],
            "properties": {
                "图号": "RC-01-001",
                "名称": "主底板",
                "工艺": "激光切割",
                "表面处理": "哑光斜纹原色",
                "备注": "3mm 双面碳纤板 CNC 倒角",
            },
        },
        {
            "id": "part_02",
            "file_name": "RC02_行星电机安装座.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/RC02_行星电机安装座.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 4,
            "material": "6061铝合金",
            "density_g_cm3": 2.70,
            "volume_cm3": 16.5,
            "mass_g": 44.55,
            "bbox_mm": [46.0, 42.0, 38.0],
            "has_drawing": False,  # Triggers MISSING_DRAWING warning for CNC part!
            "drawing_path": "",
            "sketches": [
                {"name": "草图1_L型截面", "status": 3},
                {"name": "草图3_侧边减重槽", "status": 2},  # Triggers UNDER_DEFINED_SKETCH (-)!
            ],
            "feature_errors": [],
            "properties": {
                "图号": "RC-01-002",
                "名称": "行星电机安装座",
                "工艺": "CNC机加",
                "表面处理": "阳极氧化黑",
                "备注": "4xM3 螺纹孔深 8mm",
            },
        },
        {
            "id": "part_03",
            "file_name": "RC03_激光雷达防护罩.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/RC03_激光雷达防护罩.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 1,
            "material": "",  # Triggers MISSING_MATERIAL!
            "density_g_cm3": 1.00,
            "volume_cm3": 38.6,
            "mass_g": 38.6,
            "bbox_mm": [92.0, 92.0, 64.0],
            "has_drawing": False,
            "drawing_path": "",
            "sketches": [
                {"name": "草图1_圆顶轮廓", "status": 3},
            ],
            "feature_errors": [
                {"feature": "圆角4", "kind": "warning", "detail": "边线引用丢失警告"}
            ],
            "properties": {
                "图号": "",  # Triggers MISSING_PROPS!
                "名称": "激光雷达防护罩",
                "工艺": "3D打印",
                "表面处理": "本色免处理",
                "备注": "推荐 PETG 20% 填充打印",
            },
        },
        {
            "id": "part_04",
            "file_name": "RC04_电池仓钣金护板.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/RC04_电池仓钣金护板.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": True,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 1,
            "material": "304不锈钢",
            "density_g_cm3": 7.93,
            "volume_cm3": 24.0,
            "mass_g": 190.32,
            "bbox_mm": [150.0, 88.0, 32.0],
            "has_drawing": True,
            "drawing_path": "demo://RC-2026_Rover_Chassis/parts/RC04_电池仓钣金护板.SLDDRW",
            "sketches": [
                {"name": "基体法兰草图1", "status": 3},
            ],
            "feature_errors": [],
            "properties": {
                "图号": "RC-01-004",
                "名称": "电池仓钣金护板",
                "工艺": "钣金折弯",
                "表面处理": "拉丝本色",
                "备注": "1.5mm 304 板激光下料折弯",
            },
        },
        {
            "id": "part_05",
            "file_name": "零件5_前保险杠草稿.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/零件5_前保险杠草稿.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 3,  # Triggers IPS unit system warning!
            "qty": 1,
            "material": "PLA (3D打印)",
            "density_g_cm3": 1.24,
            "volume_cm3": 68.0,
            "mass_g": 84.32,
            "bbox_mm": [210.0, 58.0, 42.0],  # Too wide for 180mm A1 mini bed -> shows fit table!
            "has_drawing": False,
            "drawing_path": "",
            "sketches": [
                {"name": "草图1", "status": 2},  # Under-defined sketch!
            ],
            "feature_errors": [],
            "properties": {
                "图号": "",
                "名称": "前防撞保险杠",
                "工艺": "3D打印",
                "表面处理": "",
                "备注": "注意检查英制单位",
            },
        },
        {
            "id": "part_06",
            "file_name": "RC06_亚克力上盖板.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/RC06_亚克力上盖板.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 1,
            "material": "亚克力(PMMA)",
            "density_g_cm3": 1.19,
            "volume_cm3": 108.5,
            "mass_g": 129.12,
            "bbox_mm": [230.0, 158.0, 3.0],
            "has_drawing": True,
            "drawing_path": "demo://RC-2026_Rover_Chassis/parts/RC06_亚克力上盖板.SLDDRW",
            "sketches": [
                {"name": "草图1_上盖轮廓", "status": 3},
            ],
            "feature_errors": [],
            "properties": {
                "图号": "RC-01-006",
                "名称": "亚克力透明上盖板",
                "工艺": "激光切割",
                "表面处理": "透明抛光",
                "备注": "3mm 高透亚克力激光直切",
            },
        },
        {
            "id": "part_07",
            "file_name": "RC07_驱动轮轴.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/parts/RC07_驱动轮轴.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 4,
            "material": "45号钢",
            "density_g_cm3": 7.85,
            "volume_cm3": 4.9,
            "mass_g": 38.47,
            "bbox_mm": [62.0, 12.0, 12.0],
            "has_drawing": True,
            "drawing_path": "demo://RC-2026_Rover_Chassis/parts/RC07_驱动轮轴.SLDDRW",
            "sketches": [
                {"name": "草图1_阶梯轴旋转截面", "status": 3},
            ],
            "feature_errors": [],
            "properties": {
                "图号": "RC-01-007",
                "名称": "驱动轮阶梯轴",
                "工艺": "CNC机加",
                "表面处理": "发黑防锈",
                "备注": "轴承位 Ø8h7 公差配合",
            },
        },
        {
            "id": "part_08",
            "file_name": "STD_深沟球轴承_688ZZ.SLDPRT",
            "file_path": "demo://RC-2026_Rover_Chassis/std/STD_深沟球轴承_688ZZ.SLDPRT",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2022,
            "unit_system": 4,
            "qty": 8,
            "material": "轴承钢 GCr15",
            "density_g_cm3": 7.81,
            "volume_cm3": 0.68,
            "mass_g": 5.31,
            "bbox_mm": [16.0, 16.0, 5.0],
            "has_drawing": False,
            "drawing_path": "",
            "sketches": [{"name": "草图1", "status": 3}],
            "feature_errors": [],
            "properties": {
                "图号": "STD-688ZZ",
                "名称": "深沟球轴承 8×16×5",
                "工艺": "外购标准件",
                "表面处理": "标准件",
                "备注": "国标外购件无需出加工图",
            },
        },
    ],
}


class DemoWorkspace:
    """Mutable in-memory Demo state so property edits, feature-tree cleanups & generated parts persist."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.state = copy.deepcopy(INITIAL_DEMO_ASSEMBLY)
        self._init_demo_feature_trees()
        self._asm_doctor_state = None
        return self.get_snapshot()

    @property
    def asm_doctor_state(self) -> Dict[str, Any]:
        if self._asm_doctor_state is None:
            from .assembly_doctor import build_demo_assembly_doctor_state
            self._asm_doctor_state = build_demo_assembly_doctor_state()
        return self._asm_doctor_state

    def _init_demo_feature_trees(self):
        presets = {
            "part_01": [
                ("01_碳纤主底板基体", "Extrusion", "拉伸凸台", False, "01_碳纤主底板基体", False, False),
                ("切除-拉伸1", "ICE", "拉伸切除", True, "02_电机与走线孔切除", False, False),
                ("倒角1", "Chamfer", "倒角", True, "03_四周边缘倒角", False, False),
            ],
            "part_02": [
                ("凸台-拉伸1", "Extrusion", "拉伸凸台", True, "01_L型支架主基体", False, False),
                ("筋1", "Rib", "加强筋", True, "02_侧边补强加强筋", False, False),
                ("切除-拉伸1", "ICE", "拉伸切除", True, "03_侧边减重槽切除", False, False),
                ("草图2_废弃定位草稿", "ProfileFeature", "独立2D草图", False, "待清理_闲置草图_1", True, False),
                ("M3螺纹孔1", "HoleWzd", "异形孔向导", False, "M3螺纹孔1", False, False),
                ("圆角1", "Fillet", "圆角", True, "05_外缘过渡圆角", False, False),
            ],
            "part_03": [
                ("旋转1", "Revolution", "旋转凸台", True, "01_防护罩回转主基体", False, False),
                ("抽壳1", "Shell", "薄壁抽壳", True, "02_薄壁抽壳内腔", False, False),
                ("切除-拉伸1", "ICE", "拉伸切除", True, "03_雷达视窗切除", False, False),
                ("草图3_忘删参考圆", "ProfileFeature", "独立2D草图", False, "待清理_闲置草图_1", True, False),
                ("圆周阵列1", "CirPattern", "圆周阵列", True, "04_底座卡扣圆周阵列", False, False),
                ("圆角4", "Fillet", "圆角", True, "05_视窗边缘圆角", False, True),
            ],
            "part_05": [
                ("凸台-拉伸1", "Extrusion", "拉伸凸台", True, "01_保险杠主基体", False, False),
                ("草图2", "ProfileFeature", "独立2D草图", True, "待清理_闲置草图_1", True, False),
                ("草图4", "ProfileFeature", "独立2D草图", True, "待清理_闲置草图_2", True, False),
                ("切除-拉伸1", "ICE", "拉伸切除", True, "02_缓冲镂空槽切除", False, False),
                ("圆角1", "Fillet", "圆角", True, "03_防撞前缘圆角", False, False),
            ],
        }
        for comp in self.state["components"]:
            rows = presets.get(comp["id"])
            if not rows:
                base_label = "钣金基体法兰" if comp.get("is_sheet_metal") else "拉伸凸台"
                base_sw = "SMBaseFlange" if comp.get("is_sheet_metal") else "Extrusion"
                rows = [
                    ("凸台-拉伸1", base_sw, base_label, True, "01_主基体结构", False, False),
                    ("切除-拉伸1", "ICE", "拉伸切除", True, "02_安装孔槽切除", False, False),
                    ("倒角1", "Chamfer", "倒角", True, "03_棱边去毛刺倒角", False, False),
                ]
            comp["feature_tree"] = [
                {
                    "index": idx,
                    "name": r[0],
                    "sw_type": r[1],
                    "type_label": r[2],
                    "is_default_name": r[3],
                    "suggested_name": r[4],
                    "is_orphan_sketch": r[5],
                    "has_warning": r[6],
                }
                for idx, r in enumerate(rows, 1)
            ]

    def get_snapshot(self) -> Dict[str, Any]:
        return copy.deepcopy(self.state)

    def _find_comp(self, part_id: str):
        if not self.state["components"]:
            return None
        if not part_id:
            return self.state["components"][0]
        for comp in self.state["components"]:
            if part_id in (comp["id"], comp["file_path"], comp["file_name"]):
                return comp
        return self.state["components"][0]

    def get_feature_tree(self, part_id: str = "") -> Dict[str, Any]:
        comp = self._find_comp(part_id)
        if not comp:
            return {"part_id": "", "file_name": "", "file_path": "", "features": [], "default_name_count": 0, "orphan_sketch_count": 0}
        feats = copy.deepcopy(comp.get("feature_tree") or [])
        return {
            "part_id": comp["id"],
            "file_name": comp["file_name"],
            "file_path": comp["file_path"],
            "features": feats,
            "default_name_count": sum(1 for f in feats if f.get("is_default_name") and not f.get("is_orphan_sketch")),
            "orphan_sketch_count": sum(1 for f in feats if f.get("is_orphan_sketch")),
        }

    def apply_feature_tree_changes(self, part_id: str, renames: Dict[str, str], delete_sketches: list) -> Dict[str, Any]:
        comp = self._find_comp(part_id)
        if not comp:
            return {"renamed_count": 0, "deleted_count": 0, "tree": self.get_feature_tree("")}
        del_set = set(delete_sketches or [])
        ren_map = {str(k): str(v).strip() for k, v in (renames or {}).items() if str(v).strip()}
        old_feats = comp.get("feature_tree") or []
        new_feats = []
        deleted_cnt = 0
        renamed_cnt = 0

        for f in old_feats:
            nm = f["name"]
            if nm in del_set and f.get("is_orphan_sketch"):
                deleted_cnt += 1
                comp["sketches"] = [s for s in comp.get("sketches", []) if s.get("name") != nm]
                continue
            if nm in ren_map and ren_map[nm] != nm:
                new_nm = ren_map[nm]
                for ferr in comp.get("feature_errors", []):
                    if ferr.get("feature") == nm:
                        ferr["feature"] = new_nm
                f["name"] = new_nm
                f["suggested_name"] = new_nm
                f["is_default_name"] = False
                renamed_cnt += 1
            new_feats.append(f)

        for idx, f in enumerate(new_feats, 1):
            f["index"] = idx
        comp["feature_tree"] = new_feats
        return {
            "renamed_count": renamed_cnt,
            "deleted_count": deleted_cnt,
            "tree": self.get_feature_tree(comp["id"]),
        }

    def add_generated_recipe_part(self, builder_cfg: Dict[str, Any]) -> Dict[str, Any]:
        kind = str(builder_cfg.get("kind") or "plate")
        kind_titles = {
            "sphere": ("RB09_参数化圆球体.SLDPRT", "参数化圆球体", "3D打印", "PLA (3D打印)", 1.24),
            "torus": ("RB09_参数化圆环体.SLDPRT", "参数化圆环体", "3D打印", "PLA (3D打印)", 1.24),
            "cone": ("RB09_参数化圆锥体.SLDPRT", "参数化圆锥体", "CNC机加", "6061铝合金", 2.70),
            "cylinder": ("RB09_参数化圆柱管.SLDPRT", "参数化圆柱/圆管", "CNC机加", "6061铝合金", 2.70),
            "cube": ("RB09_参数化正方体.SLDPRT", "参数化正方体", "CNC机加", "6061铝合金", 2.70),
            "polygon": ("RB09_参数化多棱柱.SLDPRT", "参数化正多棱柱", "CNC机加", "45号钢", 7.85),
            "step_shaft": ("RB09_参数化阶梯轴.SLDPRT", "参数化阶梯传动轴", "CNC机加", "45号钢", 7.85),
            "swept_pipe": ("RB09_90度扫描弯管.SLDPRT", "90度扫描弯管", "钣金折弯", "304不锈钢", 7.93),
            "u_channel": ("RB09_U型凹槽构件.SLDPRT", "U型凹槽构件", "CNC机加", "6061铝合金", 2.70),
            "t_bracket": ("RB09_T型结构支架.SLDPRT", "T型结构支架", "CNC机加", "6061铝合金", 2.70),
            "plate": ("RB09_参数化安装底板.SLDPRT", "参数化四角孔安装底板", "CNC机加", "6061铝合金", 2.70),
            "l_bracket": ("RB09_L型加强筋支架.SLDPRT", "L型带加强筋直角支架", "CNC机加", "6061铝合金", 2.70),
            "flange": ("RB09_圆周均布孔法兰座.SLDPRT", "圆周均布孔法兰轴套", "CNC机加", "6061铝合金", 2.70),
            "hollow_box": ("RB09_薄壁电子外壳盒.SLDPRT", "薄壁圆角电子外壳盒", "3D打印", "PETG (3D打印)", 1.27),
        }
        fname, cname, proc, mat, dens = kind_titles.get(kind, kind_titles["plate"])
        if kind == "flange":
            od = float(builder_cfg.get("flange_od", 90.0))
            th = float(builder_cfg.get("total_h", 32.0))
            bbox = [od, od, th]
            vol = round(od * od * th * 0.00038, 2)
        elif kind == "l_bracket":
            l_v = float(builder_cfg.get("length", 70.0))
            w_v = float(builder_cfg.get("width", 50.0))
            h_v = float(builder_cfg.get("height", 55.0))
            t_v = float(builder_cfg.get("thickness", 6.0))
            bbox = [l_v, w_v, h_v]
            vol = round(((l_v + h_v - t_v) * w_v * t_v) / 1000.0, 2)
        elif kind == "hollow_box":
            l_v = float(builder_cfg.get("length", 90.0))
            w_v = float(builder_cfg.get("width", 65.0))
            h_v = float(builder_cfg.get("height", 35.0))
            wall = float(builder_cfg.get("wall", 2.5))
            bbox = [l_v, w_v, h_v]
            vol = round((l_v * w_v * h_v - max(1.0, (l_v - 2 * wall) * (w_v - 2 * wall) * (h_v - wall))) / 1000.0, 2)
        else:
            l_v = float(builder_cfg.get("length", 100.0))
            w_v = float(builder_cfg.get("width", 60.0))
            t_v = float(builder_cfg.get("thickness", 8.0))
            bbox = [l_v, w_v, t_v]
            vol = round((l_v * w_v * t_v * 0.88) / 1000.0, 2)

        vol = max(1.2, vol)
        mass = round(vol * dens, 2)
        new_comp = {
            "id": "part_recipe",
            "file_name": fname,
            "file_path": f"demo://RC-2026_Rover_Chassis/generated/{fname}",
            "doc_type": 1,
            "is_sheet_metal": False,
            "suppressed": False,
            "saved_year": 2023,
            "unit_system": 4,
            "qty": 1,
            "material": mat,
            "density_g_cm3": dens,
            "volume_cm3": vol,
            "mass_g": mass,
            "bbox_mm": [round(x, 2) for x in bbox],
            "has_drawing": True,
            "drawing_path": f"demo://RC-2026_Rover_Chassis/generated/{os.path.splitext(fname)[0]}.SLDDRW",
            "sketches": [
                {"name": "草图1_主基体轮廓", "status": 3},
                {"name": "草图2_特征孔槽", "status": 3},
            ],
            "feature_errors": [],
            "properties": {
                "图号": "RB-GEN-009",
                "名称": cname,
                "工艺": proc,
                "表面处理": "本色标准处理",
                "备注": "由 Rockbell 建模步骤向导参数化生成",
            },
            "feature_tree": [
                {"index": 1, "name": "01_主基体结构", "sw_type": "Extrusion", "type_label": "拉伸凸台", "is_default_name": False, "suggested_name": "01_主基体结构", "is_orphan_sketch": False, "has_warning": False},
                {"index": 2, "name": "02_次级结构特征", "sw_type": "Extrusion", "type_label": "拉伸凸台", "is_default_name": False, "suggested_name": "02_次级结构特征", "is_orphan_sketch": False, "has_warning": False},
                {"index": 3, "name": "03_标准孔系切除", "sw_type": "ICE", "type_label": "拉伸切除", "is_default_name": False, "suggested_name": "03_标准孔系切除", "is_orphan_sketch": False, "has_warning": False},
            ],
        }
        self.state["components"] = [c for c in self.state["components"] if c["id"] != "part_recipe"]
        self.state["components"].insert(0, new_comp)
        return {"title": fname, "path": new_comp["file_path"], "part_id": "part_recipe"}

    def append_demo_feature(self, op_cfg: Dict[str, Any]) -> Dict[str, Any]:
        comp = self._find_comp("")
        if not comp:
            return {"doc_title": "", "feature_name": "", "total_features": 0}
        feats = comp.setdefault("feature_tree", [])
        idx = len(feats) + 1
        op = str(op_cfg.get("op") or "cut_hole")
        is_cut = op.startswith("cut_")
        label_map = {
            "add_fillet": "边缘过渡圆角",
            "add_chamfer": "棱边去毛刺倒角",
            "add_shell": "薄壁抽壳内腔",
            "cut_hole": "贯穿圆孔切除",
            "cut_bolt_circle": "圆周均布孔切除",
            "cut_corner_holes": "四角安装孔切除",
            "cut_rect_slot": "矩形方孔槽切除",
            "cut_slice": "平面切半切除",
            "add_box_boss": "方形底座/凸台",
            "add_sphere_boss": "圆球头凸台",
            "add_cylinder_boss": "圆柱凸台结构",
        }
        nm = f"{idx:02d}_{label_map.get(op, '追加特征')}"
        feats.append({
            "index": idx,
            "name": nm,
            "sw_type": "ICE" if is_cut else "Extrusion",
            "type_label": "拉伸切除" if is_cut else "拉伸凸台",
            "is_default_name": False,
            "suggested_name": nm,
            "is_orphan_sketch": False,
            "has_warning": False,
        })
        factor = 0.90 if is_cut else 1.15
        comp["volume_cm3"] = round(max(0.5, comp["volume_cm3"] * factor), 2)
        comp["mass_g"] = round(comp["volume_cm3"] * comp.get("density_g_cm3", 1.24), 2)
        return {"doc_title": comp["file_name"], "feature_name": nm, "total_features": idx}

    def undo_last_demo_feature(self) -> Dict[str, Any]:
        comp = self._find_comp("")
        feats = (comp or {}).get("feature_tree") or []
        if not feats:
            raise RuntimeError("当前示例零件没有可撤销的特征")
        popped = feats.pop()
        return {"doc_title": comp["file_name"], "deleted_feature": popped["name"], "remaining_features": len(feats)}

    def assign_material(self, part_id: str, mat_preset: dict) -> bool:
        for comp in self.state["components"]:
            if comp["id"] == part_id or comp["file_path"] == part_id or comp["file_name"] == part_id:
                comp["material"] = mat_preset["custom_display"]
                comp["density_g_cm3"] = mat_preset["density_g_cm3"]
                comp["mass_g"] = round(comp["volume_cm3"] * mat_preset["density_g_cm3"], 2)
                if not comp["properties"].get("工艺"):
                    comp["properties"]["工艺"] = mat_preset["default_process"]
                return True
        return False

    def fix_unit_to_mmgs(self, part_id: str) -> bool:
        for comp in self.state["components"]:
            if comp["id"] == part_id or comp["file_path"] == part_id or comp["file_name"] == part_id:
                comp["unit_system"] = 4
                return True
        return False

    def update_properties(self, updates_by_path: Dict[str, Dict[str, str]]) -> int:
        changed = 0
        for comp in self.state["components"]:
            patch = updates_by_path.get(comp["file_path"]) or updates_by_path.get(comp["file_name"])
            if not patch:
                continue
            for k, v in patch.items():
                if comp["properties"].get(k, "") != v:
                    comp["properties"][k] = v
                    changed += 1
        return changed

    def toggle_demo_mate_suppression(self, mate_name: str, suppress: bool) -> Dict[str, Any]:
        mates = self.asm_doctor_state.get("mates") or []
        before_err = sum(1 for m in mates if not m.get("suppressed") and int(m.get("err_code") or 0) != 0 and not m.get("is_warning"))
        hit = None
        for m in mates:
            if m["name"] == mate_name:
                m["suppressed"] = bool(suppress)
                hit = m
                break
        if hit is None:
            raise RuntimeError(f"未找到配合：{mate_name}")
        after_err = sum(1 for m in mates if not m.get("suppressed") and int(m.get("err_code") or 0) != 0 and not m.get("is_warning"))
        return {
            "mate_name": mate_name,
            "suppressed": bool(suppress),
            "before_errors": before_err,
            "after_errors": after_err,
        }
