"""Run a trusted contributor file on a development case through sealed validation."""

import argparse
import json
from pathlib import Path

from .run import play


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--epoch", type=int, choices=range(4), default=0)
    args = parser.parse_args()
    name = str(args.file.resolve(strict=True))
    result = play("matching-dev", args.epoch, (name, "marlin", "invalid"))
    print(json.dumps(result, indent=2))
    if not result["offers"][name]["result"]["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
