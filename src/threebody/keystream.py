import numpy as np
from numpy.typing import NDArray

from threebody.encounters import pair_distances
from threebody.simulation import Trajectory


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
