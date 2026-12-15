set final /work/results/nangate45/top/base/6_final
read_liberty platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib
read_db $final.odb
read_sdc $final.sdc
set_propagated_clock [all_clocks]
read_spef $final.spef
report_parasitic_annotation -report_unannotated
puts "check_setup_ok [check_setup -verbose]"
report_checks -path_delay max -digits 6
report_checks -path_delay min -digits 6
set_power_activity -input -activity 0.1 -duty 0.5
report_power -digits 6
