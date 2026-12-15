"""Local training examples for Quartz. No evaluation inputs required."""

import unittest

from experiments.diversity.quartz import solve
from rtlforge.challenges import generate_challenge
from rtlforge.verifier.eda import run_iverilog_sim
from rtlforge.verifier.pipeline import verify_rtl


SEED = "quartz-train"
TRAINING = {
    "mac_tile": (1, 2, 4, 5),
    "pid_datapath": (1, 2, 3, 4),
    "fir_filter": (1, 2, 4, 5),
}


class QuartzTests(unittest.TestCase):
    def test_source_and_mapped(self):
        for family, epochs in TRAINING.items():
            for epoch in epochs:
                with self.subTest(family=family, epoch=epoch):
                    challenge = generate_challenge(SEED, epoch, family)
                    rtl = solve(challenge.public_spec)
                    self.assertIsInstance(rtl, str)
                    self.assertEqual(rtl, solve(challenge.public_spec))
                    result = verify_rtl(challenge, rtl)
                    self.assertTrue(result.passed, result)

    def test_crc_abstains(self):
        self.assertIsNone(solve(generate_challenge(SEED, 1, "crc_engine").public_spec))

    def test_mac_wrap_precedes_activation(self):
        for epoch in TRAINING["mac_tile"]:
            spec = generate_challenge(SEED, epoch, "mac_tile").public_spec
            p = spec.parameters
            w, n = p["input_width"], p["acc_width"]
            packed = w * p["lanes"]
            sign = 1 << (n - 1)
            limit = p["clamp_max"]
            upper = limit if limit is not None else sign - 1
            lower = 0 if p["apply_relu"] else -sign
            # Add one to signed max and subtract one from signed min.
            tb = f"""
module tb_hidden;
    reg [{packed - 1}:0] a, b;
    reg [{n - 1}:0] bias;
    wire [{n - 1}:0] y;
    {spec.module_name} dut(a, b, bias, y);
    initial begin
        a = 1; b = 1; bias = {sign - 1}; #1;
        if (y !== {n}'d{lower % (2 * sign)}) $fatal(1);
        b = {(1 << w) - 1}; bias = {sign}; #1;
        if (y !== {n}'d{upper}) $fatal(1);
        $display("RTLFORGE_PASS");
    end
endmodule
"""
            result = run_iverilog_sim(solve(spec), tb)
            self.assertTrue(result.passed, result.error)
