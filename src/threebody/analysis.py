import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import chi2


@dataclass(frozen=True)
class StatResult:
    statistic: float
    p_value: float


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
