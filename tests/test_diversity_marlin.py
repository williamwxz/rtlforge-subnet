"""Local training cases only. Reserve marlin-training epochs 0 through 7."""

import shutil
import unittest

from experiments.diversity.marlin import _digits, solve
from rtlforge.challenges.crc_engine import generate_crc_challenge
from rtlforge.challenges.fir_filter import generate_fir_challenge
from rtlforge.verifier.pipeline import verify_rtl

SEED = "marlin-training"


class MarlinTest(unittest.TestCase):
    def test_abstains(self):
        spec = generate_crc_challenge(SEED, 0).public_spec
        for family in ("pid_datapath", "mac_tile"):
            self.assertIsNone(solve(spec.model_copy(update={"family": family})))

    def test_signed_digits(self):
        for value in range(-511, 512):
            choices = _digits(value)
            self.assertTrue(choices)
            for digits in choices:
                self.assertEqual(sum(sign << k for k, sign in digits), value)

    def test_crc_depth_bound(self):
        for epoch in range(8):
            spec = generate_crc_challenge(SEED, epoch).public_spec
            rtl = solve(spec)
            self.assertEqual(rtl, solve(spec))
            self.assertTrue(rtl.startswith(spec.port_declaration))
            self.assertEqual(rtl.count("assign crc_out["), spec.parameters["crc_width"])
            depth = {}
            for line in rtl.splitlines():
                if line.startswith("wire q"):
                    _, name, _, left, _, right = line.rstrip(";").split()
                    depth[name] = 1 + max(depth.get(left, 0), depth.get(right, 0))
            self.assertLessEqual(max(depth.values()), 6)


@unittest.skipUnless(all(shutil.which(t) for t in ("yosys", "iverilog", "vvp")), "EDA tools")
class MarlinVerificationTest(unittest.TestCase):
    def test_source_and_mapping(self):
        for generate in (generate_crc_challenge, generate_fir_challenge):
            for epoch in range(8):
                with self.subTest(family=generate.__name__, epoch=epoch):
                    challenge = generate(SEED, epoch)
                    rtl = solve(challenge.public_spec)
                    self.assertEqual(rtl, solve(challenge.public_spec))
                    result = verify_rtl(challenge, rtl)
                    self.assertTrue(result.passed, result)
                    self.assertGreater(result.gate_count, 0)
                    self.assertGreater(result.logic_depth, 0)

    def test_wrong_affine_offset_fails(self):
        challenge = generate_crc_challenge(SEED, 1)
        spec = challenge.public_spec.model_copy(deep=True)
        spec.parameters["final_xor"] ^= 1
        result = verify_rtl(challenge, solve(spec))
        self.assertEqual(result.stage_failed, "simulation")
