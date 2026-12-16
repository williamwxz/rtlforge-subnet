"""Optional integration dependencies from README required."""

from unittest.mock import patch

import networkx as nx
import pytest

from rtlforge.challenges import generate_challenge

from . import blossom
from .adapter import Adapter
from .run import play


def test_upstream():
    blossom.audit()
    spec = generate_challenge("matching-dev", 0, "crc_engine").public_spec
    with patch.object(nx, "max_weight_matching", wraps=nx.max_weight_matching) as matching:
        code = blossom.solve(spec)
        assert matching.call_count > 0
        assert all(call.args[0].number_of_edges() for call in matching.call_args_list)
    assert code == blossom.solve(spec)
    assert code != blossom.greedy(spec)
    assert blossom.solve(generate_challenge("matching-dev", 0, "fir_filter").public_spec) is None


def test_adapter(tmp_path):
    module = tmp_path / "entry.py"
    spec = generate_challenge("matching-dev", 0, "crc_engine").public_spec
    for value, status in [
        ("None", "abstain"),
        ("123", "wrong_type"),
        ("1/0", "exception"),
        ("'x'*262145", "oversize"),
    ]:
        module.write_text(f"def solve(spec): return {value}\n")
        entry = Adapter(str(module))
        assert entry.solve(spec) is None
        assert entry.stats["status"] == status


@pytest.mark.parametrize("epoch", range(4))
def test_sealed(epoch):
    row = play("matching-dev", epoch)
    for name, item in row["offers"].items():
        assert item["opened"]
        if name == "invalid":
            assert item["result"]["stage_failed"] == "simulation"
            assert item["weight"] == item["raw"] == 0
        else:
            assert item["result"]["passed"]
            assert item["result"]["structural_hash"]
