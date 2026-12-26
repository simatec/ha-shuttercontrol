"""Original adapter (Node) against the port (Python): random scenarios, compared at once.

python live.py --start 0 --count 2000 [--jobs 4] [--profile 0-3] [--coverage DIR] [--verbose]
python live.py --hand                     the hand made scenarios
python live.py --hand --immediate         without a round trip per state access, as in Home Assistant

SHUTTERCONTROL_SRC has to point to a checkout of ioBroker.shuttercontrol with a build, see README.md.
"""

from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from compare import differences  # noqa: E402
from random_scenarios import generate  # noqa: E402
from scenarios import all_scenarios  # noqa: E402
from virtual_host import run_scenario  # noqa: E402


def compare(scenarios: list[dict], immediate: bool, coverage: str) -> tuple[Counter, list[tuple[str, list[str]]]]:
    """Run a block of scenarios on both sides."""
    totals: Counter = Counter()
    failed = []
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "in.ndjson"), Path(folder, "out.ndjson")
        source.write_text("".join(json.dumps(item) + "\n" for item in scenarios))
        command = ["node", str(HERE / "record.js"), str(source), str(target)]
        subprocess.run(command + (["--coverage", coverage] if coverage else []), check=True)
        for scenario, line in zip(scenarios, target.read_text().splitlines(), strict=True):
            expected = json.loads(line)
            totals.update(entry[0] for entry in expected["trace"])
            totals["scenarios"] += 1
            totals["days"] += scenario["duration"] / 86400
            try:
                found = differences(expected, run_scenario(scenario, immediate=immediate))
            except Exception as err:  # noqa: BLE001 - reported as a difference
                found = [f"harness: {err!r}"]
            if found:
                failed.append((scenario["name"], found))
    return totals, failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=400)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--profile", type=int, choices=range(4))
    parser.add_argument("--hand", action="store_true")
    parser.add_argument("--immediate", action="store_true")
    parser.add_argument("--coverage", default="")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if args.hand:
        scenarios = all_scenarios()
    else:
        step = 1 if args.profile is None else 4
        scenarios = [generate(args.start * step + (args.profile or 0) + index * step) for index in range(args.count)]
    blocks = [scenarios[index::32] for index in range(32)]
    begin = time.time()
    totals: Counter = Counter()
    failed = []
    with ProcessPoolExecutor(args.jobs) as pool:
        jobs = [
            pool.submit(
                compare,
                block,
                args.immediate,
                f"{args.coverage}/{args.start}-{args.profile}-{number}.json" if args.coverage else "",
            )
            for number, block in enumerate(blocks)
            if block
        ]
        for job in as_completed(jobs):
            counted, bad = job.result()
            totals.update(counted)
            failed += bad
    kinds: Counter = Counter()
    for name, found in sorted(failed):
        print(name)
        for text in found if args.verbose else found[:2]:
            print(f"    {text[:500]}")
        kinds.update(text.split(" #")[0].split(":")[0] for text in found)
    print(
        f"{totals['scenarios']} scenarios, {totals['days']:.0f} simulated days, {totals['D']} drives, {totals['W']} writes, "
        f"{totals['L']} messages: {len(failed)} different ({time.time() - begin:.0f} s) {dict(kinds) or ''}"
    )
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
