create_clock -name clk -period PERIOD [get_ports clk]
set data_inputs [all_inputs -no_clock]
set_input_delay -clock clk -min 0.20 $data_inputs
set_input_delay -clock clk -max 0.40 $data_inputs
set_output_delay -clock clk -min -0.05 [all_outputs]
set_output_delay -clock clk -max 0.40 [all_outputs]
set_input_transition 0.05 $data_inputs
set_load 4 [all_outputs]
