#!/usr/bin/env bash
# Run after scripts.physical.generate, in fresh private flow directories.
set -eu
for seed in 42 43; do
  run=build/shift_add/$seed
  mkdir -p "$run/scripts" "$run/build/physical"
  cp -R scripts/physical "$run/scripts/"
  sed "s/_SEED = 42/_SEED = $seed/" scripts/physical/config.mk > "$run/scripts/physical/config.mk"
  cp scripts/shift_add/direct.v build/physical/{baseline,evolutionary}.v "$run/build/physical/"
  (
    cd "$run"
    designs="direct"
    if [ "$seed" = 43 ]; then designs="direct baseline evolutionary"; fi
    for design in $designs; do
      bash scripts/physical/route.sh "$design" 3.0 &
      other=$!
      bash scripts/physical/route.sh "$design" 1.7
      wait "$other"
    done
    for ns in 3.0 1.7; do bash scripts/physical/audit.sh "$ns"; done
  )
done
