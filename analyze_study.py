"""Parse OpenFOAM study logs/fields, evaluate pre-registered criteria, and generate plots."""

import json
import math
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

from check_case import check_case
from study_config import CRITERIA, PROBES

# Visual style palette
INK = "#142F42"
TEAL = "#006C62"
BODY = "#253C4B"
GRID = "#DCE6EC"
AMBER = "#B45309"
CRIMSON = "#B42318"
BLUE = "#1D4ED8"
SLATE = "#64748B"
PURPLE = "#6D28D9"
SAGE = "#2F855A"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 8.5,
        "axes.titlesize": 9.8,
        "axes.titleweight": "bold",
        "axes.labelsize": 8.5,
        "axes.edgecolor": "#9FB3C2",
        "axes.linewidth": 0.7,
        "xtick.color": BODY,
        "ytick.color": BODY,
        "text.color": INK,
        "legend.fontsize": 7.4,
        "legend.framealpha": 0.92,
        "legend.edgecolor": "#CFDCE4",
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
)


def parse_foam_internal_vectors(path: Path) -> np.ndarray:
    text = path.read_text()
    after = text.split("internalField", 1)[1]
    body = after.split("\n(\n", 1)[1].split("\n)", 1)[0]
    nums = np.fromstring(body.replace("(", " ").replace(")", " "), sep=" ")
    return nums.reshape(-1, 3)


def build_rectilinear_grid(case_dir: Path, field_path: Path):
    c = parse_foam_internal_vectors(case_dir / "0" / "C")
    u = parse_foam_internal_vectors(field_path)
    assert c.shape == u.shape, f"Shape mismatch: C={c.shape}, U={u.shape}"
    xs = np.unique(np.round(c[:, 0], 10))
    ys = np.unique(np.round(c[:, 1], 10))
    zs = np.unique(np.round(c[:, 2], 10))
    assert len(xs) * len(ys) * len(zs) == len(c), (
        f"Non-rectilinear grid: {len(xs)}x{len(ys)}x{len(zs)} != {len(c)}"
    )
    ix = np.searchsorted(xs, np.round(c[:, 0], 10))
    iy = np.searchsorted(ys, np.round(c[:, 1], 10))
    iz = np.searchsorted(zs, np.round(c[:, 2], 10))
    grid = np.empty((len(xs), len(ys), len(zs), 3), dtype=float)
    grid[ix, iy, iz, :] = u
    return xs, ys, zs, grid, c, u


def trilinear_sample(xs, ys, zs, grid, pt):
    x, y, z = pt

    def bracket(arr, val):
        if val <= arr[0]:
            return 0, 0, 0.0
        if val >= arr[-1]:
            return len(arr) - 1, len(arr) - 1, 0.0
        hi = int(np.searchsorted(arr, val))
        lo = hi - 1
        t = (val - arr[lo]) / (arr[hi] - arr[lo])
        return lo, hi, float(t)

    i0, i1, tx = bracket(xs, x)
    j0, j1, ty = bracket(ys, y)
    k0, k1, tz = bracket(zs, z)
    val = (
        grid[i0, j0, k0] * (1 - tx) * (1 - ty) * (1 - tz)
        + grid[i1, j0, k0] * tx * (1 - ty) * (1 - tz)
        + grid[i0, j1, k0] * (1 - tx) * ty * (1 - tz)
        + grid[i1, j1, k0] * tx * ty * (1 - tz)
        + grid[i0, j0, k1] * (1 - tx) * (1 - ty) * tz
        + grid[i1, j0, k1] * tx * (1 - ty) * tz
        + grid[i0, j1, k1] * (1 - tx) * ty * tz
        + grid[i1, j1, k1] * tx * ty * tz
    )
    return val


def parse_solve_log(path: Path) -> dict:
    text = path.read_text()
    pat = re.compile(
        r"Solving for (\w+), Initial residual = ([^,]+), Final residual = ([^,]+)"
    )
    cont_pat = re.compile(
        r"time step continuity errors : sum local = ([^,]+), global = ([^,]+), cumulative = (\S+)"
    )
    exec_pat = re.compile(r"ExecutionTime = ([0-9.eE+-]+) s\s+ClockTime = ([0-9.eE+-]+) s")
    iters = []
    init_res = {k: [] for k in ["Ux", "Uy", "Uz", "p", "k", "epsilon"]}
    final_res = {k: [] for k in ["Ux", "Uy", "Uz", "p", "k", "epsilon"]}
    cont_local, cont_global, cont_cum = [], [], []
    exec_time = None
    clock_time = None
    bounding_msgs = 0

    cur_t = None
    for line in text.splitlines():
        if line.startswith("Time = "):
            cur_t = int(line.split("=", 1)[1].strip().rstrip("s"))
            iters.append(cur_t)
        elif "bounding " in line.lower() or "negative" in line.lower():
            bounding_msgs += 1
        else:
            m = pat.search(line)
            if m and cur_t is not None:
                fld = m.group(1)
                if fld in init_res:
                    init_res[fld].append(float(m.group(2)))
                    final_res[fld].append(float(m.group(3)))
                continue
            mc = cont_pat.search(line)
            if mc:
                cont_local.append(float(mc.group(1)))
                cont_global.append(float(mc.group(2)))
                cont_cum.append(float(mc.group(3)))
                continue
            me = exec_pat.search(line)
            if me:
                exec_time = float(me.group(1))
                clock_time = float(me.group(2))

    return {
        "iters": iters,
        "init_res": init_res,
        "final_res": final_res,
        "cont_local": cont_local,
        "cont_global": cont_global,
        "cont_cum": cont_cum,
        "execution_time_s": exec_time,
        "clock_time_s": clock_time,
        "bounding_msgs": bounding_msgs,
        "completed": "End" in text.splitlines()[-5:],
    }


