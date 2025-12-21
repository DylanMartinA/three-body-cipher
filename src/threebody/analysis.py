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
