"""Frozen follow-up split. Each block has a separate cold primer."""

from rtlforge.challenges import ALL_FAMILIES

from .bench import batch

ARMS = ("broadcast", "ipc", "pruned-ipc", "pruned-central")


def cases(block):
    seed = f"rtlforge:prune:v1:{block}"
    return [(ALL_FAMILIES[block], 99, seed)] + [
        (ALL_FAMILIES[(block + i) % 4], 200 + i, seed) for i in range(10)
    ]


if __name__ == "__main__":
    for block in range(4):
        for arm in ARMS[block:] + ARMS[:block]:
            batch(arm, cases(block), block)
