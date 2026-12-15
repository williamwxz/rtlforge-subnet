// One-shot AI control derived from the public PID specification.
// raw = 2 * (316*err + 72*err_integ - 77*err_prev).
// 465*32768 fits signed 25 bits. Remove one common factor before shifting.
module pid_datapath_e0 (
    input wire signed [15:0] err,
    input wire signed [15:0] err_prev,
    input wire signed [15:0] err_integ,
    output wire signed [15:0] ctrl_out
);
    wire signed [24:0] half = 25'sd316 * err + 25'sd72 * err_integ - 25'sd77 * err_prev;
    wire signed [19:0] shifted = half[24:5];
    assign ctrl_out = (shifted > 20'sd27487) ? 16'sd27487 :
                      (shifted < -20'sd23354) ? -16'sd23354 : shifted[15:0];
endmodule
