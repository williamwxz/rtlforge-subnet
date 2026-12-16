module top(input clk, rst, input [7:0] data, input valid, last, user_in, output ready,
           output [7:0] result, output result_valid, result_last, result_user,
           input result_ready, output busy, error);
    axis_eth_fcs_check dut(
        .clk(clk), .rst(rst), .s_axis_tdata(data), .s_axis_tvalid(valid),
        .s_axis_tlast(last), .s_axis_tuser(user_in), .s_axis_tready(ready),
        .m_axis_tdata(result), .m_axis_tvalid(result_valid), .m_axis_tlast(result_last),
        .m_axis_tuser(result_user), .m_axis_tready(result_ready), .busy(busy),
        .error_bad_fcs(error));
endmodule
