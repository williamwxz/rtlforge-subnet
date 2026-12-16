"""Build only our bridge with verified upstream headers. No upstream scripts."""

import shutil
import subprocess
import tarfile
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REV = "3f28140c153adcb7888a90a72b9763ea139aa411"
ARCHIVE = "2b2d50e10b779b26d065481a48540f6c1424d7cfa31bc7ff5e3c6b8dfb73b08d"
HEADER = "7d941798330e97cf6434cfcc5b2ae6a0856cb74fab2d8c45e1d5e0ae5db443bc"
LIBS = ("bill", "kitty", "fmt", "parallel_hashmap", "percy", "nauty", "abcsat")


def build(archive, work):
    with archive.open("rb") as source:
        if sha256(source.read()).hexdigest() != ARCHIVE:
            raise ValueError("unexpected source archive")
        source.seek(0)
        with tarfile.open(fileobj=source, mode="r:gz") as tar:
            for member in tar:
                path = Path(member.name).relative_to("mockturtle-" + REV)
                if not member.isfile() or ".." in path.parts:
                    continue
                if path.parts[0] != "include" and path.parts[:2] not in [
                    ("lib", lib) for lib in LIBS
                ]:
                    continue
                if path.suffix in {".h", ".hpp", ".inl", ".tpp", ".hh"}:
                    target = work / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(member).read())
    header = work / "include/mockturtle/algorithms/linear_resynthesis.hpp"
    if sha256(header.read_bytes()).hexdigest() != HEADER:
        raise ValueError("unexpected Paar implementation")
    subprocess.run(
        [
            "clang++",
            "-std=c++17",
            "-DFMT_HEADER_ONLY",
            "-Iinclude",
            *("-Ilib/" + lib for lib in LIBS),
            "-O2",
            "-fPIC",
            "-shared",
            str(ROOT / "bridge.cpp"),
            "-o",
            "paar.so",
        ],
        check=True,
        cwd=work,
    )
    return str(shutil.copyfile(ROOT / "entry.py", work / "entry.py"))
