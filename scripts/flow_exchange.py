import math
import statistics
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from threebody.analysis import environment, results_json
from threebody.chaos import phase_space_state
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import MAX_STEPS, checked_public
from threebody.keystream import keystream_from_run, quantize, state_vectors
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, PRESETS
from threebody.seeding import derive_bodies, shake_units, to_center_of_mass_frame
from threebody.simulation import (
    Body,
    IntegrationStalled,
    RunConfig,
    Steps,
    Trajectory,
    build_simulation,
    run,
)

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'A key exchange built from the flow alone. Alice runs the public system forward for her '
    'secret time a and publishes the state, Bob does the same for b, and each runs the state the '
    'other published forward by their own time, so on paper both reach the state at a + b. The '
    "public systems are the app's starting systems that pass the checks a keyed orbit has to, "
    'recentered as keyed derivation runs them. Each run is one integrate call from start to '
    "finish, landing where REBOUND's exact finish lands, which for a target the last step started"
    ' less than halfway to can be an ulp off it. Published states are full doubles, the most '
    'favorable case for the exchange. The secret times split each total between 10% and 90% by '
    'SHAKE-256, and totals stop at 60, the end of the window the public checks cover. The gap is '
    'the phase space distance between the two final states. Shared bits is the finest grid, in '
    'fraction bits, on which all 21 state values quantize alike; the keystream works at 40. The '
    'key block is the first 32 hashed keystream bytes from each final state taken as initial '
    "conditions. The eavesdropper knows the public system, Alice's published state, how a run is "
    'made and that a is at most 60. She records every IAS15 step of one run over that range, '
    'takes the steps closest to the published positions, and bisects between the steps either '
    'side of each with fresh runs from the public system, on which side of the published '
    'positions along their velocity each run ends, until two adjacent doubles remain. She stops '
    'at a run that ends exactly on the published state. Timings are wall clock on one process, '
    "the eavesdropper's searches run one at a time, and Alice's time is the one run that makes "
    'her published state.'
)
KEYSTREAM = DEFAULT_PARAMS.keystream
TOTALS = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
SPLITS = 4
# the public checks only follow the system through the keystream window
LONGEST = KEYSTREAM.warmup + KEYSTREAM.duration
# the figure eight passes near any of its states once a period
PASSES = 12
# fits from here up, past where the gap sits at rounding level
GROWTH_FROM = 5.0
EXCHANGE_COLUMNS = [
    'system',
    'total',
    'alice_time',
    'bob_time',
    'gap',
    'alice_from_direct',
    'matching_values',
    'shared_bits',
    'key_blocks_match',
]


def public_systems() -> tuple[dict[str, list[Body]], dict[str, str]]:
    candidates = {name: preset() for name, preset in PRESETS.items()}
    for seed_name, seed in DEMO_SEEDS.items():
        for nonce_name, nonce in DEMO_NONCES.items():
            candidates[f'{seed_name}, {nonce_name}'] = derive_bodies(
                seed, nonce, DEFAULT_PARAMS.seeding, KEYSTREAM
            )
    usable: dict[str, list[Body]] = {}
    refused: dict[str, str] = {}
    for name, system in candidates.items():
        reason = checked_public(system, DEFAULT_PARAMS)[1].reason
        if reason is None:
            usable[name] = to_center_of_mass_frame(system)
        else:
            refused[name] = reason
    return usable, refused


def secret_times(name: str, total: float, split: int) -> tuple[float, float]:
    unit = shake_units(f'flow exchange {name} {total} {split}'.encode(), 1)[0]
    alice = total * (0.1 + 0.8 * unit)
    return alice, total - alice


def advance(bodies: list[Body], duration: float) -> list[Body]:
    # rebound directly, with the integrate call run() makes, since run() refuses an exact finish
    # that lands an ulp off a target its last step started less than halfway to
    sim = build_simulation(bodies)
    sim.integrate(duration, exact_finish_time=1)
    return [
        replace(body, x=x, y=y, z=z, vx=vx, vy=vy, vz=vz)
        for body, (x, y, z, vx, vy, vz) in zip(bodies, phase_space_state(sim).tolist(), strict=True)
    ]


def phase_state(bodies: list[Body]) -> NDArray[np.float64]:
    return np.array([[body.x, body.y, body.z, body.vx, body.vy, body.vz] for body in bodies])


def distance(first: list[Body], second: list[Body]) -> float:
    return float(np.linalg.norm(phase_state(first) - phase_state(second)))


