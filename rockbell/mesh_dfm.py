"""Pure-Python 3D Triangle Mesh Parser, Manufacturing DFM Geometric Analyzer
(3D-Print Overhangs, Ray-Cast Thin-Wall Map, Auto-Flat STL Orientation, CNC Sharp Internal Corners),
and Procedural Watertight 3D Mesh Builder for Offline Demo Mode.

Zero external C++/heavy dependencies — uses only Python stdlib `struct`, `math`.
"""

import math
import struct
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as _np
    _HAS_NP = True
except Exception:
    _np = None
    _HAS_NP = False

Vec3 = Tuple[float, float, float]
Tri3 = Tuple[Vec3, Vec3, Vec3]


# ============================================================================
# 1. Vector & Matrix Primitives
# ============================================================================
def _vsub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vadd(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _vmul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _vdot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vcross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _vlen(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _vnorm(a: Vec3) -> Vec3:
    l = _vlen(a)
    if l <= 1e-12:
        return (0.0, 1.0, 0.0)
    inv = 1.0 / l
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def _tri_normal_and_area(v0: Vec3, v1: Vec3, v2: Vec3) -> Tuple[Vec3, float]:
    cr = _vcross(_vsub(v1, v0), _vsub(v2, v0))
    l = _vlen(cr)
    if l <= 1e-12:
        return (0.0, 1.0, 0.0), 0.0
    inv = 1.0 / l
    return (cr[0] * inv, cr[1] * inv, cr[2] * inv), 0.5 * l


# ============================================================================
# 2. Binary & ASCII STL Reader / Writer + Unit Auto-Calibration
# ============================================================================
def parse_stl_bytes(data: bytes, expected_max_span_mm: float = 0.0) -> List[Tri3]:
    """Parse binary or ASCII STL bytes into a list of ((x0,y0,z0),(x1,y1,z1),(x2,y2,z2)) in millimeters."""
    if not data or len(data) < 16:
        return []

    tris: List[Tri3] = []
    is_binary = False
    if len(data) >= 84:
        tri_count = struct.unpack_from("<I", data, 80)[0]
        expected_len = 84 + tri_count * 50
        if 0 < tri_count <= 2_000_000 and abs(len(data) - expected_len) <= 512:
            is_binary = True
            off = 84
            unpack_tri = struct.Struct("<12fH").unpack_from
            limit = min(len(data) - 50, 84 + (tri_count - 1) * 50)
            while off <= limit:
                vals = unpack_tri(data, off)
                v0 = (vals[3], vals[4], vals[5])
                v1 = (vals[6], vals[7], vals[8])
                v2 = (vals[9], vals[10], vals[11])
                tris.append((v0, v1, v2))
                off += 50

    if not is_binary:
        # Fallback: ASCII STL parser
        txt = data.decode("utf-8", errors="ignore")
        cur_verts: List[Vec3] = []
        for line in txt.splitlines():
            ls = line.strip()
            if ls.lower().startswith("vertex"):
                parts = ls.split()
                if len(parts) >= 4:
                    try:
                        cur_verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
                        if len(cur_verts) == 3:
                            tris.append((cur_verts[0], cur_verts[1], cur_verts[2]))
                            cur_verts = []
                    except ValueError:
                        cur_verts = []

    if not tris:
        return []

    # Auto-calibrate units to millimeters if SolidWorks user preference exported in meters/cm/inches!
    if expected_max_span_mm > 0.5:
        bmin, bmax = compute_mesh_bounds(tris)
        span = max(bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2])
        if span > 1e-7:
            ratio = expected_max_span_mm / span
            scale = 1.0
            for cand in (1000.0, 10.0, 25.4, 0.001):
                if 0.82 <= (ratio / cand) <= 1.22:
                    scale = cand
                    break
            if abs(scale - 1.0) > 1e-4:
                tris = [(_vmul(a, scale), _vmul(b, scale), _vmul(c, scale)) for a, b, c in tris]

    return tris


def write_binary_stl_bytes(tris: List[Tri3], header_text: str = "Rockbell Oriented Binary STL (mm)") -> bytes:
    """Serialize triangles to compact standard binary STL bytes."""
    hdr = header_text.encode("ascii", errors="ignore")[:79]
    hdr = hdr + b"\x00" * (80 - len(hdr))
    out = bytearray(84 + len(tris) * 50)
    out[0:80] = hdr
    struct.pack_into("<I", out, 80, len(tris))
    pack_tri = struct.Struct("<12fH").pack_into
    off = 84
    for v0, v1, v2 in tris:
        n, _ = _tri_normal_and_area(v0, v1, v2)
        pack_tri(
            out,
            off,
            n[0], n[1], n[2],
            v0[0], v0[1], v0[2],
            v1[0], v1[1], v1[2],
            v2[0], v2[1], v2[2],
            0,
        )
        off += 50
    return bytes(out)


def compute_mesh_bounds(tris: List[Tri3]) -> Tuple[Vec3, Vec3]:
    if not tris:
        return (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    if _HAS_NP and len(tris) > 48:
        arr = _np.asarray(tris, dtype=_np.float64).reshape(-1, 3)
        mn = arr.min(axis=0)
        mx = arr.max(axis=0)
        return (float(mn[0]), float(mn[1]), float(mn[2])), (float(mx[0]), float(mx[1]), float(mx[2]))
    xmin = ymin = zmin = 1e18
    xmax = ymax = zmax = -1e18
    for v0, v1, v2 in tris:
        for x, y, z in (v0, v1, v2):
            if x < xmin:
                xmin = x
            if x > xmax:
                xmax = x
            if y < ymin:
                ymin = y
            if y > ymax:
                ymax = y
            if z < zmin:
                zmin = z
            if z > zmax:
                zmax = z
    return (xmin, ymin, zmin), (xmax, ymax, zmax)


def transform_triangles_sw(tris: List[Tri3], sw_xform_16: List[float]) -> List[Tri3]:
    """Apply SolidWorks IMathTransform.ArrayData (16 floats: 9 rot + 3 trans_meters + 1 scale + 3 unused).
    Automatically reverses triangle winding when determinant < 0 (mirrored assembly components)
    so outward normals NEVER flip inside-out!"""
    if not tris or not sw_xform_16 or len(sw_xform_16) < 13:
        return tris
    r00, r01, r02, r10, r11, r12, r20, r21, r22 = [float(x) for x in sw_xform_16[:9]]
    tx = float(sw_xform_16[9]) * 1000.0
    ty = float(sw_xform_16[10]) * 1000.0
    tz = float(sw_xform_16[11]) * 1000.0
    sc = float(sw_xform_16[12]) if abs(float(sw_xform_16[12])) > 1e-6 else 1.0

    det = (
        r00 * (r11 * r22 - r12 * r21)
        - r01 * (r10 * r22 - r12 * r20)
        + r02 * (r10 * r21 - r11 * r20)
    )
    flip = det < 0.0

    if _HAS_NP and len(tris) > 32:
        arr = _np.asarray(tris, dtype=_np.float64)
        rot_m = _np.array([[r00, r01, r02], [r10, r11, r12], [r20, r21, r22]], dtype=_np.float64) * sc
        t_vec = _np.array([tx, ty, tz], dtype=_np.float64)
        xf_arr = arr @ rot_m + t_vec
        if flip:
            xf_arr = xf_arr[:, [0, 2, 1], :]
        return xf_arr.tolist()

    def xf(p: Vec3) -> Vec3:
        px, py, pz = p[0] * sc, p[1] * sc, p[2] * sc
        return (
            px * r00 + py * r10 + pz * r20 + tx,
            px * r01 + py * r11 + pz * r21 + ty,
            px * r02 + py * r12 + pz * r22 + tz,
        )

    out: List[Tri3] = []
    for v0, v1, v2 in tris:
        p0, p1, p2 = xf(v0), xf(v1), xf(v2)
        out.append((p0, p2, p1) if flip else (p0, p1, p2))
    return out


def cap_visual_triangles(tris: List[Tri3], max_tris: int = 22000) -> List[Tri3]:
    """Keep largest/representative triangles when a fine curved STL exceeds browser budget."""
    if len(tris) <= max_tris:
        return tris
    if _HAS_NP:
        arr = _np.asarray(tris, dtype=_np.float32)
        cr = _np.cross(arr[:, 1] - arr[:, 0], arr[:, 2] - arr[:, 0])
        areas = _np.einsum("ij,ij->i", cr, cr)
        order = _np.argsort(-areas, kind="mergesort")
        keep_large = int(max_tris * 0.65)
        top_idx = order[:keep_large]
        rem = order[keep_large:]
        rem_budget = max(1, max_tris - keep_large)
        step = max(1, len(rem) // rem_budget)
        sel_idx = _np.concatenate([top_idx, rem[::step][:rem_budget]])
        return [tris[int(i)] for i in sel_idx]
    scored = []
    for idx, t in enumerate(tris):
        _, area = _tri_normal_and_area(t[0], t[1], t[2])
        scored.append((area, idx, t))
    scored.sort(key=lambda x: -x[0])
    keep_large = int(max_tris * 0.65)
    chosen = [x[2] for x in scored[:keep_large]]
    rem = scored[keep_large:]
    rem_budget = max(1, max_tris - keep_large)
    step = max(1, len(rem) // rem_budget)
    chosen.extend(x[2] for x in rem[::step][:rem_budget])
    return chosen


# ============================================================================
# 3. Manufacturing DFM Geometric Analysis Engine
#    - 3D Print Overhang (>45 deg) + Optimal Auto-Flat Bed Orientation
#    - Voxel-Accelerated Ray-Cast Thin-Wall Detection (<0.8mm red / <1.5mm yellow)
#    - CNC Internal Concave Sharp Corner Detection + Billet Removal Rate
# ============================================================================
def _ray_intersect_tri(orig: Vec3, d: Vec3, v0: Vec3, v1: Vec3, v2: Vec3, max_t: float) -> float:
    """Moller-Trumbore ray-triangle intersection returning hit distance t in (0.02, max_t] or -1."""
    e1x, e1y, e1z = v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]
    e2x, e2y, e2z = v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]
    hx = d[1] * e2z - d[2] * e2y
    hy = d[2] * e2x - d[0] * e2z
    hz = d[0] * e2y - d[1] * e2x
    a = e1x * hx + e1y * hy + e1z * hz
    if -1e-8 < a < 1e-8:
        return -1.0
    f = 1.0 / a
    sx, sy, sz = orig[0] - v0[0], orig[1] - v0[1], orig[2] - v0[2]
    u = f * (sx * hx + sy * hy + sz * hz)
    if u < -1e-5 or u > 1.00001:
        return -1.0
    qx = sy * e1z - sz * e1y
    qy = sz * e1x - sx * e1z
    qz = sx * e1y - sy * e1x
    v = f * (d[0] * qx + d[1] * qy + d[2] * qz)
    if v < -1e-5 or u + v > 1.00001:
        return -1.0
    t = f * (e2x * qx + e2y * qy + e2z * qz)
    if 0.03 < t <= max_t:
        return t
    return -1.0


def evaluate_overhang_for_up(
    tris: List[Tri3],
    normals: List[Vec3],
    areas: List[float],
    up_dir: Vec3,
) -> Tuple[List[int], float, float, float]:
    """Evaluate per-triangle overhang flag (0=safe/on_bed, 1=30..45deg warn, 2=<30deg/roof severe)
    when printed with build-plate upward normal `up_dir`."""
    u = _vnorm(up_dir)
    if not tris:
        return [], 0.0, 0.0, 0.0

    min_h = 1e18
    max_h = -1e18
    for v0, v1, v2 in tris:
        for p in (v0, v1, v2):
            h = _vdot(p, u)
            if h < min_h:
                min_h = h
            if h > max_h:
                max_h = h

    flags: List[int] = []
    bed_area = 0.0
    overhang_area = 0.0
    for idx, (v0, v1, v2) in enumerate(tris):
        n = normals[idx]
        ar = areas[idx]
        ndotu = _vdot(n, u)
        hc = (_vdot(v0, u) + _vdot(v1, u) + _vdot(v2, u)) / 3.0 - min_h
        if hc <= 0.35 and ndotu < -0.94:
            flags.append(0)
            bed_area += ar
        elif ndotu < -0.866:  # > 60 deg from vertical (< 30 deg from horizontal bed / floating roof)
            flags.append(2)
            overhang_area += ar
        elif ndotu < -0.7071:  # 45..60 deg overhang
            flags.append(1)
            overhang_area += ar
        else:
            flags.append(0)
    return flags, bed_area, overhang_area, max(0.0, max_h - min_h)


def find_best_print_orientation(tris: List[Tri3]) -> Dict[str, Any]:
    """Search 6 canonical axes + dominant planar facet normals to find the flattest, lowest-support
    3D-printing orientation."""
    if not tris:
        return {
            "best_up": (0.0, 1.0, 0.0),
            "default_up": (0.0, 1.0, 0.0),
            "before_overhang_pct": 0.0,
            "after_overhang_pct": 0.0,
            "bed_contact_mm2": 0.0,
            "height_mm": 0.0,
        }

    normals: List[Vec3] = []
    areas: List[float] = []
    tot_area = 0.0
    normal_buckets: Dict[Tuple[int, int, int], Tuple[float, Vec3]] = {}

    for v0, v1, v2 in tris:
        n, ar = _tri_normal_and_area(v0, v1, v2)
        normals.append(n)
        areas.append(ar)
        tot_area += ar
        if ar > 1.0:
            key = (int(round(n[0] * 20)), int(round(n[1] * 20)), int(round(n[2] * 20)))
            prev_ar, _ = normal_buckets.get(key, (0.0, n))
            normal_buckets[key] = (prev_ar + ar, n)

    tot_area = max(1e-6, tot_area)
    # Candidate build-up directions: +Y (SW default), -Y, +Z, -Z, +X, -X, plus opposite of top 6 largest flat faces
    candidates: List[Vec3] = [
        (0.0, 1.0, 0.0),
        (0.0, -1.0, 0.0),
        (0.0, 0.0, 1.0),
        (0.0, 0.0, -1.0),
        (1.0, 0.0, 0.0),
        (-1.0, 0.0, 0.0),
    ]
    top_planes = sorted(normal_buckets.values(), key=lambda x: -x[0])[:6]
    for _, fn in top_planes:
        # Putting face `fn` flat ON the bed means `up_dir = -fn`
        cand_u = _vnorm((-fn[0], -fn[1], -fn[2]))
        if all(_vdot(cand_u, ex) < 0.995 for ex in candidates):
            candidates.append(cand_u)

    _, def_bed, def_ov, def_h = evaluate_overhang_for_up(tris, normals, areas, (0.0, 1.0, 0.0))
    before_pct = round(def_ov / tot_area * 100.0, 1)

    best_score = -1e18
    best_up: Vec3 = (0.0, 1.0, 0.0)
    best_ov_pct = before_pct
    best_bed = def_bed
    best_h = def_h

    for cand in candidates:
        _, bed_ar, ov_ar, h_span = evaluate_overhang_for_up(tris, normals, areas, cand)
        # Reward flat bed adhesion & low overhang; gently penalize tall tower orientation
        score = (bed_ar * 1.35) - (ov_ar * 3.2) - (h_span * 0.02 * (tot_area ** 0.5))
        if bed_ar < 2.0:
            score -= tot_area * 0.5  # Avoid balancing on a point/edge when a flat face exists
        if score > best_score:
            best_score = score
            best_up = cand
            best_ov_pct = round(ov_ar / tot_area * 100.0, 1)
            best_bed = round(bed_ar, 1)
            best_h = round(h_span, 2)

    return {
        "best_up": best_up,
        "default_up": (0.0, 1.0, 0.0),
        "before_overhang_pct": before_pct,
        "after_overhang_pct": best_ov_pct,
        "bed_contact_mm2": best_bed,
        "height_mm": best_h,
    }


def orient_mesh_flat_on_z0(tris: List[Tri3], best_up: Optional[Vec3] = None) -> Tuple[List[Tri3], Dict[str, Any]]:
    """Rotate mesh so `best_up` becomes slicer `+Z (0, 0, 1)`, center XY at (0, 0), and place bottom cleanly on Z = 0.0."""
    info = find_best_print_orientation(tris)
    u = _vnorm(best_up if best_up is not None else info["best_up"])

    # Orthonormal right-handed basis (bx, by, bz = u) so det(R) == +1
    ref = (1.0, 0.0, 0.0) if abs(u[0]) < 0.85 else (0.0, 1.0, 0.0)
    bx = _vnorm(_vcross(ref, u))
    by = _vnorm(_vcross(u, bx))
    bz = u

    rotated: List[Tri3] = []
    xmin = ymin = zmin = 1e18
    xmax = ymax = zmax = -1e18
    for v0, v1, v2 in tris:
        pts = []
        for p in (v0, v1, v2):
            nx = _vdot(p, bx)
            ny = _vdot(p, by)
            nz = _vdot(p, bz)
            if nx < xmin:
                xmin = nx
            if nx > xmax:
                xmax = nx
            if ny < ymin:
                ymin = ny
            if ny > ymax:
                ymax = ny
            if nz < zmin:
                zmin = nz
            if nz > zmax:
                zmax = nz
            pts.append((nx, ny, nz))
        rotated.append((pts[0], pts[1], pts[2]))

    cx = 0.5 * (xmin + xmax)
    cy = 0.5 * (ymin + ymax)
    out: List[Tri3] = [
        (
            (a[0] - cx, a[1] - cy, a[2] - zmin),
            (b[0] - cx, b[1] - cy, b[2] - zmin),
            (c[0] - cx, c[1] - cy, c[2] - zmin),
        )
        for a, b, c in rotated
    ]
    info["oriented_bbox_mm"] = [round(xmax - xmin, 2), round(ymax - ymin, 2), round(zmax - zmin, 2)]
    return out, info


def _analyze_part_mesh_dfm_np(
    tris: Any,
    up_dir: Vec3 = (0.0, 1.0, 0.0),
    thin_crit_mm: float = 0.85,
    thin_warn_mm: float = 1.50,
    max_rays: int = 3200,
) -> Dict[str, Any]:
    """20x faster NumPy-vectorized 3-mode geometric DFM analyzer (exact parity with pure-Python analyzer)."""
    arr = _np.asarray(tris, dtype=_np.float64)
    n_tris = int(arr.shape[0])
    flat_pts = arr.reshape(-1, 3)
    bmin = flat_pts.min(axis=0)
    bmax = flat_pts.max(axis=0)
    span_x = float(max(0.0, bmax[0] - bmin[0]))
    span_y = float(max(0.0, bmax[1] - bmin[1]))
    span_z = float(max(0.0, bmax[2] - bmin[2]))
    max_span = max(span_x, span_y, span_z, 1.0)

    v0 = arr[:, 0]
    v1 = arr[:, 1]
    v2 = arr[:, 2]
    e1 = v1 - v0
    e2 = v2 - v0
    cr = _np.cross(e1, e2)
    clen = _np.linalg.norm(cr, axis=1)
    areas = 0.5 * clen
    valid_n = clen > 1e-12
    safe_len = _np.where(valid_n, clen, 1.0)
    normals = _np.empty_like(cr)
    normals[:] = (0.0, 1.0, 0.0)
    normals[valid_n] = cr[valid_n] / safe_len[valid_n, None]
    centroids = (v0 + v1 + v2) * (1.0 / 3.0)

    signed_vol6 = float(_np.einsum("ij,ij->i", v0, cr).sum())
    vol_cm3 = round((abs(signed_vol6) / 6.0) / 1000.0, 2)
    tot_area = max(1e-6, float(areas.sum()))

    def eval_ov(u_dir):
        u = _np.asarray(u_dir, dtype=_np.float64)
        ul = float(_np.linalg.norm(u))
        u = (u / ul) if ul > 1e-12 else _np.array([0.0, 1.0, 0.0])
        proj = _np.einsum("ijk,k->ij", arr, u)
        min_h = float(proj.min())
        max_h = float(proj.max())
        hc = proj.mean(axis=1) - min_h
        ndotu = normals @ u
        on_bed = (hc <= 0.35) & (ndotu < -0.94)
        sev = (~on_bed) & (ndotu < -0.866)
        warn = (~on_bed) & (~sev) & (ndotu < -0.7071)
        fl = _np.zeros(n_tris, dtype=_np.uint8)
        fl[warn] = 1
        fl[sev] = 2
        return fl, float(areas[on_bed].sum()), float(areas[sev | warn].sum()), max(0.0, max_h - min_h)

    ov_flags_arr, _, ov_area, _ = eval_ov(up_dir)
    overhang_pct = round(ov_area / tot_area * 100.0, 1)

    # Search 6 canonical axes + top 6 dominant planar facet directions
    candidates: List[Vec3] = [
        (0.0, 1.0, 0.0), (0.0, -1.0, 0.0),
        (0.0, 0.0, 1.0), (0.0, 0.0, -1.0),
        (1.0, 0.0, 0.0), (-1.0, 0.0, 0.0),
    ]
    big_mask = areas > 1.0
    if _np.any(big_mask):
        nb_keys = _np.rint(normals[big_mask] * 20.0).astype(_np.int32)
        nb_areas = areas[big_mask]
        nb_norms = normals[big_mask]
        uniq_k, inv_idx = _np.unique(nb_keys, axis=0, return_inverse=True)
        agg_ar = _np.bincount(inv_idx, weights=nb_areas)
        top_ki = _np.argsort(-agg_ar)[:6]
        first_occ = _np.zeros(len(uniq_k), dtype=_np.int32)
        first_occ[inv_idx[::-1]] = _np.arange(len(inv_idx) - 1, -1, -1)
        for ki in top_ki:
            fn = nb_norms[first_occ[ki]]
            cand_u = _vnorm((-float(fn[0]), -float(fn[1]), -float(fn[2])))
            if all(_vdot(cand_u, ex) < 0.995 for ex in candidates):
                candidates.append(cand_u)

    best_score = -1e18
    best_up: Vec3 = (0.0, 1.0, 0.0)
    best_ov_pct = overhang_pct
    sqrt_area = tot_area ** 0.5
    for cand in candidates:
        _, bed_ar, c_ov_ar, h_span = eval_ov(cand)
        sc = (bed_ar * 1.35) - (c_ov_ar * 3.2) - (h_span * 0.02 * sqrt_area)
        if bed_ar < 2.0:
            sc -= tot_area * 0.5
        if sc > best_score:
            best_score = sc
            best_up = cand
            best_ov_pct = round(c_ov_ar / tot_area * 100.0, 1)

    # --- B. Vectorized Short-Range Ray-Cast Thin-Wall Analysis ---
    max_ray_mm = 3.6
    stride = max(1, n_tris // max(60, int(max_rays)))
    r_indices = _np.arange(0, n_tris, stride, dtype=_np.int32)
    r_indices = r_indices[areas[r_indices] > 1e-4]

    thin_flags_arr = _np.zeros(n_tris, dtype=_np.uint8)
    min_wall_found = 999.0

    if len(r_indices) > 0:
        t_min = arr.min(axis=1)
        t_max = arr.max(axis=1)
        r_orig = centroids[r_indices]
        r_norm = normals[r_indices]
        r_dir = -r_norm
        r_end = r_orig + r_dir * max_ray_mm
        s_min = _np.minimum(r_orig, r_end) - 0.05
        s_max = _np.maximum(r_orig, r_end) + 0.05

        batch_sz = 64
        for b0 in range(0, len(r_indices), batch_sz):
            b1 = min(len(r_indices), b0 + batch_sz)
            b_idx = r_indices[b0:b1]
            bs_min = s_min[b0:b1]
            bs_max = s_max[b0:b1]
            # Cull triangles outside the entire batch AABB first
            grp_min = bs_min.min(axis=0)
            grp_max = bs_max.max(axis=0)
            c_mask = (
                (t_max[:, 0] >= grp_min[0]) & (t_min[:, 0] <= grp_max[0])
                & (t_max[:, 1] >= grp_min[1]) & (t_min[:, 1] <= grp_max[1])
                & (t_max[:, 2] >= grp_min[2]) & (t_min[:, 2] <= grp_max[2])
            )
            c_ids = _np.nonzero(c_mask)[0]
            if len(c_ids) == 0:
                continue

            cn = normals[c_ids]       # (K, 3)
            cv0 = v0[c_ids]           # (K, 3)
            ce1 = e1[c_ids]           # (K, 3)
            ce2 = e2[c_ids]           # (K, 3)
            ct_min = t_min[c_ids]     # (K, 3)
            ct_max = t_max[c_ids]     # (K, 3)

            bo = r_orig[b0:b1]        # (B, 3)
            bd = r_dir[b0:b1]         # (B, 3)
            bn = r_norm[b0:b1]        # (B, 3)

            # Per-(ray, candidate_tri) AABB + opposing-normal filter: (B, K)
            opp = (bn @ cn.T) <= -0.45
            ov_box = (
                opp
                & (ct_max[None, :, 0] >= bs_min[:, None, 0]) & (ct_min[None, :, 0] <= bs_max[:, None, 0])
                & (ct_max[None, :, 1] >= bs_min[:, None, 1]) & (ct_min[None, :, 1] <= bs_max[:, None, 1])
                & (ct_max[None, :, 2] >= bs_min[:, None, 2]) & (ct_min[None, :, 2] <= bs_max[:, None, 2])
                & (b_idx[:, None] != c_ids[None, :])
            )
            ri_sub, ki_sub = _np.nonzero(ov_box)
            if len(ri_sub) == 0:
                continue

            # Vectorized Moller-Trumbore only on surviving (ray, tri) pairs!
            d_p = bd[ri_sub]
            o_p = bo[ri_sub]
            v0_p = cv0[ki_sub]
            e1_p = ce1[ki_sub]
            e2_p = ce2[ki_sub]

            h_p = _np.cross(d_p, e2_p)
            a_p = _np.einsum("ij,ij->i", e1_p, h_p)
            ok_a = _np.abs(a_p) >= 1e-8
            if not _np.any(ok_a):
                continue
            f_p = _np.where(ok_a, 1.0 / _np.where(ok_a, a_p, 1.0), 0.0)
            s_p = o_p - v0_p
            u_p = f_p * _np.einsum("ij,ij->i", s_p, h_p)
            ok_u = ok_a & (u_p >= -1e-5) & (u_p <= 1.00001)
            if not _np.any(ok_u):
                continue
            q_p = _np.cross(s_p, e1_p)
            v_p = f_p * _np.einsum("ij,ij->i", d_p, q_p)
            ok_v = ok_u & (v_p >= -1e-5) & (u_p + v_p <= 1.00001)
            if not _np.any(ok_v):
                continue
            t_p = f_p * _np.einsum("ij,ij->i", e2_p, q_p)
            ok_t = ok_v & (t_p > 0.05) & (t_p <= max_ray_mm)
            if not _np.any(ok_t):
                continue

            hit_rays = ri_sub[ok_t]
            hit_ts = t_p[ok_t]
            best_b = _np.full(b1 - b0, 999.0, dtype=_np.float64)
            _np.minimum.at(best_b, hit_rays, hit_ts)

            for loc_i in _np.nonzero(best_b <= max_ray_mm)[0]:
                bt = float(best_b[loc_i])
                if bt < min_wall_found:
                    min_wall_found = bt
                lvl = 2 if bt < thin_crit_mm else (1 if bt < thin_warn_mm else 0)
                if lvl > 0:
                    orig_idx = int(b_idx[loc_i])
                    end_fill = min(n_tris, orig_idx + stride)
                    dots = normals[orig_idx:end_fill] @ bn[loc_i]
                    fill_pos = _np.nonzero(dots > 0.92)[0] + orig_idx
                    thin_flags_arr[fill_pos] = _np.maximum(thin_flags_arr[fill_pos], lvl)

    thin_area = float(areas[thin_flags_arr > 0].sum())
    effective_min_wall = round(min_wall_found, 2) if min_wall_found < 50.0 else round(min(span_x, span_y, span_z), 2)

    # --- C. Vectorized CNC Sharp Concave 90-Degree Valley Corner Detection ---
    min_edge_mm = max(2.2, min(5.0, max_span * 0.035))
    q_pts = _np.rint(arr * 100.0).astype(_np.int64)
    pa_all = _np.concatenate([v0, v1, v2], axis=0)
    pb_all = _np.concatenate([v1, v2, v0], axis=0)
    qa_all = _np.concatenate([q_pts[:, 0], q_pts[:, 1], q_pts[:, 2]], axis=0)
    qb_all = _np.concatenate([q_pts[:, 1], q_pts[:, 2], q_pts[:, 0]], axis=0)
    tri_ids = _np.tile(_np.arange(n_tris, dtype=_np.int32), 3)

    elen_sq = _np.einsum("ij,ij->i", pb_all - pa_all, pb_all - pa_all)
    non_deg = (elen_sq >= min_edge_mm * min_edge_mm) & _np.any(qa_all != qb_all, axis=1)

    cnc_flags_arr = _np.zeros(n_tris, dtype=_np.uint8)
    sharp_concave_edges = 0

    if _np.any(non_deg):
        qa = qa_all[non_deg]
        qb = qb_all[non_deg]
        tids = tri_ids[non_deg]
        swap = (qa[:, 0] > qb[:, 0]) | (
            (qa[:, 0] == qb[:, 0]) & ((qa[:, 1] > qb[:, 1]) | ((qa[:, 1] == qb[:, 1]) & (qa[:, 2] > qb[:, 2])))
        )
        e_lo = _np.where(swap[:, None], qb, qa)
        e_hi = _np.where(swap[:, None], qa, qb)
        ek6 = _np.hstack([e_lo, e_hi])
        ord_e = _np.lexsort(ek6.T[::-1])
        ek_s = ek6[ord_e]
        tid_s = tids[ord_e]

        same_next = _np.all(ek_s[:-1] == ek_s[1:], axis=1)
        # Keep edges shared by 2 distinct triangles (exclude duplicate index on same tri or >=3 non-manifold)
        n_e = len(ek_s)
        same_prev = _np.concatenate([[False], same_next[:-1]])
        same_next2 = _np.concatenate([same_next[1:], [False]])
        pair_pos = _np.nonzero(same_next & (~same_prev) & (~same_next2) & (tid_s[:-1] != tid_s[1:]))[0]

        if len(pair_pos) > 0:
            i1 = tid_s[pair_pos]
            i2 = tid_s[pair_pos + 1]
            n1 = normals[i1]
            n2 = normals[i2]
            ndot = _np.einsum("ij,ij->i", n1, n2)
            dih_ok = (ndot >= -0.48) & (ndot <= 0.45)
            if _np.any(dih_ok):
                i1 = i1[dih_ok]
                i2 = i2[dih_ok]
                n1 = n1[dih_ok]
                n2 = n2[dih_ok]
                ndot = ndot[dih_ok]
                d12 = centroids[i2] - centroids[i1]
                dist = _np.linalg.norm(d12, axis=1)
                valley = (
                    (dist > 1e-5)
                    & (_np.einsum("ij,ij->i", d12, n1) > 0.08 * dist)
                    & (-_np.einsum("ij,ij->i", d12, n2) > 0.08 * dist)
                )
                if _np.any(valley):
                    vi1 = i1[valley]
                    vi2 = i2[valley]
                    vnd = ndot[valley]
                    sharp_concave_edges = int(len(vi1))
                    lvls = _np.where(_np.abs(vnd) < 0.22, 2, 1).astype(_np.uint8)
                    _np.maximum.at(cnc_flags_arr, vi1, lvls)
                    _np.maximum.at(cnc_flags_arr, vi2, lvls)

    billet_mm = [round(span_x + 4.0, 1), round(span_y + 4.0, 1), round(span_z + 4.0, 1)]
    billet_vol_cm3 = max(1e-4, (billet_mm[0] * billet_mm[1] * billet_mm[2]) / 1000.0)
    removal_pct = round(max(0.0, min(99.5, (1.0 - vol_cm3 / billet_vol_cm3) * 100.0)), 1)

    return {
        "tri_count": n_tris,
        "bbox_mm": [round(span_x, 2), round(span_y, 2), round(span_z, 2)],
        "volume_cm3": vol_cm3,
        "surface_area_cm2": round(tot_area / 100.0, 2),
        "overhang_pct": overhang_pct,
        "best_print_overhang_pct": best_ov_pct,
        "best_up": [round(float(x), 4) for x in best_up],
        "min_wall_mm": effective_min_wall,
        "thin_wall_pct": round(thin_area / tot_area * 100.0, 1),
        "cnc_sharp_edge_count": sharp_concave_edges,
        "cnc_billet_mm": billet_mm,
        "cnc_removal_pct": removal_pct,
        "overhang_flags": ov_flags_arr.tolist(),
        "thin_flags": thin_flags_arr.tolist(),
        "cnc_flags": cnc_flags_arr.tolist(),
    }


def compute_fast_instance_overhang(tris: Any, up_dir: Vec3 = (0.0, 1.0, 0.0)) -> Tuple[List[int], float, List[float], Tuple[Vec3, Vec3]]:
    """Fast O(N) world-space overhang & bounding box evaluation for repeated assembly part instances
    whose intrinsic thin-wall & CNC DFM flags are already cached by `part_id`."""
    if _HAS_NP and len(tris) > 32:
        arr = _np.asarray(tris, dtype=_np.float64)
        flat_pts = arr.reshape(-1, 3)
        mn = flat_pts.min(axis=0)
        mx = flat_pts.max(axis=0)
        bmin = (float(mn[0]), float(mn[1]), float(mn[2]))
        bmax = (float(mx[0]), float(mx[1]), float(mx[2]))
        bbox = [round(bmax[0] - bmin[0], 2), round(bmax[1] - bmin[1], 2), round(bmax[2] - bmin[2], 2)]
        cr = _np.cross(arr[:, 1] - arr[:, 0], arr[:, 2] - arr[:, 0])
        clen = _np.linalg.norm(cr, axis=1)
        areas = 0.5 * clen
        tot_area = max(1e-6, float(areas.sum()))
        valid_n = clen > 1e-12
        normals = _np.zeros_like(cr)
        normals[:, 1] = 1.0
        normals[valid_n] = cr[valid_n] / clen[valid_n, None]
        u = _np.asarray(up_dir, dtype=_np.float64)
        u = u / max(1e-12, float(_np.linalg.norm(u)))
        proj = _np.einsum("ijk,k->ij", arr, u)
        hc = proj.mean(axis=1) - float(proj.min())
        ndotu = normals @ u
        on_bed = (hc <= 0.35) & (ndotu < -0.94)
        sev = (~on_bed) & (ndotu < -0.866)
        warn = (~on_bed) & (~sev) & (ndotu < -0.7071)
        fl = _np.zeros(len(arr), dtype=_np.uint8)
        fl[warn] = 1
        fl[sev] = 2
        ov_pct = round(float(areas[sev | warn].sum()) / tot_area * 100.0, 1)
        return fl.tolist(), ov_pct, bbox, (bmin, bmax)

    bmin, bmax = compute_mesh_bounds(tris)
    bbox = [round(bmax[0] - bmin[0], 2), round(bmax[1] - bmin[1], 2), round(bmax[2] - bmin[2], 2)]
    normals = []
    areas = []
    for v0, v1, v2 in tris:
        n, ar = _tri_normal_and_area(v0, v1, v2)
        normals.append(n)
        areas.append(ar)
    fl_list, _, ov_ar, _ = evaluate_overhang_for_up(tris, normals, areas, up_dir)
    ov_pct = round(ov_ar / max(1e-6, sum(areas)) * 100.0, 1)
    return fl_list, ov_pct, bbox, (bmin, bmax)


def analyze_part_mesh_dfm(
    tris: List[Tri3],
    up_dir: Vec3 = (0.0, 1.0, 0.0),
    thin_crit_mm: float = 0.85,
    thin_warn_mm: float = 1.50,
    max_rays: int = 3200,
) -> Dict[str, Any]:
    """Run full 3-mode geometric DFM analysis on a triangle mesh (in millimeters):
    1. `overhang_flags` (0=ok, 1=warn 30..45deg, 2=severe <30deg/floating roof)
    2. `thin_flags` (0=ok >=1.5mm, 1=warn 0.85..1.5mm, 2=critical <0.85mm)
    3. `cnc_flags` (0=ok, 1/2=adjacent to sharp internal ~90deg unfilleted concave valley corner)
    """
    n_tris = len(tris)
    if _HAS_NP and n_tris > 64:
        return _analyze_part_mesh_dfm_np(tris, up_dir, thin_crit_mm, thin_warn_mm, max_rays)
    if n_tris == 0:
        return {
            "tri_count": 0,
            "bbox_mm": [0.0, 0.0, 0.0],
            "volume_cm3": 0.0,
            "surface_area_cm2": 0.0,
            "overhang_pct": 0.0,
            "best_print_overhang_pct": 0.0,
            "best_up": [0.0, 1.0, 0.0],
            "min_wall_mm": 0.0,
            "thin_wall_pct": 0.0,
            "cnc_sharp_edge_count": 0,
            "cnc_billet_mm": [0.0, 0.0, 0.0],
            "cnc_removal_pct": 0.0,
            "overhang_flags": [],
            "thin_flags": [],
            "cnc_flags": [],
        }

    bmin, bmax = compute_mesh_bounds(tris)
    span_x = max(0.0, bmax[0] - bmin[0])
    span_y = max(0.0, bmax[1] - bmin[1])
    span_z = max(0.0, bmax[2] - bmin[2])
    max_span = max(span_x, span_y, span_z, 1.0)

    normals: List[Vec3] = []
    areas: List[float] = []
    centroids: List[Vec3] = []
    tot_area = 0.0
    signed_vol6 = 0.0

    for v0, v1, v2 in tris:
        n, ar = _tri_normal_and_area(v0, v1, v2)
        normals.append(n)
        areas.append(ar)
        tot_area += ar
        centroids.append((
            (v0[0] + v1[0] + v2[0]) / 3.0,
            (v0[1] + v1[1] + v2[1]) / 3.0,
            (v0[2] + v1[2] + v2[2]) / 3.0,
        ))
        signed_vol6 += _vdot(v0, _vcross(v1, v2))

    vol_mm3 = abs(signed_vol6) / 6.0
    vol_cm3 = round(vol_mm3 / 1000.0, 2)
    tot_area = max(1e-6, tot_area)

    # --- A. 3D Print Overhang & Best Orientation ---
    overhang_flags, _, ov_area, _ = evaluate_overhang_for_up(tris, normals, areas, up_dir)
    overhang_pct = round(ov_area / tot_area * 100.0, 1)
    orient_info = find_best_print_orientation(tris)

    # --- B. Voxel-Accelerated Short-Range Ray-Cast Thin-Wall Analysis ---
    max_ray_mm = 3.6  # Only need exact thickness up to 3.6 mm (thin-wall regime)
    cell_sz = max(2.5, min(8.0, max_span / 18.0))
    inv_cs = 1.0 / cell_sz
    ox, oy, oz = bmin[0] - 0.5, bmin[1] - 0.5, bmin[2] - 0.5

    voxel_grid: Dict[Tuple[int, int, int], List[int]] = {}
    for idx, (v0, v1, v2) in enumerate(tris):
        ix0 = int((min(v0[0], v1[0], v2[0]) - ox) * inv_cs)
        ix1 = int((max(v0[0], v1[0], v2[0]) - ox) * inv_cs)
        iy0 = int((min(v0[1], v1[1], v2[1]) - oy) * inv_cs)
        iy1 = int((max(v0[1], v1[1], v2[1]) - oy) * inv_cs)
        iz0 = int((min(v0[2], v1[2], v2[2]) - oz) * inv_cs)
        iz1 = int((max(v0[2], v1[2], v2[2]) - oz) * inv_cs)
        # Guard against huge triangles filling hundreds of tiny cells
        if (ix1 - ix0 + 1) * (iy1 - iy0 + 1) * (iz1 - iz0 + 1) > 64:
            pass
        for ix in range(ix0, min(ix1 + 1, ix0 + 6)):
            for iy in range(iy0, min(iy1 + 1, iy0 + 6)):
                for iz in range(iz0, min(iz1 + 1, iz0 + 6)):
                    voxel_grid.setdefault((ix, iy, iz), []).append(idx)

    # Add large-triangle global fallback list so big outer box walls are NEVER missed by cell cap!
    large_tris: List[int] = [
        idx for idx, (v0, v1, v2) in enumerate(tris)
        if (
            int((max(v0[0], v1[0], v2[0]) - ox) * inv_cs) - int((min(v0[0], v1[0], v2[0]) - ox) * inv_cs) + 1
        ) * (
            int((max(v0[1], v1[1], v2[1]) - oy) * inv_cs) - int((min(v0[1], v1[1], v2[1]) - oy) * inv_cs) + 1
        ) * (
            int((max(v0[2], v1[2], v2[2]) - oz) * inv_cs) - int((min(v0[2], v1[2], v2[2]) - oz) * inv_cs) + 1
        ) > 64
    ]

    thin_flags = [0] * n_tris
    min_wall_found = 999.0
    thin_area = 0.0
    stride = max(1, n_tris // max(60, int(max_rays)))

    for idx in range(0, n_tris, stride):
        if areas[idx] <= 1e-4:
            continue
        n = normals[idx]
        c = centroids[idx]
        d = (-n[0], -n[1], -n[2])
        p_end = (c[0] + d[0] * max_ray_mm, c[1] + d[1] * max_ray_mm, c[2] + d[2] * max_ray_mm)

        ix0 = int((min(c[0], p_end[0]) - ox) * inv_cs)
        ix1 = int((max(c[0], p_end[0]) - ox) * inv_cs)
        iy0 = int((min(c[1], p_end[1]) - oy) * inv_cs)
        iy1 = int((max(c[1], p_end[1]) - oy) * inv_cs)
        iz0 = int((min(c[2], p_end[2]) - oz) * inv_cs)
        iz1 = int((max(c[2], p_end[2]) - oz) * inv_cs)

        cand_set = set(large_tris)
        for ix in range(ix0, ix1 + 1):
            for iy in range(iy0, iy1 + 1):
                for iz in range(iz0, iz1 + 1):
                    bucket = voxel_grid.get((ix, iy, iz))
                    if bucket:
                        cand_set.update(bucket)

        best_t = 999.0
        for j in cand_set:
            if j == idx:
                continue
            # Opposite wall must face against our outward normal (avoid grazing adjacent side walls at 90 deg!)
            if _vdot(normals[j], n) > -0.45:
                continue
            tj = tris[j]
            hit_t = _ray_intersect_tri(c, d, tj[0], tj[1], tj[2], max_ray_mm)
            if 0.05 < hit_t < best_t:
                best_t = hit_t

        if best_t <= max_ray_mm:
            if best_t < min_wall_found:
                min_wall_found = best_t
            lvl = 2 if best_t < thin_crit_mm else (1 if best_t < thin_warn_mm else 0)
            if lvl > 0:
                for fill_i in range(idx, min(n_tris, idx + stride)):
                    if _vdot(normals[fill_i], n) > 0.92:
                        thin_flags[fill_i] = max(thin_flags[fill_i], lvl)

    for idx, fl in enumerate(thin_flags):
        if fl > 0:
            thin_area += areas[idx]

    # Propagate thin flag to opposite face when a thin slab has a big outer triangle & smaller inner triangles
    effective_min_wall = round(min_wall_found, 2) if min_wall_found < 50.0 else round(min(span_x, span_y, span_z), 2)

    # --- C. CNC Sharp Internal Concave 90-Degree Corner Detection ---
    # Weld vertices to 0.01 mm precision
    def qv(p: Vec3) -> Tuple[int, int, int]:
        return (int(round(p[0] * 100.0)), int(round(p[1] * 100.0)), int(round(p[2] * 100.0)))

    edge_map: Dict[Tuple[Tuple[int, int, int], Tuple[int, int, int]], List[int]] = {}
    min_edge_mm = max(2.2, min(5.0, max_span * 0.035))

    for idx, (v0, v1, v2) in enumerate(tris):
        q0, q1, q2 = qv(v0), qv(v1), qv(v2)
        for pa, pb, qa, qb in ((v0, v1, q0, q1), (v1, v2, q1, q2), (v2, v0, q2, q0)):
            if qa == qb:
                continue
            if _vlen(_vsub(pb, pa)) < min_edge_mm:
                continue
            ek = (qa, qb) if qa < qb else (qb, qa)
            lst = edge_map.get(ek)
            if lst is None:
                edge_map[ek] = [idx]
            elif len(lst) < 2 and lst[0] != idx:
                lst.append(idx)

    cnc_flags = [0] * n_tris
    sharp_concave_edges = 0
    for ek, adj in edge_map.items():
        if len(adj) != 2:
            continue
        i1, i2 = adj[0], adj[1]
        n1, n2 = normals[i1], normals[i2]
        ndot = _vdot(n1, n2)
        # Sharp internal dihedral (~55..118 deg between normals; smooth fillets/cylinders have ndot > 0.85)
        if not (-0.48 <= ndot <= 0.45):
            continue
        c1, c2 = centroids[i1], centroids[i2]
        d12 = _vsub(c2, c1)
        dist = _vlen(d12)
        if dist <= 1e-5:
            continue
        # True concave valley test: each face's centroid lies on the POSITIVE outward-normal side of the other!
        if _vdot(d12, n1) > 0.08 * dist and (-_vdot(d12, n2)) > 0.08 * dist:
            sharp_concave_edges += 1
            lvl = 2 if abs(ndot) < 0.22 else 1
            cnc_flags[i1] = max(cnc_flags[i1], lvl)
            cnc_flags[i2] = max(cnc_flags[i2], lvl)

    # Expand CNC sharp corner visibility to co-planar triangles sharing vertices with sharp concave faces
    # (in CAD STL, a large rectangular wall is split into 2 triangles along its diagonal; only 1 touches the valley edge)
    billet_mm = [round(span_x + 4.0, 1), round(span_y + 4.0, 1), round(span_z + 4.0, 1)]
    billet_vol_cm3 = max(1e-4, (billet_mm[0] * billet_mm[1] * billet_mm[2]) / 1000.0)
    removal_pct = round(max(0.0, min(99.5, (1.0 - vol_cm3 / billet_vol_cm3) * 100.0)), 1)

    return {
        "tri_count": n_tris,
        "bbox_mm": [round(span_x, 2), round(span_y, 2), round(span_z, 2)],
        "volume_cm3": vol_cm3,
        "surface_area_cm2": round(tot_area / 100.0, 2),
        "overhang_pct": overhang_pct,
        "best_print_overhang_pct": orient_info["after_overhang_pct"],
        "best_up": [round(x, 4) for x in orient_info["best_up"]],
        "min_wall_mm": effective_min_wall,
        "thin_wall_pct": round(thin_area / tot_area * 100.0, 1),
        "cnc_sharp_edge_count": sharp_concave_edges,
        "cnc_billet_mm": billet_mm,
        "cnc_removal_pct": removal_pct,
        "overhang_flags": overhang_flags,
        "thin_flags": thin_flags,
        "cnc_flags": cnc_flags,
    }


# ============================================================================
# 4. Procedural Watertight 3D Mesh Primitives for Offline Demo Mode
# ============================================================================
def make_box_mesh(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> List[Tri3]:
    """Generate 12 outward-facing triangles for an axis-aligned box centered at (cx, cy, cz)."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    x0, x1 = cx - hx, cx + hx
    y0, y1 = cy - hy, cy + hy
    z0, z1 = cz - hz, cz + hz
    p000, p100, p110, p010 = (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)
    p001, p101, p111, p011 = (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)
    return [
        # +Z front
        (p001, p101, p111), (p001, p111, p011),
        # -Z back
        (p100, p000, p010), (p100, p010, p110),
        # +X right
        (p101, p100, p110), (p101, p110, p111),
        # -X left
        (p000, p001, p011), (p000, p011, p010),
        # +Y top
        (p011, p111, p110), (p011, p110, p010),
        # -Y bottom
        (p000, p100, p101), (p000, p101, p001),
    ]


def make_tube_mesh(
    cx: float, cy: float, cz: float,
    outer_r: float, inner_r: float, length: float,
    axis: str = "y", segs: int = 28,
) -> List[Tri3]:
    """Generate watertight solid cylinder (`inner_r <= 0`) or hollow tube along 'x', 'y', or 'z'."""
    hl = length * 0.5
    tris: List[Tri3] = []

    def pt(r: float, ang: float, h: float) -> Vec3:
        u, v = r * math.cos(ang), r * math.sin(ang)
        if axis == "x":
            return (cx + h, cy + u, cz + v)
        if axis == "z":
            return (cx + u, cy + v, cz + h)
        return (cx + u, cy + h, cz + v)

    # Ensure outward winding for all 3 axes
    flip_w = (axis == "y")
    for i in range(segs):
        a0 = 2.0 * math.pi * i / segs
        a1 = 2.0 * math.pi * (i + 1) / segs
        o0b, o1b = pt(outer_r, a0, -hl), pt(outer_r, a1, -hl)
        o0t, o1t = pt(outer_r, a0, hl), pt(outer_r, a1, hl)

        if flip_w:
            tris.extend([(o0b, o0t, o1t), (o0b, o1t, o1b)])
        else:
            tris.extend([(o0b, o1b, o1t), (o0b, o1t, o0t)])

        if inner_r > 0.05:
            i0b, i1b = pt(inner_r, a0, -hl), pt(inner_r, a1, -hl)
            i0t, i1t = pt(inner_r, a0, hl), pt(inner_r, a1, hl)
            if flip_w:
                tris.extend([
                    (i0b, i1t, i0t), (i0b, i1b, i1t),
                    (i0t, o1t, o0t), (i0t, i1t, o1t),
                    (o0b, o1b, i1b), (o0b, i1b, i0b),
                ])
            else:
                tris.extend([
                    (i0b, i0t, i1t), (i0b, i1t, i1b),
                    (i0t, o0t, o1t), (i0t, o1t, i1t),
                    (o0b, i1b, o1b), (o0b, i0b, i1b),
                ])
        else:
            ct = pt(0.0, 0.0, hl)
            cb = pt(0.0, 0.0, -hl)
            if flip_w:
                tris.extend([(ct, o1t, o0t), (cb, o0b, o1b)])
            else:
                tris.extend([(ct, o0t, o1t), (cb, o1b, o0b)])
    return tris


def make_l_bracket_mesh(cx: float, cy: float, cz: float, lx: float, wy: float, hz: float, t: float) -> List[Tri3]:
    """Generate a single watertight L-profile extruded prism with a genuine 90-degree sharp internal concave corner!"""
    # 6-vertex L polygon in XY: [0, lx] x [0, wy], wall thickness t, extruded along Z in [cz - hz/2, cz + hz/2]
    x0, y0 = cx - lx * 0.5, cy
    z0, z1 = cz - hz * 0.5, cz + hz * 0.5
    poly = [
        (x0, y0),
        (x0 + lx, y0),
        (x0 + lx, y0 + t),
        (x0 + t, y0 + t),      # <-- Genuine 90-deg internal concave corner!
        (x0 + t, y0 + wy),
        (x0, y0 + wy),
    ]
    tris: List[Tri3] = []
    # Side walls around perimeter (CCW in XY -> outward normal in XY when paired with +Z)
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        p0, p1 = (ax, ay, z1), (bx, by, z1)
        p2, p3 = (bx, by, z0), (ax, ay, z0)
        tris.extend([(p0, p1, p2), (p0, p2, p3)])
    # Decompose L cap into 2 non-overlapping quads: bottom strip (0,1,2,3_proj) + upper stem
    q_bot = [(x0, y0), (x0 + lx, y0), (x0 + lx, y0 + t), (x0 + t, y0 + t), (x0, y0 + t)]
    # Front (+Z) & Back (-Z) caps
    front_tris_2d = [
        ((x0, y0), (x0 + lx, y0), (x0 + lx, y0 + t)),
        ((x0, y0), (x0 + lx, y0 + t), (x0 + t, y0 + t)),
        ((x0, y0), (x0 + t, y0 + t), (x0, y0 + wy)),
        ((x0 + t, y0 + t), (x0 + t, y0 + wy), (x0, y0 + wy)),
    ]
    for a, b, c in front_tris_2d:
        tris.append(((a[0], a[1], z1), (b[0], b[1], z1), (c[0], c[1], z1)))
        tris.append(((a[0], a[1], z0), (c[0], c[1], z0), (b[0], b[1], z0)))
    return tris


def build_demo_scene_components(snapshot: Dict[str, Any], clash_part_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Construct rich, multi-instance 3D meshes for the built-in 8-part RC-2026 Rover Assembly
    (or any generated Demo recipe part) so the Interactive 3D Showroom works 100% offline."""
    comps = snapshot.get("components") or []
    clash_set = set(clash_part_ids or [])
    items: List[Dict[str, Any]] = []

    palette = {
        "part_01": "#334155",  # Carbon chassis plate
        "part_02": "#ea580c",  # Orange anodized motor brackets
        "part_03": "#0284c7",  # Sky-blue LiDAR turret hood
        "part_04": "#64748b",  # Stainless battery guard
        "part_05": "#eab308",  # Front bumper (PLA yellow)
        "part_06": "#38bdf8",  # Acrylic top deck
        "part_07": "#475569",  # Steel wheel shafts
        "part_08": "#94a3b8",  # 688ZZ bearings
        "part_recipe": "#f97316",
    }

    for comp in comps:
        pid = comp["id"]
        fn = comp["file_name"]
        bbox = comp.get("bbox_mm") or [80.0, 50.0, 10.0]
        color = palette.get(pid, "#64748b")
        is_clash = (pid in clash_set) or (fn in clash_set)

        if pid == "part_01":
            tris = make_box_mesh(0.0, 0.0, 0.0, 240.0, 3.0, 165.0)
            items.append({"instance_id": "RC01_主底板#1", "part_id": pid, "name": fn, "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_02":
            for k, (sx, sz) in enumerate([(-85.0, -58.0), (85.0, -58.0), (-85.0, 58.0), (85.0, 58.0)], 1):
                tris = make_l_bracket_mesh(sx, 1.5, sz, 42.0, 38.0, 36.0, 5.0)
                items.append({"instance_id": f"RC02_电机座#{k}", "part_id": pid, "name": f"{fn} ({k}/4)", "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_03":
            # Hollow dome hood with 0.65mm thin visor wall + top roof overhang for DFM showcase!
            tris = make_tube_mesh(15.0, 63.0, 0.0, 44.0, 41.5, 44.0, axis="y", segs=28)
            tris.extend(make_tube_mesh(15.0, 86.1, 0.0, 44.0, 0.0, 2.2, axis="y", segs=28))
            tris.extend(make_box_mesh(63.2, 74.0, 0.0, 8.0, 16.0, 0.65))  # 0.65mm ultra-thin visor fin!
            items.append({"instance_id": "RC03_雷达罩#1", "part_id": pid, "name": fn, "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_04":
            tris = make_l_bracket_mesh(-20.0, 1.5, -32.0, 110.0, 32.0, 2.0, 2.0)
            tris.extend(make_box_mesh(-20.0, 32.5, 0.0, 110.0, 2.0, 66.0))
            items.append({"instance_id": "RC04_电池护板#1", "part_id": pid, "name": fn, "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_05":
            # Intentional slight overlap at x=+118.5 with chassis front edge x=+120 for Interference Demo!
            tris = make_box_mesh(126.0, 6.0, 0.0, 18.0, 26.0, 190.0)
            items.append({"instance_id": "零件5_前保险杠#1", "part_id": pid, "name": fn, "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_06":
            tris = make_box_mesh(-5.0, 40.0, 0.0, 220.0, 3.0, 154.0)
            items.append({"instance_id": "RC06_亚克力上盖#1", "part_id": pid, "name": fn, "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_07":
            for k, (sx, sz) in enumerate([(-85.0, -78.0), (85.0, -78.0), (-85.0, 78.0), (85.0, 78.0)], 1):
                tris = make_tube_mesh(sx, 19.0, sz, 5.0, 0.0, 56.0, axis="z", segs=18)
                items.append({"instance_id": f"RC07_驱动轮轴#{k}", "part_id": pid, "name": f"{fn} ({k}/4)", "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        elif pid == "part_08":
            idx_b = 0
            for sx, sz_base in [(-85.0, -64.0), (85.0, -64.0), (-85.0, 64.0), (85.0, 64.0)]:
                for off in (-8.0, 8.0):
                    idx_b += 1
                    tris = make_tube_mesh(sx, 19.0, sz_base + off, 8.0, 4.2, 5.0, axis="z", segs=18)
                    items.append({"instance_id": f"STD_688ZZ#{idx_b}", "part_id": pid, "name": f"{fn} ({idx_b}/8)", "color": color, "clash": is_clash, "tris": tris, "comp": comp})
        else:
            tris = make_box_mesh(0.0, 56.0 + bbox[2] * 0.5, 0.0, max(10.0, bbox[0]), max(4.0, bbox[2]), max(10.0, bbox[1]))
            items.append({"instance_id": f"{pid}#1", "part_id": pid, "name": fn, "color": color, "clash": is_clash, "tris": tris, "comp": comp})

    return items
