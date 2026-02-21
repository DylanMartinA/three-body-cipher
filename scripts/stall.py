import argparse
import json
import math
import subprocess
import sys
import time
from dataclasses import astuple
from pathlib import Path
from typing import Any

import numpy as np
import rebound

from threebody.analysis import environment, results_json
from threebody.chaos import phase_space_state
from threebody.keystream import DEFAULT_KEYSTREAM
from threebody.seeding import DEFAULT_SEEDING, rejection
from threebody.simulation import Body, build_simulation

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'A candidate found while trying out the rejection survey when the derivation was 2D, '
    'rebuilt from the bodies recorded then. Two of its bodies fall together almost head on. '
    'Each guarded run stops at the first pair distance under its limit. The window check is the '
    'one derive_bodies makes, stall guard included, and a result missing within the timeout is '
    'a run that was stopped there.'
)
# found by hand while the derivation was 2D, so its seed derives something else now
RECORDED = RESULTS / '2d' / 'stall.json'
LIMITS = [1e-8, 1e-10, 1e-12, 1e-13]
TIMEOUT = 60.0


def bodies() -> list[Body]:
    recorded = json.loads(RECORDED.read_text())['bodies']
    return [
        Body(mass=mass, x=x, y=y, z=0.0, vx=vx, vy=vy, vz=0.0) for mass, x, y, vx, vy in recorded
    ]


def guarded(limit: float) -> None:
    sim = build_simulation(bodies())
    sim.exit_min_distance = limit
    try:
        sim.integrate(DEFAULT_KEYSTREAM.warmup + DEFAULT_KEYSTREAM.duration, exact_finish_time=1)
    except rebound.Encounter:
        positions = phase_space_state(sim)[:, :3]
        closest = min(
            float(np.linalg.norm(positions[first] - positions[second]))
            for first, second in ((0, 1), (0, 2), (1, 2))
        )
        print(json.dumps({'stopped_at': sim.t, 'ulp_of_t': math.ulp(sim.t), 'distance': closest}))
        return
    print(json.dumps({'finished_at': sim.t}))


def window_check() -> None:
    start = time.perf_counter()
    reason = rejection(bodies(), DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    print(json.dumps({'rejection': reason, 'seconds': time.perf_counter() - start}))


def in_subprocess(arguments: list[str]) -> dict[str, Any]:
    try:
        finished = subprocess.run(
            [sys.executable, __file__, *arguments],
            capture_output=True,
            text=True,
            check=True,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return {'no_result_within_seconds': TIMEOUT}
    result: dict[str, Any] = json.loads(finished.stdout)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=float, help='run once, stopping under this distance')
    parser.add_argument('--window-check', action='store_true', help='run the window check')
    args = parser.parse_args()
    if args.limit is not None:
        guarded(args.limit)
        return
    if args.window_check:
        window_check()
        return
    report = {
        'note': NOTE,
        'environment': environment(),
        'recorded_in': str(RECORDED.relative_to(RESULTS.parent)),
        'bodies': [astuple(body) for body in bodies()],
        'guarded': {f'{limit:g}': in_subprocess(['--limit', str(limit)]) for limit in LIMITS},
        'window_check': in_subprocess(['--window-check']),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'stall.json').write_text(results_json(report))
    print(results_json(report))


if __name__ == '__main__':
    main()
