foreach {bus x y dx dy layer} {
  a 0 10 0 4 metal5
  b 10 80 4 0 metal6
  c 10 0 4 0 metal6
  y 80 10 0 4 metal5
} {
  for {set j 0} {$j < 16} {incr j} {
    place_pin -pin_name [format {%s[%d]} $bus $j] -layer $layer -force_to_die_boundary \
      -location [list [expr {$x+$dx*$j}] [expr {$y+$dy*$j}]]
  }
}
place_pin -pin_name clk -layer metal5 -force_to_die_boundary -location {0 5}
