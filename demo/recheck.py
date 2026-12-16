"""Recheck only the reviewed repository fixture in a trusted local checkout."""

import json

from rtlforge.challenges import generate_challenge
from rtlforge.challenges.private import validation_challenge
from rtlforge.verifier import verify_rtl

from .build import HERE


def main():
    for data in json.loads((HERE / "rounds.json").read_text()):
        s = data["spec"]
        challenge = validation_challenge(generate_challenge(s["seed"], s["epoch"], s["family"]))
        if challenge.num_test_vectors != data["samples"]:
            raise ValueError("Sample count changed")
        for row in data["rows"]:
            check = verify_rtl(challenge, row["rtl"])
            if check.model_dump(include=set(row["check"])) != row["check"]:
                raise ValueError(f"Evidence mismatch for {s['challenge_id']} local {row['uid']}")
        print(s["challenge_id"], "4/4 archived outcomes reproduced")


if __name__ == "__main__":
    main()
