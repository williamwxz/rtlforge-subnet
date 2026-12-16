"""No download at test time. Supply a local verified release for integration."""

import os
from pathlib import Path

import pytest

from .build import build
from .run import round_trip


def test_reject_unknown_release(tmp_path):
    archive = tmp_path / "bad.tgz"
    archive.write_bytes(b"wrong bytes")
    with pytest.raises(ValueError, match="unexpected source archive"):
        build(archive, tmp_path)


@pytest.fixture(scope="module")
def entry(tmp_path_factory):
    if "MOCKTURTLE_ARCHIVE" not in os.environ:
        pytest.skip("set MOCKTURTLE_ARCHIVE for integration")
    return build(Path(os.environ["MOCKTURTLE_ARCHIVE"]), tmp_path_factory.mktemp("paar"))


@pytest.mark.parametrize("epoch", [0, 1, 2, 10])
def test_all_widths(entry, epoch):
    result = round_trip(entry, "matching-dev", epoch, 0)
    for n, item in result["offers"].items():
        assert item["opened"]
        if n == "invalid":
            assert item["result"]["stage_failed"] == "simulation"
            assert item["raw"] == item["weight"] == 0
        else:
            assert item["result"]["passed"]
            assert item["result"]["structural_hash"]
            assert item["generate"]["solve_cpu"] < 0.1
