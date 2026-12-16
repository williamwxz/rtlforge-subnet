"""Loaded by the existing cold adapter, next to the locally built library."""

from ctypes import CDLL, c_char_p, c_uint
from pathlib import Path


def solve(spec):
    if spec.family != "crc_engine":
        return None
    convert = CDLL(str(Path(__file__).with_name("paar.so"))).convert
    convert.argtypes = [c_uint] * 5
    convert.restype = c_char_p
    params = spec.parameters
    body = convert(
        *(params[k] for k in ("crc_width", "data_width", "poly", "init_xor", "final_xor"))
    )
    if not body:
        raise ValueError("unsupported CRC")
    return spec.port_declaration + "\n" + body.decode("ascii") + "endmodule\n"
