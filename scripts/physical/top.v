module top(input clk, input [15:0] a,b,c, output reg [15:0] y);
  reg [15:0] e,p,i;
  wire [15:0] result;
  pid_datapath_e0 dut(.err(e),.err_prev(p),.err_integ(i),.ctrl_out(result));
  always @(posedge clk) begin
    e <= a;
    p <= b;
    i <= c;
    y <= result;
  end
endmodule
