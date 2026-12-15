"""Per-round sampled checks. Never include the memory image in public specs or telemetry."""

from dataclasses import replace
from itertools import product
from secrets import randbits

from .base import ChallengeInstance, to_signed, to_unsigned
from .crc_engine import _crc_reference
from .fir_filter import _fir_reference
from .mac_tile import _mac_reference
from .pid_datapath import _pid_reference

SAMPLES = 4096


def _lanes(bits, width, count):
    return [to_signed(bits >> (i * width), width) for i in range(count)]


def validation_challenge(c: ChallengeInstance) -> ChallengeInstance:
    """Preserve public regression cases, add boundaries and fresh OS randomness once."""
    if c.private_vectors:
        return c
    p = c.public_spec.parameters
    rows = []
    public = []

    def pack(inputs, result):
        word = to_unsigned(result, out_width)
        shift = out_width
        for x, width in reversed(list(zip(inputs, widths, strict=True))):
            word |= to_unsigned(x, width) << shift
            shift += width
        return word

    def add(inputs, result):
        rows.append(f"{pack(inputs, result):x}")

    if c.public_spec.family == "pid_datapath":
        ports, output = "err, err_prev, err_integ", "ctrl_out"
        w = out_width = p["data_width"]
        widths = [w] * 3
        limit = 1 << (w - 1)
        gains = [p[k] for k in ("kp", "ki", "kd", "frac_bits", "out_min", "out_max")]
        for values in c.public_inputs:
            signed = [to_signed(x, w) for x in values]
            public.append(pack(values, _pid_reference(*signed, *gains)))
        for values in product((-limit, -1, 0, 1, limit - 1), repeat=3):
            add(values, _pid_reference(*values, *gains))
        for threshold in (p["out_min"], 0, p["out_max"]):
            edge = (threshold << p["frac_bits"]) // (p["kp"] + p["kd"])
            for err in range(edge - 2, edge + 3):
                add((err, 0, 0), _pid_reference(err, 0, 0, *gains))
        for i in range(SAMPLES):
            # Include small signals as well as full-scale saturated inputs.
            bits = w if i % 2 else w - 3
            values = _lanes(randbits(3 * bits), bits, 3)
            add(values, _pid_reference(*values, *gains))
    elif c.public_spec.family == "mac_tile":
        ports, output = "a_vec, b_vec, bias", "acc_out"
        n, w, out_width = p["lanes"], p["input_width"], p["acc_width"]
        widths = [n * w, n * w, out_width]
        limit = 1 << (out_width - 1)
        clamp = p["clamp_max"] or 0

        def mac(a, b, bias):
            return _mac_reference(
                _lanes(a, w, n), _lanes(b, w, n), bias, p["apply_relu"], p["clamp_max"], out_width
            )

        for a, b, bias in c.public_inputs:
            public.append(pack((a, b, bias), mac(a, b, to_signed(bias, out_width))))

        for bias in (-limit, limit - 1, -1, 0, 1, clamp - 1, clamp, clamp + 1):
            for a in (0, 1, (1 << w) - 1):
                add((a, 1, bias), mac(a, 1, bias))
        for _ in range(SAMPLES):
            values = (randbits(n * w), randbits(n * w), to_signed(randbits(out_width), out_width))
            add(values, mac(*values))
    elif c.public_spec.family == "fir_filter":
        ports, output = "x_vec", "y_out"
        n, w, out_width = p["taps"], p["data_width"], p["out_width"]
        widths = [n * w]
        for (x,) in c.public_inputs:
            public.append(pack((x,), _fir_reference(_lanes(x, w, n), p["coeffs"])))
        for i in range(n):
            for v in (1, 1 << (w - 1), (1 << (w - 1)) - 1):
                x = v << (w * i)
                add((x,), _fir_reference(_lanes(x, w, n), p["coeffs"]))
        for _ in range(SAMPLES):
            x = randbits(n * w)
            add((x,), _fir_reference(_lanes(x, w, n), p["coeffs"]))
    else:
        ports, output = "crc_in, data_in", "crc_out"
        out_width = p["crc_width"]
        widths = [out_width, p["data_width"]]
        for crc, data in c.public_inputs:
            public.append(pack((crc, data), _crc_reference(crc, data, **p)))
        for i in range(sum(widths)):
            crc, data = divmod(1 << i, 1 << widths[1])
            add((crc, data), _crc_reference(crc, data, **p))
        for _ in range(SAMPLES):
            crc, data = (randbits(w) for w in widths)
            add((crc, data), _crc_reference(crc, data, **p))

    size = len(rows)
    declarations = f"""    reg [{sum(widths) + out_width - 1}:0] cases_mem [0:{size - 1}];
    reg [{out_width - 1}:0] sample_expected;
    integer idx;
"""
    loop = f"""        $readmemh("vectors.hex", cases_mem);
        for (idx=0; idx<{size}; idx=idx+1) begin
            {{{ports}, sample_expected}} = cases_mem[idx];
            #1;
            if ((^cases_mem[idx] === 1'bx) || {output} !== sample_expected) errors = errors + 1;
        end
"""
    tb = c.hidden_testbench
    for marker, extra in (
        ("    initial begin", declarations),
        ("if (errors == 0)", loop + "        "),
    ):
        if tb.count(marker) != 1:
            raise ValueError("Unexpected testbench layout")
        tb = tb.replace(marker, extra + marker)
    total = size + c.num_test_vectors
    tb = tb.replace(f'vectors=%0d", {c.num_test_vectors}', f'vectors=%0d", {total}')
    return replace(
        c,
        public_words=tuple(public),
        hidden_testbench=tb,
        private_vectors="\n".join(rows) + "\n",
        num_test_vectors=total,
    )
