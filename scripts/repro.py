import argparse
import json
import statistics
import subprocess
import sys
import tempfile
from dataclasses import astuple, replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from threebody.analysis import (
    environment,
    matching_prefix,
    quick_configs,
    results_json,
    window_keystreams,
)
from threebody.keystream import DEFAULT_KEYSTREAM, sampling_window
from threebody.simulation import Body, RunConfig, Trajectory, run, sample_times

# to compare with another rebound release, dump from a throwaway environment first; 5.2.1 can't
# set the heartbeat the stall guard uses (_hb is missing from its __slots__), so 5.2.2 or later
#   PYTHONPATH=src uv run --isolated --no-project --python 3.14 --with rebound==<version> \
#       --with numpy==2.5.4 --with scipy==1.18.1 python scripts/repro.py --dump other.json
#   uv run python scripts/repro.py --other other.json
RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'Each change is compared with the default run of the same config on the sample times both '
    'share. The keystream only decrypts if it matches byte for byte, so anything short of the '
    'whole window breaks old ciphertexts.'
)
CONFIGS = 100
MAX_ATTEMPTS = 4
REPEATS = 3
WINDOW = sampling_window(DEFAULT_KEYSTREAM)
# a run config and how many of its samples to step over to land on the shared times, for the
# default run and for the changed one
CHANGES: dict[str, tuple[RunConfig, int, int]] = {
    'ias15 epsilon 1e-8': (replace(WINDOW, epsilon=1e-8), 1, 1),
    'ias15 epsilon 1e-10': (replace(WINDOW, epsilon=1e-10), 1, 1),
    'stops every 0.05': (replace(WINDOW, sample_interval=0.05), 1, 2),
    'stops every 0.2': (replace(WINDOW, sample_interval=0.2), 2, 1),
}
TIMES = sample_times(WINDOW)


def every(trajectory: Trajectory, step: int) -> Trajectory:
    return Trajectory(
        times=trajectory.times[::step],
        positions=trajectory.positions[::step],
        velocities=trajectory.velocities[::step],
        energies=trajectory.energies[::step],
    )


def compare(
    base: dict[str, bytes], changed: dict[str, bytes], times: NDArray[np.float64]
) -> dict[str, Any]:
    # one hashed block per sample, so equal blocks mean the sample's state came out equal
    blocks = np.frombuffer(base['hashed'], dtype=np.uint8).reshape(len(times), -1)
    changed_blocks = np.frombuffer(changed['hashed'], dtype=np.uint8).reshape(len(times), -1)
    equal_samples = (blocks == changed_blocks).all(axis=1)
    differing = np.flatnonzero(~equal_samples)
    return {
        'identical': base == changed,
        'raw_matching_prefix': matching_prefix(base['raw'], changed['raw']),
        'hashed_matching_prefix': matching_prefix(base['hashed'], changed['hashed']),
        'identical_samples': float(equal_samples.mean()),
        'parting_time': float(times[differing[0]]) if len(differing) else None,
    }


def dump(path: Path) -> None:
    configs = []
    for seed, bodies in quick_configs('evaluation', CONFIGS, MAX_ATTEMPTS):
        streams = window_keystreams(run(bodies, WINDOW), DEFAULT_KEYSTREAM)
        configs.append(
            {
                'seed': seed.hex(),
                'bodies': [astuple(body) for body in bodies],
                **{extractor: stream.hex() for extractor, stream in streams.items()},
            }
        )
    path.write_text(json.dumps({'environment': environment(), 'configs': configs}))


def load_dump(path: Path) -> dict[str, Any]:
    dumped = json.loads(path.read_text())
    return {
        'environment': dumped['environment'],
        'configs': {
            config['seed']: (
                [Body(*values) for values in config['bodies']],
                {extractor: bytes.fromhex(config[extractor]) for extractor in ('raw', 'hashed')},
            )
            for config in dumped['configs']
        },
    }


def summarize_change(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    def median(field: str) -> float:
        return float(statistics.median(comparison[field] for comparison in comparisons))

    parting = [
        comparison['parting_time']
        for comparison in comparisons
        if comparison['parting_time'] is not None
    ]
    return {
        'configs': len(comparisons),
        'identical': sum(comparison['identical'] for comparison in comparisons),
        'median_raw_matching_prefix': median('raw_matching_prefix'),
        'median_hashed_matching_prefix': median('hashed_matching_prefix'),
        'median_identical_samples': median('identical_samples'),
        'median_parting_time': statistics.median(parting) if parting else None,
    }


def compare_dumps(
    base: dict[bytes, tuple[list[Body], dict[str, bytes]]], other: dict[str, Any]
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    # the derivation runs the simulation too, so the other side can accept another candidate
    # or need more attempts than the cap and pick other seeds
    derived = {'same_bodies': 0, 'other_bodies': 0, 'missing': 0}
    comparisons = []
    for seed, (bodies, streams) in base.items():
        if seed.hex() not in other['configs']:
            derived['missing'] += 1
            continue
        other_bodies, other_streams = other['configs'][seed.hex()]
        derived['same_bodies' if other_bodies == bodies else 'other_bodies'] += 1
        comparisons.append(compare(streams, other_streams, TIMES))
    return derived, comparisons


def fresh_dump() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'fresh.json'
        subprocess.run([sys.executable, __file__, '--dump', str(path)], check=True)
        return load_dump(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--dump', type=Path, help="write this environment's keystreams and stop")
    parser.add_argument('--other', type=Path, help='a dump from another environment to compare')
    args = parser.parse_args()
    if args.dump:
        dump(args.dump)
        return
    comparisons: dict[str, list[dict[str, Any]]] = {'repeated in process': []}
    comparisons.update({name: [] for name in CHANGES})
    base: dict[bytes, tuple[list[Body], dict[str, bytes]]] = {}
    for seed, bodies in quick_configs('evaluation', CONFIGS, MAX_ATTEMPTS):
        default_run = run(bodies, WINDOW)
        streams = window_keystreams(default_run, DEFAULT_KEYSTREAM)
        base[seed] = (bodies, streams)
        for _ in range(REPEATS):
            repeated = window_keystreams(run(bodies, WINDOW), DEFAULT_KEYSTREAM)
            comparisons['repeated in process'].append(compare(streams, repeated, TIMES))
        for name, (config, default_step, changed_step) in CHANGES.items():
            shared = every(default_run, default_step)
            changed = every(run(bodies, config), changed_step)
            comparisons[name].append(
                compare(
                    window_keystreams(shared, DEFAULT_KEYSTREAM),
                    window_keystreams(changed, DEFAULT_KEYSTREAM),
                    shared.times,
                )
            )
    derivations = {}
    derivations['fresh interpreter'], comparisons['fresh interpreter'] = compare_dumps(
        base, fresh_dump()
    )
    other_environment = None
    if args.other:
        other = load_dump(args.other)
        other_environment = other['environment']
        name = f'rebound {other_environment["rebound"]}'
        derivations[name], comparisons[name] = compare_dumps(base, other)
    summary = {name: summarize_change(found) for name, found in comparisons.items()}
    for name, derived in derivations.items():
        summary[name]['derivations'] = derived
    report = {
        'note': NOTE,
        'environment': environment(),
        'other_environment': other_environment,
        'configs': CONFIGS,
        'max_attempts': MAX_ATTEMPTS,
        'repeats': REPEATS,
        'summary': summary,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'repro.json').write_text(results_json(report))
    print(NOTE)
    print(results_json(summary))


if __name__ == '__main__':
    main()
