"""Cedar: factor signed linear forms, then compress one modular bit matrix."""

from collections import defaultdict, deque
from itertools import combinations


def _digits(name, coefficient):
    """Nonadjacent signed powers of two, including for negative coefficients."""
    shift = 0
    while coefficient:
        if coefficient & 1:
            sign = 2 - coefficient % 4
            yield shift, name, sign
            coefficient -= sign
        coefficient //= 2
        shift += 1


def _factor(lines, weights, width):
    # Match two terms up to common shift and polarity. Equal FIR taps,
    # repeated odd factors and cross-gain PID subexpressions all qualify.
    widths = dict.fromkeys(weights, width)
    terms = sorted(t for x, c in weights.items() for t in _digits(x, c))
    while True:
        groups = defaultdict(list)
        for a, b in combinations(terms, 2):
            i, x, s = a
            j, y, t = b
            groups[x, y, j - i, s * t].append((a, b))
        best = 0
        chosen = []
        for (x, y, gap, polarity), pairs in groups.items():
            if len(pairs) < 2:
                continue
            used = set()
            matches = []
            for a, b in pairs:
                if a not in used and b not in used:
                    matches.append(a)
                    used.update((a, b))
            # Estimate saved bit columns less the one-time preadder.
            size = max(widths[x], widths[y] + gap) + 1
            gain = len(matches) * (widths[x] + widths[y] - size) - (size - gap)
            if len(matches) >= 2 and gain > best:
                best = gain
                chosen = matches
                remove = used
                op = "+" if polarity > 0 else "-"
                expr = f"{x} {op} ({y} << {gap})"
                bits = size
        if not chosen:
            return terms, widths
        name = f"mix{len(widths)}"
        widths[name] = bits
        lines.append(f"wire signed [{bits-1}:0] {name} = {expr};")
        terms = sorted([t for t in terms if t not in remove] +
                       [(i, name, s) for i, _, s in chosen])


class _Matrix:
    def __init__(self, lines, width):
        self.lines = lines
        self.columns = [deque() for _ in range(width)]
        self.offset = 0

    def add(self, col, bit, negative=False):
        if col >= len(self.columns):
            return
        # -b = ~b - 1 for a single bit. Pool all corrections modulo 2**width.
        if negative:
            self.offset -= 1 << col
            # Concatenation keeps the complement one bit in a two-bit sum.
            bit = f"{{~({bit})}}"
        self.columns[col].append(bit)

    def emit(self):
        # FIFO keeps late carries behind the parallel partial products.
        # Only the final pair in a column needs a half adder.
        result = []
        for i, queue in enumerate(self.columns):
            if (self.offset >> i) & 1:
                queue.append("1'b1")
            while len(queue) > 1:
                name = f"cs{len(self.lines)}"
                args = " + ".join(queue.popleft() for _ in range(min(3, len(queue))))
                self.lines.append(f"wire [1:0] {name} = {args};")
                queue.append(f"{name}[0]")
                self.add(i + 1, f"{name}[1]")
            result.append(queue.pop() if queue else "1'b0")
        self.lines.append(f"wire signed [{len(result)-1}:0] total = {{" +
                          ", ".join(reversed(result)) + "};")


def _linear(lines, weights, width, out):
    terms, widths = _factor(lines, weights, width)
    matrix = _Matrix(lines, out)
    for shift, name, sign in terms:
        for i in range(widths[name]):
            matrix.add(shift + i, f"{name}[{i}]", (sign < 0) != (i == widths[name]-1))
    matrix.emit()


def _mac(lines, p):
    w, acc = p["input_width"], p["acc_width"]
    matrix = _Matrix(lines, acc)
    for base in range(0, w * p["lanes"], w):
        for i in range(w):
            for j in range(w):
                bit = f"(a_vec[{base+i}] & b_vec[{base+j}])"
                matrix.add(i + j, bit, (i == w-1) != (j == w-1))
    for i in range(acc):
        matrix.add(i, f"bias[{i}]")
    matrix.emit()
    value = "total"
    cap = p["clamp_max"]
    if cap is not None:
        limit = f"{acc}'sd{cap}"
        if 0 < cap < (1 << (acc - 2)) and not (cap & (cap + 1)):
            high = f"(|total[{acc-2}:{cap.bit_length()}])"
            if not p["apply_relu"]:
                high = f"(!total[{acc-1}] && {high})"
        else:
            high = f"(total > {limit})"
        value = f"{high} ? {limit} : total"
    if p["apply_relu"]:
        value = f"total[{acc-1}] ? {acc}'sd0 : {value}"
    lines.append(f"assign acc_out = {value};")


def solve(spec) -> str | None:
    if spec.family not in ("fir_filter", "pid_datapath", "mac_tile"):
        return None
    lines = [spec.port_declaration]
    p = spec.parameters
    if spec.family == "mac_tile":
        _mac(lines, p)
    elif spec.family == "fir_filter":
        w = p["data_width"]
        weights = {}
        for i, c in enumerate(p["coeffs"]):
            if c:
                lines.append(f"wire signed [{w-1}:0] x{i} = x_vec[{(i+1)*w-1}:{i*w}];")
                weights[f"x{i}"] = c
        _linear(lines, weights, w, p["out_width"])
        lines.append("assign y_out = total;")
    else:
        w = p["data_width"]
        weights = {"err": p["kp"] + p["kd"], "err_prev": -p["kd"], "err_integ": p["ki"]}
        # One sign bit beyond the maximum absolute input-weighted sum.
        bits = w + sum(map(abs, weights.values())).bit_length()
        _linear(lines, weights, w, bits)
        lo, hi = -p["out_min"], p["out_max"]
        lines.append(f"wire signed [{bits-1}:0] scaled = total >>> {p['frac_bits']};")
        lines.append(f"assign ctrl_out = scaled < -{bits}'sd{lo} ? -{w}'sd{lo} : "
                     f"scaled > {bits}'sd{hi} ? {w}'sd{hi} : scaled[{w-1}:0];")
    return "\n".join([*lines, "endmodule", ""])
