import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from threebody.analysis import (
    ALPHA,
    environment,
    quick_configs,
    results_json,
    stat_battery,
    summarize,
)
from threebody.keystream import DEFAULT_KEYSTREAM, capacity, keystream_from_run, sampling_window
from threebody.seeding import energy_drift
from threebody.simulation import run

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = 'The statistical tests are diagnostics. Passing them is not evidence of security.'
SEEDS = 100
MAX_ATTEMPTS = 4
# 1 to 16 bits apart, then one raw sample (15 values of 8 bits) and one hashed block apart
LAGS = [*range(1, 17), 120, 256]
RAW = replace(DEFAULT_KEYSTREAM, extractor='raw')
HASHED = replace(DEFAULT_KEYSTREAM, extractor='hashed')
# every stream is cut to the raw extractor's capacity, so each test sees the same number of bits
STREAM_BYTES = capacity(RAW)


def collect_streams() -> tuple[dict[str, list[bytes]], list[float]]:
    streams: dict[str, list[bytes]] = {'raw': [], 'hashed': [], 'shake256': []}
    drifts = []
    for index, (_, bodies) in enumerate(quick_configs('evaluation', SEEDS, MAX_ATTEMPTS)):
        trajectory = run(bodies, sampling_window(DEFAULT_KEYSTREAM))
        streams['raw'].append(keystream_from_run(trajectory, RAW)[:STREAM_BYTES])
        streams['hashed'].append(keystream_from_run(trajectory, HASHED)[:STREAM_BYTES])
        control = hashlib.shake_256(f'stats control {index}'.encode()).digest(STREAM_BYTES)
        streams['shake256'].append(control)
        drifts.append(energy_drift(bodies, trajectory))
    return streams, drifts


def source_report(streams: list[bytes]) -> dict[str, dict[str, Any]]:
    batteries = [stat_battery(stream, LAGS) for stream in streams]
    # all the streams end to end, which can see a bias too small for any one stream to show
    pooled = stat_battery(b''.join(streams), LAGS)
    tests = {}
    for name in batteries[0]:
        p_values = [battery[name].p_value for battery in batteries]
        tests[name] = {
            **asdict(summarize(p_values)),
            'pooled': asdict(pooled[name]),
            'p_values': [float(f'{p_value:.4g}') for p_value in p_values],
        }
    return tests


def main() -> None:
    streams, drifts = collect_streams()
    sources = {source: source_report(source_streams) for source, source_streams in streams.items()}
    report = {
        'note': NOTE,
        'environment': environment(),
        'seeds': SEEDS,
        'max_attempts': MAX_ATTEMPTS,
        'stream_bytes': STREAM_BYTES,
        'alpha': ALPHA,
        'lags': LAGS,
        # per config, in the same order as the p-values: the largest relative energy error
        'energy_drift': [float(f'{drift:.3g}') for drift in drifts],
        'sources': sources,
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'stats.json').write_text(results_json(report))
    print(NOTE)
    print(f'{"test":20}' + ''.join(f'{source:>29}' for source in sources))
    for name in sources['raw']:
        cells = []
        for tests in sources.values():
            summary = tests[name]
            cells.append(
                f'{summary["passed"]}/{summary["streams"]} u={summary["uniformity_p"]:.2g}'
                f' p={summary["pooled"]["p_value"]:.2g}'
            )
        print(f'{name:20}' + ''.join(f'{cell:>29}' for cell in cells))
    for threshold in (1e-6, 1e-2):
        drifted = sum(drift > threshold for drift in drifts)
        print(f'{drifted} of {SEEDS} configs drift more than {threshold:g} in energy')
    print(json.dumps(environment()))


if __name__ == '__main__':
    main()
