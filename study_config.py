"""Shared geometry, mesh definitions, probes, and quantitative criteria."""

CFM_TO_M3S = 0.0004719474432

# Exact block boundaries from original generate.py (6.0 x 5.0 x 3.0 m room)
X_AXES = [0.0, 1.3, 1.7, 2.7, 3.3, 4.3, 4.7, 6.0]
Y_AXES = [0.0, 2.3, 2.7, 4.1, 4.5, 5.0]
Z_AXES = [0.0, 0.2, 0.6, 3.0]

X_LENS = [round(X_AXES[i + 1] - X_AXES[i], 6) for i in range(len(X_AXES) - 1)]
Y_LENS = [round(Y_AXES[i + 1] - Y_AXES[i], 6) for i in range(len(Y_AXES) - 1)]
Z_LENS = [round(Z_AXES[i + 1] - Z_AXES[i], 6) for i in range(len(Z_AXES) - 1)]

# Block indices for openings
# s1:       i=1, j=1, top face k=2  -> x=[1.3,1.7], y=[2.3,2.7], z=3.0 (0.4x0.4 = 0.16 m^2)
# s2:       i=5, j=1, top face k=2  -> x=[4.3,4.7], y=[2.3,2.7], z=3.0 (0.4x0.4 = 0.16 m^2)
# ret:      i=3, j=3, top face k=2  -> x=[2.7,3.3], y=[4.1,4.5], z=3.0 (0.6x0.4 = 0.24 m^2)
# corridor: i=6, j=1, k=1 right     -> x=6.0,       y=[2.3,2.7], z=[0.2,0.6] (0.4x0.4 = 0.16 m^2)

MESHES = {
    "coarse": {
        "label": "Coarse (~0.20 m)",
        "nominal_h": 0.20,
        "nx": [7, 2, 5, 3, 5, 2, 7],   # sum = 31
        "ny": [12, 2, 7, 2, 3],         # sum = 26
        "nz": [1, 2, 12],               # sum = 15
    },
    "medium": {
        "label": "Medium (0.10 m)",
        "nominal_h": 0.10,
        "nx": [13, 4, 10, 6, 10, 4, 13],  # sum = 60 (exact match to original generate.py)
        "ny": [23, 4, 14, 4, 5],          # sum = 50
        "nz": [2, 4, 24],                 # sum = 30
    },
    "fine": {
        "label": "Fine (~0.067 m)",
        "nominal_h": 1.0 / 15.0,
        "nx": [20, 6, 15, 9, 15, 6, 20],  # sum = 91
        "ny": [34, 6, 21, 6, 8],          # sum = 75
        "nz": [3, 6, 36],                 # sum = 45
    },
}

# Pre-registered 8 physically fixed occupied-zone / room probes (meters)
PROBES = [
    ("P1_s1_seated",  (1.55, 2.55, 1.15), "Under s1, seated head height (orig P1)"),
    ("P2_mid_seated", (3.05, 2.55, 1.15), "Midline between supplies, seated (orig P2)"),
    ("P3_s2_seated",  (4.55, 2.55, 1.15), "Under s2, seated head height (orig P3)"),
    ("P4_s1_ankle",   (1.55, 2.55, 0.30), "Under s1, near-floor ankle zone"),
    ("P5_s2_ankle",   (4.55, 2.55, 0.30), "Under s2, near-floor ankle zone"),
    ("P6_mid_head",   (3.05, 2.55, 1.70), "Midline, standing head height"),
    ("P7_return_occ", (3.00, 4.30, 1.15), "Below ceiling return, seated height"),
    ("P8_front_occ",  (3.00, 1.20, 1.15), "South occupied zone"),
]

# Pre-registered criteria
CRITERIA = {
    "mass_tol_cfm": 0.1,
    "trailing_window": 500,
    "residual_max_strict": 1.0e-3,
    "residual_p_marginal": 1.0e-2,
    "cont_global_diag": 1.0e-6,
    "cont_local_diag": 1.0e-4,
    "probe_range_abs": 0.005,
    "probe_range_rel": 0.02,
    "probe_std_abs": 0.002,
    "probe_std_rel": 0.01,
    "probe_drift_abs": 0.005,
    "probe_drift_rel": 0.01,
}


def mesh_stats(mesh_name: str) -> dict:
    m = MESHES[mesh_name]
    nx, ny, nz = m["nx"], m["ny"], m["nz"]
    sx, sy, sz = sum(nx), sum(ny), sum(nz)
    dxs = [L / n for L, n in zip(X_LENS, nx)]
    dys = [L / n for L, n in zip(Y_LENS, ny)]
    dzs = [L / n for L, n in zip(Z_LENS, nz)]
    all_d = dxs + dys + dzs
    patch_faces = {
        "s1": nx[1] * ny[1],
        "s2": nx[5] * ny[1],
        "ret": nx[3] * ny[3],
        "corridor": ny[1] * nz[1],
    }
    patch_faces["walls"] = (
        2 * (sx * sy + sx * sz + sy * sz) - sum(patch_faces.values())
    )
    return {
        "name": mesh_name,
        "label": m["label"],
        "nominal_h": m["nominal_h"],
        "dims": [sx, sy, sz],
        "cells": sx * sy * sz,
        "nx": nx,
        "ny": ny,
        "nz": nz,
        "d_min": min(all_d),
        "d_max": max(all_d),
        "aspect_ratio": max(all_d) / min(all_d),
        "opening_face_size_m": {
            "s1": [X_LENS[1] / nx[1], Y_LENS[1] / ny[1]],
            "s2": [X_LENS[5] / nx[5], Y_LENS[1] / ny[1]],
            "ret": [X_LENS[3] / nx[3], Y_LENS[3] / ny[3]],
            "corridor": [Y_LENS[1] / ny[1], Z_LENS[1] / nz[1]],
        },
        "patch_faces": patch_faces,
    }


if __name__ == "__main__":
    for name in MESHES:
        s = mesh_stats(name)
        print(
            f"{name:6s}: {s['dims'][0]}x{s['dims'][1]}x{s['dims'][2]} = {s['cells']:,} cells, "
            f"d=[{s['d_min']:.5f}, {s['d_max']:.5f}] m, AR={s['aspect_ratio']:.3f}, "
            f"patches={s['patch_faces']}"
        )
