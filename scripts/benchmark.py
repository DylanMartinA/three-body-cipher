import argparse
import hashlib
import json
import math
import queue
import statistics
import subprocess
import sys
import threading
import time
import timeit
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any, get_args

import numpy as np
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from numpy.typing import NDArray

from threebody.analysis import (
    EVALUATION_NONCE,
    EXTRACTOR_CONFIGS,
    environment,
    results_json,
)
from threebody.chaos import phase_space_state
from threebody.encounters import is_bound
from threebody.keystream import DEFAULT_KEYSTREAM, capacity, keystream, sampling_window
from threebody.seeding import (
    DEFAULT_SEEDING,
    SEED_SIZE,
    Rejection,
    candidate_bodies,
    energy_drift,
    internal_energy,
    rejection,
    to_center_of_mass_frame,
)
from threebody.simulation import MIN_STEP, Body, build_simulation, run, sample_times

RESULTS = Path(__file__).resolve().parent.parent / 'results'
SEEDS = 300
# each seed derives in its own process, which is stopped if a phase goes this long without
# finishing; the one stall found while trying this out never got past t = 0.4602
PHASE_TIMEOUT = 300.0
# escape and leaving rejections carry on to here, five times the end of the window
CONTINUE_UNTIL = 300.0
CHUNK = 10.0
# unbound from the binary and this far away, a body is not coming back
FAR = 50.0
# as in the lyapunov survey, above this the run no longer follows the three-body motion
BROKEN_DRIFT = 1e-2
# derivations listed with their step counts, slowest first
SLOWEST = 10


def seed_for(index: int) -> bytes:
    return hashlib.shake_256(f'derivation {index}'.encode()).digest(SEED_SIZE)


def emit(record: dict[str, Any]) -> None:
    print(json.dumps(record), flush=True)


def outer_body(masses: list[float], state: NDArray[np.float64]) -> tuple[str, float]:
    # the closest pair is the binary and the third body the one that might leave
    positions, velocities = state[:, :3], state[:, 3:]
    pairs = [(0, 1), (0, 2), (1, 2)]
    first, second = min(
        pairs, key=lambda pair: float(np.linalg.norm(positions[pair[0]] - positions[pair[1]]))
    )
    third = 3 - first - second
    pair_mass = masses[first] + masses[second]
    binary_bound = is_bound(
        (positions[first] - positions[second])[np.newaxis],
        (velocities[first] - velocities[second])[np.newaxis],
        pair_mass,
    )[0]
    center = (masses[first] * positions[first] + masses[second] * positions[second]) / pair_mass
    drift = (masses[first] * velocities[first] + masses[second] * velocities[second]) / pair_mass
    offset = positions[third] - center
    third_bound = is_bound(
        offset[np.newaxis], (velocities[third] - drift)[np.newaxis], pair_mass + masses[third]
    )[0]
    if not binary_bound:
        return 'unresolved', float(np.linalg.norm(offset))
    return ('bound' if third_bound else 'gone'), float(np.linalg.norm(offset))


def continuation(bodies: list[Body]) -> tuple[str, float]:
    # the window check's own run, with the same stops, carried on past the window
    sim = build_simulation(bodies)
    for target in sample_times(sampling_window(DEFAULT_KEYSTREAM)):
        sim.integrate(target, exact_finish_time=1)
    initial = internal_energy(bodies)
    masses = [body.mass for body in bodies]
    while sim.t < CONTINUE_UNTIL:
        sim.integrate(min(sim.t + CHUNK, CONTINUE_UNTIL), exact_finish_time=1)
        if abs((sim.energy() - initial) / initial) > BROKEN_DRIFT:
            return 'broken', sim.t
        outcome, distance = outer_body(masses, phase_space_state(sim))
        if outcome == 'gone' and distance > FAR:
            return 'gone', sim.t
    return outer_body(masses, phase_space_state(sim))[0], sim.t


