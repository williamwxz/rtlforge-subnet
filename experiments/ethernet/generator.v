module top(input clk, rst, input [31:0] data, input [3:0] keep,
           input valid, last, user_in, output ready, output [31:0] fcs, output fcs_valid);
    axis_eth_fcs #(.DATA_WIDTH(32)) dut(
        .clk(clk), .rst(rst), .s_axis_tdata(data), .s_axis_tkeep(keep),
        .s_axis_tvalid(valid), .s_axis_tlast(last), .s_axis_tuser(user_in),
        .s_axis_tready(ready), .output_fcs(fcs), .output_fcs_valid(fcs_valid));
endmodule
