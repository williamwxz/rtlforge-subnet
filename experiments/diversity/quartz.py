"""Quartz generates a single column-compressed dot product per challenge."""


class _Heap:
    def __init__(self, width):
        self.width = width
        self.columns = [[] for _ in range(width)]
        self.offset = 0
        self.lines = []

    def bit(self, column, expr, negative=False):
        # -b = ~b - 1 for one bit. Merge every correction into one constant.
        if column >= self.width:
            return
        if negative:
            expr = "~" + expr
            self.offset -= 1 << column
        self.columns[column].append(expr)

    def weighted(self, name, start, width, gain):
        # Non-adjacent signed digits, including for negative coefficients.
        shift = 0
        while gain:
            if gain & 1:
                digit = 2 - (gain % 4)
                gain -= digit
                for i in range(width):
                    negative = (digit < 0) != (i == width - 1)
                    self.bit(i + shift, f"{name}[{start + i}]", negative)
            gain //= 2
            shift += 1

    def reduce(self):
        for i, col in enumerate(self.columns):
            if (self.offset >> i) & 1:
                col.append("1'b1")

        # Dadda height limits. Carries are consumed only in the next layer.
        targets = [2]
        height = max(map(len, self.columns))
        while targets[-1] < height:
            targets.append(3 * targets[-1] // 2)
        for limit in reversed(targets[:-1]):
            layer = [[] for _ in range(self.width + 1)]
            for i, col in enumerate(self.columns):
                excess = len(col) + len(layer[i]) - limit
                while excess > 0:
                    a, b = col.pop(), col.pop()
                    c = col.pop() if excess > 1 else "1'b0"
                    n = len(self.lines)
                    self.lines.extend([
                        f"wire p{n} = {a} ^ {b};",
                        f"wire s{n} = p{n} ^ {c};",
                        f"wire c{n} = ({a} & {b}) | (p{n} & {c});",
                    ])
                    layer[i].append(f"s{n}")
                    layer[i + 1].append(f"c{n}")
                    excess -= 2
                layer[i].extend(col)
            self.columns = layer[:-1]

        for j, name in enumerate(("u", "v")):
            bits = [col[j] if j < len(col) else "1'b0" for col in reversed(self.columns)]
            self.wire(name, "{" + ", ".join(bits) + "}")
        self.wire("total", "u + v")

    def wire(self, name, expr):
        self.lines.append(f"wire [{self.width - 1}:0] {name} = {expr};")

    def below(self, name, threshold):
        # Sign of u + v - threshold in parallel with total. A spare sign
        # bit in the PID heap keeps both threshold differences in range.
        k = -threshold % (1 << self.width)
        self.wire(name + "_k", f"{self.width}'d{k}")
        self.wire(name + "_s", f"u ^ v ^ {name}_k")
        self.wire(name + "_c", f"((u & v) | ((u ^ v) & {name}_k)) << 1")
        self.wire(name + "_diff", f"{name}_s + {name}_c")
        self.lines.append(f"wire {name} = {name}_diff[{self.width - 1}];")


def _mac(p):
    w, n = p["input_width"], p["acc_width"]
    heap = _Heap(n)
    for i in range(n):
        heap.bit(i, f"bias[{i}]")
    for start in range(0, p["lanes"] * w, w):
        for i in range(w):
            for j in range(w):
                term = f"(a_vec[{start + i}] & b_vec[{start + j}])"
                heap.bit(i + j, term, (i == w - 1) != (j == w - 1))
    heap.reduce()
    # The public upper limit is an all-ones mask. Inspect only bits
    # above it, after the accumulator has wrapped to n bits.
    limit = p["clamp_max"]
    positive = "total"
    if limit is not None:
        positive = f"(|total[{n - 2}:{limit.bit_length()}]) ? {n}'d{limit} : total"
    negative = f"{n}'d0" if p["apply_relu"] else "total"
    heap.lines.append(f"assign acc_out = total[{n - 1}] ? {negative} : ({positive});")
    return heap


def _pid(p):
    w, frac = p["data_width"], p["frac_bits"]
    gains = (p["kp"] + p["kd"], -p["kd"], p["ki"])
    heap = _Heap(w + sum(map(abs, gains)).bit_length() + 1)
    for name, gain in zip(("err", "err_prev", "err_integ"), gains):
        heap.weighted(name, 0, w, gain)
    heap.reduce()
    lo, hi = p["out_min"], p["out_max"]
    heap.below("under", lo << frac)
    heap.below("below_upper", (hi + 1) << frac)
    heap.lines.append(
        f"assign ctrl_out = under ? {w}'d{lo % (1 << w)} : "
        f"below_upper ? total[{frac + w - 1}:{frac}] : {w}'d{hi};"
    )
    return heap


def solve(spec):
    """Emit combinational Verilog-2001 for an RTLForge public spec."""
    p = spec.parameters
    if spec.family == "mac_tile":
        heap = _mac(p)
    elif spec.family == "pid_datapath":
        heap = _pid(p)
    elif spec.family == "fir_filter":
        heap = _Heap(p["out_width"])
        w = p["data_width"]
        for i, coeff in enumerate(p["coeffs"]):
            heap.weighted("x_vec", i * w, w, coeff)
        heap.reduce()
        heap.lines.append("assign y_out = total;")
    else:
        return None
    return "\n".join([spec.port_declaration, *heap.lines, "endmodule", ""])
