"""Cold public-spec adapter for reviewed Python sources only. No sandbox."""

import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter, process_time

from experiments.diversity.worker import generate
from rtlforge.protocol import PublicChallengeSpec


def load(name):
    if name in ("blossom", "greedy"):
        from experiments.external import blossom

        blossom.audit()
        return blossom.solve if name == "blossom" else blossom.greedy
    if name == "marlin":
        from experiments.diversity.marlin import solve

        return solve
    if name in ("opt", "e0"):
        from experiments.warm.search import template

        return lambda s: template(s, name)
    if name == "invalid":
        return lambda s: s.port_declaration + "\nassign crc_out = 0;\nendmodule\n"
    return runpy.run_path(name)["solve"]


class Adapter:
    def __init__(self, name):
        self.name = name
        self.stats = {}

    def solve(self, spec):
        start = perf_counter()
        with tempfile.TemporaryDirectory() as cwd:
            try:
                out = subprocess.run(
                    [sys.executable, "-B", "-m", "experiments.external.adapter", self.name],
                    cwd=cwd,
                    env={
                        "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                        "PYTHONHASHSEED": "0",
                        "OPENBLAS_NUM_THREADS": "1",
                        "OMP_NUM_THREADS": "1",
                    },
                    input=spec.model_dump_json().encode(),
                    capture_output=True,
                    timeout=5,
                    check=True,
                )
                self.stats = json.loads(out.stdout)
            except subprocess.TimeoutExpired:
                self.stats = {"status": "wall_limit"}
            except (subprocess.CalledProcessError, ValueError):
                self.stats = {"status": "worker_error"}
        self.stats["wall"] = perf_counter() - start
        return self.stats.pop("rtl", None)


if __name__ == "__main__":
    spec = PublicChallengeSpec.model_validate_json(sys.stdin.read())
    result = generate(load(sys.argv[1]), spec)
    result["worker_cpu"] = process_time()
    print(json.dumps(result))