def parse_probes(path: Path) -> dict:
    lines = path.read_text().splitlines()
    coords = []
    times = []
    vecs = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("# Probe"):
            m = re.search(r"\(([^)]+)\)", s)
            coords.append([float(x) for x in m.group(1).split()])
        elif s.startswith("#"):
            continue
        else:
            parts = s.split("(", 1)
            times.append(int(float(parts[0].strip())))
            # parse all (vx vy vz) groups
            groups = re.findall(r"\(([^)]+)\)", s)
            vecs.append([[float(x) for x in g.split()] for g in groups])
    arr = np.array(vecs, dtype=float)  # (T, P, 3)
    spd = np.linalg.norm(arr, axis=2)  # (T, P)
    return {"coords": coords, "times": np.array(times), "vecs": arr, "speed": spd}


def parse_time_log(path: Path) -> dict:
    txt = path.read_text()
    out = {}
    m = re.search(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\):\s*(\S+)", txt)
    if m:
        raw = m.group(1).strip()
        out["elapsed_raw"] = raw
        parts = [float(p) for p in raw.split(":")]
        if len(parts) == 2:
            out["elapsed_s"] = parts[0] * 60 + parts[1]
        elif len(parts) == 3:
            out["elapsed_s"] = parts[0] * 3600 + parts[1] * 60 + parts[2]
        else:
            out["elapsed_s"] = parts[0]
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", txt)
    if m:
        out["max_rss_kib"] = int(m.group(1))
        out["max_rss_mib"] = int(m.group(1)) / 1024.0
    m = re.search(r"User time \(seconds\):\s*([0-9.]+)", txt)
    if m:
        out["user_s"] = float(m.group(1))
    m = re.search(r"System time \(seconds\):\s*([0-9.]+)", txt)
    if m:
        out["sys_s"] = float(m.group(1))
    m = re.search(r"Exit status:\s*(\d+)", txt)
    if m:
        out["exit_status"] = int(m.group(1))
    return out


def parse_check_log(path: Path) -> dict:
    txt = path.read_text()
    out = {"mesh_ok": "Mesh OK." in txt}
    for key, pat in [
        ("cells", r"cells:\s+(\d+)"),
        ("total_volume", r"Total volume = ([0-9.eE+-]+)"),
        ("max_aspect_ratio", r"Max aspect ratio = ([0-9.eE+-]+)"),
        ("max_non_orth", r"Mesh non-orthogonality Max:\s*([0-9.eE+-]+)"),
        ("avg_non_orth", r"average:\s*([0-9.eE+-]+)"),
        ("max_skewness", r"Max skewness = ([0-9.eE+-]+)"),
        ("min_volume", r"Min volume = ([0-9.eE+-]+)"),
        ("max_volume", r"Max volume = ([0-9.eE+-]+)"),
    ]:
        m = re.search(pat, txt)
        if m:
            val_s = m.group(1).rstrip(".")
            out[key] = float(val_s) if key != "cells" else int(val_s)
    patches = {}
    in_patch = False
    for line in txt.splitlines():
        if line.strip().startswith("Patch ") and "Faces" in line:
            in_patch = True
            continue
        if in_patch:
            if not line.strip():
                in_patch = False
                continue
            parts = line.split()
            if len(parts) >= 3 and parts[1].isdigit():
                patches[parts[0]] = int(parts[1])
    out["patches"] = patches
    return out


def jet_reach_m(z_grid, speeds, threshold):
    # Travel downward from ceiling z=3.0 m until centerline speed drops below threshold.
    # z_grid is ascending; reverse to scan top -> bottom.
    z_desc = z_grid[::-1]
    u_desc = speeds[::-1]
    # Find first point from ceiling where jet has established above threshold (or start at z=2.95)
    for k in range(len(z_desc)):
        if u_desc[k] < threshold:
            if k == 0:
                return {"reached_floor": False, "z_m": float(z_desc[0]), "throw_m": float(3.0 - z_desc[0])}
            # linear interpolation
            u0, u1 = u_desc[k - 1], u_desc[k]
            z0, z1 = z_desc[k - 1], z_desc[k]
            frac = (threshold - u0) / (u1 - u0) if u1 != u0 else 0.0
            z_cross = z0 + frac * (z1 - z0)
            return {"reached_floor": False, "z_m": float(z_cross), "throw_m": float(3.0 - z_cross)}
    return {"reached_floor": True, "z_m": float(z_desc[-1]), "throw_m": float(3.0 - z_desc[-1])}


