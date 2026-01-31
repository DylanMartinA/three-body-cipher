import hashlib
import json
from pathlib import Path
from typing import Any

from matplotlib.figure import Figure

from threebody.analysis import EVALUATION_NONCE, EXTRACTOR_CONFIGS
from threebody.chaos import perturb, phase_space_separation, run_twins
from threebody.config_files import DEFAULT_PARAMS
from threebody.keystream import (
    DEFAULT_KEYSTREAM,
    bits_per_sample,
    keystream_from_run,
    sampling_window,
)
from threebody.plots import (
    plot_bit_images,
    plot_derived_orbits,
    plot_energy_error,
    plot_separation,
    plot_throughput,
    plot_trajectory,
)
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, pythagorean
from threebody.seeding import SEED_SIZE, derive_bodies
from threebody.simulation import RunConfig, run

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / 'images'
RESULTS = ROOT / 'results'
# config 82 of the evaluation, the second worst for energy drift in results/stats.json
BROKEN_SEED_LABEL = b'evaluation 186'
DPI = 150


def throughput_rates(benchmark: dict[str, Any]) -> dict[str, float]:
    rates = {}
    for extractor in ('hashed', 'raw'):
        measured = benchmark[extractor]['with_derivation_bytes_per_second']['median']
        rates[f'{extractor}, with derivation'] = measured
    for extractor in ('hashed', 'raw'):
        measured = benchmark[extractor]['generate_bytes_per_second']['median']
        rates[f'{extractor}, orbit already derived'] = measured
    rates['SHAKE-256'] = benchmark['hashed']['shake256_bytes_per_second']
    rates['ChaCha20'] = benchmark['hashed']['chacha20_bytes_per_second']
    return rates


def figures() -> dict[str, Figure]:
    config = RunConfig(duration=70.0, sample_interval=0.01)
    original, nudged = run_twins(pythagorean(), perturb(pythagorean(), 0, 'x', 1e-8), config)
    seed, nonce = DEMO_SEEDS['demo seed 1'], DEMO_NONCES['demo nonce 1']
    window = run(
        derive_bodies(seed, nonce, DEFAULT_PARAMS.seeding, DEFAULT_KEYSTREAM),
        sampling_window(DEFAULT_KEYSTREAM),
    )
    streams = {
        extractor: (keystream_from_run(window, extractor_config), bits_per_sample(extractor_config))
        for extractor, extractor_config in EXTRACTOR_CONFIGS.items()
    }
    broken_seed = hashlib.shake_256(BROKEN_SEED_LABEL).digest(SEED_SIZE)
    broken = derive_bodies(broken_seed, EVALUATION_NONCE, DEFAULT_PARAMS.seeding, DEFAULT_KEYSTREAM)
    benchmark = json.loads((RESULTS / 'benchmark.json').read_text())
    return {
        'pythagorean': plot_trajectory(original),
        'separation': plot_separation(original.times, phase_space_separation(original, nudged)),
        'derived_orbit': plot_derived_orbits(
            {'demo seed 1, demo nonce 1': (seed, nonce)}, DEFAULT_PARAMS
        ),
        'keystream_bits': plot_bit_images(streams, rows=64),
        'broken_energy': plot_energy_error(run(broken, sampling_window(DEFAULT_KEYSTREAM))),
        'throughput': plot_throughput(throughput_rates(benchmark)),
    }


def main() -> None:
    IMAGES.mkdir(exist_ok=True)
    for name, figure in figures().items():
        # no version stamp, so a rerun only changes a file when the drawing changes
        figure.savefig(
            IMAGES / f'{name}.png', dpi=DPI, bbox_inches='tight', metadata={'Software': None}
        )


if __name__ == '__main__':
    main()
