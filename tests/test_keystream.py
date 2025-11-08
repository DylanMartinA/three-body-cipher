import numpy as np

from threebody.keystream import state_vectors
from threebody.presets import pythagorean
from threebody.simulation import RunConfig, Trajectory, run


def test_state_vector_order_is_positions_then_velocities_then_distances() -> None:
    trajectory = Trajectory(
        times=np.array([0.0]),
        positions=np.array([[(0.0, 0.0), (3.0, 4.0), (0.0, 1.0)]]),
        velocities=np.array([[(1.0, 2.0), (3.0, 4.0), (5.0, 6.0)]]),
        energies=np.array([0.0]),
    )
    expected = [0, 0, 3, 4, 0, 1, 1, 2, 3, 4, 5, 6, 5, 1, np.hypot(3.0, 3.0)]
    np.testing.assert_array_equal(state_vectors(trajectory), [expected])


def test_state_vectors_have_one_row_of_fifteen_per_sample() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=1.0, sample_interval=0.1, warmup=1.0))
    states = state_vectors(trajectory)
    assert states.shape == (11, 15)
    assert states.dtype == np.float64
