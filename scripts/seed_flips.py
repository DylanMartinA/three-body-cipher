import statistics
from pathlib import Path
from typing import Any

from threebody.analysis import (
    EVALUATION_NONCE,
    EXTRACTOR_CONFIGS,
    bit_difference,
    config_distance,
    environment,
    flip_bit,
    matching_prefix,
    quick_configs,
    results_json,
    window_keystreams,
)
from threebody.keystream import DEFAULT_KEYSTREAM, capacity, sampling_window
from threebody.seeding import DEFAULT_SEEDING, derive_bodies
from threebody.simulation import Body, run

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'Flipping a seed bit changes the SHAKE-256 input, so this measures the seed expansion, '
    'not the dynamics: the flipped seed derives unrelated initial conditions.'
)
BASE_SEEDS = 20
MAX_ATTEMPTS = 4
FLIPPED_BITS = list(range(0, 256, 32))


def streams_for(bodies: list[Body]) -> dict[str, bytes]:
    return window_keystreams(run(bodies, sampling_window(DEFAULT_KEYSTREAM)), DEFAULT_KEYSTREAM)


def main() -> None:
    pairs: list[dict[str, Any]] = []
    for index, (seed, bodies) in enumerate(quick_configs('evaluation', BASE_SEEDS, MAX_ATTEMPTS)):
        base = streams_for(bodies)
        for bit in FLIPPED_BITS:
            # the flipped seed derives like any other, with the full number of attempts
            flipped_bodies = derive_bodies(
                flip_bit(seed, bit), EVALUATION_NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM
            )
            flipped = streams_for(flipped_bodies)
            pair: dict[str, Any] = {
                'seed': index,
                'bit': bit,
                'config_distance': config_distance(bodies, flipped_bodies),
            }
            for extractor, stream in base.items():
                pair[extractor] = {
                    'bit_difference': bit_difference(stream, flipped[extractor]),
                    'matching_prefix': matching_prefix(stream, flipped[extractor]),
                }
            pairs.append(pair)
    summary: dict[str, Any] = {
        'min_config_distance': min(pair['config_distance'] for pair in pairs),
    }
    for extractor, config in EXTRACTOR_CONFIGS.items():
        stream_bytes = capacity(config)
        differences = [pair[extractor]['bit_difference'] for pair in pairs]
        prefixes = [pair[extractor]['matching_prefix'] for pair in pairs]
        summary[extractor] = {
            'stream_bytes': stream_bytes,
            'mean_bit_difference': statistics.fmean(differences),
            'min_bit_difference': min(differences),
            'max_bit_difference': max(differences),
            # what independent random streams of this length would give
            'random_bit_difference_sd': 0.5 / (8 * stream_bytes) ** 0.5,
            'sd_bit_difference': statistics.stdev(differences),
            'max_matching_prefix': max(prefixes),
        }
    report = {
        'note': NOTE,
        'environment': environment(),
        'base_seeds': BASE_SEEDS,
        'max_attempts': MAX_ATTEMPTS,
        'flipped_bits': FLIPPED_BITS,
        'summary': summary,
        'pairs': pairs,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'seed_flips.json').write_text(results_json(report))
    print(NOTE)
    print(results_json(summary))


if __name__ == '__main__':
    main()
