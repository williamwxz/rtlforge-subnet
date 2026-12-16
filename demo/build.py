"""Build a self-contained replay with the production scores for every subset."""

import json
import sys
from pathlib import Path

from rtlforge.incentive.scoring import RawSubmission, score_epoch_submissions
from rtlforge.protocol import VerificationResult

HERE = Path(__file__).parent


def prepare(data):
    entries = [
        RawSubmission(
            row["uid"], str(row["uid"]), "local", 0, VerificationResult.model_validate(row["check"])
        )
        for row in data["rows"]
    ]
    scores = []
    for mask in range(16):
        subset = [s for s in entries if mask & (1 << s.uid)]
        scored = score_epoch_submissions(subset, data["reference"])
        scores.append({s.uid: [s.raw_score, s.normalized_weight] for s in scored})
    for row in data["rows"]:
        if scores[15][row["uid"]] != [row["raw"], row["weight"]]:
            raise ValueError("Production scores differ from captured round")
    return dict(data, scores=scores)


def build():
    rounds = [prepare(d) for d in json.loads((HERE / "rounds.json").read_text())]
    payload = json.dumps(rounds, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    template = (HERE / "template.html").read_text()
    return template.replace("{{EVIDENCE}}", payload)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(build())
