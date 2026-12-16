#!/usr/bin/env bash
# One independent (consumer, seed) block. Use fresh work directories.
set -eu
case "$1" in generator|checker) ;; *) exit 2 ;; esac
case "$2" in 42|43) ;; *) exit 2 ;; esac
run=build/ethernet/$1-$2
mkdir "$run"
mkdir -p "$run/scripts/physical" "$run/build/physical"
cp scripts/physical/{image.txt,clock.sdc,route.sh,audit.sh,audit.tcl} "$run/scripts/physical/"
cp experiments/ethernet/pins.tcl "$run/scripts/physical/"
cp "experiments/ethernet/$1.v" "$run/scripts/physical/top.v"
sed "s/_SEED = 42/_SEED = $2/" scripts/physical/config.mk > "$run/scripts/physical/config.mk"
echo "export SYNTH_HDL_FRONTEND = slang" >> "$run/scripts/physical/config.mk"
for design in stock tuned search; do
  cp "build/ethernet/${1}_$design.v" "$run/build/physical/$design.v"
  (cd "$run" && bash scripts/physical/route.sh "$design" 1.5)
done
(cd "$run" && bash scripts/physical/audit.sh 1.5)
