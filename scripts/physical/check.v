// Deterministic extra samples, checking both original RTLs against signed arithmetic.
module check;
  reg signed [15:0] e,p,i;
  wire signed [15:0] b,v;
  gold base(e,p,i,b);
  gate evol(e,p,i,v);
  integer seed, k, scaled, expected;
  initial begin
    seed = 42;
    for (k=0; k<50000; k=k+1) begin
      e = $random(seed);
      p = $random(seed);
      i = $random(seed);
      if (k%2) begin
        e = e >>> 4;
        p = p >>> 4;
        i = i >>> 4;
      end
      #1;
      scaled = (632*e - 154*p + 144*i) >>> 6;
      expected = scaled > 27487 ? 27487 : scaled < -23354 ? -23354 : scaled;
      if (b !== expected[15:0] || v !== expected[15:0])
        $fatal(1, "Mismatch at %d %d %d", e,p,i);
    end
    $display("PASS 50000 signed triples");
  end
endmodule
