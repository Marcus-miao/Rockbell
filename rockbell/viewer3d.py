"""Single-File 100% Offline Interactive WebGL 3D Showroom Generator (`rockbell/viewer3d.py`).

Packs multi-component 3D meshes + per-triangle Manufacturing DFM Heatmap flags
(Overhang >45°, Ray-Cast Thin Wall <0.85mm, CNC Sharp Internal 90° Corners, Assembly Clash Highlight)
into ONE self-contained `.html` file with ZERO external CDN links.
Anyone on Windows / macOS / mobile can double-click to orbit, section-clip, explode-assembly, and inspect BOM!
"""

import base64
import datetime
import json
import struct
from typing import Any, Dict, List, Optional

from .mesh_dfm import (
    Tri3,
    _tri_normal_and_area,
    analyze_part_mesh_dfm,
    cap_visual_triangles,
    compute_mesh_bounds,
)


def _hex_to_rgb01(h: str) -> List[float]:
    s = (h or "#64748b").lstrip("#")
    if len(s) != 6:
        return [0.45, 0.52, 0.62]
    return [round(int(s[0:2], 16) / 255.0, 3), round(int(s[2:4], 16) / 255.0, 3), round(int(s[4:6], 16) / 255.0, 3)]


def pack_component_binary_payload(tris: List[Tri3], dfm: Dict[str, Any]) -> Dict[str, Any]:
    """Pack triangle vertices (Float32 x 9), normals (Float32 x 3), and DFM flags (Uint8 x 4)
    into compact base64 binary blobs for instant zero-parse TypedArray hydration in WebGL."""
    n = len(tris)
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


