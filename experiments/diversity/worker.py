"""Cold, reviewed generators only. The worker receives no validator state."""

import json
import sys
from importlib import import_module
from time import process_time

from rtlforge.protocol import PublicChallengeSpec
from rtlforge.verifier.security import MAX_RTL_BYTES

NEW = ("cedar", "quartz", "marlin")


def generate(solve, spec):
    start = process_time()
    try:
        rtl = solve(spec)
    except Exception:  # noqa: BLE001 - count generator failures without exposing their messages
        return {"status": "exception", "solve_cpu": process_time() - start}
    used = process_time() - start
    if used > 0.1:
        status = "cpu_limit"
    elif rtl is None:
        status = "abstain"
    elif type(rtl) is not str:
        status = "wrong_type"
    elif len(rtl.encode()) > MAX_RTL_BYTES:
        status = "oversize"
    else:
        return {"status": "offered", "solve_cpu": used, "rtl": rtl}
    return {"status": status, "solve_cpu": used}


if __name__ == "__main__":
    name = sys.argv[1]
    spec = PublicChallengeSpec.model_validate_json(sys.stdin.read())
    if name in NEW:
        solver = import_module(f"experiments.diversity.{name}").solve
    else:
        from experiments.warm.search import template

        def solver(s):
            return template(s, name)

    print(json.dumps(generate(solver, spec)))
