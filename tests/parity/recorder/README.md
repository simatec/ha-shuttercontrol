# Recorder

Proof that the port behaves like the original: the same scenarios run through the original adapter (Node) and through
`custom_components/shuttercontrol/core` (Python), both in virtual time. The traces are compared: every drive command,
every write of an own state, every log message (info and above) and the runtime states at the end, with the time.

`pytest tests/parity` needs no Node, it uses the recorded traces in `../fixtures`. Node is only needed to record them
again or to compare more random scenarios.

## Preparation

```bash
git clone https://github.com/simatec/ioBroker.shuttercontrol && cd ioBroker.shuttercontrol
npm ci && npm run build
export SHUTTERCONTROL_SRC=$PWD
```

## Use

```bash
python live.py --start 5000 --count 1000   # random scenarios, original against port
python live.py --hand                      # the hand made ones of scenarios.py
python record_fixtures.py                  # write ../fixtures again (after a change of scenarios.py)
```

The port deviates intentionally in a few points, see `../test_parity.py`. These scenarios are recorded from the port with
`python record_deviations.py`, all others have to do exactly what the original does.

`live.py --coverage DIR` also measures which part of the original the scenarios execute, `node coverage.js --miss
DIR/*.json` prints it. It needs `npm i istanbul-lib-instrument istanbul-lib-coverage` in a folder of `NODE_PATH`.

| File | Content |
| --- | --- |
| `sim.js` | original adapter with a simulated js-controller, clock and node-schedule |
| `record.js` | scenarios to traces |
| `record_deviations.py` | writes the scenarios with intended deviations |
| `scenarios.py` | hand made scenarios |
| `random_scenarios.py` | random scenarios of a seed |
| `make_defaults.js` | writes `../defaults.json`, the defaults of the original |
| `../virtual_host.py` | the port with a simulated host, counterpart of `sim.js` |
| `../compare.py` | comparison of two traces |
