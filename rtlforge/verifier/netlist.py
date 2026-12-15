"""Validate the one flat, combinational graph used for all scoring metrics."""

import re
import time
from collections import Counter
from graphlib import TopologicalSorter
from operator import and_, or_, xor

import numpy as np

from rtlforge.challenges.base import ChallengeInstance
from rtlforge.challenges.private import SAMPLES
from rtlforge.verifier.fingerprint import compute_structural_hash

# Inverted results are masked to the active sample count. Yosys MUX selects B on S=1.
GATES = {
    "$_AND_": ("AB", and_),
    "$_OR_": ("AB", or_),
    "$_XOR_": ("AB", xor),
    "$_NAND_": ("AB", lambda a, b: ~(a & b)),
    "$_NOR_": ("AB", lambda a, b: ~(a | b)),
    "$_XNOR_": ("AB", lambda a, b: ~(a ^ b)),
    "$_NOT_": ("A", lambda a: ~a),
    "$_MUX_": ("ABS", lambda a, b, s: (a & ~s) | (b & s)),
}


def _sample_columns(challenge: ChallengeInstance, width: int):
    """Transpose packed {inputs, golden output} rows to one integer per port bit."""
    lines = challenge.private_vectors.splitlines()
    words = (*challenge.public_words, *(int(line, 16) for line in lines))
    if (
        len(lines) < SAMPLES
        or len(challenge.public_words) != len(challenge.public_inputs)
        or not challenge.public_words
        or len(words) != challenge.num_test_vectors
        or any(x < 0 or x.bit_length() > width for x in words)
    ):
        raise ValueError("Incomplete functional samples")
    stride = (width + 7) // 8
    raw = b"".join(word.to_bytes(stride, "little") for word in words)
    matrix = np.frombuffer(raw, dtype=np.uint8).reshape(len(words), stride)
    bits = np.unpackbits(matrix, axis=1, bitorder="little")[:, :width]
    return [
        int.from_bytes(col.tobytes(), "little")
        for col in np.packbits(bits.T, axis=1, bitorder="little")
    ]


def _check_samples(challenge, expected, ports, gates, deadline):
    columns = iter(_sample_columns(challenge, sum(width for _, _, width in expected.values())))
    mask = (1 << challenge.num_test_vectors) - 1
    values = {"0": 0, "1": mask}
    golden = []
    # Packed rows put the last public port (output) in the low bits.
    for name, (direction, _, _) in reversed(expected.items()):
        for bit in ports[name]["bits"]:
            column = next(columns)
            if direction == "input":
                values[bit] = column
            else:
                golden.append((bit, column))
    for bit, kind, inputs in gates:
        if time.perf_counter() >= deadline:
            raise TimeoutError
        values[bit] = GATES[kind][1](*(values[x] for x in inputs)) & mask
    return bool(golden) and all(values[bit] == column for bit, column in golden)


def interface(declaration: str, top: str) -> dict[str, tuple[str, int, int]]:
    """Read only the generated challenge header grammar, never infer ports from the DUT graph."""
    header = re.fullmatch(
        rf"\s*module\s+{re.escape(top)}\s*\((.*?)\)\s*;\s*", declaration, re.DOTALL
    )
    if not header:
        raise ValueError("Unsupported challenge header")
    result = {}
    for field in header[1].split(","):
        port = re.fullmatch(
            r"\s*(input|output)\s+(?:(?:wire|reg)\s+)?(signed\s+)?\[(\d+)\s*:\s*0\]\s+(\w+)\s*",
            field,
        )
        if not port or port[4] in result:
            raise ValueError("Unsupported port declaration")
        result[port[4]] = (port[1], int(bool(port[2])), int(port[3]) + 1)
    return result


def measure_netlist(data, top, expected, *, challenge=None, deadline=None):
    """Raise on missing data, unknown cells, multiple drivers, cycles or incomplete cones."""
    if not isinstance(data["modules"], dict) or set(data["modules"]) != {top}:
        raise ValueError("Expected exactly one flattened top")
    mod = data["modules"][top]
    if (
        not isinstance(mod["attributes"], dict)
        or mod.get("memories")
        or mod.get("processes")
        or any(key in mod["attributes"] for key in ("blackbox", "whitebox", "keep_hierarchy"))
    ):
        raise ValueError("Opaque or non-combinational module")
    if set(mod["ports"]) != set(expected):
        raise ValueError("Unexpected ports")

    def wire(bit):
        return type(bit) is int and bit >= 2

    def valid_bit(bit):
        return wire(bit) or bit in ("0", "1")

    depth = {"0": 0, "1": 0}
    outputs = set()
    for name, (direction, signed, width) in expected.items():
        port = mod["ports"][name]
        bits = port["bits"]
        if (
            not isinstance(bits, list)
            or not all(map(valid_bit, bits))
            or len(bits) != width
            or port["direction"] != direction
            or port.get("signed", 0) != signed
            or port.get("offset", 0)
            or port.get("upto", 0)
        ):
            raise ValueError("Port shape mismatch")
        if direction == "input":
            for bit in bits:
                if not wire(bit) or bit in depth:
                    raise ValueError("Invalid primary input")
                depth[bit] = 0
        else:
            outputs.update(bits)

    drivers = {}
    for cell in mod["cells"].values():
        kind = cell["type"]
        if kind not in GATES or cell["parameters"] != {}:
            raise ValueError("Unsupported mapped cell")
        pins = GATES[kind][0]
        directions = dict.fromkeys(pins, "input") | {"Y": "output"}
        conn = cell["connections"]
        if (
            cell["port_directions"] != directions
            or set(conn) != set(directions)
            or any(
                not isinstance(bits, list) or len(bits) != 1 or not valid_bit(bits[0])
                for bits in conn.values()
            )
        ):
            raise ValueError("Invalid primitive pins")
        y = conn["Y"][0]
        if not wire(y) or y in depth or y in drivers:
            raise ValueError("Invalid or repeated driver")
        drivers[y] = kind, tuple(conn[pin][0] for pin in pins)

    dependencies = {bit: inputs for bit, (_, inputs) in drivers.items()}
    used = outputs.union(*dependencies.values())
    if (
        not drivers
        or not outputs
        or not drivers.keys() <= used
        or any(bit not in depth and bit not in drivers for bit in used)
    ):
        raise ValueError("Empty, disconnected or undriven graph")
    # Freeze one topological gate sequence for cost and function. No file is reopened.
    gates = tuple(
        (bit, *drivers[bit])
        for bit in TopologicalSorter(dependencies).static_order()
        if bit in drivers
    )
    counts = Counter()
    for bit, kind, inputs in gates:
        counts[kind] += 1
        depth[bit] = 1 + max(depth[x] for x in inputs)
    longest = max(depth[x] for x in outputs)
    if longest <= 0:
        raise ValueError("Empty output cone")
    if (
        challenge is not None
        and _check_samples(challenge, expected, mod["ports"], gates, deadline) is not True
    ):
        raise ValueError("Mapped sample mismatch")
    return dict(counts), longest, compute_structural_hash(data, top)
