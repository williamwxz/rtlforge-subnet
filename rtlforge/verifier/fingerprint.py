"""Canonical structural netlist fingerprinting from Yosys JSON output.

Uses multi-round Weisfeiler-Lehman (WL) graph color refinement over the synthesized
gate-level bipartite (net <-> cell) graph, anchored exclusively on public module ports
and standard-cell gate types. This makes the fingerprint invariant to:
  - Whitespace, comments, and source formatting
  - Internal wire/register/signal renaming
  - Statement/assignment ordering
  - Commutative gate operand swapping (e.g. a ^ b vs b ^ a)
while remaining sensitive to genuine architectural/netlist topology differences.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

COMMUTATIVE_CELL_TYPES = frozenset(
    {
        "$_AND_",
        "$_NAND_",
        "$_OR_",
        "$_NOR_",
        "$_XOR_",
        "$_XNOR_",
    }
)


def _hash_token(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def compute_structural_hash(
    netlist_json: dict[str, Any],
    top_module: str,
    wl_rounds: int = 4,
) -> str:
    """Compute a canonical SHA-256 structural hash of a Yosys synthesized gate netlist."""
    modules = netlist_json.get("modules", {})
    mod = modules.get(top_module) or modules.get(f"\\{top_module}")
    if mod is None and len(modules) == 1:
        mod = next(iter(modules.values()))
    if mod is None:
        raise ValueError(f"Top module {top_module!r} not found in Yosys netlist JSON")

    # 1. Assign canonical anchor labels to primary port nets (public spec interface).
    net_colors: dict[str, str] = {}
    output_anchors: list[tuple[str, str]] = []

    ports = mod.get("ports", {})
    for port_name in sorted(ports.keys()):
        pinfo = ports[port_name]
        direction = pinfo.get("direction", "unknown")
        bits = pinfo.get("bits", [])
        for bit_idx, bit_id in enumerate(bits):
            key = f"N:{bit_id}" if isinstance(bit_id, int) else f"C:{bit_id}"
            anchor = f"PORT:{direction}:{port_name}[{bit_idx}]"
            if key in net_colors:
                net_colors[key] = _hash_token(f"{net_colors[key]}|{anchor}")
            else:
                net_colors[key] = _hash_token(anchor)
            if direction == "output":
                output_anchors.append((f"{port_name}[{bit_idx}]", key))

    # 2. Build bipartite adjacency between cells and bit-nets (ignoring internal names!).
    cells = mod.get("cells", {})
    cell_ids = list(cells.keys())
    cell_types: dict[str, str] = {}
    cell_colors: dict[str, str] = {}
    cell_neighbors: dict[str, list[tuple[str, str]]] = {}
    net_neighbors: dict[str, list[tuple[str, str]]] = {}
    cell_type_hist: dict[str, int] = {}

    for cid in cell_ids:
        cinfo = cells[cid]
        ctype = str(cinfo.get("type", "UNKNOWN"))
        cell_types[cid] = ctype
        cell_type_hist[ctype] = cell_type_hist.get(ctype, 0) + 1
        cell_colors[cid] = _hash_token(f"CELL:{ctype}")

        conns = cinfo.get("connections", {})
        c_adj: list[tuple[str, str]] = []
        for pin_name, bit_list in conns.items():
            # Collapse commutative input pin names (A, B) into a shared role 'IN'
            # so operand-swapped equivalent gates get identical structural neighborhoods.
            if ctype in COMMUTATIVE_CELL_TYPES and pin_name in ("A", "B"):
                role = "IN"
            else:
                role = pin_name
            for bit_pos, bit_id in enumerate(bit_list):
                nkey = f"N:{bit_id}" if isinstance(bit_id, int) else f"C:{bit_id}"
                if nkey not in net_colors:
                    if isinstance(bit_id, int):
                        net_colors[nkey] = _hash_token("INTERNAL_NET")
                    else:
                        net_colors[nkey] = _hash_token(f"CONST:{bit_id}")
                pin_tag = role if len(bit_list) == 1 else f"{role}[{bit_pos}]"
                c_adj.append((pin_tag, nkey))
                net_neighbors.setdefault(nkey, []).append((pin_tag, cid))
        cell_neighbors[cid] = c_adj

    # 3. Weisfeiler-Lehman iterative color refinement.
    for _ in range(wl_rounds):
        next_cell_colors: dict[str, str] = {}
        for cid in cell_ids:
            neigh_sig = sorted(f"{pin}={net_colors[nkey]}" for pin, nkey in cell_neighbors[cid])
            next_cell_colors[cid] = _hash_token(f"{cell_colors[cid]}|{'|'.join(neigh_sig)}")

        next_net_colors: dict[str, str] = {}
        for nkey, prev_color in net_colors.items():
            adj = net_neighbors.get(nkey, [])
            neigh_sig = sorted(f"{pin}={next_cell_colors[cid]}" for pin, cid in adj)
            next_net_colors[nkey] = _hash_token(f"{prev_color}|{'|'.join(neigh_sig)}")

        cell_colors = next_cell_colors
        net_colors = next_net_colors

    # 4. Canonical digest combining cell histogram, multiset of cell WL colors, and output cones.
    canonical_payload = {
        "cell_histogram": sorted(cell_type_hist.items()),
        "cell_colors": sorted(cell_colors.values()),
        "output_cones": sorted((label, net_colors[nkey]) for label, nkey in output_anchors),
    }
    encoded = json.dumps(canonical_payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
