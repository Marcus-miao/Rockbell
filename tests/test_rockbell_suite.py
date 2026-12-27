"""Rockbell Offline Regression & Adversarial Test Suite (cross-platform, zero CAD binary required).

Covers:
1. Wild colloquial Chinese modeling (cm/dm unit conversion, beginner typos, Chinese count numerals)
2. Honest out-of-scope rejection (0 fake substitute models for springs, bevel/helical gears, freeform lofts)
3. Pinpoint missing-parameter & stage-mismatch diagnostics
4. Dirty Excel / WPS BOM round-trip Diff & formula-error guard
5. 3D Mesh Manufacturing DFM math (ray-cast thin walls, >45° overhangs, auto-flat Z=0 STL, CNC internal 90° corners, mirrored transform winding)
6. Zero-CDN standalone WebGL 3D Interactive Showroom HTML generation
7. Assembly Interference Doctor, Mate Suppression toggle, Snapshot Vault dedup/restore & Batch Scanner
"""

import io
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import openpyxl
from rockbell.assembly_doctor import format_assembly_health_report
from rockbell.beginner_coach import (
    INCREMENTAL_STEP_TEMPLATES,
    RECIPE_TEMPLATES,
    generate_modeling_recipe,
    parse_incremental_step,
)
from rockbell.excel_sync import build_bom_workbook_bytes, parse_and_diff_bom_xlsx
from rockbell.guard_and_batch import BatchConversionManager, SnapshotManager, read_system_and_sw_memory
from rockbell.mesh_dfm import (
    _vcross,
    _vdot,
    analyze_part_mesh_dfm,
    build_demo_scene_components,
    compute_mesh_bounds,
    make_box_mesh,
    make_l_bracket_mesh,
    make_tube_mesh,
    orient_mesh_flat_on_z0,
    parse_stl_bytes,
    transform_triangles_sw,
    write_binary_stl_bytes,
)
from rockbell.mock_data import DemoWorkspace
from rockbell.viewer3d import build_interactive_3d_html


