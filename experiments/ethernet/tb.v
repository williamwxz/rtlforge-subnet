`timescale 1ns/1ps
module tb;
    reg clk=0, rst=1, valid=0, last=0, user_in=0, sink=1;
    reg [31:0] data=0, expected=0;
    reg [3:0] keep=0;
    wire ready;
    integer fd, accepted, stalls=0, cycles=0, frames=0, seed=42, count;
    integer errors=0;
`ifdef CHECKER
    wire [7:0] result;
    wire result_valid, result_last, result_user, busy, error;
    top dut(clk,rst,data[7:0],valid,last,user_in,ready,result,result_valid,
            result_last,result_user,sink,busy,error);
`else
    wire [31:0] fcs;
    wire fcs_valid;
    top dut(clk,rst,data,keep,valid,last,user_in,ready,fcs,fcs_valid);
`endif
    task tick;
    begin
        #4;
        accepted = ready && valid;
        if (valid && !ready) stalls=stalls+1;
        clk=1;
        #1;
        cycles=cycles+1;
        if (cycles>20000) $fatal(1,"timeout");
`ifdef CHECKER
        $display("%b", {ready,result,result_valid,result_last,result_user,busy,error});
        if (error) errors=errors+1;
        if (accepted && last && error !== expected[0]) $fatal(1,"error flag");
`else
        $display("%b", {ready,fcs,fcs_valid});
        if (fcs_valid !== (accepted && last)) $fatal(1,"valid");
        if (fcs_valid && fcs !== expected) $fatal(1,"FCS");
`endif
        if (accepted && last) frames=frames+1;
        #5; clk=0;
    end
    endtask
    initial begin
        fd=$fopen("vectors.txt","r");
        repeat(3) tick;
        rst=0;
        while (!$feof(fd)) begin
            count=$fscanf(fd,"%x %x %x %x\n",data,keep,last,expected);
            if (count!=4) $fatal(1,"input");
            valid=0;
            if (($random(seed)&7)==0) tick;
            valid=1;
            accepted=0;
            while (!accepted) begin
                sink=($random(seed)&3)!=0;
                tick;
            end
        end
        valid=0; sink=1;
        repeat(12) tick;
        if (frames!=65) $fatal(1,"frame count");
`ifdef CHECKER
        if (errors!=32 || stalls==0) $fatal(1,"checker coverage");
`endif
        $display("PASS %0d %0d %0d %0d",frames,cycles,stalls,errors);
        $finish;
    end
endmodule
