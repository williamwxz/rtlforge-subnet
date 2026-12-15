"""Marlin: depth-budgeted parity sharing and bias-folded symmetric FIR."""

from collections import Counter
from functools import lru_cache
from itertools import combinations, product


def solve(spec):
    if spec.family == "crc_engine":
        body = _crc(spec.parameters)
    elif spec.family == "fir_filter":
        body = _fir(spec.parameters)
    else:
        return None
    return "\n".join([spec.port_declaration, *body, "endmodule", ""])


def _crc(p):
    w, d = p["crc_width"], p["data_width"]
    # Contributions of x^i modulo x^w + poly. State and message are
    # multiplied by x^d and x^w respectively before taking the remainder.
    powers = [1]
    for _ in range(w + d - 1):
        v = powers[-1] << 1
        powers.append(v ^ ((1 << w) | p["poly"]) if v >> w else v)

    names = [f"crc_in[{i}]" for i in range(w)] + [f"data_in[{i}]" for i in range(d)]
    columns = powers[d:] + powers[w:]
    rows = [{j for j, col in enumerate(columns) if col >> i & 1} for i in range(w)]
    bias = p["final_xor"]
    for i in range(w):
        if p["init_xor"] >> i & 1:
            bias ^= columns[i]

    # Try different tradeoffs between immediate reuse and keeping inputs
    # at similar depths. Compare actual DAG sizes before emitting any RTL.
    limit = (max(map(len, rows)) - 1).bit_length()
    plans = (_network(rows, len(names), limit + slack, penalty)
             for slack in (0, 1) for penalty in (0, 2, 6))
    _, gates, outputs = min(plans, key=lambda plan: plan[0])
    lines = []
    for i, (a, b) in enumerate(gates):
        lines.append(f"wire q{i} = {names[a]} ^ {names[b]};")
        names.append(f"q{i}")
    for i, node in enumerate(outputs):
        invert = "~" if bias >> i & 1 else ""
        lines.append(f"assign crc_out[{i}] = {invert}{names[node]};")
    return lines


def _network(targets, inputs, limit, penalty):
    rows = [r.copy() for r in targets]
    gates = []
    # A signal arriving at depth k occupies 2^k leaves in a balanced
    # completion tree. Unequal pairings consume spare leaves in each row.
    weight = [1] * inputs
    room = [(1 << limit) - len(r) for r in rows]

    def combine(a, b):
        gates.append((a, b))
        weight.append(2 * max(weight[a], weight[b]))
        return len(weight) - 1

    while True:
        freq = Counter(pair for r in rows for pair in combinations(sorted(r), 2))
        best = None
        for (a, b), n in freq.items():
            if n < 2:
                continue
            cost = weight[b] - weight[a]  # May be negative for later shallow gates.
            score = (8 * n - penalty * abs(cost), -max(weight[a], weight[b]), a, b)
            if best is None or score > best:
                if not cost or all(room[i] >= abs(cost) for i, r in enumerate(rows)
                                   if a in r and b in r):
                    best = score
        if best is None:
            break
        a, b = best[-2:]
        node = combine(a, b)
        for i, r in enumerate(rows):
            if a in r and b in r:
                r.difference_update((a, b))
                r.add(node)
                room[i] -= abs(weight[a] - weight[b])

    outputs = []
    for r in rows:
        while len(r) > 1:
            a, b = sorted(r, key=lambda x: (weight[x], x))[:2]
            r.difference_update((a, b))
            r.add(combine(a, b))
        outputs.append(next(iter(r)))
    depth = max(weight[x] for x in outputs).bit_length() - 1
    return len(gates) * (20 + 3 * depth), gates, outputs


@lru_cache(maxsize=2048)
def _digits(n):
    """All minimum-weight representations as (shift, polarity) pairs."""
    if not n:
        return ((),)
    if abs(n) == 1:
        return (((0, n),),)
    options = []
    for bit in (-1, 1) if n & 1 else (0,):
        for tail in _digits((n - bit) // 2):
            prefix = ((0, bit),) if bit else ()
            options.append(prefix + tuple((k + 1, s) for k, s in tail))
    size = min(map(len, options))
    return tuple(x for x in options if len(x) == size)


def _fir(p):
    w, out = p["data_width"], p["out_width"]
    coeff = p["coeffs"]
    lines, groups = [], []
    for i in range((len(coeff) + 1) // 2):
        j = len(coeff) - 1 - i
        if not coeff[i]:
            continue
        parts = []
        for k in sorted({i, j}):
            parts.append(f"$signed(x_vec[{(k + 1) * w - 1}:{k * w}])")
        width = w + len(parts) - 1
        lines.append(f"wire signed [{width - 1}:0] s{i} = {' + '.join(parts)};")
        # Bound planning to at most 5**4 combinations for eight taps.
        groups.append((i, width, _digits(coeff[i])[:5]))

    # Flip only the sign bit to encode x + half_range. Complementing
    # this entire field encodes -x + half_range - 1. Collect all offsets
    # in one constant so every shifted operand is zero extended.
    def plan(choice):
        bias = 0
        heights = [0] * out
        fields = []
        for (i, width, _), digits in zip(groups, choice):
            half = 1 << (width - 1)
            for shift, sign in digits:
                mask = half if sign > 0 else half - 1
                bias -= mask << shift
                fields.append((shift, i, width, mask))
                for col in range(shift, shift + width):
                    heights[col] += 1
        bias %= 1 << out
        cost = sum((h + (bias >> k & 1)) ** 2 for k, h in enumerate(heights))
        return cost, bias, sorted(fields)

    _, bias, fields = min(plan(c) for c in product(*(g[2] for g in groups)))
    terms = [f"{out}'d{bias}"]
    for shift, i, width, mask in fields:
        # Concatenation fixes the XOR width before Verilog propagates
        # the output width through the shift and addition.
        terms.append(f"({{s{i} ^ {width}'d{mask}}} << {shift})")
    lines.append("assign y_out = " + " +\n    ".join(terms) + ";")
    return lines
