# Standalone OpenFOAM Room Airflow Study (`#889`)

Lightweight, non-binary scripts, convergence criteria, and summary metrics from the standalone 6 × 5 × 3 m OpenFOAM Foundation 14 room benchmark run on 27 December 2026 for [permitzip/mutinybim#889](https://github.com/permitzip/mutinybim/issues/889).

This branch intentionally lives separately from `main` as evidence for discussion. It contains **no** OpenFOAM binaries, **no** generated mesh/field directories, and **no** integration into the MutinyBIM kernel or worker.

## Headline results

- Every run passed the `0.1 CFM` face-flux mass-balance check (`s1`, `s2`, `ret`, `corridor`, and net imbalance).
- None of the four 3,000-iteration runs satisfied all strict residual (`≤ 1e-3` trailing-500 max across all 6 equations) and probe stability checks:
  - Baseline (150/150 CFM) on 12k / 90k / 307k cells: `0/6` residuals, `0/8` probes.
  - Edited (150/225.5 CFM) on 90k cells: `1/6` residuals (`epsilon` passes), `0/8` probes.
- In two 1,000-iteration restarts from iteration 3,000 on the 90k baseline (1 CPU, 1,200 MiB each), stronger under-relaxation (`p=0.2`, `U/k/epsilon=0.4` vs control `p=0.3`, `U/k/epsilon=0.7`) reached `3/6` residuals and `1/8` probes (`P3`) over iterations 3,501–4,000, while reducing speed range at 6/8 probes—but increased speed range at `P7`/`P8` and mean speed drift at 5/8 probes.
- Formal GCI and mesh-independence claims are withheld; mesh comparisons remain provisional.
- Physical validation remains open pending a chosen diffuser family and matched published throw data.

## Files in this branch

- `CRITERIA.md` — convergence and probe-stability thresholds authored locally on 27 Dec 2026 before running the 3,000-iteration extensions, uploaded here afterward so the thresholds are inspectable and reusable for future reruns (not as retroactive timestamp proof).
- `study_config.py` — room block boundaries, mesh definitions (`coarse`/`medium`/`fine`), 8 fixed probes, and thresholds.
- `generate_case.py` — mesh-parameterized OpenFOAM Foundation 14 case generator (uses hardcoded `150` / `225.5` CFM; does not call `#1683`'s `resolveAirTerminalFlow`).
- `run_case.sh` — bounded Docker runner (`--cpus=2 --memory=3g --memory-swap=3g --network none`, expects `docker --context colima` and `local/room-openfoam:14.20261008`).
- `check_case.py` — metadata-driven patch face-count and face-flux (`phi`) conservation checker.
- `analyze_study.py` — log/probe/field parser, summary generator, and plotting script.
- `compare-relaxation.sh` / `assess_relaxation.py` — iteration 3,000→4,000 under-relaxation comparison (note: `compare-relaxation.sh` uses macOS BSD `sed -i ''` and `docker --context colima`).
- `summary.json` — parsed summary metrics for the four 3,000-iteration runs and provisional three-mesh comparison.
- `RESULTS.md` — written summary of the 3,000-iteration runs and three-mesh sensitivity study.
- `relaxation/RESULTS.md` — written summary of the 3,000→4,000 under-relaxation trial.
- `Dockerfile` — container recipe used locally with OpenFOAM Foundation 14 (`openfoam14` `20261008`, `arm64`, build `14-a4867fc914c1`).

## Intentionally omitted

- **`openfoam.deb` (121 MB)** — OpenFOAM Foundation 14 is GPL-3.0-or-later, so the `.deb` binary is not redistributed on this fork. Obtain `openfoam14` package `20261008` (`arm64` on Apple Silicon) directly from the OpenFOAM Foundation (`https://openfoam.org` / `https://dl.openfoam.org`), place it next to `Dockerfile` as `openfoam.deb`, and verify its SHA-256 matches `42a384ebb4a289a94376ea8644c03d8bb081a147ce67d5847ba8feb1d60c086d` before running `docker build -t local/room-openfoam:14.20261008 .`.
- **`cases/` (~636 MiB)** and **`relaxation/{control,damped}/` (~134 MiB)** — full OpenFOAM mesh/field outputs and local PDF/PNG renders stay off Git.
- Local PDF generation scripts (`build_*.py`) are omitted.

## How to rerun (macOS / Colima ARM64)

```bash
set -e
work=$(mktemp -d "${TMPDIR:-/tmp}/room-rerun.XXXXXX")
cp *.py run_case.sh compare-relaxation.sh "$work/"
cd "$work"

# Build the local image once (supply openfoam.deb locally with matching sha256)
# docker --context colima build -t local/room-openfoam:14.20261008 /path/to/dir-with-Dockerfile-and-deb

colima start
bash run_case.sh coarse_baseline_3000 150 coarse 3000 500 1
bash run_case.sh medium_baseline_3000 150 medium 3000 500 1
bash run_case.sh fine_baseline_3000 150 fine 3000 500 1
bash run_case.sh medium_edited_3000 225.5 medium 3000 500 1
bash compare-relaxation.sh
python3 assess_relaxation.py > relaxation/RESULTS.md
```

On Linux or Docker Desktop (non-Colima), replace `docker --context colima` with `docker` and change `sed -i ''` in `compare-relaxation.sh` to GNU `sed -i`.

## Notes

- In `summary.json` and `RESULTS.md`, `delta_medium_to_fine_pct` uses the fine-mesh trailing-500 mean as denominator (`100 × |fine − medium| / fine`), matching the standard GCI relative-error convention.
- See the [OpenFOAM worker boundary section of #889](https://github.com/permitzip/mutinybim/issues/889) regarding GPL-3.0-or-later isolation from the Apache-2.0 MutinyBIM repository.
