"""Record the fixtures of tests/parity/test_parity.py with the original adapter.

python record_fixtures.py [--random 120] [--jobs 4]
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from compare import digest, summary  # noqa: E402
from random_scenarios import generate  # noqa: E402
from scenarios import all_scenarios  # noqa: E402


def record(scenarios: list[dict]) -> list[dict]:
    """Traces of the original."""
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "in.ndjson"), Path(folder, "out.ndjson")
        source.write_text("".join(json.dumps(item) + "\n" for item in scenarios))
        subprocess.run(["node", str(HERE / "record.js"), str(source), str(target)], check=True)
        return [json.loads(line) for line in target.read_text().splitlines()]


def write(name: str, entries: list[dict]) -> None:
    text = "".join(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n" for entry in entries)
    path = HERE.parent / "fixtures" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    print(f"{path}: {len(entries)} scenarios, {path.stat().st_size / 1024:.0f} KiB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--random", type=int, default=120)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()

    hand = all_scenarios()
    scenarios = hand + [generate(seed) for seed in range(args.random)]
    size = 20
    blocks = [scenarios[index : index + size] for index in range(0, len(scenarios), size)]
    with ThreadPoolExecutor(args.jobs) as pool:
        traces = [trace for block in pool.map(record, blocks) for trace in block]
    # the hand made scenarios are created again by the test, the random ones are stored: the generator of Python may
    # give other numbers in another version
    entries = [
        {"name": scenario["name"], "scenario": digest(scenario), **summary(trace)}
        for scenario, trace in zip(hand, traces[: len(hand)], strict=True)
    ]
    write("scenarios.ndjson.gz", entries)
    entries = [
        {"name": scenario["name"], "scenario": scenario, **summary(trace)}
        for scenario, trace in zip(scenarios[len(hand) :], traces[len(hand) :], strict=True)
    ]
    write("random.ndjson.gz", entries)


if __name__ == "__main__":
    main()