def analyze_case(case_dir: Path) -> dict:
    meta = json.loads((case_dir / "case_meta.json").read_text())
    flux = check_case(case_dir, strict=False)
    log = parse_solve_log(case_dir / "solve.log")
    probes = parse_probes(case_dir / "postProcessing" / "occupiedProbes" / "0" / "U")
    tinfo = parse_time_log(case_dir / "time.log")
    cmesh = parse_check_log(case_dir / "check.log")
    peak_raw = (case_dir / "peak.bytes").read_text().strip()
    peak_mib = int(peak_raw) / (1024 * 1024) if peak_raw.isdigit() else None
    foam_ver = (case_dir / "foam_version.txt").read_text().strip() if (case_dir / "foam_version.txt").exists() else "unknown"

    end_t = meta["end_time"]
    w = CRITERIA["trailing_window"]
    iters = np.array(log["iters"])
    mask_last = (iters >= end_t - w + 1) & (iters <= end_t)
    assert int(mask_last.sum()) == w, f"Expected {w} trailing iters, got {mask_last.sum()}"

    res_summary = {}
    all_res_strict_pass = True
    for fld in ["Ux", "Uy", "Uz", "p", "k", "epsilon"]:
        arr = np.array(log["init_res"][fld])
        tail = arr[mask_last]
        x_tail = iters[mask_last]
        # log10 slope in decades per 1000 iterations
        slope = float(np.polyfit(x_tail, np.log10(np.maximum(tail, 1e-30)), 1)[0] * 1000.0)
        mx = float(tail.max())
        strict_ok = mx <= CRITERIA["residual_max_strict"]
        if not strict_ok:
            all_res_strict_pass = False
        res_summary[fld] = {
            "at_500": float(arr[499]) if len(arr) >= 500 else None,
            "final": float(arr[-1]),
            "tail_min": float(tail.min()),
            "tail_mean": float(tail.mean()),
            "tail_median": float(np.median(tail)),
            "tail_max": mx,
            "tail_log10_slope_per_1k": slope,
            "strict_pass": strict_ok,
            "p_marginal_pass": (mx <= CRITERIA["residual_p_marginal"]) if fld == "p" else None,
        }

    # Continuity errors over trailing window
    cl_tail = np.array(log["cont_local"])[mask_last]
    cg_tail = np.abs(np.array(log["cont_global"])[mask_last])
    cont_summary = {
        "final_sum_local": float(log["cont_local"][-1]),
        "final_global": float(log["cont_global"][-1]),
        "final_cumulative": float(log["cont_cum"][-1]),
        "tail_max_sum_local": float(cl_tail.max()),
        "tail_max_abs_global": float(cg_tail.max()),
        "diag_pass": bool(
            cg_tail.max() <= CRITERIA["cont_global_diag"]
            and cl_tail.max() <= CRITERIA["cont_local_diag"]
        ),
    }

    # Probe stability over trailing 500-iter window & prev 500-iter window
    ptimes = probes["times"]
    pmask_last = (ptimes >= end_t - w + 1) & (ptimes <= end_t)
    pmask_prev = (ptimes >= end_t - 2 * w + 1) & (ptimes <= end_t - w)
    idx_500 = int(np.where(ptimes == 500)[0][0]) if 500 in ptimes else None
    idx_400 = int(np.where(ptimes == 400)[0][0]) if 400 in ptimes else None
    idx_m100 = int(np.where(ptimes == end_t - 100)[0][0]) if (end_t - 100) in ptimes else None
    idx_m500 = int(np.where(ptimes == end_t - 500)[0][0]) if (end_t - 500) in ptimes else None
    idx_end = int(np.where(ptimes == end_t)[0][0])

    # Load final 3D field for exact trilinear cross-check, nearest-cell check, centerline & slice
    xs, ys, zs, grid, cell_c, cell_u = build_rectilinear_grid(case_dir, case_dir / str(end_t) / "U")

    probe_summary = []
    all_probes_pass = True
    max_interp_diff = 0.0
    for pi, (pid, xyz, role) in enumerate(PROBES):
        # Verify probe coords match meta/OpenFOAM header
        hdr_xyz = probes["coords"][pi]
        assert np.allclose(hdr_xyz, xyz, atol=1e-9), f"Probe {pid} mismatch: {hdr_xyz} vs {xyz}"
        spd_all = probes["speed"][:, pi]
        tail = spd_all[pmask_last]
        prev = spd_all[pmask_prev] if pmask_prev.sum() == w else None

        mean_last = float(tail.mean())
        std_last = float(tail.std(ddof=0))
        min_last = float(tail.min())
        max_last = float(tail.max())
        rng_last = max_last - min_last
        mean_prev = float(prev.mean()) if prev is not None else None
        drift = abs(mean_last - mean_prev) if mean_prev is not None else None

        tol_rng = max(CRITERIA["probe_range_abs"], CRITERIA["probe_range_rel"] * mean_last)
        tol_std = max(CRITERIA["probe_std_abs"], CRITERIA["probe_std_rel"] * mean_last)
        tol_drift = max(CRITERIA["probe_drift_abs"], CRITERIA["probe_drift_rel"] * mean_last)

        pass_rng = rng_last <= tol_rng
        pass_std = std_last <= tol_std
        pass_drift = (drift <= tol_drift) if drift is not None else False
        pass_p = bool(pass_rng and pass_std and pass_drift)
        if not pass_p:
            all_probes_pass = False

        # Cross-check trilinear interpolation and nearest cell center at end_t
        u_tri = trilinear_sample(xs, ys, zs, grid, xyz)
        spd_tri = float(np.linalg.norm(u_tri))
        spd_of = float(spd_all[idx_end])
        interp_diff = abs(spd_tri - spd_of)
        max_interp_diff = max(max_interp_diff, interp_diff)

        dists = np.linalg.norm(cell_c - np.array(xyz), axis=1)
        ni = int(np.argmin(dists))
        nearest_dist = float(dists[ni])
        nearest_spd = float(np.linalg.norm(cell_u[ni]))

        probe_summary.append(
            {
                "id": pid,
                "xyz": list(xyz),
                "role": role,
                "at_400": float(spd_all[idx_400]) if idx_400 is not None else None,
                "at_500": float(spd_all[idx_500]) if idx_500 is not None else None,
                "at_end_minus_500": float(spd_all[idx_m500]) if idx_m500 is not None else None,
                "at_end_minus_100": float(spd_all[idx_m100]) if idx_m100 is not None else None,
                "final_cellpoint": spd_of,
                "final_trilinear": spd_tri,
                "interp_diff": interp_diff,
                "nearest_cell_speed": nearest_spd,
                "nearest_cell_dist_m": nearest_dist,
                "tail_mean": mean_last,
                "tail_std": std_last,
                "tail_min": min_last,
                "tail_max": max_last,
                "tail_range": rng_last,
                "tail_range_pct": (100.0 * rng_last / mean_last) if mean_last > 0 else None,
                "prev_mean": mean_prev,
                "window_drift": drift,
                "window_drift_pct": (100.0 * drift / mean_last) if (drift is not None and mean_last > 0) else None,
                "shift_100": abs(spd_of - float(spd_all[idx_m100])) if idx_m100 is not None else None,
                "shift_500": abs(spd_of - float(spd_all[idx_m500])) if idx_m500 is not None else None,
                "tol_range": tol_rng,
                "tol_std": tol_std,
                "tol_drift": tol_drift,
                "pass_range": bool(pass_rng),
                "pass_std": bool(pass_std),
                "pass_drift": bool(pass_drift),
                "pass_all": pass_p,
            }
        )

    # Jet centerline profiles at s1 (1.50, 2.50, z) and s2 (4.50, 2.50, z)
    z_line = np.round(np.arange(0.05, 2.951, 0.05), 4)
    s1_line = [float(np.linalg.norm(trilinear_sample(xs, ys, zs, grid, (1.50, 2.50, z)))) for z in z_line]
    s2_line = [float(np.linalg.norm(trilinear_sample(xs, ys, zs, grid, (4.50, 2.50, z)))) for z in z_line]
    s1_reach = {str(th): jet_reach_m(z_line, np.array(s1_line), th) for th in [0.50, 0.35, 0.25]}
    s2_reach = {str(th): jet_reach_m(z_line, np.array(s2_line), th) for th in [0.50, 0.35, 0.25]}

    # Uniform 2D vertical mid-plane slice at y = 2.50 m
    x_sl = np.linspace(0.05, 5.95, 120)
    z_sl = np.linspace(0.05, 2.95, 60)
    mag_sl = np.zeros((len(z_sl), len(x_sl)), dtype=float)
    for kz, zv in enumerate(z_sl):
        for kx, xv in enumerate(x_sl):
            mag_sl[kz, kx] = np.linalg.norm(trilinear_sample(xs, ys, zs, grid, (xv, 2.50, zv)))

    converged = bool(flux["pass"] and all_res_strict_pass and all_probes_pass and log["completed"])
    classification = "CONVERGED" if converged else "PROVISIONAL / NOT CONVERGED"

    n_probes_pass = sum(1 for p in probe_summary if p["pass_all"])
    n_res_pass = sum(1 for k in res_summary if res_summary[k]["strict_pass"])

    return {
        "meta": meta,
        "foam_version": foam_ver,
        "completed": log["completed"],
        "bounding_msgs": log["bounding_msgs"],
        "check_mesh": cmesh,
        "timing": {**tinfo, "execution_time_s": log["execution_time_s"], "clock_time_s": log["clock_time_s"], "cgroup_peak_mib": peak_mib},
        "flux": flux,
        "residuals": res_summary,
        "residuals_all_strict_pass": all_res_strict_pass,
        "residuals_pass_count": n_res_pass,
        "continuity": cont_summary,
        "probes": probe_summary,
        "probes_all_pass": all_probes_pass,
        "probes_pass_count": n_probes_pass,
        "max_cellpoint_vs_trilinear_diff": max_interp_diff,
        "classification": classification,
        "converged": converged,
        "jet_profiles": {
            "z_m": z_line.tolist(),
            "s1_speed": s1_line,
            "s2_speed": s2_line,
            "s1_reach_from_ceiling_m": s1_reach,
            "s2_reach_from_ceiling_m": s2_reach,
        },
        # Raw arrays kept only in-memory for plotting
        "_raw": {
            "iters": iters,
            "init_res": {k: np.array(v) for k, v in log["init_res"].items()},
            "ptimes": ptimes,
            "pspeed": probes["speed"],
            "slice_x": x_sl,
            "slice_z": z_sl,
            "slice_mag": mag_sl,
        },
    }


