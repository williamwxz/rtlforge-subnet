#!/usr/bin/env bash
set -eu
cd build/physical
sed s/pid_datapath_e0/gold/ baseline.v > gold.v
sed s/pid_datapath_e0/gate/ evolutionary.v > gate.v
iverilog -g2012 -o check.vvp gold.v gate.v ../../scripts/physical/check.v
vvp check.vvp