def step_profile(bodies: list[Body]) -> tuple[int, float]:
    # the window check's run again, keeping the smallest step ias15 proposed wherever the stall
    # guard looks, to see how close a candidate came to the guard
    sim = build_simulation(bodies)
    smallest = math.inf

    def watch(pointer: Any) -> None:
        nonlocal smallest
        state = pointer.contents
        if state.t == target:
            return
        smallest = min(smallest, state.dt)
        if state.dt < MIN_STEP:
            sim.stop()

    sim.heartbeat = watch
    for target in sample_times(sampling_window(DEFAULT_KEYSTREAM)):
        sim.integrate(target, exact_finish_time=1)
        # as run() checks it, since the last step can land on a neighbor of the target
        if abs(sim.t - target) > math.ulp(target):
            break
    return sim.steps_done, smallest


def worker(index: int) -> None:
    seed = seed_for(index)
    for counter in range(DEFAULT_SEEDING.max_attempts):
        emit({'checking': counter})
        start = time.perf_counter()
        bodies = to_center_of_mass_frame(
            candidate_bodies(seed, EVALUATION_NONCE, DEFAULT_SEEDING, counter)
        )
        reason = rejection(bodies, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
        check: dict[str, Any] = {
            'counter': counter,
            'reason': reason,
            'seconds': time.perf_counter() - start,
        }
        # untimed, so the profile leaves the derivation's time alone
        if reason != 'unbound':
            check['steps'], check['smallest_step'] = step_profile(bodies)
        emit(check)
        if reason is None:
            break
        if reason in ('escape', 'leaving'):
            emit({'continuing': counter})
            outcome, until = continuation(bodies)
            emit({'counter': counter, 'continued': outcome, 'until': until})
    else:
        return
    generate = {}
    for extractor, config in EXTRACTOR_CONFIGS.items():
        start = time.perf_counter()
        keystream(bodies, config, capacity(config))
        generate[extractor] = time.perf_counter() - start
    drift = energy_drift(bodies, run(bodies, sampling_window(DEFAULT_KEYSTREAM)))
    emit({'generate_seconds': generate, 'energy_drift': drift})


def read_lines(stream: IO[str], lines: queue.Queue[str | None]) -> None:
    for line in stream:
        lines.put(line)
    lines.put(None)


def survey_seed(index: int) -> list[dict[str, Any]]:
    process = subprocess.Popen(
        [sys.executable, __file__, '--worker', str(index)], stdout=subprocess.PIPE, text=True
    )
    assert process.stdout is not None
    lines: queue.Queue[str | None] = queue.Queue()
    threading.Thread(target=read_lines, args=(process.stdout, lines), daemon=True).start()
    records = []
    while True:
        try:
            line = lines.get(timeout=PHASE_TIMEOUT)
        except queue.Empty:
            process.kill()
            records.append({'stalled': True})
            break
        if line is None:
            break
        records.append(json.loads(line))
    process.wait()
    return records


def baseline_rate(generate: Callable[[int], bytes], length: int) -> float:
    timer = timeit.Timer(lambda: generate(length))
    number, _ = timer.autorange()
    return length / (min(timer.repeat(repeat=5, number=number)) / number)


def shake(length: int) -> bytes:
    return hashlib.shake_256(seed_for(0) + EVALUATION_NONCE).digest(length)


def chacha20(length: int) -> bytes:
    cipher = Cipher(algorithms.ChaCha20(seed_for(0), EVALUATION_NONCE), mode=None)
    return cipher.encryptor().update(bytes(length))


def spread(values: list[float]) -> dict[str, float]:
    return {
        'median': statistics.median(values),
        'p90': float(np.percentile(values, 90)),
        'min': min(values),
        'max': max(values),
    }


def summarize_surveys(surveys: list[list[dict[str, Any]]]) -> tuple[dict[str, Any], dict[str, Any]]:
    reasons: Counter[str] = Counter()
    continued: Counter[str] = Counter()
    attempts = []
    derive_seconds = []
    generate_seconds: dict[str, list[float]] = {extractor: [] for extractor in EXTRACTOR_CONFIGS}
    drifts = []
    stalls: Counter[str] = Counter()
    derivations = []
    for index, records in enumerate(surveys):
        checks = [record for record in records if 'reason' in record]
        for record in checks:
            reasons[record['reason'] or 'accepted'] += 1
        continued.update(record['continued'] for record in records if 'continued' in record)
        if records[-1].get('stalled'):
            # the phase it was in when it went quiet
            last_phase = next(record for record in reversed(records[:-1]) if len(record) == 1)
            stalls['continuation' if 'continuing' in last_phase else 'window check'] += 1
            continue
        final = records[-1]
        attempts.append(len(checks))
        derive_seconds.append(sum(record['seconds'] for record in checks))
        profiled = [record for record in checks if 'steps' in record]
        derivations.append(
            {
                'derivation': index,
                'seconds': round(derive_seconds[-1], 4),
                'attempts': len(checks),
                'steps': sum(record['steps'] for record in profiled),
                'most_steps': max(record['steps'] for record in profiled),
                'smallest_step': min(record['smallest_step'] for record in profiled),
            }
        )
        for extractor, seconds in final['generate_seconds'].items():
            generate_seconds[extractor].append(seconds)
        drifts.append(final['energy_drift'])
    checked = sum(reasons.values())
    window_checks = [record for records in surveys for record in records if 'steps' in record]
    decades = Counter(math.floor(math.log10(record['smallest_step'])) for record in window_checks)
    rejections = {
        'note': (
            'Each seed derives with the zero nonce and the default params. Escape and leaving '
            f'rejections are carried on to t = {CONTINUE_UNTIL:g}; a body counts as gone once it '
            f'is unbound from the closest pair and more than {FAR:g} away, or unbound at the end. '
            "Each candidate's window check runs again, untimed, to count IAS15's steps and keep "
            'the smallest step it proposed where the stall guard looks.'
        ),
        'environment': environment(),
        'seeds': len(surveys),
        'derived': len(attempts),
        'stalled': dict(stalls),
        'phase_timeout_seconds': PHASE_TIMEOUT,
        'candidates': checked,
        'reasons': {reason: reasons[reason] for reason in (*get_args(Rejection), 'accepted')},
        'rejected_share': 1 - reasons['accepted'] / checked,
        'mean_attempts': statistics.fmean(attempts),
        'escape_rejections_continued': dict(continued),
        'accepted_energy_drift_over_1e-6': sum(drift > 1e-6 for drift in drifts),
        'accepted_energy_drift_over_1e-2': sum(drift > BROKEN_DRIFT for drift in drifts),
        'derive_seconds': spread(derive_seconds),
        'min_step': MIN_STEP,
        'window_check_steps': spread([record['steps'] for record in window_checks]),
        # each candidate under the decade its smallest proposed step falls in
        'candidates_by_smallest_step': {
            f'{10.0**decade:g} to {10.0 ** (decade + 1):g}': decades[decade]
            for decade in sorted(decades)
        },
        'slowest_derivations': sorted(
            derivations, key=lambda derivation: derivation['seconds'], reverse=True
        )[:SLOWEST],
        # per derived seed, in seed order with stalled seeds left out
        'attempts_each': attempts,
        'derive_seconds_each': [round(seconds, 4) for seconds in derive_seconds],
    }
    throughput: dict[str, Any] = {'environment': environment(), 'seeds': len(attempts)}
    for extractor, config in EXTRACTOR_CONFIGS.items():
        length = capacity(config)
        generate = generate_seconds[extractor]
        throughput[extractor] = {
            'bytes': length,
            'generate_bytes_per_second': spread([length / seconds for seconds in generate]),
            'with_derivation_bytes_per_second': spread(
                [
                    length / (seconds + derive)
                    for seconds, derive in zip(generate, derive_seconds, strict=True)
                ]
            ),
            'shake256_bytes_per_second': baseline_rate(shake, length),
            'chacha20_bytes_per_second': baseline_rate(chacha20, length),
        }
    return rejections, throughput


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', type=int, help='derive one seed and report each step')
    args = parser.parse_args()
    if args.worker is not None:
        worker(args.worker)
        return
    surveys = []
    for index in range(SEEDS):
        surveys.append(survey_seed(index))
        if surveys[-1][-1].get('stalled'):
            print(f'seed {index} stalled', flush=True)
    rejections, throughput = summarize_surveys(surveys)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'rejections.json').write_text(results_json(rejections))
    (RESULTS / 'benchmark.json').write_text(results_json(throughput))
    print(results_json(rejections))
    print(results_json(throughput))


if __name__ == '__main__':
    main()
