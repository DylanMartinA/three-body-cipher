import math
import statistics
from dataclasses import replace
from pathlib import Path
from typing import Any

from threebody.analysis import (
    bit_difference,
    environment,
    matching_prefix,
    quick_configs,
    results_json,
    window_keystreams,
)
from threebody.chaos import perturb
from threebody.keystream import DEFAULT_KEYSTREAM, KeystreamConfig, sampling_window
from threebody.simulation import Body, run

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    "Each nudge is added to body 1's x in the derived initial conditions, bypassing SHAKE-256, "
    'so this measures the dynamics and the integration rather than the seed expansion.'
)
CONFIGS = 100
MAX_ATTEMPTS = 4
# the grid step at 40 fraction bits is 2**-40, about 9.1e-13, so the first four are below it
NUDGES: list[str | float] = ['1 ulp', 1e-15, 1e-14, 1e-13, 1e-12, 1e-10, 1e-8]
SAMPLINGS = {
    'window': DEFAULT_KEYSTREAM,
    # the same grid from t = 0, so the warm-up doesn't hide when the outputs part
    'from_start': replace(
        DEFAULT_KEYSTREAM,
        warmup=0.0,
        duration=DEFAULT_KEYSTREAM.warmup + DEFAULT_KEYSTREAM.duration,
    ),
}
HASH_BLOCK = 32


def nudge_amount(bodies: list[Body], nudge: str | float) -> float:
    if nudge == '1 ulp':
        return math.nextafter(bodies[0].x, math.inf) - bodies[0].x
    return float(nudge)


def streams(bodies: list[Body], sampling: KeystreamConfig) -> dict[str, bytes]:
    return window_keystreams(run(bodies, sampling_window(sampling)), sampling)


def divergence_time(hashed_prefix: int, sampling: KeystreamConfig) -> float | None:
    # one hashed block per sample, so the first differing block is the first differing sample
    sample = hashed_prefix // HASH_BLOCK
    samples = round(sampling.duration / sampling.sample_interval) + 1
    if sample == samples:
        return None
    return round(sampling.warmup + sample * sampling.sample_interval, 6)


def summarize_nudge(measured: dict[str, Any], sampling: KeystreamConfig) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for extractor, record in measured.items():
        prefixes = record['matching_prefix']
        differences = record['bit_difference']
        summary[extractor] = {
            'median_matching_prefix': statistics.median(prefixes),
            'max_matching_prefix': max(prefixes),
            'median_bit_difference': statistics.median(differences),
            'min_bit_difference': min(differences),
        }
    times = [divergence_time(prefix, sampling) for prefix in measured['hashed']['matching_prefix']]
    parted = [time for time in times if time is not None]
    summary['never_parted'] = len(times) - len(parted)
    summary['median_divergence_time'] = round(statistics.median(parted), 6)
    summary['max_divergence_time'] = max(parted)
    return summary


def main() -> None:
    measured: dict[str, Any] = {
        str(nudge): {
            name: {
                extractor: {'matching_prefix': [], 'bit_difference': []}
                for extractor in ('raw', 'hashed')
            }
            for name in SAMPLINGS
        }
        for nudge in NUDGES
    }
    ulp_sizes = []
    for _, bodies in quick_configs('evaluation', CONFIGS, MAX_ATTEMPTS):
        ulp_sizes.append(nudge_amount(bodies, '1 ulp'))
        for name, sampling in SAMPLINGS.items():
            base = streams(bodies, sampling)
            for nudge in NUDGES:
                nudged = streams(perturb(bodies, 0, 'x', nudge_amount(bodies, nudge)), sampling)
                for extractor, stream in base.items():
                    record = measured[str(nudge)][name][extractor]
                    record['matching_prefix'].append(matching_prefix(stream, nudged[extractor]))
                    difference = bit_difference(stream, nudged[extractor])
                    record['bit_difference'].append(round(difference, 4))
    summary = {
        nudge: {
            name: summarize_nudge(by_sampling[name], sampling)
            for name, sampling in SAMPLINGS.items()
        }
        for nudge, by_sampling in measured.items()
    }
    report = {
        'note': NOTE,
        'environment': environment(),
        'configs': CONFIGS,
        'max_attempts': MAX_ATTEMPTS,
        'nudges': [str(nudge) for nudge in NUDGES],
        'samplings': {
            name: {
                'warmup': sampling.warmup,
                'duration': sampling.duration,
                'sample_interval': sampling.sample_interval,
            }
            for name, sampling in SAMPLINGS.items()
        },
        'summary': summary,
        # one ulp of each config's x, which shrinks with the size of x
        'ulp_sizes': [float(f'{size:.3g}') for size in ulp_sizes],
        'measured': measured,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'nudges.json').write_text(results_json(report))
    print(NOTE)
    print(results_json(summary))


if __name__ == '__main__':
    main()
