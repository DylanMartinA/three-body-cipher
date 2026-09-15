import hashlib
import statistics
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from threebody.analysis import config_distance, environment, quick_configs, results_json
from threebody.chaos import phase_space_separation
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import MAX_STEPS, keyed_candidate
from threebody.keystream import quantize, sampling_window, state_vectors
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, figure_eight
from threebody.seeding import NONCE_SIZE, checked_window, derive_bodies, to_center_of_mass_frame
from threebody.simulation import Body, Trajectory, run

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'Each public system gets the same keyed candidates at every spread: counters 0 up from one '
    'secret and the zero nonce, recentered, then put through the derivation checks one by one '
    'rather than derived, so every candidate counts once. The public run is the recentered '
    'public system over the same window, and every run has the keyed step limit. Separation is '
    'the phase space distance between the two runs. Raw-reachable values are state values '
    "within 2**-32 of the public run's at the first sample, where the 8 low bits the raw "
    'extractor keeps still follow the public value. The figure eight is the regular preset the '
    'app will offer.'
)
SPREADS = [10.0**exponent for exponent in range(-12, 0)]
CANDIDATES = 24
RANDOM_SYSTEMS = 4
SECRET = hashlib.sha256(b'keyed spread sweep').digest()
NONCE = bytes(NONCE_SIZE)
KEYSTREAM = DEFAULT_PARAMS.keystream
WINDOW = sampling_window(KEYSTREAM)
RAW_REACH = 2.0 ** (KEYSTREAM.low_bits - KEYSTREAM.fraction_bits)
# about what the orbit view can show as two separate trails
VISIBLE = 0.1
REASONS = ['unbound', 'stall', 'drift', 'escape', 'leaving', 'unseparated', 'accepted']


def public_systems() -> dict[str, list[Body]]:
    systems = {
        f'random {index + 1}': bodies
        for index, (_, bodies) in enumerate(quick_configs('keyed public', RANDOM_SYSTEMS, 4))
    }
    for seed_name, seed in DEMO_SEEDS.items():
        for nonce_name, nonce in DEMO_NONCES.items():
            systems[f'{seed_name}, {nonce_name}'] = derive_bodies(
                seed, nonce, DEFAULT_PARAMS.seeding, KEYSTREAM
            )
    systems['figure eight'] = figure_eight()
    return systems


def measure(system: list[Body], spread: float) -> dict[str, Any]:
    reference = to_center_of_mass_frame(system)
    # with the derivation's step limit, as keyed derivation runs it
    public = run(reference, WINDOW, max_steps=MAX_STEPS)
    public_states = quantize(state_vectors(public), KEYSTREAM)
    reasons: Counter[str] = Counter()
    passed = []
    for counter in range(CANDIDATES):
        bodies = to_center_of_mass_frame(keyed_candidate(SECRET, NONCE, system, spread, counter))
        checked = checked_window(bodies, DEFAULT_PARAMS.seeding, KEYSTREAM, MAX_STEPS)
        if not isinstance(checked, Trajectory):
            reasons[checked] += 1
            continue
        keyed_states = quantize(state_vectors(checked), KEYSTREAM)
        matches_public = (keyed_states == public_states).all(axis=1).any()
        reasons['unseparated' if matches_public else 'accepted'] += 1
        separation = phase_space_separation(public, checked)
        first_gap = np.abs(state_vectors(checked)[0] - state_vectors(public)[0])
        passed.append(
            {
                # masses match, so this is over positions and velocities alone
                'initial': config_distance(bodies, reference),
                'window_start': float(separation[0]),
                'window_end': float(separation[-1]),
                'visible': bool((separation > VISIBLE).any()),
                'raw_reachable': float((first_gap < RAW_REACH).mean()),
            }
        )
    return {'reasons': reasons, 'passed': passed}


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def summary(measured: list[dict[str, Any]]) -> dict[str, Any]:
    reasons: Counter[str] = sum((entry['reasons'] for entry in measured), Counter())
    passed = [candidate for entry in measured for candidate in entry['passed']]
    candidates = sum(reasons.values())
    return {
        'candidates': candidates,
        'reasons': {reason: reasons[reason] for reason in REASONS},
        'rejected_share': 1 - reasons['accepted'] / candidates,
        'mean_attempts': candidates / reasons['accepted'] if reasons['accepted'] else None,
        'median_separation': {
            moment: median([candidate[moment] for candidate in passed])
            for moment in ('initial', 'window_start', 'window_end')
        },
        'visible_within_window_share': (
            sum(candidate['visible'] for candidate in passed) / len(passed) if passed else None
        ),
        'max_raw_reachable_share': max(
            (candidate['raw_reachable'] for candidate in passed), default=None
        ),
    }


def measure_task(task: tuple[str, list[Body], float]) -> tuple[str, float, dict[str, Any]]:
    name, system, spread = task
    return name, spread, measure(system, spread)


def main() -> None:
    systems = public_systems()
    tasks = [(name, system, spread) for name, system in systems.items() for spread in SPREADS]
    with ProcessPoolExecutor() as pool:
        measured = list(pool.map(measure_task, tasks))
    by_spread = {
        f'{spread:g}': summary([entry for _, at, entry in measured if at == spread])
        for spread in SPREADS
    }
    by_system = {
        name: {
            f'{spread:g}': [entry['reasons'][reason] for reason in REASONS]
            for system_name, spread, entry in measured
            if system_name == name
        }
        for name in systems
    }
    report = {
        'note': NOTE,
        'environment': environment(),
        'candidates_per_system_and_spread': CANDIDATES,
        'systems': list(systems),
        'by_spread': by_spread,
        'reason_order': REASONS,
        'reasons_by_system': by_system,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'keyed_spreads.json').write_text(results_json(report))
    print(results_json(report))


if __name__ == '__main__':
    main()
