"""Generate an OpenFOAM 14 room benchmark case preserving geometry, flows, and settings."""

import itertools as it
import json
import sys
from pathlib import Path

from study_config import (
    CFM_TO_M3S,
    PROBES,
    X_AXES,
    Y_AXES,
    Z_AXES,
    mesh_stats,
)


def main():
    if len(sys.argv) < 5:
        raise SystemExit(
            "Usage: generate_case.py <out_dir> <supply2_cfm> <coarse|medium|fine> <end_time> [write_interval] [probe_interval]"
        )
    root = Path(sys.argv[1])
    cfm = float(sys.argv[2])
    mesh_name = sys.argv[3]
    end_time = int(sys.argv[4])
    write_interval = int(sys.argv[5]) if len(sys.argv) >= 6 else 500
    probe_interval = int(sys.argv[6]) if len(sys.argv) >= 7 else 1

    if root.exists():
        raise SystemExit(f"Refusing to overwrite existing directory: {root}")
    stats = mesh_stats(mesh_name)
    nx_list, ny_list, nz_list = stats["nx"], stats["ny"], stats["nz"]

    def write(rel_path: str, body: str, cls: str = "dictionary"):
        p = root / rel_path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            f"FoamFile\n{{ version 2.0; format ascii; class {cls}; object {p.name}; }}\n{body}\n"
        )

    def vec(v):
        return "(" + " ".join(str(x) for x in v) + ")"

    axes = [X_AXES, Y_AXES, Z_AXES]
    counts = [nx_list, ny_list, nz_list]
    points = list(it.product(*axes))
    blocks = []
    faces = {k: [] for k in ["s1", "s2", "ret", "corridor", "walls"]}

    for i, j, k in it.product(*(range(len(a) - 1) for a in axes)):
        pairs = [a[b : b + 2] for a, b in zip(axes, (i, j, k))]
        v = [
            points.index(tuple(a[d] for a, d in zip(pairs, dims)))
            for dims in [
                (0, 0, 0),
                (1, 0, 0),
                (1, 1, 0),
                (0, 1, 0),
                (0, 0, 1),
                (1, 0, 1),
                (1, 1, 1),
                (0, 1, 1),
            ]
        ]
        blocks.append(
            f"hex {vec(v)} {vec([counts[0][i], counts[1][j], counts[2][k]])} simpleGrading (1 1 1)"
        )

        def face(indices, key="walls"):
            faces[key].append(vec(v[n] for n in indices))

        if i == 0:
            face([0, 4, 7, 3])
        if i == 6:
            face([1, 2, 6, 5], "corridor" if j == 1 and k == 1 else "walls")
        if j == 0:
            face([0, 1, 5, 4])
        if j == 4:
            face([3, 7, 6, 2])
        if k == 0:
            face([0, 3, 2, 1])
        if k == 2:
            face(
                [4, 5, 6, 7],
                {(1, 1): "s1", (5, 1): "s2", (3, 3): "ret"}.get((i, j), "walls"),
            )

    write(
        "system/blockMeshDict",
        "vertices (\n"
        + "\n".join(map(vec, points))
        + "\n);\nblocks (\n"
        + "\n".join(blocks)
        + "\n);\nboundary (\n"
        + "".join(
            f"{name} {{ type {'wall' if name == 'walls' else 'patch'}; faces (\n"
            + "\n".join(fs)
            + "\n); }\n"
            for name, fs in faces.items()
        )
        + ");",
    )

    probe_lines = "\n".join(f"            ({c[0]} {c[1]} {c[2]})" for _, c, _ in PROBES)
    write(
        "system/controlDict",
        f"""application foamRun;
solver incompressibleFluid;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime {end_time};
deltaT 1;
writeControl timeStep;
writeInterval {write_interval};
writeFormat ascii;
writePrecision 12;
runTimeModifiable false;

functions
{{
    occupiedProbes
    {{
        type probes;
        libs ("libsampling.so");
        writeControl timeStep;
        writeInterval {probe_interval};
        interpolationScheme cellPoint;
        fields (U p);
        probeLocations
        (
{probe_lines}
        );
    }}
}}
""",
    )

    # Identical physics, schemes, and solver settings to original generate.py
    write("constant/physicalProperties", "viscosityModel constant; nu 1.5e-5;")
    write(
        "constant/momentumTransport",
        "simulationType RAS; RAS { model kEpsilon; turbulence on; printCoeffs on; }",
    )
    write(
        "system/fvSchemes",
        """ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; }
divSchemes { default none; div(phi,U) bounded Gauss upwind; div(phi,k) bounded Gauss upwind; div(phi,epsilon) bounded Gauss upwind; div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }""",
    )
    write(
        "system/fvSolution",
        """solvers
{
 p { solver GAMG; smoother GaussSeidel; tolerance 1e-9; relTol 0.02; }
 "(U|k|epsilon)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-9; relTol 0.1; }
}
SIMPLE { nNonOrthogonalCorrectors 0; }
relaxationFactors { fields { p 0.3; } equations { U 0.7; k 0.7; epsilon 0.7; } }""",
    )

    # Exact same initial/boundary conditions as original generate.py
    for f, d, val, wall in [
        ("U", "1 -1", "(0 0 0)", "noSlip"),
        ("p", "2 -2", "0", "zeroGradient"),
        ("k", "2 -2", "0.001", "kqRWallFunction"),
        ("epsilon", "2 -3", "0.0005", "epsilonWallFunction"),
        ("nut", "2 -1", "0", "nutkWallFunction"),
    ]:
        s = (
            f"dimensions [0 {d} 0 0 0 0];\n"
            f"internalField uniform {val};\n"
            "boundaryField\n{\n"
        )
        for patch in faces:
            typ = "zeroGradient"
            x = val
            if patch == "walls":
                typ = wall
            elif f == "U":
                if patch == "corridor":
                    typ = "pressureInletOutletVelocity"
                else:
                    typ = "fixedValue"
                    x = vec(
                        [
                            0,
                            0,
                            CFM_TO_M3S
                            * {"s1": -150 / 0.16, "s2": -cfm / 0.16, "ret": 200 / 0.24}[
                                patch
                            ],
                        ]
                    )
            elif f == "p" and patch == "corridor":
                typ = "fixedValue"
            elif f == "nut":
                typ = "calculated"
            elif f in ("k", "epsilon"):
                if patch == "corridor":
                    typ = "inletOutlet; inletValue uniform " + val
                elif patch != "ret":
                    typ = "fixedValue"
            s += f"{patch} {{ type {typ}; value uniform {x}; }}\n"
        write("0/" + f, s + "}", "volVectorField" if f == "U" else "volScalarField")

    meta = {
        "case": root.name,
        "mesh": stats,
        "supply1_cfm": 150.0,
        "supply2_cfm": cfm,
        "return_cfm": 200.0,
        "expected_corridor_cfm": cfm + 150.0 - 200.0,
        "expected_outward_cfm": {
            "s1": -150.0,
            "s2": -cfm,
            "ret": 200.0,
            "corridor": cfm - 50.0,
        },
        "end_time": end_time,
        "write_interval": write_interval,
        "probe_interval": probe_interval,
        "probes": [
            {"id": pid, "xyz": list(coords), "role": role}
            for pid, coords, role in PROBES
        ],
    }
    (root / "case_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(
        f"Generated {root}: mesh={mesh_name} ({stats['cells']:,} cells), "
        f"s2={cfm} CFM, endTime={end_time}, writeInterval={write_interval}, probeInterval={probe_interval}"
    )


if __name__ == "__main__":
    main()