def make_room_schematic(out_path: Path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.6), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Plan view (x-y)
    ax1.add_patch(mpatches.Rectangle((0, 0), 6.0, 5.0, facecolor="#F5F9FA", edgecolor=INK, lw=1.4))
    # Occupied zone box (0.5 m from walls dashed)
    ax1.add_patch(mpatches.Rectangle((0.5, 0.5), 5.0, 4.0, facecolor="none", edgecolor="#94A3B8", lw=0.8, ls="--"))
    # Openings
    ax1.add_patch(mpatches.Rectangle((1.3, 2.3), 0.4, 0.4, facecolor="#0EA5E9", alpha=0.35, edgecolor=BLUE, lw=1.2))
    ax1.add_patch(mpatches.Rectangle((4.3, 2.3), 0.4, 0.4, facecolor="#0EA5E9", alpha=0.35, edgecolor=BLUE, lw=1.2))
    ax1.add_patch(mpatches.Rectangle((2.7, 4.1), 0.6, 0.4, facecolor="#F59E0B", alpha=0.35, edgecolor=AMBER, lw=1.2))
    ax1.plot([6.0, 6.0], [2.3, 2.7], color=TEAL, lw=4.5, solid_capstyle="butt")

    ax1.text(1.5, 2.86, "s1\n150 CFM", ha="center", va="bottom", fontsize=7.0, color=BLUE, weight="bold")
    ax1.text(4.5, 2.86, "s2\n150 / 225.5", ha="center", va="bottom", fontsize=7.0, color=BLUE, weight="bold")
    ax1.text(3.0, 4.58, "return 200 CFM", ha="center", va="bottom", fontsize=7.0, color=AMBER, weight="bold")
    ax1.text(6.14, 2.5, "corridor\np=0", ha="left", va="center", fontsize=6.9, color=TEAL, weight="bold")

    # Plot probe projections
    plan_pts = [
        (1.55, 2.55, "P1, P4", (-26, -15), TEAL),
        (3.05, 2.55, "P2, P6", (0, -15), PURPLE),
        (4.55, 2.55, "P3, P5", (26, -15), CRIMSON),
        (3.00, 4.30, "P7", (20, -2), AMBER),
        (3.00, 1.20, "P8", (14, -2), SLATE),
    ]
    for x, y, lbl, off, col in plan_pts:
        ax1.scatter([x], [y], s=42, color=col, edgecolor="white", lw=0.9, zorder=5)
        ax1.annotate(lbl, (x, y), xytext=off, textcoords="offset points", ha="center", va="center", fontsize=7.0, weight="bold", color=col)

    ax1.set_xlim(-0.25, 7.05)
    ax1.set_ylim(-0.25, 5.25)
    ax1.set_aspect("equal")
    ax1.set_xlabel("x (m)")
    ax1.set_ylabel("y (m)")
    ax1.set_title("Plan view (z = 0–3 m; dashed = 0.5 m wall offset)")
    ax1.grid(True, alpha=0.5)

    # Elevation view (x-z) looking from south
    ax2.add_patch(mpatches.Rectangle((0, 0), 6.0, 3.0, facecolor="#F5F9FA", edgecolor=INK, lw=1.4))
    ax2.plot([1.3, 1.7], [3.0, 3.0], color=BLUE, lw=4.5, solid_capstyle="butt")
    ax2.plot([4.3, 4.7], [3.0, 3.0], color=BLUE, lw=4.5, solid_capstyle="butt")
    ax2.plot([2.7, 3.3], [3.0, 3.0], color=AMBER, lw=3.8, solid_capstyle="butt", ls=":")
    ax2.plot([6.0, 6.0], [0.2, 0.6], color=TEAL, lw=4.5, solid_capstyle="butt")
    ax2.annotate("", xy=(1.5, 2.55), xytext=(1.5, 2.98), arrowprops=dict(arrowstyle="->", color=BLUE, lw=1.4))
    ax2.annotate("", xy=(4.5, 2.55), xytext=(4.5, 2.98), arrowprops=dict(arrowstyle="->", color=BLUE, lw=1.4))
    ax2.text(1.5, 3.10, "s1", ha="center", va="bottom", fontsize=7.2, color=BLUE, weight="bold")
    ax2.text(4.5, 3.10, "s2", ha="center", va="bottom", fontsize=7.2, color=BLUE, weight="bold")
    ax2.text(3.0, 3.10, "ret (y=4.3)", ha="center", va="bottom", fontsize=6.7, color=AMBER, weight="bold")
    ax2.text(6.14, 0.40, "corridor", ha="left", va="center", fontsize=6.9, color=TEAL, weight="bold")

    # Height guide lines
    for zh, hlbl in [(0.30, "0.30 m"), (1.15, "1.15 m"), (1.70, "1.70 m")]:
        ax2.axhline(zh, color="#CBD5E1", lw=0.7, ls="--", zorder=1)
        ax2.text(0.12, zh + 0.06, hlbl, fontsize=6.3, color=SLATE)

    elev_pts = [
        (1.55, 1.15, "P1", (14, 8), TEAL),
        (3.05, 1.15, "P2", (16, 8), PURPLE),
        (4.55, 1.15, "P3", (14, 8), CRIMSON),
        (1.55, 0.30, "P4", (14, 8), TEAL),
        (4.55, 0.30, "P5", (14, 8), CRIMSON),
        (3.05, 1.70, "P6", (16, 8), PURPLE),
        (3.00, 1.15, "P7/P8*", (-28, -12), SLATE),
    ]
    for x, z, lbl, off, col in elev_pts:
        ax2.scatter([x], [z], s=38, color=col, edgecolor="white", lw=0.8, zorder=5)
        ax2.annotate(lbl, (x, z), xytext=off, textcoords="offset points", ha="center", va="center", fontsize=6.8, weight="bold", color=col)

    ax2.text(2.85, 2.52, "*P7 at y = 4.30 m, P8 at y = 1.20 m", fontsize=6.2, color=SLATE, ha="center")
    ax2.set_xlim(-0.2, 7.05)
    ax2.set_ylim(-0.15, 3.45)
    ax2.set_aspect("equal")
    ax2.set_xlabel("x (m)")
    ax2.set_ylabel("z (m)")
    ax2.set_title("Side elevation (y projection; corridor on x = 6 m)")
    ax2.grid(True, alpha=0.5)

    fig.tight_layout(w_pad=2.0)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_residuals_baseline_edited(base, edit, out_path: Path):
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.7), sharey=True)
    colors = {"p": CRIMSON, "Ux": BLUE, "Uy": TEAL, "Uz": "#0EA5E9", "k": AMBER, "epsilon": PURPLE}
    lws = {"p": 1.15, "Ux": 0.9, "Uy": 0.85, "Uz": 0.85, "k": 0.85, "epsilon": 0.8}
    for ax, res, title in [
        (axes[0], base, "Baseline · 90,000 cells (150 / 150 CFM)"),
        (axes[1], edit, "Edited · 90,000 cells (150 / 225.5 CFM)"),
    ]:
        it = res["_raw"]["iters"]
        end_t = res["meta"]["end_time"]
        ax.axvspan(end_t - 499, end_t, color="#E6F4F1", alpha=0.9, zorder=0, label="Trailing 500 window")
        ax.axvline(500, color=SLATE, lw=0.9, ls=":", zorder=1)
        ax.text(520, 0.55, "orig.\n500", fontsize=6.6, color=SLATE, va="top")
        ax.axhline(CRITERIA["residual_max_strict"], color=INK, lw=1.0, ls="--", zorder=2, label="Strict target (1e-3)")
        for fld in ["p", "Ux", "Uy", "Uz", "k", "epsilon"]:
            ax.semilogy(it, res["_raw"]["init_res"][fld], color=colors[fld], lw=lws[fld], alpha=0.9, label=fld)
        ax.set_xlim(0, end_t)
        ax.set_ylim(1e-5, 1.5)
        ax.set_xlabel("SIMPLE iteration")
        ax.set_title(title)
        ax.grid(True, which="both", alpha=0.45)
    axes[0].set_ylabel("Initial residual (log scale)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.03), ncol=8, fontsize=7.2, frameon=True)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_probes_baseline_edited(base, edit, out_path: Path):
    fig, axes = plt.subplots(2, 2, figsize=(9.6, 5.8), sharex=True)
    primary = [0, 1, 2, 3, 4]  # P1..P5 (seated + ankle under jets)
    secondary = [5, 6, 7]      # P6..P8 (standing mid, return, south)
    pcols = [TEAL, PURPLE, CRIMSON, "#0284C7", "#EA580C", "#4F46E5", AMBER, SLATE]
    plabels = [
        "P1 s1 seated (1.55,2.55,1.15)",
        "P2 mid seated (3.05,2.55,1.15)",
        "P3 s2 seated (4.55,2.55,1.15)",
        "P4 s1 ankle (1.55,2.55,0.30)",
        "P5 s2 ankle (4.55,2.55,0.30)",
        "P6 mid head (3.05,2.55,1.70)",
        "P7 return occ (3.00,4.30,1.15)",
        "P8 south occ (3.00,1.20,1.15)",
    ]
    for col_i, (res, label) in enumerate([(base, "Baseline (150 / 150 CFM)"), (edit, "Edited (150 / 225.5 CFM)")]):
        t = res["_raw"]["ptimes"]
        spd = res["_raw"]["pspeed"]
        end_t = res["meta"]["end_time"]
        for row_i, idxs in enumerate([primary, secondary]):
            ax = axes[row_i, col_i]
            ax.axvspan(end_t - 499, end_t, color="#E6F4F1", alpha=0.85, zorder=0)
            ax.axvline(500, color=SLATE, lw=0.85, ls=":", zorder=1)
            for pi in idxs:
                ax.plot(t, spd[:, pi], color=pcols[pi], lw=0.85, label=plabels[pi])
            ax.set_xlim(0, end_t)
            ax.grid(True, alpha=0.5)
            if row_i == 0:
                ax.set_title(f"{label} · P1–P5 (jets & seated mid)", fontsize=9.1)
            else:
                ax.set_title(f"{label} · P6–P8 (other occupied zone)", fontsize=9.1)
                ax.set_xlabel("SIMPLE iteration")
            if col_i == 0:
                ax.set_ylabel("|U| (m/s)")
    # Shared row legends positioned cleanly below titles via bbox / extra space
    for row_i in range(2):
        ymax = max(axes[row_i, 0].get_ylim()[1], axes[row_i, 1].get_ylim()[1])
        axes[row_i, 0].set_ylim(0, ymax * 1.05)
        axes[row_i, 1].set_ylim(0, ymax * 1.05)
    h0, l0 = axes[0, 0].get_legend_handles_labels()
    h1, l1 = axes[1, 0].get_legend_handles_labels()
    fig.legend(h0, l0, loc="upper center", bbox_to_anchor=(0.5, 1.005), ncol=3, fontsize=7.0, frameon=True)
    fig.legend(h1, l1, loc="lower center", bbox_to_anchor=(0.5, -0.015), ncol=3, fontsize=7.0, frameon=True)
    fig.tight_layout(rect=[0, 0.04, 1, 0.905], h_pad=1.4, w_pad=1.4)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_mesh_residuals_probes(coarse, med, fine, out_path: Path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 3.8))
    specs = [
        (coarse, f"Coarse ({coarse['meta']['mesh']['cells']:,})", AMBER, "--"),
        (med, f"Medium ({med['meta']['mesh']['cells']:,})", TEAL, "-"),
        (fine, f"Fine ({fine['meta']['mesh']['cells']:,})", BLUE, "-"),
    ]
    end_t = med["meta"]["end_time"]
    ax1.axvspan(end_t - 499, end_t, color="#E6F4F1", alpha=0.85, zorder=0)
    ax1.axhline(CRITERIA["residual_max_strict"], color=INK, lw=0.9, ls=":", label="Strict target (1e-3)")
    for res, lbl, col, ls in specs:
        it = res["_raw"]["iters"]
        ax1.semilogy(it, res["_raw"]["init_res"]["p"], color=col, lw=0.95, ls=ls, alpha=0.95, label=f"{lbl} · p")
        ax1.semilogy(it, res["_raw"]["init_res"]["Ux"], color=col, lw=0.65, ls=ls, alpha=0.55)
    ax1.set_xlim(0, end_t)
    ax1.set_ylim(1e-5, 1.5)
    ax1.set_xlabel("SIMPLE iteration")
    ax1.set_ylabel("Initial residual (log scale)")
    ax1.set_title("Baseline residual history (bold = p, faint = Ux)")
    ax1.grid(True, which="both", alpha=0.45)
    ax1.legend(loc="upper right", fontsize=6.9)

    ax2.axvspan(end_t - 499, end_t, color="#E6F4F1", alpha=0.85, zorder=0)
    for res, lbl, col, ls in specs:
        t = res["_raw"]["ptimes"]
        spd = res["_raw"]["pspeed"]
        ax2.plot(t, spd[:, 0], color=col, lw=0.9, ls=ls, label=f"{lbl} · P1 (s1 seated)")
    ax2.set_xlim(0, end_t)
    ax2.set_xlabel("SIMPLE iteration")
    ax2.set_ylabel("Speed |U| at P1 (m/s)")
    ax2.set_title("P1 (1.55, 2.55, 1.15) m across three meshes")
    ax2.grid(True, alpha=0.5)
    ax2.legend(loc="lower right", fontsize=6.9)
    fig.tight_layout(w_pad=1.5)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_mesh_comparison_profiles(coarse, med, fine, out_path: Path):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.6, 4.0), gridspec_kw={"width_ratios": [1.18, 1.0]})

    # Left: trailing-500 mean with min-max bars at all 8 probes
    short_labels = ["P1\ns1 seat", "P2\nmid seat", "P3\ns2 seat", "P4\ns1 ankle", "P5\ns2 ankle", "P6\nmid head", "P7\nret occ", "P8\nsouth occ"]
    x = np.arange(len(short_labels))
    width = 0.25
    specs = [
        (coarse, f"Coarse ({coarse['meta']['mesh']['cells']:,})", AMBER, -width),
        (med, f"Medium ({med['meta']['mesh']['cells']:,})", TEAL, 0.0),
        (fine, f"Fine ({fine['meta']['mesh']['cells']:,})", BLUE, width),
    ]
    for res, lbl, col, off in specs:
        means = np.array([p["tail_mean"] for p in res["probes"]])
        lo = np.array([p["tail_mean"] - p["tail_min"] for p in res["probes"]])
        hi = np.array([p["tail_max"] - p["tail_mean"] for p in res["probes"]])
        ax1.bar(x + off, means, width=width * 0.92, color=col, alpha=0.82, label=lbl, edgecolor="white", lw=0.4)
        ax1.errorbar(x + off, means, yerr=[lo, hi], fmt="none", ecolor=INK, elinewidth=0.9, capsize=2.2, capthick=0.8, zorder=4)
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, fontsize=7.0)
    ax1.set_ylabel("Speed |U| (m/s), trailing-500 mean & min–max")
    ax1.set_title("8 occupied-zone probes (bars = mean, whiskers = min–max)")
    ax1.grid(True, axis="y", alpha=0.5)
    ax1.legend(loc="upper right", fontsize=7.0)

    # Right: vertical jet centerline under s1 (1.50, 2.50, z)
    for res, lbl, col, ls in [
        (coarse, f"Coarse ({coarse['meta']['mesh']['cells']:,})", AMBER, "--"),
        (med, f"Medium ({med['meta']['mesh']['cells']:,})", TEAL, "-"),
        (fine, f"Fine ({fine['meta']['mesh']['cells']:,})", BLUE, "-."),
    ]:
        z = res["jet_profiles"]["z_m"]
        u = res["jet_profiles"]["s1_speed"]
        ax2.plot(u, z, color=col, lw=1.5, ls=ls, label=lbl)
    for th in [0.25, 0.35, 0.50]:
        ax2.axvline(th, color=SLATE, lw=0.7, ls=":")
        ax2.text(th, 0.08, f"{th:.2f}", fontsize=6.2, color=SLATE, ha="center", va="bottom",
                 bbox=dict(boxstyle="round,pad=0.1", facecolor="white", edgecolor="none", alpha=0.8))
    ax2.set_xlabel("Final-iter centerline speed |U| (m/s)")
    ax2.set_ylabel("Height z above floor (m)")
    ax2.set_ylim(0, 3.0)
    ax2.set_title("s1 centerline speed at (1.50, 2.50, z) — final snapshot")
    ax2.grid(True, alpha=0.5)
    ax2.legend(loc="upper left", fontsize=7.0)

    fig.tight_layout(w_pad=1.6)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_velocity_slice(base, edit, out_path: Path):
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 2.95), sharey=True, gridspec_kw={"wspace": 0.08})
    vmax = max(base["_raw"]["slice_mag"].max(), edit["_raw"]["slice_mag"].max())
    vmax = min(vmax, 1.4)
    im = None
    in_plane = [
        (1.55, 1.15, "P1"),
        (3.05, 1.15, "P2"),
        (4.55, 1.15, "P3"),
        (1.55, 0.30, "P4"),
        (4.55, 0.30, "P5"),
        (3.05, 1.70, "P6"),
    ]
    for ax, res, title in [
        (axes[0], base, f"Baseline · y = 2.50 m (snapshot iter {base['meta']['end_time']})"),
        (axes[1], edit, f"Edited · y = 2.50 m (snapshot iter {edit['meta']['end_time']})"),
    ]:
        x = res["_raw"]["slice_x"]
        z = res["_raw"]["slice_z"]
        m = res["_raw"]["slice_mag"]
        im = ax.pcolormesh(x, z, m, shading="auto", cmap="viridis", vmin=0.0, vmax=vmax)
        ax.plot([1.3, 1.7], [2.98, 2.98], color="white", lw=3.0)
        ax.plot([4.3, 4.7], [2.98, 2.98], color="white", lw=3.0)
        ax.plot([5.98, 5.98], [0.2, 0.6], color="#FDE047", lw=3.5)
        for px, pz, plbl in in_plane:
            ax.scatter([px], [pz], s=18, color="white", edgecolor=INK, lw=0.7, zorder=5)
            ax.text(px + 0.11, pz + 0.06, plbl, fontsize=6.0, color="white", weight="bold",
                    bbox=dict(boxstyle="round,pad=0.08", facecolor=INK, edgecolor="none", alpha=0.55))
        ax.set_xlim(0, 6.0)
        ax.set_ylim(0, 3.0)
        ax.set_aspect("equal")
        ax.set_xlabel("x (m)")
        ax.set_title(title, fontsize=9.2)
    axes[0].set_ylabel("z (m)")
    cbar = fig.colorbar(im, ax=axes.ravel().tolist(), fraction=0.024, pad=0.02)
    cbar.set_label("|U| (m/s)")
    fig.suptitle("Vertical mid-plane |U| from saved OpenFOAM U fields (single snapshot; white dots = probes near y = 2.55 m)",
                 fontsize=8.2, color=BODY, y=0.98)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    cases_dir = root / "cases"
    plots_dir = root / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    names = [
        "coarse_baseline_3000",
        "medium_baseline_3000",
        "fine_baseline_3000",
        "medium_edited_3000",
    ]
    results = {}
    for n in names:
        cdir = cases_dir / n
        if cdir.exists():
            print(f"Analyzing {n}...")
            results[n] = analyze_case(cdir)

    # Always make schematic
    make_room_schematic(plots_dir / "room_schematic_probes.png")

    if "medium_baseline_3000" in results and "medium_edited_3000" in results:
        make_residuals_baseline_edited(
            results["medium_baseline_3000"],
            results["medium_edited_3000"],
            plots_dir / "residuals_baseline_edited.png",
        )
        make_probes_baseline_edited(
            results["medium_baseline_3000"],
            results["medium_edited_3000"],
            plots_dir / "probes_baseline_edited.png",
        )
        make_velocity_slice(
            results["medium_baseline_3000"],
            results["medium_edited_3000"],
            plots_dir / "velocity_slice_y25.png",
        )

    if all(k in results for k in ["coarse_baseline_3000", "medium_baseline_3000", "fine_baseline_3000"]):
        make_mesh_residuals_probes(
            results["coarse_baseline_3000"],
            results["medium_baseline_3000"],
            results["fine_baseline_3000"],
            plots_dir / "mesh_residuals_probes.png",
        )
        make_mesh_comparison_profiles(
            results["coarse_baseline_3000"],
            results["medium_baseline_3000"],
            results["fine_baseline_3000"],
            plots_dir / "mesh_comparison_profiles.png",
        )

    # Strip raw arrays before saving JSON
    serializable = {k: {fk: fv for fk, fv in v.items() if fk != "_raw"} for k, v in results.items()}
    mesh_summary = None
    if all(k in results for k in ["coarse_baseline_3000", "medium_baseline_3000", "fine_baseline_3000"]):
        c, m, f = results["coarse_baseline_3000"], results["medium_baseline_3000"], results["fine_baseline_3000"]
        nc, nm, nf = c["meta"]["mesh"]["cells"], m["meta"]["mesh"]["cells"], f["meta"]["mesh"]["cells"]
        all_conv = c["converged"] and m["converged"] and f["converged"]
        deltas = []
        for i in range(len(PROBES)):
            pc, pm, pf = c["probes"][i], m["probes"][i], f["probes"][i]
            d_cm = pm["tail_mean"] - pc["tail_mean"]
            d_mf = pf["tail_mean"] - pm["tail_mean"]
            deltas.append(
                {
                    "id": pc["id"],
                    "coarse_mean": pc["tail_mean"],
                    "medium_mean": pm["tail_mean"],
                    "fine_mean": pf["tail_mean"],
                    "delta_coarse_to_medium_ms": d_cm,
                    "delta_medium_to_fine_ms": d_mf,
                    "delta_medium_to_fine_pct": (100.0 * abs(d_mf) / pf["tail_mean"]) if pf["tail_mean"] > 0 else None,
                    "coarse_range": pc["tail_range"],
                    "medium_range": pm["tail_range"],
                    "fine_range": pf["tail_range"],
                }
            )
        mesh_summary = {
            "cells": {"coarse": nc, "medium": nm, "fine": nf},
            "refinement_ratio_coarse_to_medium": (nm / nc) ** (1 / 3),
            "refinement_ratio_medium_to_fine": (nf / nm) ** (1 / 3),
            "all_meshes_converged": all_conv,
            "status": "CONVERGED" if all_conv else "PROVISIONAL (one or more meshes did not meet strict convergence criteria; no mesh-independence claim)",
            "probe_deltas_trailing_mean": deltas,
        }

    out = {"criteria": CRITERIA, "cases": serializable, "mesh_study": mesh_summary}
    (root / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {root / 'summary.json'} and plots in {plots_dir}")
    for k, v in results.items():
        print(
            f"  {k}: {v['classification']} | flux={'PASS' if v['flux']['pass'] else 'FAIL'} "
            f"| res={v['residuals_pass_count']}/6 | probes={v['probes_pass_count']}/8 "
            f"| p_max_tail={v['residuals']['p']['tail_max']:.3e} "
            f"| rss={v['timing']['max_rss_mib']:.1f} MiB | wall={v['timing']['elapsed_s']:.1f}s"
        )


if __name__ == "__main__":
    main()
