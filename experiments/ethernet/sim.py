"""Replay complete consumer modules against stock and independent CRC-32 frames."""

import hashlib
import json
import random
import subprocess
import zlib

from .generate import CASES, HERE, OUT, VARIANTS, digest


def vectors(case):
    rng = random.Random(42)
    for frame, size in enumerate([*range(1, 65), 1500]):
        payload = rng.randbytes(size)
        expected = zlib.crc32(payload)
        step = 4
        if case == "checker":
            bad = frame % 2
            payload += (expected ^ bad).to_bytes(4, "little")
            expected = bad
            step = 1
        for i in range(0, len(payload), step):
            word = payload[i : i + step]
            yield f"{int.from_bytes(word, 'little'):x} {(1 << len(word)) - 1:x} {int(i + step >= len(payload))} {expected:x}\n"


def main():
    rows = {}
    for case in CASES:
        (OUT / "vectors.txt").write_text("".join(vectors(case)))
        for design in VARIANTS:
            src = OUT / f"{case}_{design}.v"
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-s",
                    "tb",
                    f"-D{case.upper()}",
                    "-o",
                    str(OUT / "sim.vvp"),
                    str(src),
                    str(HERE / f"{case}.v"),
                    str(HERE / "tb.v"),
                ],
                check=True,
                timeout=120,
            )
            result = subprocess.run(
                ["vvp", "sim.vvp"], cwd=OUT, stdout=subprocess.PIPE, check=True, timeout=60
            )
            trace = result.stdout.split(b"PASS ")[0]
            assert b"PASS " in result.stdout and b"x" not in trace and b"z" not in trace
            if design == "stock":
                golden = trace
            assert trace == golden
            frames, cycles, stalls, errors = map(
                int, result.stdout.split(b"PASS ")[1].splitlines()[0].split()
            )
            rows[case + "_" + design] = {
                "rtl": digest(src),
                "trace": hashlib.sha256(trace).hexdigest(),
                "frames": frames,
                "cycles": cycles,
                "stalls": stalls,
                "errors": errors,
            }
    (OUT / "sim.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
