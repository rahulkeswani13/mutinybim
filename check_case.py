"""Mesh-agnostic flux balance and patch-count checker reading case_meta.json."""

import json
import re
import sys
from pathlib import Path

from study_config import CFM_TO_M3S, CRITERIA


def check_case(case_dir: Path, strict: bool = True) -> dict:
    meta = json.loads((case_dir / "case_meta.json").read_text())
    patch_faces = meta["mesh"]["patch_faces"]
    expected = meta["expected_outward_cfm"]
    tol = CRITERIA["mass_tol_cfm"]

    times = sorted(
        int(p.name)
        for p in case_dir.iterdir()
        if p.is_dir() and p.name.isdigit() and int(p.name) > 0 and (p / "phi").exists()
    )
    if not times:
        raise RuntimeError(f"No saved phi fields found in {case_dir}")

    rows = []
    for n in times:
        s = (case_dir / str(n) / "phi").read_text()
        flows = {}
        for name in ["s1", "s2", "ret", "corridor"]:
            count = patch_faces[name]
            m = re.search(r"\b" + name + r"\s*\{[^}]*?value\s+([^;]+);", s)
            if not m:
                raise RuntimeError(f"Patch {name} missing in {case_dir}/{n}/phi")
            v = m.group(1).strip()
            if v.startswith("uniform"):
                q = float(v.split()[1]) * count
            else:
                nums = [float(x) for x in v.split("(")[1].split(")")[0].split()]
                if len(nums) != count:
                    raise RuntimeError(
                        f"{case_dir}/{n}/phi patch {name}: expected {count} faces, got {len(nums)}"
                    )
                q = sum(nums)
            flows[name] = q / CFM_TO_M3S
        net = sum(flows.values())
        max_open_err = max(abs(flows[k] - expected[k]) for k in expected)
        rows.append(
            {
                "step": n,
                "flows_cfm": flows,
                "net_cfm": net,
                "max_opening_err_cfm": max_open_err,
                "pass": (max_open_err < tol) and (abs(net) < tol),
            }
        )

    final = rows[-1]
    result = {
        "case": meta["case"],
        "cells": meta["mesh"]["cells"],
        "expected_outward_cfm": expected,
        "tol_cfm": tol,
        "rows": rows,
        "final": final,
        "pass": final["pass"],
    }
    if strict and not final["pass"]:
        raise AssertionError(
            f"Mass balance FAILED for {case_dir}: final={final}, expected={expected}, tol={tol}"
        )
    return result


def main():
    case_dir = Path(sys.argv[1])
    res = check_case(case_dir, strict=True)
    print(f"Outward CFM for {res['case']} ({res['cells']:,} cells)")
    print("step   supply1   supply2    return  corridor       net   status")
    for r in res["rows"]:
        f = r["flows_cfm"]
        print(
            f"{r['step']:4d} {f['s1']:9.4f} {f['s2']:9.4f} {f['ret']:9.4f} "
            f"{f['corridor']:9.4f} {r['net_cfm']:9.4f}   {'PASS' if r['pass'] else 'FAIL'}"
        )


if __name__ == "__main__":
    main()
