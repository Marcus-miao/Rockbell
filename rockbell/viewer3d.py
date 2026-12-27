"""Single-File 100% Offline Interactive WebGL 3D Showroom Generator (`rockbell/viewer3d.py`).

Packs multi-component 3D meshes + Native SolidWorks Exploded Views + Native SolidWorks Motion Studies
(60 FPS Quaternion SLERP rigid-body keyframe playback) + Manufacturing DFM Heatmap flags
(Overhang >45°, Ray-Cast Thin Wall <0.85mm, CNC Sharp Internal 90° Corners, Assembly Clash Highlight)
into ONE self-contained `.html` file with ZERO external CDN links.
Ready to send and open directly inside WeChat (微信), QQ, mobile browsers, and desktop browsers!
"""

import base64
import datetime
import json
import math
import struct
from typing import Any, Dict, List, Optional, Tuple

from .mesh_dfm import (
    Tri3,
    _HAS_NP,
    _np,
    _tri_normal_and_area,
    analyze_part_mesh_dfm,
    cap_visual_triangles,
    compute_fast_instance_overhang,
    compute_mesh_bounds,
)


def _hex_to_rgb01(h: str) -> List[float]:
    s = (h or "#64748b").lstrip("#")
    if len(s) != 6:
        return [0.45, 0.52, 0.62]
    return [round(int(s[0:2], 16) / 255.0, 3), round(int(s[2:4], 16) / 255.0, 3), round(int(s[4:6], 16) / 255.0, 3)]


