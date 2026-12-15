module pid_datapath_e0 (
    input  wire signed [15:0] err,
    input  wire signed [15:0] err_prev,
    input  wire signed [15:0] err_integ,
    output wire signed [15:0] ctrl_out
);
    wire signed [25:0] X_err=err;
    wire signed [25:0] X_err_integ=err_integ;
    wire signed [25:0] X_err_prev=err_prev;
    wire signed [25:0] raw = 0 -(X_err<<<3) +(X_err<<<7) +(X_err<<<9) +(X_err_integ<<<4) +(X_err_integ<<<7) -(X_err_prev<<<1) +(X_err_prev<<<3) -(X_err_prev<<<5) -(X_err_prev<<<7);
    wire signed [25:0] y = raw >>> 6;
    assign ctrl_out = y > 27487 ? 27487 : y < -23354 ? -23354 : y[15:0];
endmodule