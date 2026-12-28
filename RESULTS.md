# Extended Convergence and Three-Mesh Sensitivity Results (27 Dec 2026)

Standalone local verification study for MutinyBIM `#889`, stored entirely in
`study-20261227/` so the original `baseline/`, `edited/`, and `repeat/` runs
(500 iterations, 90,000 cells) remain completely untouched.

## Bottom Line

- **All four 3,000-iteration runs exited with status 0 and passed the 0.1 CFM
  face-flux mass-balance check at every saved snapshot (500..3000).**
- **None of the four runs met all pre-registered strict convergence criteria**
  in [CRITERIA.md](CRITERIA.md) (`max` initial residual `<= 1.0e-3` across all
  six equations and all eight occupied-zone probes stable over the trailing
  500-iteration window `2501–3000`).
- **Baseline (150/150 CFM, symmetric supplies)** exhibits sustained
  recirculation oscillation across all three meshes (`12,090 / 90,000 / 307,125`
  cells). Mass balance holds while `p` initial residuals cycle in roughly
  `1.3e-2`–`7.7e-2` and probe `P1` swings `0.125 m/s` (`35.4%`) on medium and
  `0.157 m/s` (`42.9%`) on fine.
- **Edited (150/225.5 CFM, asymmetric supplies, 90,000 cells)** drops roughly
  5× lower in residual magnitude and oscillation amplitude than baseline;
  `Uy, Uz, k, epsilon` finish below `1e-3` at iter 3,000, but only `epsilon`
  stays `<= 1e-3` across the entire trailing 500 window (`1/6`), `p` sits in
  `4.88e-3`–`1.29e-2`, and `0/8` probes satisfy strict range/std bounds.
- **Three-mesh sensitivity comparisons are provisional**, with **no
  mesh-independence claim** and **no formal GCI / order-of-accuracy claim**.
- **Manufacturer-specific physical validation remains open** pending matched
  diffuser geometry, airflow, mounting height, and published/measured throw data.

## Environment & Repeatability

- Host: 8 GB Apple Silicon M2 Mac, macOS.
- Container runtime: Colima `default` profile (`aarch64`, 2 CPUs, 4 GiB RAM),
  stopped again after study completion; Docker context restored to `default`.
- Image: `local/room-openfoam:14.20261008` (OpenFOAM Foundation
  `openfoam14 20261008`, build `14-a4867fc914c1`).
- Container limits: sequential runs with `--cpus=2 --memory=3g --memory-swap=3g --network none`.
- Physics/numerics preserved identically from `../generate.py`: `foamRun`
  (`incompressibleFluid`), steady isothermal RANS, standard `kEpsilon`, wall
  functions, `bounded Gauss upwind` convection, GAMG `p` (`relTol 0.02`),
  smoothSolver `U/k/epsilon` (`relTol 0.1`), relaxation `p=0.3`, `U/k/epsilon=0.7`.
- **Byte-for-byte check at iter 500:** adding the `probes` functionObject
  (`cellPoint` every iteration) did not perturb the solution:
  - `../baseline/500/U` == `cases/medium_baseline_3000/500/U`
  - `../baseline/500/phi` == `cases/medium_baseline_3000/500/phi`
  - `../edited/500/U` == `cases/medium_edited_3000/500/U`
  - `../edited/500/phi` == `cases/medium_edited_3000/500/phi`

## Run Matrix, Mass Balance, and Resources

| Case | Dims (nx×ny×nz) | Cells | Opening faces s1/s2/ret/cor | checkMesh AR (global d_max/d_min) | Total vol (m³) | Corridor @3k (CFM) | Net @3k (CFM) | Wall time | foamRun exec | Max RSS | cgroup peak | Disk | Classification |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `coarse_baseline_3000` | 31×26×15 | 12,090 | 4/4/6/4 | 1.200 (1.200) | 90.0 | 99.9692 | −0.0308 | 0:46.30 | 44.4 s | 142.1 MiB | 69.5 MiB | 21 MiB | PROVISIONAL (0/6 R, 0/8 P) |
| `medium_baseline_3000` | 60×50×30 | 90,000 | 16/16/24/16 | 1.000 (1.000) | 90.0000000001 | 99.9918 | −0.0082 | 5:52.66 | 347.3 s | 271.4 MiB | 275.6 MiB | 114 MiB | PROVISIONAL (0/6 R, 0/8 P) |
| `fine_baseline_3000` | 91×75×45 | 307,125 | 36/36/54/36 | 1.067 (1.082) | 90.0 | 99.9942 | −0.0058 | 21:10.28 | 1260.4 s | 573.5 MiB | 816.7 MiB | 393 MiB | PROVISIONAL (0/6 R, 0/8 P) |
| `medium_edited_3000` | 60×50×30 | 90,000 | 16/16/24/16 | 1.000 (1.000) | 90.0000000001 | 175.5008 | +0.0008 | 5:58.14 | 352.2 s | 271.4 MiB | 274.6 MiB | 113 MiB | PROVISIONAL (1/6 R, 0/8 P) |

