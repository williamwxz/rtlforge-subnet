"""CRC synthesis with NetworkX's BSD-3-Clause max_weight_matching (see README)."""

from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

import networkx as nx

SOURCE = "a6f4571c875d268690f89bec2f8a8e717531b1afb69bee8cea60f90ca8c48ca6"


def audit():
    path = Path(nx.algorithms.matching.__file__)
    if nx.__version__ != "3.7" or sha256(path.read_bytes()).hexdigest() != SOURCE:
        raise RuntimeError("Unexpected NetworkX matching source")


def _greedy(graph):
    used = set()
    for a, b, w in sorted(graph.edges(data="weight"), key=lambda e: (-e[2], e[:2])):
        if a not in used and b not in used:
            used.update((a, b))
            yield a, b


def _plan(matrix, match, flexible):
    rows = [set(row) for row in matrix]
    gates = []
    depth = {i: 0 for row in rows for i in row}

    def join(a, b):
        node = 32 + len(gates)  # at most 16 state and 16 message bits
        gates.append((a, b))
        depth[node] = 1 + max(depth[a], depth[b])
        return node

    while True:
        # Disjoint graph edges can all be contracted in one batch. Each
        # shared gate eliminates count-1 XORs across the output equations.
        counts = Counter(pair for row in rows for pair in combinations(sorted(row), 2))
        graph = nx.Graph()
        for (a, b), count in sorted(counts.items()):
            gap = abs(depth[a] - depth[b])
            if count > 1 and gap <= flexible:
                graph.add_edge(a, b, weight=16 * (count - 1) - 5 * gap - max(depth[a], depth[b]))
        if not graph:
            break
        for a, b in sorted(tuple(sorted(edge)) for edge in match(graph)):
            node = join(a, b)
            for row in rows:
                if a in row and b in row:
                    row.difference_update((a, b))
                    row.add(node)

    outputs = []
    for row in rows:
        while len(row) > 1:
            a, b = sorted(row, key=lambda x: (depth[x], x))[:2]
            row.difference_update((a, b))
            row.add(join(a, b))
        outputs.append(row.pop())
    return len(gates) * (20 + 3 * max(depth.values())), gates, outputs


def build(spec, match):
    if spec.family != "crc_engine":
        return None
    p = spec.parameters
    w, d = p["crc_width"], p["data_width"]
    # Symbolically propagate input dependency bitsets, including a constant bit.
    state = [(1 << i) | (((p["init_xor"] >> i) & 1) << 32) for i in range(w)]
    for bit in reversed(range(d)):
        feedback = state[-1] ^ (1 << (w + bit))
        state = [0] + state[:-1]
        for i in range(w):
            if p["poly"] >> i & 1:
                state[i] ^= feedback
    matrix = [[j for j in range(w + d) if mask >> j & 1] for mask in state]
    _, gates, outputs = min(_plan(matrix, match, gap) for gap in (0, 1))
    names = {i: f"crc_in[{i}]" for i in range(w)}
    names.update({w + i: f"data_in[{i}]" for i in range(d)})
    lines = [spec.port_declaration]
    for i, (a, b) in enumerate(gates):
        names[32 + i] = f"g{i}"
        lines.append(f"wire g{i} = {names[a]} ^ {names[b]};")
    for i, node in enumerate(outputs):
        flip = "~" if (state[i] >> 32) ^ (p["final_xor"] >> i & 1) else ""
        lines.append(f"assign crc_out[{i}] = {flip}{names[node]};")
    return "\n".join([*lines, "endmodule", ""])


def solve(spec):
    return build(spec, nx.max_weight_matching)


def greedy(spec):
    return build(spec, _greedy)
