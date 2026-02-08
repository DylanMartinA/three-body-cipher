from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from threebody.analysis import (
    environment,
    quick_configs,
    results_json,
    stat_battery,
    summarize,
)
from threebody.keystream import DEFAULT_KEYSTREAM, keystream_from_run, sampling_window
from threebody.seeding import energy_drift
from threebody.simulation import run

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'The raw extractor keeps the low 8 bits of each value on a grid of 2**-fraction_bits. The '
    'statistical tests are diagnostics: passing them is not evidence of security.'
)
CONFIGS = 100
MAX_ATTEMPTS = 4
FRACTION_BITS = [8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56]
# the same lags as the stats report
LAGS = [*range(1, 17), 120, 256]
# as in the lyapunov survey, above this the run no longer follows the three-body motion
BROKEN_DRIFT = 1e-2


def group_report(streams: list[bytes]) -> dict[str, Any]:
    batteries = [stat_battery(stream, LAGS) for stream in streams]
    # pooling can see a bias too small for one stream, but opposite biases can cancel in it
    pooled = stat_battery(b''.join(streams), LAGS)
    return {
        name: {
            **asdict(summarize([battery[name].p_value for battery in batteries])),
            'pooled': asdict(pooled[name]),
        }
        for name in pooled
    }


def main() -> None:
    # per grid, each config's stream and whether its run kept its energy
    streams: dict[int, list[tuple[bytes, bool]]] = {bits: [] for bits in FRACTION_BITS}
    overflowed = dict.fromkeys(FRACTION_BITS, 0)
    broken = 0
    for _, bodies in quick_configs('evaluation', CONFIGS, MAX_ATTEMPTS):
        # quantizing comes after the run, so one run serves every grid
        trajectory = run(bodies, sampling_window(DEFAULT_KEYSTREAM))
        healthy = energy_drift(bodies, trajectory) <= BROKEN_DRIFT
        broken += not healthy
        for bits in FRACTION_BITS:
            config = replace(DEFAULT_KEYSTREAM, extractor='raw', fraction_bits=bits)
            try:
                streams[bits].append((keystream_from_run(trajectory, config), healthy))
            except ValueError:
                # a value too large for int64 on this grid
                overflowed[bits] += 1
    by_bits: dict[str, Any] = {}
    for bits, bit_streams in streams.items():
        by_bits[str(bits)] = {
            'overflowed': overflowed[bits],
            'all': group_report([stream for stream, _ in bit_streams]),
            # without the configs whose energy drifted past BROKEN_DRIFT
            'healthy': group_report([stream for stream, healthy in bit_streams if healthy]),
        }
    report = {
        'note': NOTE,
        'environment': environment(),
        'configs': CONFIGS,
        'max_attempts': MAX_ATTEMPTS,
        'lags': LAGS,
        'broken_drift': BROKEN_DRIFT,
        'broken_configs': broken,
        'fraction_bits': by_bits,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'precision.json').write_text(results_json(report))
    print(NOTE)
    for label, found in by_bits.items():
        print(f'{label:>3} bits, {found["overflowed"]} overflowed')
        for group in ('all', 'healthy'):
            failing = [
                name
                for name, test in found[group].items()
                if test['passed'] < test['min_passed'] or test['pooled']['p_value'] < 1e-4
            ]
            print(f'    {group}, short of the pass count or pooled p < 1e-4: {", ".join(failing)}')


if __name__ == '__main__':
    main()
