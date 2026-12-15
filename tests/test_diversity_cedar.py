"""Local training only. Reserve cedar-local epochs 1 through 5."""

import shutil
import unittest
from time import process_time

from experiments.diversity.cedar import solve
from rtlforge.challenges.fir_filter import generate_fir_challenge
from rtlforge.challenges.mac_tile import generate_mac_challenge
from rtlforge.challenges.pid_datapath import generate_pid_challenge
from rtlforge.verifier.eda import run_iverilog_sim
from rtlforge.verifier.pipeline import verify_rtl


class CedarTests(unittest.TestCase):
    def test_unsupported(self):
        spec = generate_fir_challenge("cedar-local", 1).public_spec
        self.assertIsNone(solve(spec.model_copy(update={"family": "crc_engine"})))

    @unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "requires Icarus")
    def test_wrap_before_activation(self):
        spec = generate_mac_challenge("cedar-local", 3).public_spec
        # One active INT4 lane. MAX+1 wraps negative, MIN-1 wraps positive.
        for cap in (2047, None):
            with self.subTest(cap=cap):
                p = dict(spec.parameters, clamp_max=cap)
                rtl = solve(spec.model_copy(update={"parameters": p}))
                tb = f"""
                    module tb_hidden;
                    reg [23:0] a, b;
                    reg signed [15:0] bias;
                    wire signed [15:0] result;
                    {spec.module_name} dut(a,b,bias,result);
                    initial begin
                        a=1; b=1; bias=32767; #1;
                        if (result !== 16'h0000) $fatal(1);
                        a=15; bias=16'h8000; #1;
                        if (result !== 16'd{cap or 32767}) $fatal(1);
                        $display("RTLFORGE_PASS");
                        $finish;
                    end
                    endmodule
                """
                sim = run_iverilog_sim(rtl, tb)
                self.assertTrue(sim.passed, sim.error)

    @unittest.skipUnless(all(map(shutil.which, ("iverilog", "vvp", "yosys"))), "needs EDA")
    def test_source_and_mapping(self):
        for generate in (generate_fir_challenge, generate_mac_challenge, generate_pid_challenge):
            for epoch in range(1, 5):
                challenge = generate("cedar-local", epoch)
                spec = challenge.public_spec
                with self.subTest(family=spec.family, epoch=epoch):
                    start = process_time()
                    rtl = solve(spec)
                    ms = (process_time() - start) * 1000
                    self.assertIsInstance(rtl, str)
                    self.assertEqual(rtl, solve(spec))
                    result = verify_rtl(challenge, rtl)
                    self.assertTrue(result.passed, result)
                    print(spec.module_name, spec.parameters, f"{ms:.2f}ms",
                          result.gate_count, result.logic_depth, result.ppa_cost)