def build_interactive_3d_html(
    doc_title: str,
    sw_version_label: str,
    scene_items: List[Dict[str, Any]],
    interferences: Optional[List[Dict[str, Any]]] = None,
    max_total_tris: int = 56000,
) -> Dict[str, Any]:
    """Build a standalone, zero-CDN interactive WebGL 3D HTML document + aggregated DFM summary."""
    n_items = max(1, len(scene_items))
    per_item_cap = max(1800, max_total_tris // n_items)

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

    for idx, item in enumerate(scene_items):
        raw_tris: List[Tri3] = item.get("tris") or []
        if not raw_tris:
            continue
        vis_tris = cap_visual_triangles(raw_tris, max_tris=per_item_cap)
        dfm = analyze_part_mesh_dfm(vis_tris)
        blobs = pack_component_binary_payload(vis_tris, dfm)

        bmin, bmax = compute_mesh_bounds(vis_tris)
        all_xmin = min(all_xmin, bmin[0])
        all_ymin = min(all_ymin, bmin[1])
        all_zmin = min(all_zmin, bmin[2])
        all_xmax = max(all_xmax, bmax[0])
        all_ymax = max(all_ymax, bmax[1])
        all_zmax = max(all_zmax, bmax[2])

        cx = 0.5 * (bmin[0] + bmax[0])
        cy = 0.5 * (bmin[1] + bmax[1])
        cz = 0.5 * (bmin[2] + bmax[2])

        comp = item.get("comp") or {}
        props = comp.get("properties") or {}
        pid = str(item.get("part_id") or f"part_{idx+1:02d}")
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

        packed_parts.append({
            "idx": len(packed_parts),
            "instance_id": item.get("instance_id") or f"{pid}#{idx+1}",
            "part_id": pid,
            "name": item.get("name") or comp.get("file_name") or f"组件_{idx+1}",
            "part_no": props.get("图号") or "-",
            "material": comp.get("material") or "未设材质",
            "process": props.get("工艺") or ("钣金折弯" if comp.get("is_sheet_metal") else "常规加工"),
            "mass_g": round(unit_m, 2),
            "bbox_mm": dfm["bbox_mm"],
            "center": [round(cx, 3), round(cy, 3), round(cz, 3)],
            "bmin": [round(bmin[0], 3), round(bmin[1], 3), round(bmin[2], 3)],
            "bmax": [round(bmax[0], 3), round(bmax[1], 3), round(bmax[2], 3)],
            "rgb": _hex_to_rgb01(item.get("color") or "#64748b"),
            "clash": bool(item.get("clash", False)),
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
            "summary": dfm_summary,
            "interferences": interferences or [],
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
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Rockbell 3D 离线交互展厅 — __ROCKBELL_DOC_TITLE__</title>
<style>
:root{
  --bg:#f4f5f7;--panel:#ffffff;--ink:#0f172a;--muted:#64748b;--line:#cbd5e1;
  --accent:#ea580c;--accent-soft:#fff7ed;--ok:#059669;--warn:#d97706;--err:#dc2626;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;background:var(--bg);color:var(--ink)}
.shell{display:grid;grid-template-columns:1fr 330px;width:100%;height:100%}
@media(max-width:860px){.shell{grid-template-columns:1fr;grid-template-rows:1fr 270px}}
.stage{position:relative;width:100%;height:100%;background:radial-gradient(circle at 50% 42%,#ffffff 0%,#e9edf2 68%,#dce2ea 100%);overflow:hidden}
canvas{display:block;width:100%;height:100%;cursor:grab;touch-action:none}
canvas:active{cursor:grabbing}
.hud-top{position:absolute;top:12px;left:12px;right:12px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;pointer-events:none}
.brand-pill{pointer-events:auto;background:rgba(255,255,255,.93);border:1px solid var(--line);border-radius:8px;padding:7px 12px;box-shadow:0 4px 14px rgba(15,23,42,.06);display:flex;align-items:center;gap:9px}
.brand-dot{width:10px;height:10px;border-radius:2px;background:var(--accent)}
.brand-title{font-weight:700;font-size:13px}
.brand-sub{font-size:11px;color:var(--muted)}
.mode-bar{pointer-events:auto;display:flex;flex-wrap:wrap;gap:5px;background:rgba(255,255,255,.94);border:1px solid var(--line);border-radius:8px;padding:5px;box-shadow:0 4px 14px rgba(15,23,42,.06)}
.btn{border:1px solid var(--line);background:#fff;color:var(--ink);font-size:11.5px;font-weight:600;padding:5px 9px;border-radius:5px;cursor:pointer;transition:.12s}
.btn:hover{border-color:#94a3b8;background:#f8fafc}
.btn.active{background:var(--ink);color:#fff;border-color:var(--ink)}
.btn.heat-active{background:var(--accent);color:#fff;border-color:var(--accent)}
.btn.clash-active{background:var(--err);color:#fff;border-color:var(--err)}
.hud-bottom{position:absolute;bottom:12px;left:12px;right:12px;display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;justify-content:space-between;pointer-events:none}
.ctrl-dock{pointer-events:auto;background:rgba(255,255,255,.94);border:1px solid var(--line);border-radius:9px;padding:9px 12px;box-shadow:0 6px 20px rgba(15,23,42,.08);display:flex;flex-direction:column;gap:7px;min-width:290px;max-width:520px}
.slider-row{display:flex;align-items:center;gap:8px;font-size:11.5px}
.slider-row label{font-weight:700;min-width:66px;color:#334155}
.slider-row input[type=range]{flex:1;accent-color:var(--accent);cursor:pointer}
.legend-box{pointer-events:auto;background:rgba(15,23,42,.88);color:#f8fafc;border-radius:8px;padding:8px 12px;font-size:11.5px;max-width:340px;line-height:1.45}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:4px;vertical-align:middle}
.sidebar{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;height:100%;overflow:hidden}
.sb-head{padding:12px 14px;border-bottom:1px solid var(--line);background:#f8fafc}
.sb-head h2{margin:0;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sb-meta{font-size:11px;color:var(--muted);margin-top:3px}
.kpi-grid{display:grid;grid-template-columns:1fr 1fr;gap:7px;padding:10px 14px;border-bottom:1px solid var(--line);background:#fff}
.kpi{border:1px solid #e2e8f0;border-radius:6px;padding:6px 8px;background:#f8fafc}
.kpi span{display:block;font-size:10.5px;color:var(--muted)}
.kpi b{font-size:13px;color:var(--ink)}
.kpi b.bad{color:var(--err)} .kpi b.warn{color:var(--warn)} .kpi b.good{color:var(--ok)}
.part-list{flex:1;overflow-y:auto;padding:8px 10px;display:flex;flex-direction:column;gap:5px}
.part-card{border:1px solid #e2e8f0;border-radius:7px;padding:7px 9px;background:#fff;cursor:pointer;transition:.12s;display:flex;flex-direction:column;gap:3px}
.part-card:hover{border-color:#94a3b8;background:#f8fafc}
.part-card.sel{border-color:var(--accent);background:var(--accent-soft);box-shadow:0 0 0 1px var(--accent)}
.part-card.hidden-part{opacity:.42}
.part-card.clash-part{border-left:4px solid var(--err)}
.pc-top{display:flex;align-items:center;justify-content:space-between;gap:6px}
.pc-name{font-size:12px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.swatch{width:11px;height:11px;border-radius:3px;flex-shrink:0;border:1px solid rgba(0,0,0,.15)}
.pc-sub{font-size:10.5px;color:var(--muted);display:flex;justify-content:space-between}
.eye-btn{border:1px solid #cbd5e1;background:#fff;border-radius:4px;font-size:10.5px;padding:1px 6px;cursor:pointer}
.sb-foot{padding:8px 12px;border-top:1px solid var(--line);font-size:10.5px;color:var(--muted);background:#f8fafc;display:flex;justify-content:space-between;align-items:center}
</style>
</head>
<body>
<div class="shell">
  <div class="stage" id="stageWrap">
    <canvas id="glCanvas"></canvas>

    <div class="hud-top">
      <div class="brand-pill">
        <span class="brand-dot"></span>
        <div>
          <div class="brand-title" id="hudTitle">Rockbell 3D 离线展厅</div>
          <div class="brand-sub" id="hudSub">左键旋转 · 右键平移 · 滚轮缩放 · 点击零件拾取 · 100% 离线免装 SW</div>
        </div>
      </div>

      <div class="mode-bar">
        <button class="btn active" data-mode="0" onclick="setHeatMode(0)">🎨 材质原色</button>
        <button class="btn" data-mode="1" onclick="setHeatMode(1)">🖨️ 悬空支撑热力</button>
        <button class="btn" data-mode="2" onclick="setHeatMode(2)">🔬 薄壁脆断热力</button>
        <button class="btn" data-mode="3" onclick="setHeatMode(3)">⚙️ CNC内直角死角</button>
        <button class="btn" id="btnClashMode" data-mode="4" onclick="setHeatMode(4)" style="display:none">💥 穿模干涉透视</button>
      </div>
    </div>

    <div class="hud-bottom">
      <div class="ctrl-dock">
        <div style="display:flex;gap:5px;flex-wrap:wrap">
          <button class="btn" onclick="setView('iso')">等轴测</button>
          <button class="btn" onclick="setView('front')">主视</button>
          <button class="btn" onclick="setView('top')">俯视</button>
          <button class="btn" onclick="setView('right')">右视</button>
          <button class="btn" id="btnXray" onclick="toggleXray()">半透明透视</button>
          <button class="btn" id="btnWire" onclick="toggleWire()">网格线</button>
        </div>
        <div class="slider-row" id="explodeRow">
          <label>💥 爆炸拆解</label>
          <input type="range" id="rngExplode" min="0" max="100" value="0" oninput="onExplodeInput(this.value)">
          <span id="lblExplode" style="min-width:34px;text-align:right">0%</span>
        </div>
        <div class="slider-row">
          <label><input type="checkbox" id="chkClip" onchange="onClipToggle()"> ✂️ 剖切</label>
          <select id="selClipAxis" onchange="onClipChange()" style="font-size:11px;padding:2px 4px;border-radius:4px;border:1px solid #cbd5e1">
            <option value="x">X 轴剖面</option>
            <option value="y">Y 轴剖面</option>
            <option value="z" selected>Z 轴剖面</option>
          </select>
          <input type="range" id="rngClip" min="-100" max="100" value="15" oninput="onClipChange()">
          <button class="btn" style="padding:2px 6px" onclick="flipClipDir()" title="翻转剖切方向">⇄</button>
        </div>
      </div>

      <div class="legend-box" id="legendBox">
        <b>🎨 实体材质模式</b>：展示零件外观与装配空间关系，可拖动左侧「剖切」观察内部孔槽或拖动「爆炸拆解」查看整机结构。
      </div>
    </div>
  </div>

  <aside class="sidebar">
    <div class="sb-head">
      <h2 id="sbDocTitle">-</h2>
      <div class="sb-meta" id="sbMeta">-</div>
    </div>
    <div class="kpi-grid">
      <div class="kpi"><span>外包络尺寸 (mm)</span><b id="kpiBbox">-</b></div>
      <div class="kpi"><span>预估质量 / 组件</span><b id="kpiMass">-</b></div>
      <div class="kpi"><span>3D打印 &gt;45° 悬空率</span><b id="kpiOverhang">-</b></div>
      <div class="kpi"><span>最薄壁厚 / CNC内死角</span><b id="kpiWallCnc">-</b></div>
    </div>
    <div style="padding:7px 12px 3px;display:flex;justify-content:space-between;align-items:center;font-size:11.5px;font-weight:700;color:#334155">
      <span id="lblBomCount">组件与 BOM 清单</span>
      <button class="btn" style="padding:2px 7px;font-size:10.5px" onclick="showAllParts()">全部显示</button>
    </div>
    <div class="part-list" id="partListBox"></div>
    <div class="sb-foot">
      <span>Generated by Rockbell Studio</span>
      <span>WebGL · Offline Ready</span>
    </div>
  </aside>
</div>

<script>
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
uniform vec3 uOffset;
varying vec3 vNormal;
varying vec3 vWorldPos;
varying vec3 vFlag;
void main(){
  vec3 wp = aPos + uOffset;
  vWorldPos = wp;
  vNormal = aNormal;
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
    gl_FragColor = vec4(0.08, 0.12, 0.20, 0.26);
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
    col = mix(col, vec3(1.0, 0.52, 0.08), 0.38);
  }
  if(backFace && uClipOn == 1){
    col = mix(col, vec3(0.92, 0.36, 0.05), 0.55);
  }

  vec3 l1 = normalize(vec3(0.55, 0.78, 0.62));
  vec3 l2 = normalize(vec3(-0.60, -0.35, -0.50));
  float diff = max(dot(n, l1), 0.0) * 0.64 + max(dot(n, l2), 0.0) * 0.22;
  vec3 lit = col * (0.36 + diff);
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
  uOffset: gl.getUniformLocation(prog, 'uOffset'),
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

  const dx = p.center[0] - SCENE.center[0];
  const dy = p.center[1] - SCENE.center[1];
  const dz = p.center[2] - SCENE.center[2];

  return {
    meta: p,
    visible: true,
    vertCount: nTri * 3,
    wireCount: nTri * 6,
    posBuf: mkBuf(fPos),
    nrmBuf: mkBuf(expNrm),
    flgBuf: mkBuf(expFlg),
    wireBuf: mkBuf(wirePos),
    explodeVec: [dx * 1.35, dy * 1.35, dz * 1.35],
  };
});

// Camera & Interaction State
const spanMax = Math.max(SCENE.bbox_mm[0], SCENE.bbox_mm[1], SCENE.bbox_mm[2], 20);
let camYaw = 0.68, camPitch = 0.48, camDist = spanMax * 1.95;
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
  gl.clearColor(0.925, 0.94, 0.96, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);

  const aspect = canvas.width / Math.max(1, canvas.height);
  const {eye, target, up} = getCameraBasis();
  const near = Math.max(0.5, spanMax * 0.01);
  const far = Math.max(1000, spanMax * 20.0);
  const mvp = matMul(matPerspective(0.72, aspect, near, far), matLookAt(eye, target, up));
  gl.uniformMatrix4fv(loc.uMVP, false, mvp);
  gl.uniform1i(loc.uHeatMode, heatMode);

  gl.uniform1i(loc.uClipOn, clipOn ? 1 : 0);
  const axIdx = clipAxis === 'x' ? 0 : (clipAxis === 'y' ? 1 : 2);
  const cn = [0,0,0]; cn[axIdx] = clipFlip;
  const halfSpan = Math.max(5, (SCENE.bmax[axIdx] - SCENE.bmin[axIdx]) * (0.55 + explodeRatio * 0.8));
  const limitVal = (SCENE.center[axIdx] + clipRatio * halfSpan) * clipFlip;
  gl.uniform3fv(loc.uClipNormal, cn);
  gl.uniform1f(loc.uClipLimit, limitVal);

  const isTransparentPass = xrayOn || heatMode === 4;

  function drawPart(gp, idx, alpha, wirePass){
    const off = [gp.explodeVec[0]*explodeRatio, gp.explodeVec[1]*explodeRatio, gp.explodeVec[2]*explodeRatio];
    gl.uniform3fv(loc.uOffset, off);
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

  // Pass 1: Opaque parts (or clash parts in mode 4)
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

  // Pass 2: Translucent X-Ray parts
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

  // Pass 3: Optional wireframe overlay
  if(wireOn){
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gpuParts.forEach((gp, idx) => {
      if(gp.visible) drawPart(gp, idx, 0.26, true);
    });
    gl.disable(gl.BLEND);
  }
}

// Pointer Orbit / Pan / Zoom / Click-Pick
let dragging = false, dragBtn = 0, startX = 0, startY = 0, movedPx = 0;
canvas.addEventListener('contextmenu', e => e.preventDefault());
canvas.addEventListener('pointerdown', e => {
  dragging = true; dragBtn = e.button; startX = e.clientX; startY = e.clientY; movedPx = 0;
  canvas.setPointerCapture(e.pointerId);
});
canvas.addEventListener('pointermove', e => {
  if(!dragging) return;
  const dx = e.clientX - startX, dy = e.clientY - startY;
  startX = e.clientX; startY = e.clientY;
  movedPx += Math.abs(dx) + Math.abs(dy);
  if(dragBtn === 2 || e.shiftKey){
    const scale = camDist * 0.0014;
    panX -= dx * scale;
    panY += dy * scale;
  } else {
    camYaw -= dx * 0.0075;
    camPitch = Math.max(-1.50, Math.min(1.50, camPitch + dy * 0.0075));
  }
  requestAnimationFrame(render);
});
canvas.addEventListener('pointerup', e => {
  dragging = false;
  if(movedPx < 5 && dragBtn === 0) pickPartAt(e.clientX, e.clientY);
});
canvas.addEventListener('wheel', e => {
  e.preventDefault();
  camDist = Math.max(spanMax * 0.25, Math.min(spanMax * 9.0, camDist * (e.deltaY > 0 ? 1.11 : 0.90)));
  requestAnimationFrame(render);
}, {passive:false});
window.addEventListener('resize', () => requestAnimationFrame(render));

// Ray-AABB Part Picking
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
  const rd = [rx,ry,rz];

  let bestIdx = -1, bestT = 1e18;
  gpuParts.forEach((gp, idx) => {
    if(!gp.visible) return;
    const off = [gp.explodeVec[0]*explodeRatio, gp.explodeVec[1]*explodeRatio, gp.explodeVec[2]*explodeRatio];
    let tmin = -1e18, tmax = 1e18;
    for(let a=0;a<3;a++){
      const b0 = gp.meta.bmin[a] + off[a], b1 = gp.meta.bmax[a] + off[a];
      if(Math.abs(rd[a]) < 1e-7){
        if(eye[a] < b0 || eye[a] > b1) return;
      } else {
        let t1 = (b0 - eye[a]) / rd[a], t2 = (b1 - eye[a]) / rd[a];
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
    leg.innerHTML = '<b>🎨 实体材质模式</b>：展示零件外观与装配空间结构；支持拖动「剖切」看内孔，或拖动「爆炸拆解」看整机拆装。';
  } else if(m === 1){
    leg.innerHTML = '<b>🖨️ 3D打印 · 悬空支撑热力图</b>：<span class="dot" style="background:#e11d48"></span>严重悬空(&lt;30°/顶棚) <span class="dot" style="background:#f59e0b"></span>中度悬空(30°~45°) · 当前悬空面积占比 <b>' + s.overhang_pct + '%</b>。';
  } else if(m === 2){
    leg.innerHTML = '<b>🔬 3D打印 · 薄壁脆断热力图</b>：<span class="dot" style="background:#dc2626"></span>高危极薄壁(&lt;0.85mm) <span class="dot" style="background:#eab308"></span>偏薄壁(0.85~1.5mm) · 实测最薄处 <b>' + (s.min_wall_mm || '-') + ' mm</b>。';
  } else if(m === 3){
    leg.innerHTML = '<b>⚙️ CNC机加 · 内直角死角透视</b>：<span class="dot" style="background:#db2777"></span>内凹 ~90° 未倒圆角尖角（立铣刀无法直接清出尖角，建议加 R 角或工艺清根）· 检出 <b>' + s.cnc_sharp_edge_count + ' 处</b> · 毛坯去除率 <b>' + s.cnc_removal_pct + '%</b>。';
  } else if(m === 4){
    leg.innerHTML = '<b>💥 装配穿模干涉透视</b>：<span class="dot" style="background:#dc2626"></span>发生硬碰撞穿模的零件已高亮标红，其余无干涉零件自动切换为半透明 X-Ray 透视。';
  }
  requestAnimationFrame(render);
}

function setView(v){
  panX = 0; panY = 0; camDist = spanMax * 1.95;
  if(v === 'iso'){ camYaw = 0.68; camPitch = 0.48; }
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
function onExplodeInput(v){
  explodeRatio = parseFloat(v) / 100.0;
  document.getElementById('lblExplode').textContent = v + '%';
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
function flipClipDir(){
  clipFlip *= -1;
  onClipChange();
}

function selectPart(idx){
  selectedIdx = (selectedIdx === idx) ? -1 : idx;
  document.querySelectorAll('.part-card').forEach((el, i) => el.classList.toggle('sel', i === selectedIdx));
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
        <span>${m.material} · ${m.process}</span>
        <span>${m.bbox_mm[0]}×${m.bbox_mm[1]}×${m.bbox_mm[2]} · ${m.mass_g}g</span>
      </div>
    </div>`;
  }).join('');
}

// Hydrate Header & Telemetry
(function init(){
  const s = SCENE.summary;
  document.getElementById('hudTitle').textContent = SCENE.title + ' · 3D 离线展厅';
  document.getElementById('sbDocTitle').textContent = SCENE.title;
  document.getElementById('sbMeta').textContent = SCENE.sw_version + ' · ' + s.total_triangles + ' 三角面 · ' + SCENE.generated_at;
  document.getElementById('kpiBbox').textContent = s.scene_bbox_mm.join(' × ');
  document.getElementById('kpiMass').textContent = s.total_mass_g + ' g (' + s.total_instances + ' 件)';

  const ovEl = document.getElementById('kpiOverhang');
  ovEl.textContent = s.overhang_pct + '%';
  ovEl.className = s.overhang_pct > 18 ? 'warn' : 'good';

  const wcEl = document.getElementById('kpiWallCnc');
  wcEl.textContent = (s.min_wall_mm ? s.min_wall_mm + 'mm' : '-') + ' / ' + s.cnc_sharp_edge_count + '处';
  wcEl.className = (s.min_wall_mm > 0 && s.min_wall_mm < 0.85) ? 'bad' : (s.cnc_sharp_edge_count > 0 ? 'warn' : 'good');

  document.getElementById('lblBomCount').textContent = '组件清单 (' + s.total_instances + ')';
  if(s.total_instances <= 1){
    document.getElementById('explodeRow').style.display = 'none';
  }
  const hasClash = SCENE.parts.some(p => p.clash);
  if(hasClash){
    document.getElementById('btnClashMode').style.display = 'inline-block';
  }
  renderBomList();
  render();
})();
</script>
</body>
</html>
"""
