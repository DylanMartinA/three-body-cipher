import numpy as np

from threebody.encounters import (
    min_pair_distance_at_samples,
    min_sampled_pair_distance,
    pair_distances,
)
from threebody.presets import pythagorean
from threebody.simulation import RunConfig, Trajectory, run


def still_trajectory(positions: list[list[tuple[float, float]]]) -> Trajectory:
    position_array = np.array(positions, dtype=np.float64)
    samples = len(positions)
    return Trajectory(
        times=np.arange(samples, dtype=np.float64),
        positions=position_array,
        velocities=np.zeros_like(position_array),
        energies=np.zeros(samples),
    )


def test_pair_distances_cover_each_pair_at_each_sample() -> None:
    trajectory = still_trajectory([[(0.0, 0.0), (3.0, 4.0), (0.0, 1.0)]])
    np.testing.assert_allclose(pair_distances(trajectory), [[5.0, 1.0, np.hypot(3.0, 3.0)]])


def test_min_pair_distance_at_samples_takes_the_closest_pair() -> None:
    trajectory = still_trajectory(
        [
            [(0.0, 0.0), (3.0, 4.0), (0.0, 1.0)],
            [(0.0, 0.0), (0.0, 0.5), (2.0, 0.0)],
        ]
    )
    np.testing.assert_allclose(min_pair_distance_at_samples(trajectory), [1.0, 0.5])
    assert min_sampled_pair_distance(trajectory) == 0.5


def test_sampled_minimum_depends_on_the_sample_grid() -> None:
    coarse = run(pythagorean(), RunConfig(duration=20.0, sample_interval=0.1))
    fine = run(pythagorean(), RunConfig(duration=20.0, sample_interval=0.01))
    # measured 0.061 and 0.006, the true closest approach is about 4e-4 at t = 15.83
    assert min_sampled_pair_distance(coarse) > 0.05
    assert min_sampled_pair_distance(fine) < 0.01