class RockbellAdversarialSuite(unittest.TestCase):
    def test_builtin_templates_zero_regression(self):
        for t in RECIPE_TEMPLATES:
            r = generate_modeling_recipe(t["prompt"])
            self.assertTrue(r["diagnosis"]["ok"], f"Base template failed: {t['id']} -> {r['diagnosis']}")
            self.assertIsNotNone(r["live_builder"])
        for t in INCREMENTAL_STEP_TEMPLATES:
            r = parse_incremental_step(t["prompt"])
            self.assertTrue(r["diagnosis"]["ok"], f"Inc template failed: {t['id']} -> {r['diagnosis']}")
            self.assertTrue(len(r["op_cfgs"]) >= 1)

    def test_wild_units_typos_and_chinese_numerals(self):
        r1 = generate_modeling_recipe("画一块10*6*1厘米的铝板")
        self.assertEqual((r1["live_builder"]["length"], r1["live_builder"]["width"], r1["live_builder"]["thickness"]), (100.0, 60.0, 10.0))

        r2 = generate_modeling_recipe("画一个二十个齿、模数3、齿宽厚1.5厘米的直齿轮")
        self.assertEqual((r2["live_builder"]["teeth"], r2["live_builder"]["module"], r2["live_builder"]["height"]), (20, 3.0, 15.0))

        inc1 = parse_incremental_step("把外边四个角磨成半径5的原角")
        self.assertEqual(inc1["op_cfg"]["op"], "add_fillet")
        self.assertEqual(inc1["op_cfg"]["radius"], 5.0)

        inc2 = parse_incremental_step("四角打4个M5螺丝洞")
        self.assertEqual(inc2["op_cfg"]["op"], "cut_corner_holes")
        self.assertAlmostEqual(inc2["op_cfg"]["hole_d"], 5.5, places=1)

        inc3 = parse_incremental_step("绕中心分度圆直径80均匀打八个直径6的通孔")
        self.assertEqual((inc3["op_cfg"]["op"], inc3["op_cfg"]["count"], inc3["op_cfg"]["pcd"]), ("cut_bolt_circle", 8, 80.0))

    def test_zero_fake_drawings_on_unsupported_prompts(self):
        for p in (
            "画一个中径30线径3螺距10高80的压缩弹簧",
            "画一个20齿模数3螺旋角15度的斜齿轮",
            "画一个流线型汽车外壳曲面",
            "在圆柱表面包覆刻字ROCKBELL",
        ):
            r = generate_modeling_recipe(p)
            self.assertFalse(r["diagnosis"]["ok"])
            self.assertEqual(r["diagnosis"]["status"], "unsupported")
            self.assertIsNone(r["live_builder"])

        for p in ("把刚才那个圆孔改大一点改成直径20", "撤回刚才那一步"):
            inc = parse_incremental_step(p)
            self.assertFalse(inc["diagnosis"]["ok"])
            self.assertEqual(inc["diagnosis"]["status"], "unsupported")
            self.assertEqual(inc["op_cfgs"], [])

    def test_anti_hallucination_and_missing_param_diagnostics(self):
        inc_round = parse_incremental_step("把边弄圆一点")
        self.assertEqual(inc_round["diagnosis"]["status"], "incomplete")
        self.assertEqual(inc_round["op_cfg"]["op"], "add_fillet")

        inc_vague = parse_incremental_step("在上面加一点东西")
        self.assertEqual(inc_vague["diagnosis"]["status"], "unrecognized")
        self.assertIsNone(inc_vague["op_cfg"])

        inc_pocket = parse_incremental_step("在顶面挖个长40宽20的方坑盲槽")
        self.assertEqual(inc_pocket["diagnosis"]["status"], "incomplete")
        self.assertEqual(inc_pocket["op_cfg"]["op"], "cut_rect_slot")

        mismatch = parse_incremental_step("画一块长100宽60厚10的底板")
        self.assertEqual(mismatch["diagnosis"]["status"], "stage_mismatch")

    def test_dirty_excel_bom_diff_and_formula_guard(self):
        ws_demo = DemoWorkspace()
        snap = ws_demo.get_snapshot()
        wb = openpyxl.load_workbook(io.BytesIO(build_bom_workbook_bytes(snap)))
        wb.create_sheet("额外封面页", 0)
        sheet = wb["BOM与属性同步清单"]
        sheet.cell(row=4, column=3, value=202609.0)
        buf = io.BytesIO()
        wb.save(buf)
        diff = parse_and_diff_bom_xlsx(snap, buf.getvalue())
        self.assertTrue(any(d["new_value"] == "202609" for d in diff["diffs"]))

        sheet.cell(row=5, column=3, value="#REF!")
        buf_bad = io.BytesIO()
        wb.save(buf_bad)
        with self.assertRaises(ValueError):
            parse_and_diff_bom_xlsx(snap, buf_bad.getvalue())

    def test_mesh_dfm_and_offline_3d_viewer(self):
        thin_dfm = analyze_part_mesh_dfm(make_box_mesh(0, 0, 0, 40.0, 25.0, 0.6))
        self.assertTrue(0.55 <= thin_dfm["min_wall_mm"] <= 0.65)
        self.assertEqual(thin_dfm["cnc_sharp_edge_count"], 0)

        tube_dfm = analyze_part_mesh_dfm(make_tube_mesh(0, 0, 0, 24.0, 12.0, 30.0))
        self.assertEqual(tube_dfm["cnc_sharp_edge_count"], 0)

        l_dfm = analyze_part_mesh_dfm(make_l_bracket_mesh(0, 0, 0, 50.0, 45.0, 30.0, 6.0))
        self.assertGreaterEqual(l_dfm["cnc_sharp_edge_count"], 1)

        oriented, _ = orient_mesh_flat_on_z0(make_box_mesh(0, 40, 0, 80.0, 90.0, 4.0))
        bmin, bmax = compute_mesh_bounds(oriented)
        self.assertAlmostEqual(bmin[2], 0.0, places=4)
        self.assertLessEqual(bmax[2] - bmin[2], 4.1)
        self.assertEqual(len(parse_stl_bytes(write_binary_stl_bytes(oriented), 90.0)), len(oriented))

        mir = transform_triangles_sw(make_box_mesh(0, 0, 0, 20.0, 20.0, 20.0), [-1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0])
        svol = sum(_vdot(a, _vcross(b, c)) for a, b, c in mir) / 6.0
        self.assertGreater(svol, 0.0)

        snap = DemoWorkspace().get_snapshot()
        html_res = build_interactive_3d_html(snap["doc_title"], snap["sw_version_label"], build_demo_scene_components(snap, ["part_01", "part_05"]))
        self.assertNotIn("http://", html_res["html"])
        self.assertNotIn("https://", html_res["html"])
        self.assertGreaterEqual(html_res["part_count"], 18)

    def test_assembly_doctor_snapshots_and_batch_scanner(self):
        mem = read_system_and_sw_memory()
        self.assertGreater(mem["sys_total_gb"], 1.0)

        ws = DemoWorkspace()
        rep = format_assembly_health_report(ws.asm_doctor_state, ws.get_snapshot())
        self.assertEqual(rep["summary"]["clash_count"], 2)
        tog = ws.toggle_demo_mate_suppression("同心4_前保险杠右安装孔冲突", True)
        self.assertEqual(tog["after_errors"], 0)

        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            sm = SnapshotManager(td_p / "snaps", max_keep_per_model=3)
            s1 = sm.create_snapshot(False, None, ws, note="v1")
            self.assertTrue(s1["created"])
            self.assertTrue(sm.create_snapshot(False, None, ws, dedup_if_unchanged=True)["skipped_unchanged"])
            ws.state["components"][0]["material"] = "Mutated"
            sm.restore_snapshot(s1["snapshot"]["id"], None, ws)
            self.assertEqual(ws.state["components"][0]["material"], "碳纤维板")

            bdir = td_p / "batch_parts"
            bdir.mkdir()
            (bdir / "p1.SLDPRT").write_bytes(b"demo")
            (bdir / "~$p1.SLDPRT").write_bytes(b"lock")
            bm = BatchConversionManager(td_p / "exports")
            self.assertEqual(bm.scan_folder(str(bdir))["count"], 1)

    def test_modular_registry_presets_and_lazy_http_isolation(self):
        import json
        import subprocess
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        import rockbell.server as srv_mod
        from rockbell.module_registry import ALL_MODULE_IDS, ModuleConfigStore

        # 1. Verify fresh Python process importing rockbell.server does NOT eagerly import heavy feature modules
        probe_code = (
            "import json, sys; import rockbell.server; "
            "heavy = ['rockbell.beginner_coach','rockbell.viewer3d','rockbell.mesh_dfm',"
            "'rockbell.assembly_doctor','rockbell.excel_sync','rockbell.poster',"
            "'rockbell.exporter','rockbell.guard_and_batch']; "
            "print(json.dumps([m for m in heavy if m in sys.modules]))"
        )
        out = subprocess.check_output([sys.executable, "-c", probe_code], cwd=str(REPO_ROOT), text=True).strip()
        self.assertEqual(json.loads(out), [], f"Heavy modules leaked at startup: {out}")

        # 2. Verify presets, custom cherry-pick & empty-selection rejection
        with tempfile.TemporaryDirectory() as td:
            cfg_fp = Path(td) / "user_modules.json"
            store = ModuleConfigStore(cfg_fp)
            self.assertFalse(store.configured)
            self.assertEqual(store.enabled_modules, ALL_MODULE_IDS)

            p_starter = store.apply_preset("starter")
            self.assertTrue(store.configured)
            self.assertEqual(p_starter["active_preset"], "starter")
            self.assertEqual(p_starter["enabled_modules"], ["recipe", "finder", "tree", "audit"])

            p_custom = store.save_selection(["viewer3d", "recipe"])
            self.assertEqual(p_custom["active_preset"], "custom")
            self.assertEqual(p_custom["enabled_modules"], ["recipe", "viewer3d"])

            with self.assertRaises(ValueError):
                store.save_selection([])

            # 3. Verify live HTTP endpoint isolation & hot module switching
            old_state = srv_mod._STATE
            srv = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.RockbellHandler)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                srv_mod._STATE = srv_mod.AppState(force_demo=True, config_path=cfg_fp)
                srv_mod._STATE.mod_store.apply_preset("starter", persist=True)

                def req_json(method, path, body=None):
                    data = json.dumps(body).encode("utf-8") if body is not None else None
                    rq = urllib.request.Request(
                        f"http://127.0.0.1:{port}{path}",
                        data=data,
                        method=method,
                        headers={"Content-Type": "application/json"} if data else {},
                    )
                    try:
                        with urllib.request.urlopen(rq, timeout=10) as resp:
                            return resp.status, json.loads(resp.read().decode("utf-8"))
                    except urllib.error.HTTPError as he:
                        try:
                            return he.code, json.loads(he.read().decode("utf-8"))
                        finally:
                            he.close()

                # Enabled in starter -> 200 OK; guard disabled -> ram is None in /api/report
                code_rep, rep_data = req_json("GET", "/api/report")
                self.assertEqual(code_rep, 200)
                self.assertIsNone(rep_data["ram"])

                code_rec, rec_data = req_json("POST", "/api/recipe", {"description": "画一块长80宽50厚6的底板"})
                self.assertEqual(code_rec, 200)
                self.assertTrue(rec_data["ok"])

                # Disabled in starter -> strict 403 module_disabled
                for m_verb, d_path, d_body in (
                    ("POST", "/api/export_3d_viewer", {}),
                    ("GET", "/api/ram_status", None),
                    ("GET", "/api/assembly_doctor", None),
                    ("GET", "/api/bom.xlsx", None),
                ):
                    c_dis, b_dis = req_json(m_verb, d_path, d_body)
                    self.assertEqual(c_dis, 403, f"Expected 403 on disabled {d_path}")
                    self.assertEqual(b_dis["code"], "module_disabled")

                # Single-module cherry-pick ('recipe' WITHOUT 'tree') still allows /api/feature_tree for timeline, blocks /api/feature_tree_apply
                c_mod1, _ = req_json("POST", "/api/modules", {"modules": ["recipe"]})
                self.assertEqual(c_mod1, 200)
                c_ft_read, _ = req_json("GET", "/api/feature_tree?part_id=part_01")
                self.assertEqual(c_ft_read, 200)
                c_ft_write, _ = req_json("POST", "/api/feature_tree_apply", {"part_id": "part_01"})
                self.assertEqual(c_ft_write, 403)

                # Hot-enable 'guard' + 'viewer3d' -> endpoints immediately unlock 200 OK!
                c_mod2, b_mod2 = req_json("POST", "/api/modules", {"modules": ["guard", "viewer3d"]})
                self.assertEqual(c_mod2, 200)
                self.assertEqual(b_mod2["enabled_count"], 2)
                c_ram, b_ram = req_json("GET", "/api/ram_status")
                self.assertEqual(c_ram, 200)
                self.assertIn("sys_used_pct", b_ram["ram"])
            finally:
                srv.shutdown()
                srv.server_close()
                srv_mod._STATE = old_state


if __name__ == "__main__":
    unittest.main(verbosity=2)
