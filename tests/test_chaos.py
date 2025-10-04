import numpy as np
import pytest

from threebody.chaos import perturb, phase_space_separation, run_twins
from threebody.presets import pythagorean
from threebody.simulation import RunConfig, Trajectory


def test_perturb_nudges_one_field_of_one_body() -> None:
    bodies = pythagorean()
    nudged = perturb(bodies, 1, 'vy', 1e-6)
    assert nudged[1].vy == bodies[1].vy + 1e-6
    assert (nudged[1].mass, nudged[1].x, nudged[1].y, nudged[1].vx) == (
        bodies[1].mass,
        bodies[1].x,
        bodies[1].y,
        bodies[1].vx,
    )
    assert nudged[0] == bodies[0]
    assert nudged[2] == bodies[2]


def test_perturb_leaves_input_untouched() -> None:
    bodies = pythagorean()
    perturb(bodies, 0, 'x', 0.5)
    assert bodies == pythagorean()


def test_perturb_returns_a_new_list() -> None:
    bodies = pythagorean()
    assert perturb(bodies, 2, 'mass', 0.0) is not bodies


def test_run_twins_share_a_time_grid() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-6), RunConfig(2.0, 0.1))
    np.testing.assert_array_equal(original.times, nudged.times)
    assert original.positions.shape == nudged.positions.shape


def test_run_twins_start_apart_by_the_nudge() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-6), RunConfig(2.0, 0.1))
    expected = original.positions[0].copy()
    expected[0, 0] = bodies[0].x + 1e-6
    np.testing.assert_array_equal(nudged.positions[0], expected)
    np.testing.assert_array_equal(nudged.velocities[0], original.velocities[0])


def test_phase_space_separation_combines_positions_and_velocities() -> None:
    times = np.array([0.0, 1.0])
    zeros = np.zeros((2, 3, 2))
    first = Trajectory(times=times, positions=zeros, velocities=zeros, energies=np.zeros(2))
    positions = zeros.copy()
    velocities = zeros.copy()
    positions[1, 0] = (3.0, 4.0)
    velocities[1, 2] = (12.0, 0.0)
    second = Trajectory(
        times=times, positions=positions, velocities=velocities, energies=np.zeros(2)
    )
    np.testing.assert_array_equal(phase_space_separation(first, second), [0.0, 13.0])


def test_phase_space_separation_starts_at_the_nudge() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 2, 'vx', 1e-6), RunConfig(1.0, 0.1))
    separation = phase_space_separation(original, nudged)
    assert separation.shape == original.times.shape
    assert separation[0] == pytest.approx(1e-6, rel=1e-9)