def mat3_cols_to_quat(c0: Tuple[float, float, float], c1: Tuple[float, float, float], c2: Tuple[float, float, float]) -> Tuple[float, float, float, float]:
    """Convert a 3x3 proper orthogonal matrix (given by its 3 columns c0, c1, c2) into unit quaternion (qx, qy, qz, qw)."""
    m00, m10, m20 = c0
    m01, m11, m21 = c1
    m02, m12, m22 = c2
    tr = m00 + m11 + m22
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        qw = 0.25 * s
        qx = (m21 - m12) / s
        qy = (m02 - m20) / s
        qz = (m10 - m01) / s
    elif (m00 > m11) and (m00 > m22):
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2.0
        qw = (m21 - m12) / s
        qx = 0.25 * s
        qy = (m01 + m10) / s
        qz = (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2.0
        qw = (m02 - m20) / s
        qx = (m01 + m10) / s
        qy = 0.25 * s
        qz = (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2.0
        qw = (m10 - m01) / s
        qx = (m02 + m20) / s
        qy = (m12 + m21) / s
        qz = 0.25 * s
    nrm = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    return (qx / nrm, qy / nrm, qz / nrm, qw / nrm)


def compute_relative_center_pose(
    sw_xf0: List[float],
    sw_xff: List[float],
    part_center_mm: List[float],
) -> Tuple[float, float, float, float, float, float, float]:
    """Given t=0 SolidWorks ArrayData `sw_xf0`, frame-f ArrayData `sw_xff`, and t=0 world part center `C` (in mm),
    compute `(dx, dy, dz, qx, qy, qz, qw)` such that for every t=0 world vertex `v0`:
        `v_f = C + d + R_rel * (v0 - C)`
    Works identically for normal and mirrored (`det < 0`) assembly instances (`det(R_rel) == +1`).
    """
    if not sw_xf0 or not sw_xff or len(sw_xf0) < 12 or len(sw_xff) < 12:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)

    # M0 and Mf are 3x3 matrices whose columns are arr[0..2], arr[3..5], arr[6..8]
    a00, a10, a20, a01, a11, a21, a02, a12, a22 = [float(v) for v in sw_xf0[:9]]
    b00, b10, b20, b01, b11, b21, b02, b12, b22 = [float(v) for v in sw_xff[:9]]

    # R_rel = M_f * M_0^T -> entry (r, c) = sum_k M_f[r,k] * M_0[c,k]
    r00 = b00 * a00 + b01 * a01 + b02 * a02
    r01 = b00 * a10 + b01 * a11 + b02 * a12
    r02 = b00 * a20 + b01 * a21 + b02 * a22

    r10 = b10 * a00 + b11 * a01 + b12 * a02
    r11 = b10 * a10 + b11 * a11 + b12 * a12
    r12 = b10 * a20 + b11 * a21 + b12 * a22

    r20 = b20 * a00 + b21 * a01 + b22 * a02
    r21 = b20 * a10 + b21 * a11 + b22 * a12
    r22 = b20 * a20 + b21 * a21 + b22 * a22

    tx0, ty0, tz0 = float(sw_xf0[9]) * 1000.0, float(sw_xf0[10]) * 1000.0, float(sw_xf0[11]) * 1000.0
    txf, tyf, tzf = float(sw_xff[9]) * 1000.0, float(sw_xff[10]) * 1000.0, float(sw_xff[11]) * 1000.0

    cx, cy, cz = float(part_center_mm[0]), float(part_center_mm[1]), float(part_center_mm[2])
    ux, uy, uz = cx - tx0, cy - ty0, cz - tz0

    # C(f) = R_rel * (C - t0) + tf; d = C(f) - C
    cfx = r00 * ux + r01 * uy + r02 * uz + txf
    cfy = r10 * ux + r11 * uy + r12 * uz + tyf
    cfz = r20 * ux + r21 * uy + r22 * uz + tzf

    dx, dy, dz = cfx - cx, cfy - cy, cfz - cz
    qx, qy, qz, qw = mat3_cols_to_quat((r00, r10, r20), (r01, r11, r21), (r02, r12, r22))
    return (dx, dy, dz, qx, qy, qz, qw)


def pack_motion_study_binary(
    study_name: str,
    duration: float,
    times: List[float],
    raw_frames_by_inst: List[Dict[str, List[float]]],
    packed_parts: List[Dict[str, Any]],
    base_xforms_by_inst: Dict[str, List[float]],
    stages: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Pack an N-frame, P-part motion study into a single compact base64 Float32Array (`N * P * 7` floats:
    `[dx, dy, dz, qx, qy, qz, qw]`) with automatic sign-continuity on quaternions across consecutive frames
    so shortest-arc SLERP spins smoothly without sign flips!"""
    n_frames = len(times)
    n_parts = len(packed_parts)
    buf = bytearray(n_frames * n_parts * 7 * 4)
    pack7f = struct.Struct("<7f").pack_into

    prev_quats: List[Tuple[float, float, float, float]] = [(0.0, 0.0, 0.0, 1.0)] * n_parts
    moving_parts = set()

    for fi in range(n_frames):
        frame_dict = raw_frames_by_inst[fi]
        for pi, part in enumerate(packed_parts):
            inst_id = part["instance_id"]
            xf0 = base_xforms_by_inst.get(inst_id)
            xff = frame_dict.get(inst_id)
            if xf0 and xff:
                dx, dy, dz, qx, qy, qz, qw = compute_relative_center_pose(xf0, xff, part["center"])
            else:
                dx, dy, dz, qx, qy, qz, qw = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)

            # Enforce hemisphere continuity with previous frame for smooth SLERP
            pqx, pqy, pqz, pqw = prev_quats[pi]
            if (qx * pqx + qy * pqy + qz * pqz + qw * pqw) < 0.0:
                qx, qy, qz, qw = -qx, -qy, -qz, -qw
            prev_quats[pi] = (qx, qy, qz, qw)

            if abs(dx) > 0.05 or abs(dy) > 0.05 or abs(dz) > 0.05 or abs(qw) < 0.9998:
                moving_parts.add(pi)

            off = (fi * n_parts + pi) * 28
            pack7f(buf, off, dx, dy, dz, qx, qy, qz, qw)

    return {
        "name": study_name,
        "duration": round(float(duration), 3),
        "frame_count": n_frames,
        "moving_part_count": len(moving_parts),
        "times": [round(float(t), 4) for t in times],
        "stages": stages or [],
        "poses_b64": base64.b64encode(bytes(buf)).decode("ascii"),
    }


def pack_component_binary_payload(tris: List[Tri3], dfm: Dict[str, Any]) -> Dict[str, Any]:
    """Pack triangle vertices (Float32 x 9), normals (Float32 x 3), and DFM flags (Uint8 x 4)
    into compact base64 binary blobs for instant zero-parse TypedArray hydration in WebGL."""
    n = len(tris)
    if _HAS_NP and n > 32:
        arr = _np.asarray(tris, dtype=_np.float32)
        pos_bytes = _np.ascontiguousarray(arr, dtype="<f4").tobytes()
        cr = _np.cross(arr[:, 1] - arr[:, 0], arr[:, 2] - arr[:, 0])
        clen = _np.linalg.norm(cr, axis=1)
        valid = clen > 1e-12
        nrm = _np.zeros((n, 3), dtype="<f4")
        nrm[:, 1] = 1.0
        nrm[valid] = (cr[valid] / clen[valid, None]).astype("<f4")
        nrm_bytes = nrm.tobytes()

        flg_arr = _np.zeros((n, 4), dtype=_np.uint8)
        ov_flags = dfm.get("overhang_flags")
        th_flags = dfm.get("thin_flags")
        cn_flags = dfm.get("cnc_flags")
        if ov_flags:
            flg_arr[: len(ov_flags), 0] = _np.asarray(ov_flags[:n], dtype=_np.uint8)
        if th_flags:
            flg_arr[: len(th_flags), 1] = _np.asarray(th_flags[:n], dtype=_np.uint8)
        if cn_flags:
            flg_arr[: len(cn_flags), 2] = _np.asarray(cn_flags[:n], dtype=_np.uint8)
        return {
            "tri_count": n,
            "pos_b64": base64.b64encode(pos_bytes).decode("ascii"),
            "nrm_b64": base64.b64encode(nrm_bytes).decode("ascii"),
            "flg_b64": base64.b64encode(flg_arr.tobytes()).decode("ascii"),
        }

    pos_buf = bytearray(n * 9 * 4)
    nrm_buf = bytearray(n * 3 * 4)
    flg_buf = bytearray(n * 4)  # [overhang, thin, cnc, pad]

    ov_flags = dfm.get("overhang_flags") or [0] * n
    th_flags = dfm.get("thin_flags") or [0] * n
    cn_flags = dfm.get("cnc_flags") or [0] * n

    pack9f = struct.Struct("<9f").pack_into
    pack3f = struct.Struct("<3f").pack_into

    for i, (v0, v1, v2) in enumerate(tris):
        nrm, _ = _tri_normal_and_area(v0, v1, v2)
        pack9f(pos_buf, i * 36, v0[0], v0[1], v0[2], v1[0], v1[1], v1[2], v2[0], v2[1], v2[2])
        pack3f(nrm_buf, i * 12, nrm[0], nrm[1], nrm[2])
        fb = i * 4
        flg_buf[fb] = int(ov_flags[i]) if i < len(ov_flags) else 0
        flg_buf[fb + 1] = int(th_flags[i]) if i < len(th_flags) else 0
        flg_buf[fb + 2] = int(cn_flags[i]) if i < len(cn_flags) else 0
        flg_buf[fb + 3] = 0

    return {
        "tri_count": n,
        "pos_b64": base64.b64encode(bytes(pos_buf)).decode("ascii"),
        "nrm_b64": base64.b64encode(bytes(nrm_buf)).decode("ascii"),
        "flg_b64": base64.b64encode(bytes(flg_buf)).decode("ascii"),
    }


def _synthesize_fallback_explode_study(packed_parts: List[Dict[str, Any]], scene_center: List[float]) -> Optional[Dict[str, Any]]:
    """When an assembly has >1 parts but no native SolidWorks Motion Study, synthesize a smooth 8-second
    progressive Explode & Reassemble Motion Study so every exported assembly has a playable animation."""
    n_parts = len(packed_parts)
    if n_parts <= 1:
        return None
    times = [0.0, 2.0, 4.0, 6.0, 8.0]
    buf = bytearray(len(times) * n_parts * 7 * 4)
    pack7f = struct.Struct("<7f").pack_into
    ratios = [0.0, 0.55, 1.0, 0.55, 0.0]
    for fi, r in enumerate(ratios):
        for pi, p in enumerate(packed_parts):
            ev = p.get("explode_vec") or [
                (p["center"][0] - scene_center[0]) * 1.35,
                (p["center"][1] - scene_center[1]) * 1.35,
                (p["center"][2] - scene_center[2]) * 1.35,
            ]
            off = (fi * n_parts + pi) * 28
            pack7f(buf, off, ev[0] * r, ev[1] * r, ev[2] * r, 0.0, 0.0, 0.0, 1.0)
    return {
        "name": "爆炸与复原演示算例",
        "duration": 8.0,
        "frame_count": len(times),
        "moving_part_count": n_parts,
        "times": times,
        "stages": [
            {"t0": 0.0, "t1": 4.0, "label": "逐级向外爆炸展开"},
            {"t0": 4.0, "t1": 8.0, "label": "逆序归位精准组装"},
        ],
        "poses_b64": base64.b64encode(bytes(buf)).decode("ascii"),
    }


def build_interactive_3d_html(
    doc_title: str,
    sw_version_label: str,
    scene_items: List[Dict[str, Any]],
    interferences: Optional[List[Dict[str, Any]]] = None,
    max_total_tris: int = 68000,
    raw_motion_studies: Optional[List[Dict[str, Any]]] = None,
    base_xforms_by_inst: Optional[Dict[str, List[float]]] = None,
    has_native_explode: bool = False,
) -> Dict[str, Any]:
    """Build a standalone, zero-CDN interactive WebGL 3D HTML document with Exploded View & Motion Studies."""
    # Proportional triangle budgeting: small pins/spacers don't waste budget needed by complex arm links
    raw_counts = [len(it.get("tris") or []) for it in scene_items]
    tot_raw = sum(raw_counts)
    if tot_raw <= max_total_tris:
        per_caps = [max(1, c) for c in raw_counts]
    else:
        scale = max_total_tris / float(max(1, tot_raw))
        per_caps = [max(450, min(c, int(round(c * scale)))) for c in raw_counts]

    all_xmin = all_ymin = all_zmin = 1e18
    all_xmax = all_ymax = all_zmax = -1e18

    packed_parts = []
    tot_tris = 0
    tot_mass_g = 0.0
    seen_part_mass = set()

    max_ov_pct = 0.0
    global_min_wall = 999.0
    tot_cnc_edges = 0
    weighted_ov_area = 0.0
    weighted_thin_area = 0.0
    tot_surf_cm2 = 0.0
    avg_removal_pct = 0.0

    ray_budget = 3200 if len(scene_items) <= 2 else max(120, 2800 // len(scene_items))
    # Cache rigid-body-invariant intrinsic DFM metrics (thin-wall ray-cast & CNC sharp corners) by (part_id, tri_count)
    intrinsic_dfm_cache: Dict[Tuple[str, int], Dict[str, Any]] = {}

    for idx, item in enumerate(scene_items):
        raw_tris: List[Tri3] = item.get("tris") or []
        if not raw_tris:
            continue
        vis_tris = cap_visual_triangles(raw_tris, max_tris=per_caps[idx])
        comp = item.get("comp") or {}
        props = comp.get("properties") or {}
        pid = str(item.get("part_id") or f"part_{idx+1:02d}")
        cache_k = (pid, len(vis_tris))

        cached_dfm = intrinsic_dfm_cache.get(cache_k)
        if cached_dfm is None:
            dfm = analyze_part_mesh_dfm(vis_tris, max_rays=ray_budget)
            intrinsic_dfm_cache[cache_k] = dfm
            bmin, bmax = compute_mesh_bounds(vis_tris)
        else:
            ov_fl, ov_pct, inst_bbox, (bmin, bmax) = compute_fast_instance_overhang(vis_tris)
            dfm = {
                **cached_dfm,
                "bbox_mm": inst_bbox,
                "overhang_pct": ov_pct,
                "overhang_flags": ov_fl,
            }

        blobs = pack_component_binary_payload(vis_tris, dfm)
        all_xmin = min(all_xmin, bmin[0])
        all_ymin = min(all_ymin, bmin[1])
        all_zmin = min(all_zmin, bmin[2])
        all_xmax = max(all_xmax, bmax[0])
        all_ymax = max(all_ymax, bmax[1])
        all_zmax = max(all_zmax, bmax[2])

        cx = 0.5 * (bmin[0] + bmax[0])
        cy = 0.5 * (bmin[1] + bmax[1])
        cz = 0.5 * (bmin[2] + bmax[2])

        unit_m = float(comp.get("mass_g") or round(dfm["volume_cm3"] * 1.24, 2))
        if pid not in seen_part_mass:
            seen_part_mass.add(pid)
            tot_mass_g += unit_m * max(1, int(comp.get("qty") or 1))

        tot_tris += blobs["tri_count"]
        max_ov_pct = max(max_ov_pct, dfm["overhang_pct"])
        if dfm["min_wall_mm"] > 0:
            global_min_wall = min(global_min_wall, dfm["min_wall_mm"])
        tot_cnc_edges += dfm["cnc_sharp_edge_count"]
        surf = max(0.01, dfm["surface_area_cm2"])
        tot_surf_cm2 += surf
        weighted_ov_area += surf * dfm["overhang_pct"]
        weighted_thin_area += surf * dfm["thin_wall_pct"]
        avg_removal_pct = dfm["cnc_removal_pct"]

        ev_raw = item.get("explode_vec")
        ev_clean = [round(float(ev_raw[0]), 2), round(float(ev_raw[1]), 2), round(float(ev_raw[2]), 2)] if (ev_raw and len(ev_raw) >= 3) else None

        packed_parts.append({
            "idx": len(packed_parts),
            "instance_id": item.get("instance_id") or f"{pid}#{idx+1}",
            "part_id": pid,
            "name": item.get("name") or comp.get("file_name") or f"组件_{idx+1}",
            "part_no": props.get("图号") or "-",
            "material": comp.get("material") or "工程合金/结构件",
            "process": props.get("工艺") or ("钣金折弯" if comp.get("is_sheet_metal") else "精密加工"),
            "mass_g": round(unit_m, 2),
            "bbox_mm": dfm["bbox_mm"],
            "center": [round(cx, 3), round(cy, 3), round(cz, 3)],
            "bmin": [round(bmin[0], 3), round(bmin[1], 3), round(bmin[2], 3)],
            "bmax": [round(bmax[0], 3), round(bmax[1], 3), round(bmax[2], 3)],
            "rgb": _hex_to_rgb01(item.get("color") or "#64748b"),
            "clash": bool(item.get("clash", False)),
            "explode_vec": ev_clean,
            "dfm": {
                "overhang_pct": dfm["overhang_pct"],
                "best_print_overhang_pct": dfm["best_print_overhang_pct"],
                "min_wall_mm": dfm["min_wall_mm"],
                "thin_wall_pct": dfm["thin_wall_pct"],
                "cnc_sharp_edge_count": dfm["cnc_sharp_edge_count"],
                "cnc_billet_mm": dfm["cnc_billet_mm"],
                "cnc_removal_pct": dfm["cnc_removal_pct"],
            },
            **blobs,
        })

    if all_xmin > all_xmax:
        all_xmin = all_ymin = all_zmin = -30.0
        all_xmax = all_ymax = all_zmax = 30.0

    scene_bbox = [
        round(all_xmax - all_xmin, 2),
        round(all_ymax - all_ymin, 2),
        round(all_zmax - all_zmin, 2),
    ]
    scene_center = [
        round(0.5 * (all_xmin + all_xmax), 3),
        round(0.5 * (all_ymin + all_ymax), 3),
        round(0.5 * (all_zmin + all_zmax), 3),
    ]

    # Fill radial fallback explode_vec for any part without an explicit SolidWorks ExplodedView delta
    for p in packed_parts:
        if p["explode_vec"] is None:
            p["explode_vec"] = [
                round((p["center"][0] - scene_center[0]) * 1.35, 2),
                round((p["center"][1] - scene_center[1]) * 1.35, 2),
                round((p["center"][2] - scene_center[2]) * 1.35, 2),
            ]

    packed_studies: List[Dict[str, Any]] = []
    if raw_motion_studies and base_xforms_by_inst:
        for st in raw_motion_studies:
            packed_studies.append(
                pack_motion_study_binary(
                    study_name=st["name"],
                    duration=st["duration"],
                    times=st["times"],
                    raw_frames_by_inst=st["frames"],
                    packed_parts=packed_parts,
                    base_xforms_by_inst=base_xforms_by_inst,
                    stages=st.get("stages"),
                )
            )
    elif len(packed_parts) > 1:
        fb_st = _synthesize_fallback_explode_study(packed_parts, scene_center)
        if fb_st:
            packed_studies.append(fb_st)

    overall_ov_pct = round(weighted_ov_area / max(0.01, tot_surf_cm2), 1)
    overall_thin_pct = round(weighted_thin_area / max(0.01, tot_surf_cm2), 1)
    eff_min_wall = round(global_min_wall, 2) if global_min_wall < 900.0 else 0.0

    dfm_summary = {
        "total_instances": len(packed_parts),
        "total_triangles": tot_tris,
        "scene_bbox_mm": scene_bbox,
        "total_mass_g": round(tot_mass_g, 2),
        "overhang_pct": overall_ov_pct,
        "max_part_overhang_pct": max_ov_pct,
        "min_wall_mm": eff_min_wall,
        "thin_wall_pct": overall_thin_pct,
        "cnc_sharp_edge_count": tot_cnc_edges,
        "cnc_removal_pct": avg_removal_pct,
        "clash_count": len(interferences or []),
        "motion_study_count": len(packed_studies),
        "has_native_explode": bool(has_native_explode),
    }

    scene_json = json.dumps(
        {
            "title": doc_title,
            "sw_version": sw_version_label,
            "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "center": scene_center,
            "bmin": [round(all_xmin, 3), round(all_ymin, 3), round(all_zmin, 3)],
            "bmax": [round(all_xmax, 3), round(all_ymax, 3), round(all_zmax, 3)],
            "bbox_mm": scene_bbox,
            "has_native_explode": bool(has_native_explode),
            "summary": dfm_summary,
            "interferences": interferences or [],
            "motion_studies": packed_studies,
            "parts": packed_parts,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )

    html = _VIEWER_HTML_TEMPLATE.replace("__ROCKBELL_SCENE_JSON__", scene_json).replace(
        "__ROCKBELL_DOC_TITLE__", (doc_title or "Rockbell 3D Model").replace("<", "&lt;")
    )
    return {
        "html": html,
        "summary": dfm_summary,
        "part_count": len(packed_parts),
        "triangle_count": tot_tris,
    }


_VIEWER_HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<title>__ROCKBELL_DOC_TITLE__ — 3D 交互展厅（运动算例 & 爆炸视图）</title>
<style>
:root{
  --bg:#f1f5f9;--panel:#ffffff;--ink:#0f172a;--muted:#64748b;--line:#cbd5e1;
  --accent:#ea580c;--accent-soft:#fff7ed;--ok:#059669;--warn:#d97706;--err:#dc2626;--blue:#0284c7;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;font-family:"Microsoft YaHei","PingFang SC",-apple-system,system-ui,sans-serif;background:var(--bg);color:var(--ink)}
.shell{display:grid;grid-template-columns:minmax(0,1fr) 336px;width:100%;height:100%;overflow:hidden}
.stage{position:relative;width:100%;height:100%;min-width:0;min-height:0;background:radial-gradient(circle at 50% 38%,#ffffff 0%,#e8eef5 64%,#d6e0ec 100%);overflow:hidden}
canvas{display:block;width:100%;height:100%;cursor:grab;touch-action:none}
canvas:active{cursor:grabbing}
.hud-top{position:absolute;top:10px;left:10px;right:10px;display:flex;flex-wrap:wrap;gap:7px;align-items:flex-start;justify-content:space-between;pointer-events:none;z-index:10}
.brand-pill{pointer-events:auto;background:rgba(255,255,255,.94);backdrop-filter:blur(6px);border:1px solid var(--line);border-radius:9px;padding:7px 11px;box-shadow:0 4px 14px rgba(15,23,42,.07);display:flex;align-items:center;gap:8px;max-width:100%}
.brand-dot{width:10px;height:10px;border-radius:2px;background:var(--accent);flex-shrink:0}
.brand-title{font-weight:800;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.brand-sub{font-size:11px;color:var(--muted)}
.mode-bar{pointer-events:auto;display:flex;flex-wrap:wrap;gap:4px;background:rgba(255,255,255,.94);backdrop-filter:blur(6px);border:1px solid var(--line);border-radius:9px;padding:4px;box-shadow:0 4px 14px rgba(15,23,42,.07)}
.btn{border:1px solid var(--line);background:#fff;color:var(--ink);font-size:11.5px;font-weight:600;padding:5px 9px;border-radius:6px;cursor:pointer;transition:.12s;user-select:none}
.btn:hover{border-color:#94a3b8;background:#f8fafc}
.btn.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.btn.accent-btn{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:700}
.btn.accent-btn:hover{background:#c2410c}
.btn.blue-btn{background:var(--blue);color:#fff;border-color:var(--blue);font-weight:700}
.btn.heat-active{background:var(--accent);color:#fff;border-color:var(--accent)}
.btn.clash-active{background:var(--err);color:#fff;border-color:var(--err)}
.zoom-fab{position:absolute;right:12px;top:50%;transform:translateY(-50%);display:flex;flex-direction:column;gap:5px;z-index:10}
.zoom-fab .btn{width:34px;height:34px;padding:0;font-size:15px;font-weight:800;display:flex;align-items:center;justify-content:center;border-radius:8px;box-shadow:0 4px 12px rgba(15,23,42,.10);background:rgba(255,255,255,.94)}
.hud-bottom{position:absolute;bottom:10px;left:10px;right:10px;display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;justify-content:space-between;pointer-events:none;z-index:10}
.ctrl-dock{pointer-events:auto;background:rgba(255,255,255,.95);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:11px;padding:10px 12px;box-shadow:0 8px 24px rgba(15,23,42,.10);display:flex;flex-direction:column;gap:7px;min-width:300px;max-width:560px;flex:1}
.motion-box{background:linear-gradient(135deg,#fff7ed 0%,#ffffff 75%);border:1px solid #fed7aa;border-radius:8px;padding:8px 10px;display:flex;flex-direction:column;gap:6px}
.study-tabs{display:flex;flex-wrap:wrap;gap:5px;align-items:center;justify-content:space-between}
.stage-pill{font-size:11px;font-weight:700;color:var(--accent);background:#ffedd5;padding:2px 8px;border-radius:99px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.slider-row{display:flex;align-items:center;gap:6px;font-size:11.5px;min-width:0}
.slider-row label{font-weight:700;min-width:58px;color:#334155;white-space:nowrap}
.slider-row input[type=range]{flex:1;min-width:44px;width:100%;accent-color:var(--accent);cursor:pointer;margin:0}
.legend-box{pointer-events:auto;background:rgba(15,23,42,.90);color:#f8fafc;border-radius:9px;padding:8px 12px;font-size:11.5px;max-width:310px;line-height:1.45}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px;vertical-align:middle}
.sidebar{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;height:100%;overflow:hidden;z-index:15}
.sb-head{padding:11px 14px;border-bottom:1px solid var(--line);background:#f8fafc;display:flex;justify-content:space-between;align-items:center;gap:8px}
.sb-head h2{margin:0;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sb-meta{font-size:11px;color:var(--muted);margin-top:2px}
.mob-toggle{display:none}
.kpi-grid{display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:9px 12px;border-bottom:1px solid var(--line);background:#fff}
.kpi{border:1px solid #e2e8f0;border-radius:6px;padding:5px 8px;background:#f8fafc}
.kpi span{display:block;font-size:10px;color:var(--muted)}
.kpi b{font-size:12.5px;color:var(--ink)}
.kpi b.bad{color:var(--err)} .kpi b.warn{color:var(--warn)} .kpi b.good{color:var(--ok)}
.part-list{flex:1;overflow-y:auto;padding:7px 10px;display:flex;flex-direction:column;gap:5px}
.part-card{border:1px solid #e2e8f0;border-radius:7px;padding:6px 9px;background:#fff;cursor:pointer;transition:.12s;display:flex;flex-direction:column;gap:3px}
.part-card:hover{border-color:#94a3b8;background:#f8fafc}
.part-card.sel{border-color:var(--accent);background:var(--accent-soft);box-shadow:0 0 0 1px var(--accent)}
.part-card.hidden-part{opacity:.42}
.part-card.clash-part{border-left:4px solid var(--err)}
.pc-top{display:flex;align-items:center;justify-content:space-between;gap:6px}
.pc-name{font-size:12px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.swatch{width:11px;height:11px;border-radius:3px;flex-shrink:0;border:1px solid rgba(0,0,0,.18)}
.pc-sub{font-size:10.5px;color:var(--muted);display:flex;justify-content:space-between}
.eye-btn{border:1px solid #cbd5e1;background:#fff;border-radius:4px;font-size:10.5px;padding:1px 6px;cursor:pointer}
.sb-foot{padding:7px 12px;border-top:1px solid var(--line);font-size:10.5px;color:var(--muted);background:#f8fafc;display:flex;justify-content:space-between;align-items:center}
@media(max-width:860px){
  .shell{grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;width:100%;max-width:100vw;overflow:hidden}
  .stage{width:100%;max-width:100vw;min-width:0}
  .sidebar{border-left:none;border-top:1px solid var(--line);height:230px;transition:height .2s ease;width:100%;max-width:100vw;min-width:0}
  .sidebar.collapsed{height:44px}
  .sidebar.collapsed .kpi-grid,.sidebar.collapsed .bom-bar,.sidebar.collapsed .part-list,.sidebar.collapsed .sb-foot{display:none}
  .sb-head{padding:8px 112px 8px 12px;min-width:0}
  .mob-toggle{display:inline-block;flex-shrink:0}
  .legend-box{display:none}
  .brand-sub{display:none}
  .hud-top{left:8px;right:8px;top:8px}
  .zoom-fab{top:86px;right:8px;transform:none}
  .hud-bottom{left:6px;right:6px;bottom:6px}
  .ctrl-dock{min-width:0;width:100%;max-width:100%;padding:7px 8px;gap:5px;overflow:hidden}
  .motion-box{padding:6px 7px;gap:5px;min-width:0}
  .study-tabs{min-width:0;width:100%}
  #studyTabBtns{width:100%;min-width:0}
  #studyTabBtns .btn{flex:1 1 110px;min-width:0;font-size:10.5px;padding:4px 5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .mode-bar .btn{padding:4px 6px;font-size:10.5px}
  #rngClip{width:42px!important}
}
</style>
</head>
<body>
<div id="staticReaderTip" style="padding:26px 20px;font-family:-apple-system,sans-serif;line-height:1.75;color:#0f172a;background:#f8fafc">
  <div style="background:#ffffff;border:1px solid #cbd5e1;border-left:5px solid #ea580c;border-radius:10px;padding:18px 18px">
    <div style="font-size:17px;font-weight:800;color:#c2410c;margin-bottom:8px">⚠️ 当前处于手机微信 / QQ 的「静态文档预览器」（3D 脚本已被系统屏蔽）</div>
    <div style="font-size:14px;color:#334155;margin-bottom:12px">为了防钓鱼安全，手机微信/QQ 直接点开聊天里的 <b>.html 文件附件</b>时不会启动浏览器，而是按纯文本展示。</div>
    <div style="font-size:14px;color:#0f172a;background:#fff7ed;border:1px solid #fed7aa;border-radius:8px;padding:12px 14px">
      <b>✅ 手机端正确查看方式（二选一）：</b><br>
      1️⃣ <b>聊天窗口直接看动画</b>：请直接点击聊天中配套导出的 <b>.mp4 高清视频</b>（手机微信/QQ 原生一键全屏播放运动算例与爆炸视图）；<br>
      2️⃣ <b>手指 360° 自由旋转交互</b>：在电脑浏览器直接双击打开本文件，或通过 <b>HTTPS 网页链接 / 二维码</b> 在手机微信/QQ 内置浏览器中打开。
    </div>
  </div>
</div>
<div class="shell" id="appShell" style="display:none">
  <div class="stage" id="stageWrap">
    <canvas id="glCanvas"></canvas>

    <div class="hud-top">
      <div class="brand-pill">
        <span class="brand-dot"></span>
        <div style="min-width:0">
          <div class="brand-title" id="hudTitle">Rockbell 3D 交互展厅</div>
          <div class="brand-sub">单指/左键旋转 · 双指捏合缩放平移 · 点击零件高亮 · 电脑双击 / 手机网页链接直开</div>
        </div>
      </div>

      <div class="mode-bar">
        <button class="btn active" data-mode="0" onclick="setHeatMode(0)">🎨 实体原色</button>
        <button class="btn" data-mode="1" onclick="setHeatMode(1)">🖨️ 悬空热力</button>
        <button class="btn" data-mode="2" onclick="setHeatMode(2)">🔬 薄壁热力</button>
        <button class="btn" data-mode="3" onclick="setHeatMode(3)">⚙️ CNC内直角</button>
        <button class="btn" id="btnClashMode" data-mode="4" onclick="setHeatMode(4)" style="display:none">💥 干涉透视</button>
      </div>
    </div>

    <div class="zoom-fab">
      <button class="btn" onclick="stepZoom(0.84)" title="放大">＋</button>
      <button class="btn" onclick="stepZoom(1.19)" title="缩小">－</button>
      <button class="btn" onclick="setView('iso')" title="等轴测居中复位" style="font-size:12px">复位</button>
    </div>

    <div class="hud-bottom">
      <div class="ctrl-dock">
        <!-- Native SolidWorks Motion Study Player -->
        <div class="motion-box" id="motionBox" style="display:none">
          <div class="study-tabs">
            <div style="display:flex;gap:4px;flex-wrap:wrap;align-items:center" id="studyTabBtns"></div>
            <span class="stage-pill" id="lblMotionStage">就绪 · 点击播放算例</span>
          </div>
          <div class="slider-row">
            <button class="btn accent-btn" id="btnPlayMotion" onclick="toggleMotionPlay()" style="white-space:nowrap;padding:4px 8px">▶ 播放算例</button>
            <input type="range" id="rngMotion" min="0" max="1000" value="0" oninput="onMotionScrub(this.value)">
            <span id="lblMotionTime" style="font-variant-numeric:tabular-nums;font-weight:700;white-space:nowrap;text-align:right;font-size:10.5px">0.0s / 0.0s</span>
            <button class="btn" id="btnSpeed" onclick="cycleMotionSpeed()" style="padding:4px 6px;white-space:nowrap" title="切换播放倍速">1.0×</button>
            <button class="btn" onclick="resetMotionZero()" style="padding:4px 6px;white-space:nowrap" title="归零复位">↺</button>
          </div>
        </div>

        <!-- Exploded View Bar -->
        <div class="slider-row" id="explodeRow">
          <button class="btn blue-btn" id="btnExplodeAnim" onclick="toggleExplodeAnim()" style="min-width:86px;padding:4px 8px">💥 爆炸视图</button>
          <input type="range" id="rngExplode" min="0" max="100" value="0" oninput="onExplodeInput(this.value)">
          <span id="lblExplode" style="min-width:34px;text-align:right;font-weight:700">0%</span>
          <label style="min-width:0;font-weight:600;font-size:11px;display:flex;align-items:center;gap:3px"><input type="checkbox" id="chkExpLines" checked onchange="requestAnimationFrame(render)">轨迹线</label>
        </div>

        <!-- Camera Views & Section Cut -->
        <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;justify-content:space-between">
          <div style="display:flex;gap:4px;flex-wrap:wrap">
            <button class="btn" onclick="setView('iso')">等轴</button>
            <button class="btn" onclick="setView('front')">主视</button>
            <button class="btn" onclick="setView('top')">俯视</button>
            <button class="btn" onclick="setView('right')">右视</button>
            <button class="btn" id="btnXray" onclick="toggleXray()">透视</button>
            <button class="btn" id="btnWire" onclick="toggleWire()">线框</button>
          </div>
          <div style="display:flex;align-items:center;gap:4px;font-size:11px">
            <label style="font-weight:700;display:flex;align-items:center;gap:2px"><input type="checkbox" id="chkClip" onchange="onClipToggle()">✂️剖切</label>
            <select id="selClipAxis" onchange="onClipChange()" style="font-size:11px;padding:2px 3px;border-radius:4px;border:1px solid #cbd5e1">
              <option value="x">X</option>
              <option value="y">Y</option>
              <option value="z" selected>Z</option>
            </select>
            <input type="range" id="rngClip" min="-100" max="100" value="15" oninput="onClipChange()" style="width:66px;accent-color:var(--accent)">
          </div>
        </div>
      </div>

      <div class="legend-box" id="legendBox">
        <b>🎬 运动算例 & 💥 爆炸视图已就绪</b>：点击左侧「▶ 播放算例」观看机械臂多关节运动或逐级拆装动画，或点击「💥 爆炸视图」一键展开全部零件结构。
      </div>
    </div>
  </div>

  <aside class="sidebar collapsed" id="sidebarPanel">
    <div class="sb-head" onclick="if(window.innerWidth<=860)toggleMobileSidebar()">
      <div style="min-width:0">
        <h2 id="sbDocTitle">-</h2>
        <div class="sb-meta" id="sbMeta">-</div>
      </div>
      <button class="btn mob-toggle" id="btnMobSb" type="button">📋 BOM清单 ▴</button>
    </div>
    <div class="kpi-grid">
      <div class="kpi"><span>外包络尺寸 (mm)</span><b id="kpiBbox">-</b></div>
      <div class="kpi"><span>总质量 / 零件数</span><b id="kpiMass">-</b></div>
      <div class="kpi"><span>原生算例 / 爆炸视图</span><b id="kpiMotionExp">-</b></div>
      <div class="kpi"><span>最薄壁厚 / CNC死角</span><b id="kpiWallCnc">-</b></div>
    </div>
    <div class="bom-bar" style="padding:6px 12px 3px;display:flex;justify-content:space-between;align-items:center;font-size:11.5px;font-weight:700;color:#334155">
      <span id="lblBomCount">组件与 BOM 清单</span>
      <button class="btn" style="padding:2px 7px;font-size:10.5px" onclick="showAllParts()">全部显示</button>
    </div>
    <div class="part-list" id="partListBox"></div>
    <div class="sb-foot">
      <span>Rockbell 3D · 零外链单文件</span>
      <span>电脑直开 / 手机链接交互</span>
    </div>
  </aside>
</div>

<script>
(function(){
  var tip = document.getElementById('staticReaderTip');
  if(tip) tip.style.display = 'none';
  var sh = document.getElementById('appShell');
  if(sh) sh.style.display = '';
})();
const SCENE = __ROCKBELL_SCENE_JSON__;

function b64ToBytes(b64){
  const bin = atob(b64);
  const u8 = new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) u8[i] = bin.charCodeAt(i);
  return u8;
}

const canvas = document.getElementById('glCanvas');
const gl = canvas.getContext('webgl', {antialias:true, alpha:false, preserveDrawingBuffer:true});

const VS_SRC = `
attribute vec3 aPos;
attribute vec3 aNormal;
attribute vec3 aFlag;
uniform mat4 uMVP;
uniform mat3 uRot3;
uniform vec3 uPartCenter;
uniform vec3 uPartDisp;
varying vec3 vNormal;
varying vec3 vWorldPos;
varying vec3 vFlag;
void main(){
  vec3 wp = uPartCenter + uPartDisp + uRot3 * (aPos - uPartCenter);
  vWorldPos = wp;
  vNormal = uRot3 * aNormal;
  vFlag = aFlag;
  gl_Position = uMVP * vec4(wp, 1.0);
}`;

const FS_SRC = `
precision mediump float;
varying vec3 vNormal;
varying vec3 vWorldPos;
varying vec3 vFlag;
uniform vec3 uBaseColor;
uniform float uAlpha;
uniform int uHeatMode;
uniform int uSelected;
uniform int uIsClash;
uniform int uClipOn;
uniform vec3 uClipNormal;
uniform float uClipLimit;
uniform int uWirePass;
void main(){
  if(uClipOn == 1){
    if(dot(vWorldPos, uClipNormal) > uClipLimit) discard;
  }
  if(uWirePass == 1){
    gl_FragColor = vec4(0.08, 0.12, 0.20, 0.24);
    return;
  }
  if(uWirePass == 2){
    gl_FragColor = vec4(0.92, 0.35, 0.05, 0.65);
    return;
  }
  vec3 n = normalize(vNormal);
  bool backFace = !gl_FrontFacing;
  if(backFace) n = -n;

  vec3 col = uBaseColor;
  if(uHeatMode == 1){
    if(vFlag.x > 1.5) col = vec3(0.88, 0.16, 0.16);
    else if(vFlag.x > 0.5) col = vec3(0.96, 0.55, 0.08);
    else col = vec3(0.82, 0.87, 0.92);
  } else if(uHeatMode == 2){
    if(vFlag.y > 1.5) col = vec3(0.86, 0.13, 0.18);
    else if(vFlag.y > 0.5) col = vec3(0.94, 0.68, 0.06);
    else col = vec3(0.80, 0.88, 0.85);
  } else if(uHeatMode == 3){
    if(vFlag.z > 0.5) col = vec3(0.85, 0.14, 0.36);
    else col = vec3(0.83, 0.86, 0.91);
  } else if(uHeatMode == 4){
    if(uIsClash == 1) col = vec3(0.91, 0.12, 0.15);
    else col = vec3(0.75, 0.80, 0.86);
  }

  if(uSelected == 1){
    col = mix(col, vec3(1.0, 0.52, 0.08), 0.42);
  }
  if(backFace && uClipOn == 1){
    col = mix(col, vec3(0.92, 0.36, 0.05), 0.55);
  }

  vec3 l1 = normalize(vec3(0.52, 0.80, 0.60));
  vec3 l2 = normalize(vec3(-0.62, -0.30, -0.52));
  vec3 h1 = normalize(l1 + vec3(0.0, 0.25, 1.0));
  float diff = max(dot(n, l1), 0.0) * 0.65 + max(dot(n, l2), 0.0) * 0.23;
  float spec = pow(max(dot(n, h1), 0.0), 26.0) * 0.14;
  vec3 lit = col * (0.35 + diff) + vec3(spec);
  gl_FragColor = vec4(lit, uAlpha);
}`;

function compileShader(type, src){
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  return s;
}
const prog = gl.createProgram();
gl.attachShader(prog, compileShader(gl.VERTEX_SHADER, VS_SRC));
gl.attachShader(prog, compileShader(gl.FRAGMENT_SHADER, FS_SRC));
gl.linkProgram(prog);
gl.useProgram(prog);

const loc = {
  aPos: gl.getAttribLocation(prog, 'aPos'),
  aNormal: gl.getAttribLocation(prog, 'aNormal'),
  aFlag: gl.getAttribLocation(prog, 'aFlag'),
  uMVP: gl.getUniformLocation(prog, 'uMVP'),
  uRot3: gl.getUniformLocation(prog, 'uRot3'),
  uPartCenter: gl.getUniformLocation(prog, 'uPartCenter'),
  uPartDisp: gl.getUniformLocation(prog, 'uPartDisp'),
  uBaseColor: gl.getUniformLocation(prog, 'uBaseColor'),
  uAlpha: gl.getUniformLocation(prog, 'uAlpha'),
  uHeatMode: gl.getUniformLocation(prog, 'uHeatMode'),
  uSelected: gl.getUniformLocation(prog, 'uSelected'),
  uIsClash: gl.getUniformLocation(prog, 'uIsClash'),
  uClipOn: gl.getUniformLocation(prog, 'uClipOn'),
  uClipNormal: gl.getUniformLocation(prog, 'uClipNormal'),
  uClipLimit: gl.getUniformLocation(prog, 'uClipLimit'),
  uWirePass: gl.getUniformLocation(prog, 'uWirePass'),
};

const ID_MAT3 = new Float32Array([1,0,0, 0,1,0, 0,0,1]);
const ZERO_VEC3 = new Float32Array([0,0,0]);
const leaderBuf = gl.createBuffer();

const gpuParts = SCENE.parts.map(p => {
  const posBytes = b64ToBytes(p.pos_b64);
  const nrmBytes = b64ToBytes(p.nrm_b64);
  const flgBytes = b64ToBytes(p.flg_b64);
  const fPos = new Float32Array(posBytes.buffer);
  const fNrmT = new Float32Array(nrmBytes.buffer);
  const nTri = p.tri_count;

  const expNrm = new Float32Array(nTri * 9);
  const expFlg = new Float32Array(nTri * 9);
  const wirePos = new Float32Array(nTri * 18);

  for(let t=0;t<nTri;t++){
    const nx = fNrmT[t*3], ny = fNrmT[t*3+1], nz = fNrmT[t*3+2];
    const f0 = flgBytes[t*4], f1 = flgBytes[t*4+1], f2 = flgBytes[t*4+2];
    for(let k=0;k<3;k++){
      const b = t*9 + k*3;
      expNrm[b]=nx; expNrm[b+1]=ny; expNrm[b+2]=nz;
      expFlg[b]=f0; expFlg[b+1]=f1; expFlg[b+2]=f2;
    }
    const pBase = t*9, wBase = t*18;
    const x0=fPos[pBase], y0=fPos[pBase+1], z0=fPos[pBase+2];
    const x1=fPos[pBase+3], y1=fPos[pBase+4], z1=fPos[pBase+5];
    const x2=fPos[pBase+6], y2=fPos[pBase+7], z2=fPos[pBase+8];
    wirePos.set([x0,y0,z0, x1,y1,z1, x1,y1,z1, x2,y2,z2, x2,y2,z2, x0,y0,z0], wBase);
  }

  function mkBuf(arr){
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, arr, gl.STATIC_DRAW);
    return b;
  }

  const ev = (p.explode_vec && p.explode_vec.length === 3)
    ? p.explode_vec
    : [(p.center[0] - SCENE.center[0]) * 1.35, (p.center[1] - SCENE.center[1]) * 1.35, (p.center[2] - SCENE.center[2]) * 1.35];

  return {
    meta: p,
    visible: true,
    vertCount: nTri * 3,
    wireCount: nTri * 6,
    posBuf: mkBuf(fPos),
    nrmBuf: mkBuf(expNrm),
    flgBuf: mkBuf(expFlg),
    wireBuf: mkBuf(wirePos),
    explodeVec: ev,
    curDisp: new Float32Array([0, 0, 0]),
    curRot3: new Float32Array([1,0,0, 0,1,0, 0,0,1]),
  };
});

// Hydrate Motion Studies
const studies = (SCENE.motion_studies || []).map(st => {
  const bytes = b64ToBytes(st.poses_b64);
  return {
    name: st.name,
    duration: st.duration || 1.0,
    frameCount: st.frame_count,
    times: st.times || [],
    stages: st.stages || [],
    poses: new Float32Array(bytes.buffer),
  };
});

let activeStudyIdx = 0;
let motionTime = 0.0;
let motionPlaying = false;
let motionSpeed = 1.0;
let lastRafTs = 0;
let explodeAnimId = 0;

function quatSlerpToMat3(ax,ay,az,aw, bx,by,bz,bw, u, outMat3){
  let dot = ax*bx + ay*by + az*bz + aw*bw;
  if(dot < 0.0){ dot = -dot; bx = -bx; by = -by; bz = -bz; bw = -bw; }
  let s0, s1;
  if(dot > 0.9995){
    s0 = 1.0 - u; s1 = u;
  } else {
    const th = Math.acos(Math.min(1.0, dot));
    const invSin = 1.0 / Math.sin(th);
    s0 = Math.sin((1.0 - u) * th) * invSin;
    s1 = Math.sin(u * th) * invSin;
  }
  let qx = s0*ax + s1*bx, qy = s0*ay + s1*by, qz = s0*az + s1*bz, qw = s0*aw + s1*bw;
  const n = Math.hypot(qx,qy,qz,qw) || 1.0;
  qx/=n; qy/=n; qz/=n; qw/=n;

  const xx = qx*qx, yy = qy*qy, zz = qz*qz;
  const xy = qx*qy, xz = qx*qz, yz = qy*qz;
  const wx = qw*qx, wy = qw*qy, wz = qw*qz;
  // Column-major 3x3 for WebGL
  outMat3[0] = 1 - 2*(yy + zz);
  outMat3[1] = 2*(xy + wz);
  outMat3[2] = 2*(xz - wy);
  outMat3[3] = 2*(xy - wz);
  outMat3[4] = 1 - 2*(xx + zz);
  outMat3[5] = 2*(yz + wx);
  outMat3[6] = 2*(xz + wy);
  outMat3[7] = 2*(yz - wx);
  outMat3[8] = 1 - 2*(xx + yy);
}

function evaluateMotionAt(tSec){
  const nParts = gpuParts.length;
  if(!studies.length){
    for(let i=0;i<nParts;i++){
      gpuParts[i].curDisp[0]=0; gpuParts[i].curDisp[1]=0; gpuParts[i].curDisp[2]=0;
      gpuParts[i].curRot3.set(ID_MAT3);
    }
    return;
  }
  const st = studies[activeStudyIdx];
  const ts = st.times;
  const nf = st.frameCount;
  const clamped = Math.max(0.0, Math.min(st.duration, tSec));

  let k = 0;
  while(k + 1 < nf - 1 && ts[k + 1] < clamped) k++;
  const t0 = ts[k], t1 = ts[Math.min(nf - 1, k + 1)];
  const u = (t1 > t0 + 1e-6) ? Math.max(0.0, Math.min(1.0, (clamped - t0) / (t1 - t0))) : 0.0;
  const kNext = Math.min(nf - 1, k + 1);
  const poses = st.poses;

  for(let pi=0;pi<nParts;pi++){
    const b0 = (k * nParts + pi) * 7;
    const b1 = (kNext * nParts + pi) * 7;
    const gp = gpuParts[pi];
    gp.curDisp[0] = poses[b0]   + (poses[b1]   - poses[b0])   * u;
    gp.curDisp[1] = poses[b0+1] + (poses[b1+1] - poses[b0+1]) * u;
    gp.curDisp[2] = poses[b0+2] + (poses[b1+2] - poses[b0+2]) * u;
    quatSlerpToMat3(
      poses[b0+3], poses[b0+4], poses[b0+5], poses[b0+6],
      poses[b1+3], poses[b1+4], poses[b1+5], poses[b1+6],
      u, gp.curRot3
    );
  }

  // Update Motion UI readout & active stage pill
  const rng = document.getElementById('rngMotion');
  if(rng) rng.value = String(Math.round((clamped / Math.max(0.01, st.duration)) * 1000));
  const lblT = document.getElementById('lblMotionTime');
  if(lblT) lblT.textContent = clamped.toFixed(1) + 's / ' + st.duration.toFixed(1) + 's';
  const stgEl = document.getElementById('lblMotionStage');
  if(stgEl){
    const hit = (st.stages || []).find(s => clamped >= s.t0 - 0.01 && clamped <= s.t1 + 0.01);
    stgEl.textContent = hit ? hit.label : (clamped <= 0.02 ? '零位装态就绪' : ('运行中 · ' + st.name));
  }
}

// Camera & Interaction State (Aspect-Aware Auto-Fit for Mobile Portrait Screens!)
const spanMax = Math.max(SCENE.bbox_mm[0], SCENE.bbox_mm[1], SCENE.bbox_mm[2], 20);
function computeFitDist(){
  const w = Math.max(240, canvas.clientWidth || window.innerWidth || 390);
  const h = Math.max(240, canvas.clientHeight || window.innerHeight || 700);
  const asp = w / h;
  return spanMax * (asp < 1.0 ? Math.min(3.85, 1.78 / Math.max(0.40, asp)) : 1.85);
}
let camYaw = 0.64, camPitch = 0.36, camDist = computeFitDist();
let panX = 0, panY = 0;
let heatMode = 0, xrayOn = false, wireOn = false;
let explodeRatio = 0.0;
let clipOn = false, clipAxis = 'z', clipRatio = 0.15, clipFlip = 1;
let selectedIdx = -1;

function matMul(a, b){
  const o = new Float32Array(16);
  for(let r=0;r<4;r++){
    for(let c=0;c<4;c++){
      o[c*4+r] = a[0*4+r]*b[c*4+0] + a[1*4+r]*b[c*4+1] + a[2*4+r]*b[c*4+2] + a[3*4+r]*b[c*4+3];
    }
  }
  return o;
}
function matPerspective(fov, aspect, near, far){
  const f = 1.0 / Math.tan(fov/2), nf = 1/(near - far);
  return new Float32Array([f/aspect,0,0,0, 0,f,0,0, 0,0,(far+near)*nf,-1, 0,0,(2*far*near)*nf,0]);
}
function matLookAt(eye, target, up){
  let zx=eye[0]-target[0], zy=eye[1]-target[1], zz=eye[2]-target[2];
  let zl=Math.hypot(zx,zy,zz)||1; zx/=zl; zy/=zl; zz/=zl;
  let xx=up[1]*zz-up[2]*zy, xy=up[2]*zx-up[0]*zz, xz=up[0]*zy-up[1]*zx;
  let xl=Math.hypot(xx,xy,xz)||1; xx/=xl; xy/=xl; xz/=xl;
  let yx=zy*xz-zz*xy, yy=zz*xx-zx*xz, yz=zx*xy-zy*xx;
  return new Float32Array([
    xx,yx,zx,0, xy,yy,zy,0, xz,yz,zz,0,
    -(xx*eye[0]+xy*eye[1]+xz*eye[2]),
    -(yx*eye[0]+yy*eye[1]+yz*eye[2]),
    -(zx*eye[0]+zy*eye[1]+zz*eye[2]), 1
  ]);
}

function getCameraBasis(){
  const cp = Math.cos(camPitch), sp = Math.sin(camPitch);
  const cy = Math.cos(camYaw), sy = Math.sin(camYaw);
  const dir = [cp*sy, sp, cp*cy];
  const right = [cy, 0, -sy];
  const up = [-sp*sy, cp, -sp*cy];
  const target = [
    SCENE.center[0] + right[0]*panX + up[0]*panY,
    SCENE.center[1] + right[1]*panX + up[1]*panY,
    SCENE.center[2] + right[2]*panX + up[2]*panY,
  ];
  const eye = [
    target[0] + dir[0]*camDist,
    target[1] + dir[1]*camDist,
    target[2] + dir[2]*camDist,
  ];
  return {eye, target, up, right};
}

function resizeCanvas(){
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if(canvas.width !== Math.floor(w*dpr) || canvas.height !== Math.floor(h*dpr)){
    canvas.width = Math.max(1, Math.floor(w*dpr));
    canvas.height = Math.max(1, Math.floor(h*dpr));
  }
}

function render(){
  resizeCanvas();
  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(0.92, 0.94, 0.965, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);

  const aspect = canvas.width / Math.max(1, canvas.height);
  const {eye, target, up} = getCameraBasis();
  const near = Math.max(0.5, spanMax * 0.008);
  const far = Math.max(1500, spanMax * 25.0);
  const mvp = matMul(matPerspective(0.72, aspect, near, far), matLookAt(eye, target, up));
  gl.uniformMatrix4fv(loc.uMVP, false, mvp);
  gl.uniform1i(loc.uHeatMode, heatMode);

  gl.uniform1i(loc.uClipOn, clipOn ? 1 : 0);
  const axIdx = clipAxis === 'x' ? 0 : (clipAxis === 'y' ? 1 : 2);
  const cn = [0,0,0]; cn[axIdx] = clipFlip;
  const halfSpan = Math.max(5, (SCENE.bmax[axIdx] - SCENE.bmin[axIdx]) * (0.6 + explodeRatio * 0.9));
  const limitVal = (SCENE.center[axIdx] + clipRatio * halfSpan) * clipFlip;
  gl.uniform3fv(loc.uClipNormal, cn);
  gl.uniform1f(loc.uClipLimit, limitVal);

  const isTransparentPass = xrayOn || heatMode === 4;

  function drawPart(gp, idx, alpha, wirePass){
    const totDisp = [
      gp.curDisp[0] + gp.explodeVec[0] * explodeRatio,
      gp.curDisp[1] + gp.explodeVec[1] * explodeRatio,
      gp.curDisp[2] + gp.explodeVec[2] * explodeRatio,
    ];
    gl.uniformMatrix3fv(loc.uRot3, false, gp.curRot3);
    gl.uniform3fv(loc.uPartCenter, gp.meta.center);
    gl.uniform3fv(loc.uPartDisp, totDisp);
    gl.uniform3fv(loc.uBaseColor, gp.meta.rgb);
    gl.uniform1f(loc.uAlpha, alpha);
    gl.uniform1i(loc.uSelected, idx === selectedIdx ? 1 : 0);
    gl.uniform1i(loc.uIsClash, gp.meta.clash ? 1 : 0);
    gl.uniform1i(loc.uWirePass, wirePass ? 1 : 0);

    if(wirePass){
      gl.bindBuffer(gl.ARRAY_BUFFER, gp.wireBuf);
      gl.enableVertexAttribArray(loc.aPos);
      gl.vertexAttribPointer(loc.aPos, 3, gl.FLOAT, false, 0, 0);
      gl.disableVertexAttribArray(loc.aNormal);
      gl.disableVertexAttribArray(loc.aFlag);
      gl.drawArrays(gl.LINES, 0, gp.wireCount);
      return;
    }

    gl.bindBuffer(gl.ARRAY_BUFFER, gp.posBuf);
    gl.enableVertexAttribArray(loc.aPos);
    gl.vertexAttribPointer(loc.aPos, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, gp.nrmBuf);
    gl.enableVertexAttribArray(loc.aNormal);
    gl.vertexAttribPointer(loc.aNormal, 3, gl.FLOAT, false, 0, 0);

    gl.bindBuffer(gl.ARRAY_BUFFER, gp.flgBuf);
    gl.enableVertexAttribArray(loc.aFlag);
    gl.vertexAttribPointer(loc.aFlag, 3, gl.FLOAT, false, 0, 0);

    gl.drawArrays(gl.TRIANGLES, 0, gp.vertCount);
  }

  gl.disable(gl.BLEND);
  gl.depthMask(true);
  gpuParts.forEach((gp, idx) => {
    if(!gp.visible) return;
    if(heatMode === 4 && gp.meta.clash){
      drawPart(gp, idx, 1.0, false);
    } else if(!isTransparentPass){
      drawPart(gp, idx, 1.0, false);
    }
  });

  if(isTransparentPass){
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    gpuParts.forEach((gp, idx) => {
      if(!gp.visible) return;
      if(heatMode === 4 && gp.meta.clash) return;
      drawPart(gp, idx, heatMode === 4 ? 0.24 : 0.42, false);
    });
    gl.depthMask(true);
    gl.disable(gl.BLEND);
  }

  if(wireOn){
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gpuParts.forEach((gp, idx) => {
      if(gp.visible) drawPart(gp, idx, 0.24, true);
    });
    gl.disable(gl.BLEND);
  }

  // Draw 3D Explosion Axis Guide Lines when exploded (either via slider or explode study)
  const showLines = document.getElementById('chkExpLines')?.checked;
  if(showLines && gpuParts.length > 1){
    const segs = [];
    for(let i=0;i<gpuParts.length;i++){
      const gp = gpuParts[i];
      if(!gp.visible) continue;
      const dx = gp.curDisp[0] + gp.explodeVec[0] * explodeRatio;
      const dy = gp.curDisp[1] + gp.explodeVec[1] * explodeRatio;
      const dz = gp.curDisp[2] + gp.explodeVec[2] * explodeRatio;
      // Only draw guide trace if pure translation explosion (>3mm) without joint rotation
      const isPureTrans = Math.abs(gp.curRot3[0]-1) < 1e-3 && Math.abs(gp.curRot3[4]-1) < 1e-3 && Math.abs(gp.curRot3[8]-1) < 1e-3;
      if((explodeRatio > 0.02 || isPureTrans) && Math.hypot(dx,dy,dz) > 3.0){
        const c = gp.meta.center;
        segs.push(c[0], c[1], c[2], c[0]+dx, c[1]+dy, c[2]+dz);
      }
    }
    if(segs.length > 0){
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniformMatrix3fv(loc.uRot3, false, ID_MAT3);
      gl.uniform3fv(loc.uPartCenter, ZERO_VEC3);
      gl.uniform3fv(loc.uPartDisp, ZERO_VEC3);
      gl.uniform1i(loc.uWirePass, 2);
      gl.bindBuffer(gl.ARRAY_BUFFER, leaderBuf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(segs), gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(loc.aPos);
      gl.vertexAttribPointer(loc.aPos, 3, gl.FLOAT, false, 0, 0);
      gl.disableVertexAttribArray(loc.aNormal);
      gl.disableVertexAttribArray(loc.aFlag);
      gl.drawArrays(gl.LINES, 0, segs.length / 3);
      gl.disable(gl.BLEND);
    }
  }
}

// Unified Desktop Mouse + WeChat/QQ Mobile 1-Finger Orbit & 2-Finger Pinch-Zoom/Pan
const activePtrs = new Map();
let lastPinchDist = 0, lastMidX = 0, lastMidY = 0;
let singleBtn = 0, singleMovedPx = 0, downClientX = 0, downClientY = 0;

canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('pointerdown', e => {
  activePtrs.set(e.pointerId, {x: e.clientX, y: e.clientY});
  try { canvas.setPointerCapture(e.pointerId); } catch(_){}
  if(activePtrs.size === 1){
    singleBtn = e.button;
    singleMovedPx = 0;
    downClientX = e.clientX;
    downClientY = e.clientY;
  } else if(activePtrs.size === 2){
    const pts = [...activePtrs.values()];
    lastPinchDist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y) || 1;
    lastMidX = 0.5 * (pts[0].x + pts[1].x);
    lastMidY = 0.5 * (pts[0].y + pts[1].y);
    singleMovedPx = 999;
  }
});
canvas.addEventListener('pointermove', e => {
  if(!activePtrs.has(e.pointerId)) return;
  const prev = activePtrs.get(e.pointerId);
  const cur = {x: e.clientX, y: e.clientY};
  activePtrs.set(e.pointerId, cur);

  if(activePtrs.size === 1){
    const dx = cur.x - prev.x, dy = cur.y - prev.y;
    singleMovedPx += Math.abs(dx) + Math.abs(dy);
    if(singleBtn === 2 || e.shiftKey){
      const scale = camDist * 0.0014;
      panX -= dx * scale;
      panY += dy * scale;
    } else {
      camYaw -= dx * 0.0075;
      camPitch = Math.max(-1.50, Math.min(1.50, camPitch + dy * 0.0075));
    }
    requestAnimationFrame(render);
  } else if(activePtrs.size >= 2){
    const pts = [...activePtrs.values()];
    const dist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y) || 1;
    const midX = 0.5 * (pts[0].x + pts[1].x);
    const midY = 0.5 * (pts[0].y + pts[1].y);
    if(lastPinchDist > 0){
      const ratio = lastPinchDist / dist;
      camDist = Math.max(spanMax * 0.22, Math.min(spanMax * 10.0, camDist * ratio));
      const scale = camDist * 0.0015;
      panX -= (midX - lastMidX) * scale;
      panY += (midY - lastMidY) * scale;
    }
    lastPinchDist = dist;
    lastMidX = midX;
    lastMidY = midY;
    requestAnimationFrame(render);
  }
});
function onPtrEnd(e){
  activePtrs.delete(e.pointerId);
  if(activePtrs.size < 2) lastPinchDist = 0;
  if(activePtrs.size === 0 && singleMovedPx < 6 && singleBtn === 0){
    pickPartAt(downClientX, downClientY);
  }
}
canvas.addEventListener('pointerup', onPtrEnd);
canvas.addEventListener('pointercancel', onPtrEnd);
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  camDist = Math.max(spanMax * 0.22, Math.min(spanMax * 10.0, camDist * (e.deltaY > 0 ? 1.11 : 0.90)));
  requestAnimationFrame(render);
}, {passive:false});
window.addEventListener('resize', () => requestAnimationFrame(render));

function stepZoom(mult){
  camDist = Math.max(spanMax * 0.22, Math.min(spanMax * 10.0, camDist * mult));
  requestAnimationFrame(render);
}

// Motion- & Explosion-Aware Ray-OBB Part Picking
function pickPartAt(clientX, clientY){
  const rect = canvas.getBoundingClientRect();
  const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
  const ndcY = 1 - ((clientY - rect.top) / rect.height) * 2;
  const aspect = rect.width / Math.max(1, rect.height);
  const tanHalf = Math.tan(0.36);
  const {eye, target, up, right} = getCameraBasis();
  let fx=target[0]-eye[0], fy=target[1]-eye[1], fz=target[2]-eye[2];
  const fl=Math.hypot(fx,fy,fz)||1; fx/=fl; fy/=fl; fz/=fl;
  let rx = fx + right[0]*ndcX*aspect*tanHalf + up[0]*ndcY*tanHalf;
  let ry = fy + right[1]*ndcX*aspect*tanHalf + up[1]*ndcY*tanHalf;
  let rz = fz + right[2]*ndcX*aspect*tanHalf + up[2]*ndcY*tanHalf;
  const rl=Math.hypot(rx,ry,rz)||1; rx/=rl; ry/=rl; rz/=rl;

  let bestIdx = -1, bestT = 1e18;
  gpuParts.forEach((gp, idx) => {
    if(!gp.visible) return;
    const c = gp.meta.center;
    const wc = [
      c[0] + gp.curDisp[0] + gp.explodeVec[0]*explodeRatio,
      c[1] + gp.curDisp[1] + gp.explodeVec[1]*explodeRatio,
      c[2] + gp.curDisp[2] + gp.explodeVec[2]*explodeRatio,
    ];
    // Transform ray into part's rotated frame via R^T
    const R = gp.curRot3;
    const ox = eye[0] - wc[0], oy = eye[1] - wc[1], oz = eye[2] - wc[2];
    const lo = [
      c[0] + (R[0]*ox + R[1]*oy + R[2]*oz),
      c[1] + (R[3]*ox + R[4]*oy + R[5]*oz),
      c[2] + (R[6]*ox + R[7]*oy + R[8]*oz),
    ];
    const ld = [
      R[0]*rx + R[1]*ry + R[2]*rz,
      R[3]*rx + R[4]*ry + R[5]*rz,
      R[6]*rx + R[7]*ry + R[8]*rz,
    ];
    let tmin = -1e18, tmax = 1e18;
    for(let a=0;a<3;a++){
      const b0 = gp.meta.bmin[a], b1 = gp.meta.bmax[a];
      if(Math.abs(ld[a]) < 1e-7){
        if(lo[a] < b0 || lo[a] > b1) return;
      } else {
        let t1 = (b0 - lo[a]) / ld[a], t2 = (b1 - lo[a]) / ld[a];
        if(t1 > t2){ const tmp=t1; t1=t2; t2=tmp; }
        tmin = Math.max(tmin, t1); tmax = Math.min(tmax, t2);
      }
    }
    if(tmax >= Math.max(0, tmin) && tmin < bestT){
      bestT = tmin; bestIdx = idx;
    }
  });
  selectPart(bestIdx);
}

// Motion Study Playback Loop
function selectMotionStudy(idx){
  if(idx < 0 || idx >= studies.length) return;
  activeStudyIdx = idx;
  motionTime = 0.0;
  document.querySelectorAll('#studyTabBtns .btn').forEach((b, i) => b.classList.toggle('active', i === idx));
  evaluateMotionAt(0.0);
  requestAnimationFrame(render);
}

function motionTick(ts){
  if(!motionPlaying) return;
  if(!lastRafTs) lastRafTs = ts;
  const dt = Math.min(0.1, (ts - lastRafTs) / 1000.0);
  lastRafTs = ts;
  const st = studies[activeStudyIdx];
  if(!st){ motionPlaying = false; return; }
  motionTime += dt * motionSpeed;
  if(motionTime >= st.duration){
    motionTime = 0.0; // Seamless cyclic loop
  }
  evaluateMotionAt(motionTime);
  render();
  requestAnimationFrame(motionTick);
}

function toggleMotionPlay(){
  if(!studies.length) return;
  motionPlaying = !motionPlaying;
  lastRafTs = 0;
  const btn = document.getElementById('btnPlayMotion');
  btn.textContent = motionPlaying ? '⏸ 暂停算例' : '▶ 播放算例';
  if(motionPlaying){
    // Auto-collapse static explode slider when running native Explode Motion Study so they don't double-add
    if(studies[activeStudyIdx].name.includes('爆炸') && explodeRatio > 0.01){
      setExplodeRatioImmediate(0);
    }
    requestAnimationFrame(motionTick);
  }
}

function onMotionScrub(val){
  if(!studies.length) return;
  if(motionPlaying){
    motionPlaying = false;
    document.getElementById('btnPlayMotion').textContent = '▶ 播放算例';
  }
  const st = studies[activeStudyIdx];
  motionTime = (parseFloat(val) / 1000.0) * st.duration;
  evaluateMotionAt(motionTime);
  requestAnimationFrame(render);
}

function resetMotionZero(){
  motionPlaying = false;
  const btn = document.getElementById('btnPlayMotion');
  if(btn) btn.textContent = '▶ 播放算例';
  motionTime = 0.0;
  evaluateMotionAt(0.0);
  requestAnimationFrame(render);
}

function cycleMotionSpeed(){
  const speeds = [0.5, 1.0, 2.0];
  const idx = (speeds.indexOf(motionSpeed) + 1) % speeds.length;
  motionSpeed = speeds[idx];
  document.getElementById('btnSpeed').textContent = motionSpeed.toFixed(1) + '×';
}

// Smooth Animated 1-Click Exploded View Toggle + Manual Slider
function setExplodeRatioImmediate(pct){
  explodeRatio = pct / 100.0;
  document.getElementById('rngExplode').value = String(Math.round(pct));
  document.getElementById('lblExplode').textContent = Math.round(pct) + '%';
  const b = document.getElementById('btnExplodeAnim');
  if(b) b.textContent = pct > 50 ? '🧲 收拢装配' : '💥 爆炸视图';
}

function onExplodeInput(v){
  if(explodeAnimId){ cancelAnimationFrame(explodeAnimId); explodeAnimId = 0; }
  setExplodeRatioImmediate(parseFloat(v));
  requestAnimationFrame(render);
}

function toggleExplodeAnim(){
  if(explodeAnimId){ cancelAnimationFrame(explodeAnimId); explodeAnimId = 0; }
  // If native Explode Motion Study is currently mid-explode, reset it so static Exploded View is crisp
  if(studies.length && studies[activeStudyIdx].name.includes('爆炸') && motionTime > 0.01){
    resetMotionZero();
  }
  const startPct = explodeRatio * 100.0;
  const targetPct = startPct > 45.0 ? 0.0 : 100.0;
  const tStart = performance.now();
  const durMs = 820.0;

  function stepExp(now){
    const u = Math.min(1.0, (now - tStart) / durMs);
    const ease = 1.0 - Math.pow(1.0 - u, 3);
    const cur = startPct + (targetPct - startPct) * ease;
    setExplodeRatioImmediate(cur);
    render();
    if(u < 1.0){
      explodeAnimId = requestAnimationFrame(stepExp);
    } else {
      explodeAnimId = 0;
    }
  }
  explodeAnimId = requestAnimationFrame(stepExp);
}

function toggleMobileSidebar(){
  const sb = document.getElementById('sidebarPanel');
  const collapsed = sb.classList.toggle('collapsed');
  document.getElementById('btnMobSb').textContent = collapsed ? '📋 BOM清单 ▴' : '📋 收起清单 ▾';
  setTimeout(() => requestAnimationFrame(render), 220);
}

// UI Controls
function setHeatMode(m){
  heatMode = m;
  document.querySelectorAll('.mode-bar .btn').forEach(b => {
    const bm = parseInt(b.getAttribute('data-mode'), 10);
    b.classList.remove('active', 'heat-active', 'clash-active');
    if(bm === m){
      b.classList.add(m === 0 ? 'active' : (m === 4 ? 'clash-active' : 'heat-active'));
    }
  });
  const leg = document.getElementById('legendBox');
  const s = SCENE.summary;
  if(m === 0){
    leg.innerHTML = '<b>🎨 实体材质 & 算例模式</b>：支持播放 SolidWorks 原生「运动算例」与「爆炸视图」，单指旋转、双指缩放、点击任意零件查看 BOM 规格。';
  } else if(m === 1){
    leg.innerHTML = '<b>🖨️ 3D打印 · 悬空支撑热力图</b>：<span class="dot" style="background:#e11d48"></span>严重悬空(&lt;30°) <span class="dot" style="background:#f59e0b"></span>中度悬空(30°~45°) · 悬空面积占比 <b>' + s.overhang_pct + '%</b>。';
  } else if(m === 2){
    leg.innerHTML = '<b>🔬 3D打印 · 薄壁脆断热力图</b>：<span class="dot" style="background:#dc2626"></span>极薄壁(&lt;0.85mm) <span class="dot" style="background:#eab308"></span>偏薄壁(0.85~1.5mm) · 最薄处 <b>' + (s.min_wall_mm || '-') + ' mm</b>。';
  } else if(m === 3){
    leg.innerHTML = '<b>⚙️ CNC机加 · 内直角死角</b>：<span class="dot" style="background:#db2777"></span>内凹 ~90° 尖角（检出 <b>' + s.cnc_sharp_edge_count + ' 处</b>）。';
  } else if(m === 4){
    leg.innerHTML = '<b>💥 装配穿模干涉透视</b>：干涉零件标红，其余自动半透明 X-Ray 透视。';
  }
  requestAnimationFrame(render);
}

function setView(v){
  panX = 0; panY = 0; camDist = computeFitDist();
  if(v === 'iso'){ camYaw = 0.64; camPitch = 0.36; }
  else if(v === 'front'){ camYaw = 0.0; camPitch = 0.0; }
  else if(v === 'top'){ camYaw = 0.0; camPitch = 1.49; }
  else if(v === 'right'){ camYaw = 1.5708; camPitch = 0.0; }
  requestAnimationFrame(render);
}
function toggleXray(){
  xrayOn = !xrayOn;
  document.getElementById('btnXray').classList.toggle('active', xrayOn);
  requestAnimationFrame(render);
}
function toggleWire(){
  wireOn = !wireOn;
  document.getElementById('btnWire').classList.toggle('active', wireOn);
  requestAnimationFrame(render);
}
function onClipToggle(){
  clipOn = document.getElementById('chkClip').checked;
  requestAnimationFrame(render);
}
function onClipChange(){
  clipAxis = document.getElementById('selClipAxis').value;
  clipRatio = parseFloat(document.getElementById('rngClip').value) / 100.0;
  if(!clipOn){
    clipOn = true;
    document.getElementById('chkClip').checked = true;
  }
  requestAnimationFrame(render);
}

function selectPart(idx){
  selectedIdx = (selectedIdx === idx) ? -1 : idx;
  document.querySelectorAll('.part-card').forEach((el, i) => el.classList.toggle('sel', i === selectedIdx));
  if(selectedIdx >= 0){
    const cards = document.querySelectorAll('.part-card');
    if(cards[selectedIdx]) cards[selectedIdx].scrollIntoView({block:'nearest', behavior:'smooth'});
  }
  requestAnimationFrame(render);
}
function togglePartVis(e, idx){
  e.stopPropagation();
  gpuParts[idx].visible = !gpuParts[idx].visible;
  renderBomList();
  requestAnimationFrame(render);
}
function isolatePart(e, idx){
  e.stopPropagation();
  const onlyThis = gpuParts.every((gp, i) => (i === idx ? gp.visible : !gp.visible));
  gpuParts.forEach((gp, i) => { gp.visible = onlyThis ? true : (i === idx); });
  selectedIdx = onlyThis ? -1 : idx;
  renderBomList();
  requestAnimationFrame(render);
}
function showAllParts(){
  gpuParts.forEach(gp => gp.visible = true);
  selectedIdx = -1;
  renderBomList();
  requestAnimationFrame(render);
}

function renderBomList(){
  const box = document.getElementById('partListBox');
  box.innerHTML = gpuParts.map((gp, idx) => {
    const m = gp.meta;
    const hex = 'rgb(' + m.rgb.map(c=>Math.round(c*255)).join(',') + ')';
    const cls = ['part-card', idx===selectedIdx?'sel':'', !gp.visible?'hidden-part':'', m.clash?'clash-part':''].filter(Boolean).join(' ');
    return `<div class="${cls}" onclick="selectPart(${idx})">
      <div class="pc-top">
        <div style="display:flex;align-items:center;gap:6px;min-width:0">
          <span class="swatch" style="background:${hex}"></span>
          <span class="pc-name" title="${m.name}">${m.clash?'💥 ':''}${m.name}</span>
        </div>
        <div style="display:flex;gap:4px;flex-shrink:0">
          <button class="eye-btn" onclick="isolatePart(event,${idx})" title="仅看此件">仅看</button>
          <button class="eye-btn" onclick="togglePartVis(event,${idx})">${gp.visible?'显':'隐'}</button>
        </div>
      </div>
      <div class="pc-sub">
        <span>${m.material}</span>
        <span>${m.bbox_mm[0]}×${m.bbox_mm[1]}×${m.bbox_mm[2]}mm · ${m.mass_g}g</span>
      </div>
    </div>`;
  }).join('');
}

(function init(){
  if(window.innerWidth > 860){
    document.getElementById('sidebarPanel').classList.remove('collapsed');
  }
  const s = SCENE.summary;
  document.getElementById('hudTitle').textContent = SCENE.title;
  document.getElementById('sbDocTitle').textContent = SCENE.title;
  document.getElementById('sbMeta').textContent = SCENE.sw_version + ' · ' + s.total_triangles + ' 面 · ' + SCENE.generated_at;
  document.getElementById('kpiBbox').textContent = s.scene_bbox_mm.join(' × ');
  document.getElementById('kpiMass').textContent = s.total_mass_g + ' g (' + s.total_instances + ' 件)';
  document.getElementById('kpiMotionExp').textContent = studies.length + ' 个算例 / ' + (SCENE.has_native_explode ? '原生28步爆炸' : '径向爆炸');
  document.getElementById('kpiMotionExp').className = 'good';

  const wcEl = document.getElementById('kpiWallCnc');
  wcEl.textContent = (s.min_wall_mm ? s.min_wall_mm + 'mm' : '-') + ' / ' + s.cnc_sharp_edge_count + '处';
  wcEl.className = (s.min_wall_mm > 0 && s.min_wall_mm < 0.85) ? 'bad' : (s.cnc_sharp_edge_count > 0 ? 'warn' : 'good');

  document.getElementById('lblBomCount').textContent = '组件清单 (' + s.total_instances + ')';
  if(s.total_instances <= 1){
    document.getElementById('explodeRow').style.display = 'none';
  }
  if(studies.length > 0){
    document.getElementById('motionBox').style.display = 'flex';
    const tabBox = document.getElementById('studyTabBtns');
    tabBox.innerHTML = studies.map((st, idx) =>
      `<button class="btn ${idx===0?'active':''}" onclick="selectMotionStudy(${idx})">🎬 ${st.name} (${st.duration}s)</button>`
    ).join('');
    // Default to kinematic motor study first if multiple studies exist
    const kinIdx = studies.findIndex(st => !st.name.includes('爆炸'));
    selectMotionStudy(kinIdx >= 0 ? kinIdx : 0);
  }
  const hasClash = SCENE.parts.some(p => p.clash);
  if(hasClash){
    document.getElementById('btnClashMode').style.display = 'inline-block';
  }
  camDist = computeFitDist();
  renderBomList();
  render();
})();
</script>
</body>
</html>
"""