All three meshes passed `checkMesh` (`Mesh OK.`), with `Max non-orthogonality = 0` and
`Max skewness <= 1.17e-13`. Zero `bounding` warnings occurred in any run.
Effective refinement ratios `r = (N_fine / N_coarse)^(1/3)`:
Coarse → Medium `r = 1.953` (`7.44×` cells); Medium → Fine `r = 1.506` (`3.41×` cells).
Total `study-20261227/` disk usage: `644 MiB`.

## Extended Convergence: Trailing-500 Residuals (2501–3000)

| Eq. | Base (90k) @500 | Base @3k | Base tail [min, max] | Base slope/1k | Edit (90k) @500 | Edit @3k | Edit tail [min, max] | Edit slope/1k |
| --- | ---: | ---: | --- | ---: | ---: | ---: | --- | ---: |
| `Ux` | 8.11e−03 | 4.02e−03 | [4.01e−03, 9.67e−03] | −0.61 | 2.22e−03 | 7.54e−04 | [6.87e−04, 2.09e−03] | −0.03 |
| `Uy` | 6.63e−03 | 3.56e−03 | [3.12e−03, 7.34e−03] | −0.53 | 2.01e−03 | 5.84e−04 | [4.85e−04, 1.47e−03] | −0.09 |
| `Uz` | 5.38e−03 | 3.36e−03 | [2.47e−03, 6.48e−03] | −0.34 | 1.32e−03 | 4.69e−04 | [3.63e−04, 1.22e−03] | −0.10 |
| `p` | 5.77e−02 | 2.77e−02 | [2.57e−02, 6.79e−02] | −0.47 | 1.46e−02 | 4.89e−03 | [4.88e−03, 1.29e−02] | −0.06 |
| `k` | 8.16e−03 | 4.70e−03 | [3.59e−03, 1.11e−02] | −0.45 | 1.57e−03 | 4.18e−04 | [4.05e−04, 1.09e−03] | −0.09 |
| `epsilon` | 1.23e−02 | 7.54e−03 | [4.20e−03, 2.10e−02] | −0.35 | 1.05e−03 | 1.77e−04 | [1.70e−04, 5.26e−04] | −0.23 |

Diagnostic continuity errors (`diag_pass = True` on all four runs):
- `coarse_baseline_3000`: final local `1.22e-05`, global `−1.61e-07`, cum `−3.27e-05`; tail max local `3.13e-05`, `|global|` `9.79e-07`.
- `medium_baseline_3000`: final local `6.12e-06`, global `−4.32e-08`, cum `−9.30e-06`; tail max local `2.08e-05`, `|global|` `2.80e-07`.
- `fine_baseline_3000`: final local `3.92e-06`, global `−3.02e-08`, cum `−1.29e-05`; tail max local `5.22e-06`, `|global|` `6.16e-08`.
- `medium_edited_3000`: final local `1.42e-06`, global `+4.25e-09`, cum `−3.12e-05`; tail max local `3.76e-06`, `|global|` `2.77e-08`.

## Occupied-Zone Probes (Trailing 500 Iterations, `cellPoint` m/s)

| Probe | Coords (m) | Base mean (rng, %) | Base drift | Edit mean (rng, %) | Edit drift | Fine base mean (rng, %) | Max interp Δ (90k) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `P1_s1_seated` | (1.55, 2.55, 1.15) | 0.3537 (0.1252, 35.4%) | 0.0278 | 0.4244 (0.0364, 8.6%) | 0.0022 | 0.3646 (0.1565, 42.9%) | 0.0000 |
| `P2_mid_seated` | (3.05, 2.55, 1.15) | 0.0391 (0.0573, 146.8%) | 0.0081 | 0.0378 (0.0177, 46.8%) | 0.0030 | 0.0537 (0.0792, 147.4%) | 0.0000 |
| `P3_s2_seated` | (4.55, 2.55, 1.15) | 0.4089 (0.0281, 6.9%) | 0.0144 | 0.6206 (0.0256, 4.1%) | 0.0039 | 0.4250 (0.0271, 6.4%) | 0.0000 |
| `P4_s1_ankle` | (1.55, 2.55, 0.30) | 0.2253 (0.1149, 51.0%) | 0.0218 | 0.2848 (0.0472, 16.6%) | 0.0039 | 0.2483 (0.1846, 74.3%) | 0.0362 |
| `P5_s2_ankle` | (4.55, 2.55, 0.30) | 0.2711 (0.0370, 13.6%) | 0.0183 | 0.4226 (0.0147, 3.5%) | 0.0018 | 0.3292 (0.0461, 14.0%) | 0.0356 |
| `P6_mid_head` | (3.05, 2.55, 1.70) | 0.0301 (0.0283, 93.9%) | 0.0066 | 0.0641 (0.0156, 24.4%) | 0.0020 | 0.0255 (0.0305, 119.3%) | 0.0005 |
| `P7_return_occ` | (3.00, 4.30, 1.15) | 0.0222 (0.0609, 274.8%) | 0.0045 | 0.0879 (0.0116, 13.1%) | 0.0006 | 0.0315 (0.0828, 262.7%) | 0.0003 |
| `P8_front_occ` | (3.00, 1.20, 1.15) | 0.0295 (0.0239, 80.9%) | 0.0048 | 0.0668 (0.0076, 11.4%) | 0.0013 | 0.0345 (0.0316, 91.5%) | 0.0008 |