def state_values(bodies: list[Body]) -> NDArray[np.float64]:
    state = phase_state(bodies)
    snapshot = Trajectory(
        times=np.zeros(1),
        positions=state[np.newaxis, :, :3],
        velocities=state[np.newaxis, :, 3:],
        energies=np.zeros(1),
    )
    values: NDArray[np.float64] = state_vectors(snapshot)[0]
    return values


def shared_bits(first: list[Body], second: list[Body]) -> int:
    ours, theirs = state_values(first), state_values(second)
    # agreeing on a grid means agreeing on every coarser one, so the first found is the finest
    for bits in range(64, -64, -1):
        if (np.floor(np.ldexp(ours, bits)) == np.floor(np.ldexp(theirs, bits))).all():
            return bits
    return -64


def key_block(bodies: list[Body]) -> bytes | None:
    # through the warm-up to the first sample, as keystream() makes its first 32 bytes
    first_sample = RunConfig(
        duration=0.0, sample_interval=KEYSTREAM.sample_interval, warmup=KEYSTREAM.warmup
    )
    try:
        return keystream_from_run(run(bodies, first_sample, max_steps=MAX_STEPS), KEYSTREAM)
    except IntegrationStalled:
        return None


def exchange(task: tuple[str, list[Body], float, int]) -> list[Any]:
    name, public, total, split = task
    alice_time, bob_time = secret_times(name, total, split)
    alice_public = advance(public, alice_time)
    bob_public = advance(public, bob_time)
    alice_key = advance(bob_public, alice_time)
    bob_key = advance(alice_public, bob_time)
    direct = advance(public, alice_time + bob_time)
    alice_values = quantize(state_values(alice_key)[np.newaxis], KEYSTREAM)
    bob_values = quantize(state_values(bob_key)[np.newaxis], KEYSTREAM)
    alice_block, bob_block = key_block(alice_key), key_block(bob_key)
    return [
        name,
        total,
        alice_time,
        bob_time,
        distance(alice_key, bob_key),
        distance(alice_key, direct),
        int((alice_values == bob_values).sum()),
        shared_bits(alice_key, bob_key),
        alice_block is not None and alice_block == bob_block,
    ]


def closest_passes(steps: Steps, target: list[Body]) -> list[tuple[float, float]]:
    distances = np.linalg.norm(steps.positions - phase_state(target)[:, :3], axis=(1, 2))
    inner = np.arange(1, len(distances) - 1)
    minima = inner[
        (distances[inner] < distances[inner - 1]) & (distances[inner] <= distances[inner + 1])
    ]
    closest = minima[np.argsort(distances[minima])][:PASSES]
    return [(float(steps.times[index - 1]), float(steps.times[index + 1])) for index in closest]


def bisect_pass(
    public: list[Body], target: list[Body], low: float, high: float
) -> tuple[float | None, int]:
    target_state = phase_state(target)

    # how far past the target's positions a run ends, along the target's velocities
    def lead(time: float) -> float:
        offset = phase_state(advance(public, time))[:, :3] - target_state[:, :3]
        return float(np.dot(offset.ravel(), target_state[:, 3:].ravel()))

    low_lead = lead(low)
    runs = 2
    if (low_lead < 0) == (lead(high) < 0):
        return None, runs
    while math.nextafter(low, math.inf) < high:
        middle = (low + high) / 2
        middle_lead = lead(middle)
        runs += 1
        if middle_lead == 0:
            return middle, runs
        if (middle_lead < 0) == (low_lead < 0):
            low = middle
        else:
            high = middle
    return min((low, high), key=lambda time: distance(advance(public, time), target)), runs + 2


