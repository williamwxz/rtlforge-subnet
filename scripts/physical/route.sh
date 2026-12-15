#!/usr/bin/env bash
set -eu
image=$(cat scripts/physical/image.txt)
root=$PWD/build/physical
work=$root/$1-$2
mkdir "$work"
cp "$root/$1.v" "$work/design.v"
sed "s/PERIOD/$2/" scripts/physical/clock.sdc > "$work/clock.sdc"
SECONDS=0
docker run --rm --platform linux/amd64 --network none \
  -v "$PWD/scripts/physical:/cfg:ro" -v "$work:/work" "$image" bash -ec '
  source env.sh
  cd flow
  make DESIGN_CONFIG=/cfg/config.mk WORK_HOME=/work /work/logs/nangate45/top/base/6_report.log
' > "$work/flow.log" 2>&1
echo "$SECONDS" > "$work/seconds"
