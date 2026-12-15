"""Static security pre-filter for untrusted miner Verilog RTL submissions."""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_RTL_BYTES = 256 * 1024  # 256 KiB hard cap per submission

ALLOWED_SYSTEM_TASKS = frozenset({"$signed", "$unsigned"})

FORBIDDEN_PRAGMAS = (
    "translate_off",
    "translate_on",
    "synthesis_off",
    "synopsys",
    "blackbox",
    "`include",
    "`protect",
    "`pragma",
    "`line",
    "`celldefine",
    "`unconnected_drive",
    "`default_nettype",
)

FORBIDDEN_KEYWORDS_RE = re.compile(
    r"\b(initial|force|release|deassign|fork|join|join_any|join_none|wait|"
    r"specify|endspecify|primitive|endprimitive|table|endtable|import\s+\"DPI\")\b",
    re.IGNORECASE,
)

SYSTEM_TASK_RE = re.compile(r"\$[a-zA-Z_][a-zA-Z0-9_$]*")

# Reject non-synthesizable timing delays (#5, #(10), #1.5, etc.)
DELAY_CONTROL_RE = re.compile(r"(?:^|[;={,\s\)])#\s*(?:\d+|\()")


@dataclass(frozen=True)
class SecurityCheckResult:
    ok: bool
    reason: str | None = None


def strip_verilog_comments(code: str) -> str:
    """Strip /* ... */ and // ... comments while preserving line structure."""
    # Honor the first comment opener. A block opener inside a line comment is inert.
    return re.sub(r"//[^\r\n]*|/\*.*?\*/", " ", code, flags=re.DOTALL)


def check_rtl_security(rtl_code: str, expected_module_name: str) -> SecurityCheckResult:
    """Validate untrusted miner RTL before invoking any external EDA binary."""
    if not rtl_code or not rtl_code.strip():
        return SecurityCheckResult(ok=False, reason="Empty RTL submission")

    raw_bytes = rtl_code.encode("utf-8", errors="strict")
    if len(raw_bytes) > MAX_RTL_BYTES:
        return SecurityCheckResult(
            ok=False,
            reason=f"RTL submission exceeds maximum size ({len(raw_bytes)} > {MAX_RTL_BYTES} bytes)",
        )

    if "\x00" in rtl_code:
        return SecurityCheckResult(ok=False, reason="Null byte detected in RTL submission")

    # Inspect raw text FIRST for synthesis-vs-simulation backdoor pragmas inside comments.
    lower_raw = rtl_code.lower()
    for pragma in FORBIDDEN_PRAGMAS:
        if pragma in lower_raw:
            return SecurityCheckResult(
                ok=False, reason=f"Forbidden directive or synthesis pragma detected: {pragma!r}"
            )

    cleaned = strip_verilog_comments(rtl_code)

    # Constrain the accepted language before either tool parses it. Preserve @(*).
    if not re.fullmatch(r"[A-Za-z_]\w*", expected_module_name, re.ASCII) or not (
        re.match(rf"\s*module\s+{re.escape(expected_module_name)}\s*\(", cleaned)
        and re.search(r"\bendmodule\s*\Z", cleaned)
        and re.findall(r"\b(?:module|macromodule|endmodule)\b", cleaned) == ["module", "endmodule"]
    ):
        return SecurityCheckResult(False, "Expected only the required top module")
    if (
        not cleaned.isascii()
        or any(token in cleaned for token in ('"', "\\", "/*", "*/"))
        or re.search(r"\(\s*\*", re.sub(r"@\s*\(\s*\*\s*\)", "", cleaned))
    ):
        return SecurityCheckResult(False, "Attributes or unsupported Verilog syntax")

    # Reject all Verilog system tasks except $signed and $unsigned (blocks $system, $fopen, $readmem*, etc.).
    for match in SYSTEM_TASK_RE.finditer(cleaned):
        task = match.group(0)
        if task not in ALLOWED_SYSTEM_TASKS:
            return SecurityCheckResult(
                ok=False, reason=f"Forbidden Verilog system task detected: {task}"
            )

    kw_match = FORBIDDEN_KEYWORDS_RE.search(cleaned)
    if kw_match:
        return SecurityCheckResult(
            ok=False, reason=f"Forbidden non-synthesizable keyword detected: {kw_match.group(0)}"
        )

    if DELAY_CONTROL_RE.search(cleaned):
        return SecurityCheckResult(
            ok=False, reason="Forbidden non-synthesizable delay control (#) detected"
        )

    if "`" in cleaned or re.search(r"\btb_hidden\b", cleaned):
        return SecurityCheckResult(
            ok=False, reason="Directives and testbench references are forbidden"
        )

    return SecurityCheckResult(ok=True)
