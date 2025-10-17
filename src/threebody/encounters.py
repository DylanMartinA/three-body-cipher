import numpy as np
from numpy.typing import NDArray

from threebody.simulation import Trajectory

PAIRS = ((0, 1), (0, 2), (1, 2))


def pair_distances(trajectory: Trajectory) -> NDArray[np.float64]:
    positions = trajectory.positions
    return np.stack(
        [
            np.linalg.norm(positions[:, first] - positions[:, second], axis=1)
            for first, second in PAIRS
        ],
        axis=1,
    )


def min_pair_distance_at_samples(trajectory: Trajectory) -> NDArray[np.float64]:
    return pair_distances(trajectory).min(axis=1)


def min_sampled_pair_distance(trajectory: Trajectory) -> float:
    return float(min_pair_distance_at_samples(trajectory).min())
