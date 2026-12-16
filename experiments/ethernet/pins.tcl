# Fixed port order and spacing, independent of the synthesis result.
set names {}
foreach pin [[ord::get_db_block] getBTerms] {
  if { [$pin getSigType] ni {POWER GROUND} } { lappend names [$pin getName] }
}
set i 0
foreach name [lsort -dictionary $names] {
  set x [expr {($i % 2) * 80}]
  set y [expr {5 + ($i / 2) * 1.8}]
  place_pin -pin_name $name -layer metal5 -force_to_die_boundary -location [list $x $y]
  incr i
}