def eavesdrop(
    name: str, public: list[Body], steps: Steps, scan_seconds: float, total: float
) -> dict[str, Any]:
    alice_time, bob_time = secret_times(name, total, 0)
    started = time.perf_counter()
    alice_public = advance(public, alice_time)
    alice_seconds = time.perf_counter() - started

    started = time.perf_counter()
    found: float | None = None
    gap = math.inf
    runs = tried = 0
    for low, high in closest_passes(steps, alice_public):
        tried += 1
        candidate, used = bisect_pass(public, alice_public, low, high)
        runs += used
        if candidate is None:
            continue
        candidate_gap = distance(advance(public, candidate), alice_public)
        runs += 1
        if candidate_gap < gap:
            found, gap = candidate, candidate_gap
        if gap == 0:
            break
    search_seconds = time.perf_counter() - started

    bob_public = advance(public, bob_time)
    alice_key = advance(bob_public, alice_time)
    bob_key = advance(alice_public, bob_time)
    eve_key = None if found is None else advance(bob_public, found)
    return {
        'system': name,
        'total': total,
        'alice_time': alice_time,
        'found_time': found,
        'time_error': None if found is None else abs(found - alice_time),
        'state_gap': gap,
        'passes_tried': tried,
        'runs': runs,
        'alice_seconds': alice_seconds,
        'scan_seconds': scan_seconds,
        'search_seconds': search_seconds,
        'eve_key_gap': None if eve_key is None else distance(eve_key, alice_key),
        'eve_key_identical': eve_key is not None and distance(eve_key, alice_key) == 0,
        'bob_key_gap': distance(bob_key, alice_key),
    }


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def agreement(rows: list[list[Any]]) -> dict[str, Any]:
    columns = {name: [row[index] for row in rows] for index, name in enumerate(EXCHANGE_COLUMNS)}
    return {
        'exchanges': len(rows),
        'median_gap': median(columns['gap']),
        'max_gap': max(columns['gap']),
        'median_alice_from_direct': median(columns['alice_from_direct']),
        'quantized_states_match': sum(count == 21 for count in columns['matching_values']),
        'median_matching_values': median(columns['matching_values']),
        'median_shared_bits': median(columns['shared_bits']),
        'fewest_shared_bits': min(columns['shared_bits']),
        'key_blocks_match': sum(columns['key_blocks_match']),
    }


def growth(rows: list[list[Any]]) -> dict[str, float]:
    # e-folding time of the median gap against the total, fitted from GROWTH_FROM up
    columns = {name: [row[index] for row in rows] for index, name in enumerate(EXCHANGE_COLUMNS)}
    totals = [total for total in TOTALS if total >= GROWTH_FROM]
    gaps = [
        statistics.median(
            gap for gap, at in zip(columns['gap'], columns['total'], strict=True) if at == total
        )
        for total in totals
    ]
    slope = float(np.polyfit(totals, np.log(gaps), 1)[0])
    return {'e_folding_time': 1 / slope, 'median_gap_at_60': gaps[-1]}


def main() -> None:
    systems, refused = public_systems()
    tasks = [
        (name, public, total, split)
        for name, public in systems.items()
        for total in TOTALS
        for split in range(SPLITS)
    ]
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(exchange, tasks))

    searches: list[dict[str, Any]] = []
    for name, public in systems.items():
        started = time.perf_counter()
        steps = run(
            public,
            RunConfig(duration=LONGEST, sample_interval=LONGEST),
            max_steps=MAX_STEPS,
            record_steps=True,
        ).steps
        scan_seconds = time.perf_counter() - started
        searches.extend(eavesdrop(name, public, steps, scan_seconds, total) for total in TOTALS)

    report = {
        'note': NOTE,
        'environment': environment(),
        'systems': list(systems),
        'refused_systems': refused,
        'totals': TOTALS,
        'splits_per_total': SPLITS,
        'agreement_by_total': {
            f'{total:g}': agreement([row for row in rows if row[1] == total]) for total in TOTALS
        },
        'agreement_by_system': {
            name: {
                **agreement([row for row in rows if row[0] == name]),
                **growth([row for row in rows if row[0] == name]),
            }
            for name in systems
        },
        'eavesdropper': {
            'searches': len(searches),
            'exact_state': sum(search['state_gap'] == 0 for search in searches),
            'exact_time': sum(search['time_error'] == 0 for search in searches),
            'eve_key_identical': sum(search['eve_key_identical'] for search in searches),
            'bob_key_identical': sum(search['bob_key_gap'] == 0 for search in searches),
            'median_runs': median([search['runs'] for search in searches]),
            'median_alice_seconds': median([search['alice_seconds'] for search in searches]),
            'median_search_seconds': median([search['search_seconds'] for search in searches]),
            'longest_search_seconds': max(search['search_seconds'] for search in searches),
            'scan_seconds': {
                name: next(s['scan_seconds'] for s in searches if s['system'] == name)
                for name in systems
            },
        },
        'searches': searches,
        'exchange_columns': EXCHANGE_COLUMNS,
        'exchanges': rows,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'flow_exchange.json').write_text(results_json(report))
    print(results_json({key: report[key] for key in list(report)[:9]}))


if __name__ == '__main__':
    main()
