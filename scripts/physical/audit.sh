#!/usr/bin/env bash
set -eu
image=$(cat scripts/physical/image.txt)
for work in "$PWD"/build/physical/*-"$1"; do
  test -s "$work/seconds"
  docker run --rm --platform linux/amd64 --network none \
    -v "$PWD/scripts/physical:/cfg:ro" -v "$work:/work:ro" "$image" bash -ec '
    source env.sh
    cd flow
    openroad -threads 2 -exit /cfg/audit.tcl
  ' > "$work/audit.rpt"
done
