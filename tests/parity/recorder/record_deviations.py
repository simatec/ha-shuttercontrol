"""Record the scenarios with intended deviations again: ../fixtures/deviations.ndjson.gz.

Look at every new deviation before (python -m pytest tests/parity shows them), only wanted ones may be recorded.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE.parent)]

import test_parity as parity  # noqa: E402


def main() -> None:
    """Compare all scenarios with the original and write the different ones."""
    jobs = [(name, parity.HAND_MADE[name], parity.RECORDED[name]) for name in parity.HAND_MADE]
    jobs += [(name, entry["scenario"], entry) for name, entry in parity.RANDOM.items()]
    lines = []
    for name, scenario, original in jobs:
        actual = parity.summary(parity.run_scenario(scenario))
        if parity.deviations(original, actual):
            lines.append(json.dumps({"name": name, **actual}))
    target = HERE.parent / "fixtures" / "deviations.ndjson.gz"
    target.write_bytes(gzip.compress("\n".join(lines).encode(), mtime=0))
    print(f"{len(lines)} of {len(jobs)} scenarios deviate")


if __name__ == "__main__":
    main()
