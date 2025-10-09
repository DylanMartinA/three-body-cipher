import math

import numpy as np
import pytest

from threebody.chaos import lyapunov_estimate, perturb, phase_space_separation, run_twins
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import Body, RunConfig, Trajectory

SAME_RUN = RunConfig(duration=70.0, sample_interval=0.1)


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


def peak_separation_growth(bodies: list[Body]) -> float:
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-8), SAME_RUN)
    separation = phase_space_separation(original, nudged)
    return float(separation.max() / separation[0])


def test_identical_runs_have_exactly_zero_separation() -> None:
    bodies = pythagorean()
    first, second = run_twins(bodies, bodies, SAME_RUN)
    assert not phase_space_separation(first, second).any()


def test_pythagorean_separation_grows_by_orders_of_magnitude() -> None:
    # measured about 1e9 by t = 70
    assert peak_separation_growth(pythagorean()) > 1e7


def test_figure_eight_separation_stays_small() -> None:
    # measured about 460, roughly linear in time
    assert peak_separation_growth(figure_eight()) < 1e4


def test_lyapunov_estimate_reports_one_value_per_renormalization() -> None:
    estimate = lyapunov_estimate(pythagorean(), RunConfig(2.0, 0.1), 1e-7)
    np.testing.assert_allclose(estimate.times, np.arange(1, 21) * 0.1)
    assert estimate.exponents.shape == estimate.times.shape


def test_lyapunov_estimate_first_interval_matches_twin_runs() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-7), RunConfig(0.1, 0.1))
    stretch = phase_space_separation(original, nudged)[1] / 1e-7
    estimate = lyapunov_estimate(bodies, RunConfig(0.1, 0.1), 1e-7)
    assert estimate.exponents[0] == pytest.approx(math.log(stretch) / 0.1, rel=1e-12)
