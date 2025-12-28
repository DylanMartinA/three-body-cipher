import hashlib
import json
import math
import platform
import re
from dataclasses import dataclass, replace

import numpy as np
import rebound
from numpy.typing import NDArray
from scipy.stats import chi2

from threebody.keystream import DEFAULT_KEYSTREAM
from threebody.seeding import (
    DEFAULT_SEEDING,
    NONCE_SIZE,
    SEED_SIZE,
    derive_bodies,
    internal_energy,
)
from threebody.simulation import Body, Trajectory

# NIST SP 800-22 passes a stream at a p-value of 0.01 or more
ALPHA = 0.01
EVALUATION_NONCE = bytes(NONCE_SIZE)


@dataclass(frozen=True)
class StatResult:
    statistic: float
    p_value: float


@dataclass(frozen=True)
class BatchSummary:
    streams: int
    passed: int
    min_passed: int
    uniformity_p: float


def byte_histogram(stream: bytes) -> NDArray[np.int64]:
    return np.bincount(np.frombuffer(stream, dtype=np.uint8), minlength=256)


def byte_chi_square(stream: bytes) -> StatResult:
    expected = len(stream) / 256
    statistic = float(((byte_histogram(stream) - expected) ** 2 / expected).sum())
    return StatResult(statistic=statistic, p_value=float(chi2.sf(statistic, 255)))


def stream_bits(stream: bytes) -> NDArray[np.uint8]:
    return np.unpackbits(np.frombuffer(stream, dtype=np.uint8))


def monobit(bits: NDArray[np.uint8]) -> StatResult:
    # NIST SP 800-22 section 2.1
    excess = 2 * int(bits.sum()) - len(bits)
    statistic = abs(excess) / math.sqrt(len(bits))
    return StatResult(statistic=statistic, p_value=math.erfc(statistic / math.sqrt(2)))


def runs(bits: NDArray[np.uint8]) -> StatResult:
    # NIST SP 800-22 section 2.3, the statistic is the number of runs
    n = len(bits)
    ones = float(bits.mean())
    observed = 1 + int(np.count_nonzero(bits[1:] != bits[:-1]))
    # NIST fails the test outright when the ones are too far off half for the runs to mean much
    if abs(ones - 0.5) >= 2 / math.sqrt(n):
        return StatResult(statistic=float(observed), p_value=0.0)
    spread = ones * (1 - ones)
    deviation = abs(observed - 2 * n * spread) / (2 * math.sqrt(2 * n) * spread)
    return StatResult(statistic=float(observed), p_value=math.erfc(deviation))


def autocorrelation(bits: NDArray[np.uint8], lag: int) -> StatResult:
    # Handbook of Applied Cryptography 5.4.4, the statistic is signed: below zero means bits
    # lag apart agree more often than chance
    compared = len(bits) - lag
    differing = int(np.count_nonzero(bits[lag:] != bits[:-lag]))
    statistic = 2 * (differing - compared / 2) / math.sqrt(compared)
    return StatResult(statistic=statistic, p_value=math.erfc(abs(statistic) / math.sqrt(2)))


def stat_battery(stream: bytes, lags: list[int]) -> dict[str, StatResult]:
    bits = stream_bits(stream)
    results = {
        'chi-square': byte_chi_square(stream),
        'monobit': monobit(bits),
        'runs': runs(bits),
    }
    for lag in lags:
        results[f'autocorrelation {lag}'] = autocorrelation(bits, lag)
    return results


def summarize(p_values: list[float]) -> BatchSummary:
    streams = len(p_values)
    passed = sum(p_value >= ALPHA for p_value in p_values)
    # NIST SP 800-22 section 4.2.1: the pass rate may fall three standard deviations below 0.99
    expected = 1 - ALPHA
    lowest_rate = expected - 3 * math.sqrt(expected * ALPHA / streams)
    # section 4.2.2: the p-values themselves should be spread evenly over ten bins
    counts = np.histogram(p_values, bins=10, range=(0.0, 1.0))[0]
    statistic = float(((counts - streams / 10) ** 2 / (streams / 10)).sum())
    return BatchSummary(
        streams=streams,
        passed=passed,
        min_passed=math.ceil(lowest_rate * streams),
        uniformity_p=float(chi2.sf(statistic, 9)),
    )


def quick_configs(label: str, count: int, max_attempts: int) -> list[tuple[bytes, list[Body]]]:
    # candidates are independent draws, so skipping seeds that need more attempts leaves the
    # accepted configs distributed as before; it only cuts the long derivations
    seeding = replace(DEFAULT_SEEDING, max_attempts=max_attempts)
    configs: list[tuple[bytes, list[Body]]] = []
    index = 0
    while len(configs) < count:
        seed = hashlib.shake_256(f'{label} {index}'.encode()).digest(SEED_SIZE)
        index += 1
        try:
            bodies = derive_bodies(seed, EVALUATION_NONCE, seeding, DEFAULT_KEYSTREAM)
        except ValueError:
            continue
        configs.append((seed, bodies))
    return configs


def energy_drift(bodies: list[Body], trajectory: Trajectory) -> float:
    # against the energy at t = 0, so a blow-up during the warm-up still counts
    initial = internal_energy(bodies)
    return float(np.abs((trajectory.energies - initial) / initial).max())


def environment() -> dict[str, str]:
    return {
        'python': platform.python_version(),
        'numpy': np.__version__,
        'rebound': rebound.__version__,
        'platform': f'{platform.system()} {platform.machine()}',
    }


def results_json(report: dict[str, object]) -> str:
    text = json.dumps(report, indent=2)
    # each list of plain values goes on one line, so a results file reads as rows, not a column
    return re.sub(r'\[[^\[\]{}]*\]', lambda match: json.dumps(json.loads(match[0])), text) + '\n'
