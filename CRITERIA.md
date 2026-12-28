# Quantitative Convergence and Stability Criteria (Pre-Registered)

Established **before** running the extended convergence and three-mesh sensitivity studies (27 December 2026). These thresholds are not adjusted after seeing results.

## 0. Separation of Claims

- **Solver exit status 0** proves only that `foamRun` terminated without a fatal error.
- **Mass conservation (face-flux balance)** is a *necessary* sanity check, **not** evidence of iterative convergence, steady-state stability, mesh independence, or physical accuracy.
- If any residual or probe stability criterion fails after the bounded iteration extension, the run is classified as **not converged / oscillatory / residual-stalled** (whichever matches the data), its probe drift and min/max spread are reported explicitly, and any cross-mesh comparison is marked **provisional** with **no mesh-independence claim**.
- Manufacturer-specific physical validation remains **open** pending matched diffuser geometry, airflow, mounting height, and published/measured throw data.

## 1. Mass Conservation Check (Necessary, Not Sufficient)

Evaluated from summed outward volumetric face flux `phi` (converted using `1 CFM = 0.0004719474432 m^3/s`) at every saved field snapshot and at `endTime`:

- Per-opening outward flow error: `|Q_solved - Q_expected| < 0.1 CFM` for `s1`, `s2`, `ret`, and `corridor`.
- Net room imbalance: `|sum(Q_out)| < 0.1 CFM` (also reported as `%` of total supply flow).

## 2. Iterative Residual Criteria (Trailing 500-Iteration Window)

Evaluated on OpenFOAM **initial residuals** printed by `foamRun` at every iteration in `[endTime - 500 + 1, endTime]` (500 consecutive iterations):

- **Strict pass:** maximum initial residual over the trailing 500 iterations is `<= 1.0e-3` for **all six** solved equations (`Ux`, `Uy`, `Uz`, `p`, `k`, `epsilon`).
- **Diagnostic context (does not replace strict pass):** also report min, mean, median, max, and log10 linear trend slope (decades per 1,000 iterations) over the trailing window, plus whether `p` sits in `1.0e-3 .. 1.0e-2` (marginal/stalled) or `> 1.0e-2` (unconverged).
- **Continuity error (reported at `endTime` and max over trailing window):** report `sum local`, `|global|`, and `cumulative`; diagnostic reference `|global| <= 1.0e-6` and `sum local <= 1.0e-4`.

## 3. Occupied-Zone Probe Velocity Stability (Trailing 500-Iteration Window)

Eight physically fixed interior points sampled every iteration via OpenFOAM `probes` (`interpolationScheme cellPoint`) and cross-checked at saved snapshots by exact trilinear interpolation (and nearest cell-centre lookup) on the rectilinear grid:

| Probe | Coordinates (x, y, z) m | Zone / Role |
| --- | --- | --- |
| `P1_s1_seated` | `(1.55, 2.55, 1.15)` | Below supply 1, seated head height (original probe 1) |
| `P2_mid_seated` | `(3.05, 2.55, 1.15)` | Midline between supplies, seated head height (original probe 2) |
| `P3_s2_seated` | `(4.55, 2.55, 1.15)` | Below supply 2, seated head height (original probe 3) |
| `P4_s1_ankle` | `(1.55, 2.55, 0.30)` | Below supply 1, near-floor / ankle impingement zone |
| `P5_s2_ankle` | `(4.55, 2.55, 0.30)` | Below supply 2, near-floor / ankle impingement zone |
| `P6_mid_head` | `(3.05, 2.55, 1.70)` | Midline between supplies, standing head height |
| `P7_return_occ` | `(3.00, 4.30, 1.15)` | Below ceiling return, seated head height |
| `P8_front_occ` | `(3.00, 1.20, 1.15)` | South occupied zone, away from jets and return |

For velocity magnitude `|U|` (m/s) at **each** of the 8 probes, letting `mean_last` be the mean over `[N-499, N]` and `mean_prev` be the mean over `[N-999, N-500]` (when `N >= 1000`):

- **Trailing range (oscillation bound):** `max(|U|) - min(|U|) <= max(0.005 m/s, 0.02 * mean_last)`
- **Trailing standard deviation:** `std(|U|) <= max(0.002 m/s, 0.01 * mean_last)`
- **Window-to-window mean drift:** `|mean_last - mean_prev| <= max(0.005 m/s, 0.01 * mean_last)`

The `0.005 m/s` (5 mm/s) and `0.002 m/s` (2 mm/s) absolute floors prevent division amplification in low-speed recirculation regions (such as `P2_mid_seated` where `|U| ~ 0.04 m/s`). Also report the single-step endpoint shift `|U(N) - U(N-100)|` and `|U(N) - U(N-500)|` for direct comparison with the original 500-iteration benchmark.

## 4. Overall Classification

- **CONVERGED**: Mass balance PASS **and** all 6 equation residuals `<= 1.0e-3` (trailing-500 max) **and** all 8 probes PASS range, std, and window-drift checks.
- **PROVISIONAL / NOT CONVERGED**: Any failure above. Report which specific criteria passed and failed, plus trailing-window mean ± range instead of single-snapshot values.

## 5. Three-Mesh Sensitivity Study Protocol

All three meshes model the exact same `6.0 × 5.0 × 3.0 m` room, opening sizes (`s1`: 0.4×0.4 m, `s2`: 0.4×0.4 m, `ret`: 0.6×0.4 m, `corridor`: 0.4×0.4 m), baseline flows (`s1`: 150 CFM, `s2`: 150 CFM, `ret`: 200 CFM, `corridor`: zero gauge pressure), turbulence model (`kEpsilon`), discretization (`bounded Gauss upwind`, `Gauss linear`), linear solvers, tolerances, and relaxation factors. Only cell counts change, keeping opening faces exact squares:

- **Coarse (`~0.20 m`)**: `31 × 26 × 15 = 12,090` cells; `AR = 1.200`; opening face counts `s1=4, s2=4, ret=6, corridor=4`.
- **Medium (`0.10 m`, matches original benchmark)**: `60 × 50 × 30 = 90,000` cells; `AR = 1.000`; opening face counts `s1=16, s2=16, ret=24, corridor=16`.
- **Fine (`~0.0667 m`)**: `91 × 75 × 45 = 307,125` cells; `AR = 1.082`; opening face counts `s1=36, s2=36, ret=54, corridor=36`.

Effective linear refinement ratios `r = (N_fine / N_coarse)^(1/3)`:
- Coarse → Medium: `r = 1.953`
- Medium → Fine: `r = 1.506`

(A `0.05 m` / `720,000`-cell mesh was intentionally not selected as the primary fine mesh because of the 4 GiB Colima VM / 3 GiB container budget on the 8 GB M2 host.)

Because steady RANS jets may oscillate, mesh-to-mesh comparisons report **both** trailing-500-iteration **mean** (with min–max range) and final-iteration snapshot values at the identical physical probe coordinates `P1`–`P8`, plus vertical jet centerline profiles under `s1` `(1.50, 2.50, z)` and `s2` `(4.50, 2.50, z)` and downward jet reach to threshold speeds `0.50`, `0.35`, and `0.25 m/s`. If any of the three runs fails Section 2 or 3, GCI / formal order-of-accuracy claims are **withheld** and mesh sensitivity is explicitly labeled **provisional**.
