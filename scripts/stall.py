import argparse
import hashlib
import json
import math
import subprocess
import sys
from dataclasses import astuple
from pathlib import Path
from typing import Any

import numpy as np
import rebound

from threebody.analysis import EVALUATION_NONCE, environment, results_json
from threebody.chaos import phase_space_state
from threebody.keystream import DEFAULT_KEYSTREAM
from threebody.seeding import (
    DEFAULT_SEEDING,
    SEED_SIZE,
    candidate_bodies,
    rejection,
    to_center_of_mass_frame,
)
from threebody.simulation import Body, build_simulation

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'A candidate found while trying out the rejection survey. Two of its bodies fall together '
    'almost head on. Each guarded run stops at the first pair distance under its limit. The '
    'unguarded run is the window check derive_bodies makes, and a result missing within the '
    'timeout is a run that was stopped there.'
)
# found by hand, outside the seeds the survey uses
SEED_LABEL = b'rejection 6'
COUNTER = 3
LIMITS = [1e-8, 1e-10, 1e-12, 1e-13]
TIMEOUT = 60.0


def bodies() -> list[Body]:
    seed = hashlib.shake_256(SEED_LABEL).digest(SEED_SIZE)
    return to_center_of_mass_frame(
        candidate_bodies(seed, EVALUATION_NONCE, DEFAULT_SEEDING, COUNTER)
    )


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


def unguarded() -> None:
    print(json.dumps({'rejection': rejection(bodies(), DEFAULT_SEEDING, DEFAULT_KEYSTREAM)}))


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
    parser.add_argument('--unguarded', action='store_true', help='run the window check as is')
    args = parser.parse_args()
    if args.limit is not None:
        guarded(args.limit)
        return
    if args.unguarded:
        unguarded()
        return
    report = {
        'note': NOTE,
        'environment': environment(),
        'seed_label': SEED_LABEL.decode(),
        'counter': COUNTER,
        'bodies': [astuple(body) for body in bodies()],
        'guarded': {f'{limit:g}': in_subprocess(['--limit', str(limit)]) for limit in LIMITS},
        'unguarded_window_check': in_subprocess(['--unguarded']),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'stall.json').write_text(results_json(report))
    print(results_json(report))


if __name__ == '__main__':
    main()
