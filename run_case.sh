#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ $# -lt 4 || $# -gt 6 ]]; then
  echo "Usage: $0 <case_name> <supply2_cfm> <coarse|medium|fine> <end_time> [write_interval] [probe_interval]" >&2
  exit 2
fi

NAME="$1"
CFM="$2"
MESH="$3"
END_TIME="$4"
WRITE_INT="${5:-500}"
PROBE_INT="${6:-1}"
CASE_DIR="$PWD/cases/$NAME"

if [[ ! "$NAME" =~ ^[a-zA-Z0-9_-]+$ || -e "$CASE_DIR" ]]; then
  echo "Provide a new alphanumeric/dash/underscore case name (got: $NAME)" >&2
  exit 2
fi

mkdir -p "$PWD/cases"

# Check host free disk space (require >= 10 GiB free)
FREE_KB=$(df -k "$PWD" | awk 'NR==2{print $4}')
if (( FREE_KB < 10485760 )); then
  echo "Less than 10 GiB free disk (${FREE_KB} KiB); aborting." >&2
  exit 3
fi

python3 generate_case.py "$CASE_DIR" "$CFM" "$MESH" "$END_TIME" "$WRITE_INT" "$PROBE_INT"

echo "=== Running $NAME ($MESH, s2=${CFM} CFM, endTime=${END_TIME}) ==="
docker --context colima run --rm \
  --cpus=2 \
  --memory=3g \
  --memory-swap=3g \
  --network none \
  -v "$CASE_DIR:/case" \
  local/room-openfoam:14.20261008 \
  'set -euo pipefail
   dpkg-query -W openfoam14 > foam_version.txt
   blockMesh > mesh.log 2>&1
   checkMesh > check.log 2>&1
   grep "Mesh OK" check.log
   grep -E "cells:|Max aspect ratio|Max skewness|Mesh non-orthogonality" check.log
   /usr/bin/time -v -o time.log foamRun > solve.log 2>&1
   cat /sys/fs/cgroup/memory.peak > peak.bytes 2>/dev/null || echo "unavailable" > peak.bytes
   foamPostProcess -func writeCellCentres -time 0 > centres.log 2>&1
   tail -n 10 solve.log'

python3 check_case.py "$CASE_DIR"
du -sh "$CASE_DIR"
