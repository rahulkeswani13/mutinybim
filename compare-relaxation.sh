#!/bin/bash
set -eu
cd "$(dirname "$0")"
base=cases/medium_baseline_3000
mkdir relaxation
for variant in control damped; do
 dir="$PWD/relaxation/$variant"
 mkdir "$dir"
 cp -R "$base"/{system,constant,3000,case_meta.json} "$dir/"
 sed -i '' -e 's/startTime 0;/startTime 3000;/' -e 's/endTime 3000;/endTime 4000;/' "$dir/system/controlDict"
 if [[ "$variant" = damped ]]; then
 sed -i '' 's/p 0.3;/p 0.2;/;s/0.7;/0.4;/g' "$dir/system/fvSolution"
 fi
 docker --context colima run --rm --network none --memory=1200m --cpus=1 -v "$dir:/case" local/room-openfoam:14.20261008 'set -e; checkMesh > check.log; grep "Mesh OK" check.log; /usr/bin/time -v -o time.log foamRun >solve.log 2>&1; tail -3 solve.log' &
 if [[ "$variant" = control ]]; then first=$!; else second=$!; fi
done
wait "$first"
wait "$second"