(Notice: `0/8` probes passed strict stability across all four cases.)

## Three-Mesh Baseline Comparison (Provisional)

| Probe | Coarse mean (rng) | Medium mean (rng) | Fine mean (rng) | Δ C→M | Δ M→F (|%/fine|) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `P1_s1_seated` | 0.3699 (0.0246) | 0.3537 (0.1252) | 0.3646 (0.1565) | −0.0163 | +0.0109 (3.0%) |
| `P2_mid_seated` | 0.0172 (0.0247) | 0.0391 (0.0573) | 0.0537 (0.0792) | +0.0219 | +0.0146 (27.3%) |
| `P3_s2_seated` | 0.3701 (0.0288) | 0.4089 (0.0281) | 0.4250 (0.0271) | +0.0388 | +0.0161 (3.8%) |
| `P4_s1_ankle` | 0.2586 (0.0240) | 0.2253 (0.1149) | 0.2483 (0.1846) | −0.0333 | +0.0231 (9.3%) |
| `P5_s2_ankle` | 0.2558 (0.0304) | 0.2711 (0.0370) | 0.3292 (0.0461) | +0.0153 | +0.0581 (17.7%) |
| `P6_mid_head` | 0.0275 (0.0198) | 0.0301 (0.0283) | 0.0255 (0.0305) | +0.0026 | −0.0046 (17.9%) |
| `P7_return_occ` | 0.1138 (0.1730) | 0.0222 (0.0609) | 0.0315 (0.0828) | −0.0917 | +0.0094 (29.7%) |
| `P8_front_occ` | 0.0507 (0.0294) | 0.0295 (0.0239) | 0.0345 (0.0316) | −0.0212 | +0.0050 (14.4%) |

Downward jet centerline reach from ceiling (`z = 3.0 m`, final snapshot, trilinear
interpolation; `0.50 m/s` is N/A for `150 CFM` because the uniform inlet speed is
`0.442 m/s` over `0.16 m²`):

- **`s1` (1.50, 2.50, z):** `0.35 m/s` → Coarse `2.14 m`, Medium `2.13 m`, Fine `2.63 m`;
  `0.25 m/s` → Coarse `2.71 m`, Medium `2.70 m`, Fine `2.83 m`.
- **`s2` (4.50, 2.50, z):** `0.35 m/s` → Coarse `2.04 m`, Medium `2.55 m`, Fine `2.68 m`;
  `0.25 m/s` → Coarse `2.69 m`, Medium `2.80 m`, Fine `2.84 m`.

## Reproducible Commands

```sh
# Run from a fresh copy of this directory
colima start

# Use fresh names to avoid overwriting saved cases
./run_case.sh coarse_baseline_3000_r2  150   coarse 3000 500 1
./run_case.sh medium_baseline_3000_r2  150   medium 3000 500 1
./run_case.sh fine_baseline_3000_r2    150   fine   3000 500 1
./run_case.sh medium_edited_3000_r2    225.5 medium 3000 500 1

# Verify iter-500 identity against preserved original benchmark cases
# (If original 500-iter runs are present locally)
# cmp ../baseline/500/U cases/medium_baseline_3000/500/U && cmp ../baseline/500/phi cases/medium_baseline_3000/500/phi
# cmp ../edited/500/U   cases/medium_edited_3000/500/U   && cmp ../edited/500/phi   cases/medium_edited_3000/500/phi

# Offline analysis, plots, and PDF rebuild (no Docker required)
python3 analyze_study.py .
# PDF build script is omitted from this branch

# Restore Docker context and stop Colima
docker context use default && colima stop
```

## Limitations

1. Steady RANS exhibits sustained oscillation/limit-cycling (especially symmetric
   150/150 CFM across all three meshes). Tighter solver tolerances/under-relaxation
   or transient URANS with time averaging remain to be tested under `#889`.
2. First-order `bounded Gauss upwind` adds numerical diffusion; second-order
   convection schemes were not tested.
3. Standard `k–ε` with wall functions and assumed inlet `k=0.001`, `ε=0.0005`;
   no `y+` sensitivity or turbulence-model comparison.
4. `cellPoint` vs cell-center trilinear interpolation differs by `0.015–0.036 m/s`
   at `P4/P5` (`z = 0.30 m` sits on a horizontal cell face in the steep
   floor-impingement layer), while exact cell-center probes `P1–P3` on medium
   match to `0.0000 m/s`.
5. Three-mesh study covers baseline `150/150` only (edited `150/225.5` only at
   `90,000` cells); `0.05 m` (`720k` cells) deferred to stay safely within the
   4 GiB Colima VM / 3 GiB container RAM budget.
6. Idealized isothermal empty box with square downward ceiling openings; no
   furniture, heat sources, buoyancy, corridor volume, or real diffuser louvers.
7. Manufacturer-specific physical validation remains open pending matched diffuser
   family, mounting, airflow, velocity threshold, and uncertainty data.
