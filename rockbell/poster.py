"""Engineering Tech-Spec Poster PNG Generator (`rockbell/poster.py`).

Composes a 1920x1200 high-resolution Swiss-Industrial Technical Specification Poster
combining 4 orthographic/isometric views (live SolidWorks PNGs or crisp vector blueprint
wireframes in Demo Mode) with a precision mechanical nameplate (dimensions, volume, mass,
material, process, 3D-print filament/bed estimate, and health score) — ready for
coursework Word reports and defense PPT slides.
"""

import datetime
import math
import os
from typing import Any, Dict, List, Optional

from PIL import Image, ImageDraw, ImageFont


def _load_cjk_font(size: int, bold: bool = False):
    candidates = (
        [
            r"C:\Windows\Fonts\msyhbd.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\msyh.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simsun.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        ]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _load_mono_font(size: int):
    for fp in (
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ):
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return _load_cjk_font(size, bold=True)


def _draw_demo_technical_view(draw: ImageDraw.ImageDraw, box: tuple, view_idx: int, bbox_mm: List[float]):
    """Draw a crisp engineering blueprint schematic when no live CAD PNG is provided."""
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    w_avail, h_avail = (x2 - x1) - 80, (y2 - y1) - 80
    lx, ly, lz = [max(8.0, float(v)) for v in (bbox_mm or [80.0, 50.0, 25.0])]

    # Subtle millimeter grid
    for gx in range(x1 + 20, x2 - 15, 24):
        draw.line([(gx, y1 + 36), (gx, y2 - 16)], fill=(238, 242, 247), width=1)
    for gy in range(y1 + 36, y2 - 15, 24):
        draw.line([(x1 + 16, gy), (x2 - 16, gy)], fill=(238, 242, 247), width=1)

    # Center crosshair
    draw.line([(cx - 110, cy), (cx + 110, cy)], fill=(203, 213, 225), width=1)
    draw.line([(cx, cy - 85), (cx, cy + 85)], fill=(203, 213, 225), width=1)

    ink = (17, 24, 39)
    accent = (234, 88, 12)
    fill_soft = (241, 245, 249)

    if view_idx == 0:
        # Isometric 3D projection of bounding prism + mounting bosses
        scale = min(w_avail / (lx + ly + 10.0), h_avail / (lz + (lx + ly) * 0.58 + 10.0)) * 0.78
        ca, sa = math.cos(math.radians(30)), math.sin(math.radians(30))

        def iso(px, py, pz):
            u = (px - py) * ca * scale
            v = ((px + py) * sa - pz) * scale
            return (cx + u, cy + v + lz * scale * 0.25)

        hx, hy, hz = lx / 2, ly / 2, lz
        pts_bot = [iso(-hx, -hy, 0), iso(hx, -hy, 0), iso(hx, hy, 0), iso(-hx, hy, 0)]
        pts_top = [iso(-hx, -hy, hz), iso(hx, -hy, hz), iso(hx, hy, hz), iso(-hx, hy, hz)]

        draw.polygon([pts_top[0], pts_top[1], pts_top[2], pts_top[3]], fill=(226, 232, 240), outline=ink)
        draw.polygon([pts_top[1], pts_top[2], pts_bot[2], pts_bot[1]], fill=(203, 213, 225), outline=ink)
        draw.polygon([pts_top[2], pts_top[3], pts_bot[3], pts_bot[2]], fill=(241, 245, 249), outline=ink)
        for a, b in [(pts_top[0], pts_top[1]), (pts_top[1], pts_top[2]), (pts_top[2], pts_top[3]), (pts_top[3], pts_top[0]),
                     (pts_top[1], pts_bot[1]), (pts_top[2], pts_bot[2]), (pts_top[3], pts_bot[3]),
                     (pts_bot[1], pts_bot[2]), (pts_bot[2], pts_bot[3])]:
            draw.line([a, b], fill=ink, width=2)
    else:
        # Orthographic 2D views with dimension callout line
        dim_a, dim_b = (lx, lz) if view_idx == 1 else ((lx, ly) if view_idx == 2 else (ly, lz))
        scale = min(w_avail / max(dim_a, 1.0), h_avail / max(dim_b, 1.0)) * 0.66
        rw, rh = max(36, int(dim_a * scale)), max(16, int(dim_b * scale))
        rx1, ry1, rx2, ry2 = cx - rw // 2, cy - rh // 2, cx + rw // 2, cy + rh // 2
        draw.rectangle([rx1, ry1, rx2, ry2], fill=fill_soft, outline=ink, width=2)
        if view_idx == 2 and rw > 70 and rh > 50:
            # Corner mounting holes on Top view
            for hx_p in (rx1 + 14, rx2 - 14):
                for hy_p in (ry1 + 14, ry2 - 14):
                    draw.ellipse([hx_p - 5, hy_p - 5, hx_p + 5, hy_p + 5], fill=(255, 255, 255), outline=ink, width=2)
        # Dimension line below rectangle
        dy = min(y2 - 22, ry2 + 20)
        draw.line([(rx1, ry2 + 4), (rx1, dy + 4)], fill=accent, width=1)
        draw.line([(rx2, ry2 + 4), (rx2, dy + 4)], fill=accent, width=1)
        draw.line([(rx1, dy), (rx2, dy)], fill=accent, width=2)
        f_sm = _load_mono_font(13)
        draw.text((cx - 24, dy - 16), f"{dim_a:.1f} mm", fill=accent, font=f_sm)


def _normalize_cad_viewport_image(im: Image.Image, avail_w: int, avail_h: int) -> Image.Image:
    """Scale authentic SolidWorks viewport render cleanly without erasing light-shaded faces."""
    rgb = im.convert("RGB")
    rgb.thumbnail((max(40, avail_w), max(40, avail_h)), Image.Resampling.LANCZOS)
    return rgb


def render_tech_spec_poster(
    comp: Dict[str, Any],
    doc_title: str,
    score: int,
    out_png_path: str,
    view_png_paths: Optional[List[str]] = None,
) -> str:
    """Compose and save a 1920x1200 high-resolution Engineering Specification Poster PNG."""
    W, H = 1920, 1200
    canvas = Image.new("RGB", (W, H), (244, 245, 247))
    draw = ImageDraw.Draw(canvas)

    f_brand = _load_mono_font(20)
    f_h1 = _load_cjk_font(34, bold=True)
    f_sub = _load_cjk_font(17, bold=False)
    f_sec = _load_cjk_font(18, bold=True)
    f_lbl = _load_cjk_font(15, bold=False)
    f_val = _load_cjk_font(20, bold=True)
    f_cjk_sm = _load_cjk_font(14, bold=True)
    f_mono_lg = _load_mono_font(26)
    f_mono_sm = _load_mono_font(15)

    # Outer precision engineering frame
    margin = 28
    draw.rectangle([margin, margin, W - margin, H - margin], outline=(17, 24, 39), width=3)
    draw.rectangle([margin + 6, margin + 6, W - margin - 6, H - margin - 6], outline=(203, 213, 225), width=1)

    # Top Header Bar
    hdr_y2 = 136
    draw.rectangle([margin + 6, margin + 6, W - margin - 6, hdr_y2], fill=(17, 24, 39))
    # Signature industrial orange accent bar
    draw.rectangle([margin + 6, margin + 6, margin + 20, hdr_y2], fill=(249, 115, 22))

    canon = comp.get("canonical") or {}
    part_title = canon.get("name") or os.path.splitext(comp["file_name"])[0]
    part_no = canon.get("part_no") or f"RB-{comp.get('index', 1):03d}"

    draw.text((64, 46), "ROCKBELL // ENGINEERING SPECIFICATION SHEET", fill=(249, 115, 22), font=f_brand)
    draw.text((64, 76), f"{part_title}  ({comp['file_name']})", fill=(255, 255, 255), font=f_h1)

    # Top-right Drawing Number badge
    draw.rounded_rectangle([W - 420, 48, W - 56, 118], radius=8, fill=(31, 41, 55), outline=(249, 115, 22), width=2)
    draw.text((W - 400, 56), "PART NO. / 图样代号", fill=(156, 163, 175), font=f_cjk_sm)
    draw.text((W - 400, 78), part_no, fill=(255, 255, 255), font=f_mono_lg)

    # Left 2x2 Orthographic + Isometric Viewport Grid
    grid_x1, grid_y1, grid_x2, grid_y2 = 52, 158, 1308, 1086
    mid_x = (grid_x1 + grid_x2) // 2
    mid_y = (grid_y1 + grid_y2) // 2
    gap = 14
    quads = [
        ("01 · ISOMETRIC / 等轴测立体视图", (grid_x1, grid_y1, mid_x - gap // 2, mid_y - gap // 2)),
        ("02 · FRONT / 主视图", (mid_x + gap // 2, grid_y1, grid_x2, mid_y - gap // 2)),
        ("03 · TOP / 俯视图", (grid_x1, mid_y + gap // 2, mid_x - gap // 2, grid_y2)),
        ("04 · LEFT / 左视图", (mid_x + gap // 2, mid_y + gap // 2, grid_x2, grid_y2)),
    ]

    for idx, (v_title, qbox) in enumerate(quads):
        qx1, qy1, qx2, qy2 = qbox
        draw.rounded_rectangle(qbox, radius=10, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
        draw.rectangle([qx1 + 2, qy1 + 2, qx2 - 2, qy1 + 34], fill=(248, 250, 252))
        draw.line([(qx1 + 2, qy1 + 34), (qx2 - 2, qy1 + 34)], fill=(226, 232, 240), width=1)
        draw.text((qx1 + 14, qy1 + 8), v_title, fill=(51, 65, 85), font=f_cjk_sm)

        if view_png_paths and idx < len(view_png_paths) and os.path.exists(view_png_paths[idx]):
            try:
                avail_w = (qx2 - qx1) - 24
                avail_h = (qy2 - qy1) - 52
                with Image.open(view_png_paths[idx]) as raw_im:
                    im = _normalize_cad_viewport_image(raw_im, avail_w, avail_h)
                px = qx1 + ((qx2 - qx1) - im.width) // 2
                py = qy1 + 38 + (avail_h - im.height) // 2
                canvas.paste(im, (px, py))
                continue
            except Exception:
                pass
        _draw_demo_technical_view(draw, qbox, idx, comp.get("bbox_mm") or [80, 50, 20])

    # Right Technical Nameplate Column
    rx1, rx2 = 1330, W - 52
    ry = 158

    # Card 1: Geometric & Physical Parameters
    draw.rounded_rectangle([rx1, ry, rx2, ry + 390], radius=10, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    draw.rectangle([rx1, ry, rx1 + 8, ry + 390], fill=(249, 115, 22))
    draw.text((rx1 + 24, ry + 16), "机械几何与物理铭牌 · SPECIFICATIONS", fill=(17, 24, 39), font=f_sec)
    draw.line([(rx1 + 24, ry + 48), (rx2 - 20, ry + 48)], fill=(226, 232, 240), width=1)

    bbox = comp.get("bbox_mm") or [0.0, 0.0, 0.0]
    pe = comp.get("print_estimate") or {}
    specs = [
        ("所属总装 / 文档", doc_title[:26]),
        ("零件材料 (Material)", f"{comp.get('material') or '未指定'} ({comp.get('density_g_cm3', 1.0)} g/cm³)"),
        ("制造工艺 (Process)", f"{comp.get('effective_process', '其他')}  |  数量 x{comp.get('qty', 1)}"),
        ("表面处理 (Finish)", canon.get("finish") or "常规标准处理"),
        ("外包络尺寸 (L×W×H)", f"{bbox[0]:.1f} × {bbox[1]:.1f} × {bbox[2]:.1f} mm"),
        ("实体体积 / 单件质量", f"{comp.get('volume_cm3', 0.0)} cm³  /  {comp.get('mass_g', 0.0)} g"),
        ("单位制 (Unit System)", comp.get("unit_label", "MMGS (毫米·克·秒)")),
    ]
    sy = ry + 62
    for lbl, val in specs:
        draw.text((rx1 + 24, sy), lbl, fill=(100, 116, 139), font=f_lbl)
        draw.text((rx1 + 24, sy + 20), str(val), fill=(17, 24, 39), font=f_val)
        sy += 46

    # Card 2: 3D Printing & Rapid Prototyping Estimate
    ry2 = ry + 408
    draw.rounded_rectangle([rx1, ry2, rx2, ry2 + 260], radius=10, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
    draw.rectangle([rx1, ry2, rx1 + 8, ry2 + 260], fill=(16, 185, 129))
    draw.text((rx1 + 24, ry2 + 16), "3D 打印打样与成本估算 · RAPID PROTOTYPE", fill=(17, 24, 39), font=f_sec)
    draw.line([(rx1 + 24, ry2 + 48), (rx2 - 20, ry2 + 48)], fill=(226, 232, 240), width=1)

    p_specs = [
        ("最小适配打印热床", str(pe.get("smallest_fit_printer") or "标准桌面机")),
        ("预估 PLA 耗材 (20%填充)", f"约 {pe.get('est_filament_g', 0)} g  (实心 {pe.get('solid_pla_g', 0)} g)"),
        ("打样参考成本", f"自打耗材 ≈ ¥{pe.get('self_cost_rmb', 0)}   |   代打参考 ≈ ¥{pe.get('shop_cost_rmb', 0)}"),
        ("技术备注", (canon.get("remark") or "已完成三维几何尺寸与建模规范核验")[:26]),
    ]
    sy = ry2 + 60
    for lbl, val in p_specs:
        draw.text((rx1 + 24, sy), lbl, fill=(100, 116, 139), font=f_lbl)
        draw.text((rx1 + 24, sy + 20), str(val), fill=(17, 24, 39), font=f_val)
        sy += 48

    # Card 3: Standard Engineering Title Block Stamp & Health Score
    ry3 = ry2 + 278
    draw.rounded_rectangle([rx1, ry3, rx2, grid_y2], radius=10, fill=(17, 24, 39), outline=(17, 24, 39), width=2)
    draw.text((rx1 + 24, ry3 + 18), "PRE-FLIGHT QUALITY STAMP / 建模规范评级", fill=(249, 115, 22), font=f_cjk_sm)
    score_color = (52, 211, 153) if score >= 85 else ((251, 191, 36) if score >= 65 else (248, 113, 113))
    draw.text((rx1 + 24, ry3 + 48), f"SCORE  {score} / 100", fill=score_color, font=_load_mono_font(36))

    sk_total = len(comp.get("sketches") or [])
    sk_under = sum(1 for s in (comp.get("sketches") or []) if s.get("status") == 2)
    sk_txt = f"草图总计 {sk_total} 个（欠定义 {sk_under} 个） · 特征报错 {len(comp.get('feature_errors') or [])} 处"
    draw.text((rx1 + 24, ry3 + 104), sk_txt, fill=(209, 213, 219), font=f_sub)
    draw.text(
        (rx1 + 24, ry3 + 142),
        f"DATE: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}   |   GENERATED BY ROCKBELL STUDIO",
        fill=(156, 163, 175),
        font=f_mono_sm,
    )

    # Bottom technical ruler bar
    draw.text(
        (56, H - 64),
        "PROJECTION: FIRST-ANGLE ISO/GB  ·  TOLERANCE: GB/T 1804-m  ·  DIMENSIONS IN MILLIMETERS (MMGS)",
        fill=(71, 85, 105),
        font=f_mono_sm,
    )

    os.makedirs(os.path.dirname(out_png_path), exist_ok=True)
    canvas.save(out_png_path, format="PNG", optimize=True)
    return out_png_path
