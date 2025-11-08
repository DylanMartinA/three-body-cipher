from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from threebody.encounters import pair_distances
from threebody.simulation import Trajectory

INT64_LIMIT = 2.0**63


@dataclass(frozen=True)
class KeystreamConfig:
    fraction_bits: int


def state_vectors(trajectory: Trajectory) -> NDArray[np.float64]:
    # x1 y1 x2 y2 x3 y3, the velocities in the same order, then distances 12, 13, 23
    samples = len(trajectory.times)
    return np.concatenate(
        [
            trajectory.positions.reshape(samples, -1),
            trajectory.velocities.reshape(samples, -1),
            pair_distances(trajectory),
        ],
        axis=1,
        dtype=np.float64,
    )


def quantize(states: NDArray[np.float64], config: KeystreamConfig) -> NDArray[np.int64]:
    # ldexp and floor have no rounding error in float64, so this is reproducible bit for bit
    scaled = np.floor(np.ldexp(states, config.fraction_bits))
    # raise instead of wrapping or clipping, either of which would quietly change the keystream
    if not np.all(np.abs(scaled) < INT64_LIMIT):
        raise ValueError(f'state value outside int64 at {config.fraction_bits} fraction bits')
    return scaled.astype(np.int64)


def pack(quantized: NDArray[np.int64]) -> list[bytes]:
    little_endian = quantized.astype('<i8')
    return [sample.tobytes() for sample in little_endian]
