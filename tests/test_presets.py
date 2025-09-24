import itertools
from collections.abc import Callable

import numpy as np
import pytest

from threebody.presets import FIGURE_EIGHT_PERIOD, figure_eight, pythagorean
from threebody.simulation import Body, RunConfig, relative_energy_error, run


@pytest.mark.parametrize('preset', [figure_eight, pythagorean])
def test_preset_has_center_of_mass_at_rest_at_origin(preset: Callable[[], list[Body]]) -> None:
    bodies = preset()
    total_mass = sum(body.mass for body in bodies)
    center_x = sum(body.mass * body.x for body in bodies) / total_mass
    center_y = sum(body.mass * body.y for body in bodies) / total_mass
    momentum_x = sum(body.mass * body.vx for body in bodies)
    momentum_y = sum(body.mass * body.vy for body in bodies)
    assert (center_x, center_y) == pytest.approx((0.0, 0.0), abs=1e-12)
    assert (momentum_x, momentum_y) == pytest.approx((0.0, 0.0), abs=1e-12)


def test_figure_eight_returns_to_start_after_one_period() -> None:
    one_period = RunConfig(duration=FIGURE_EIGHT_PERIOD, sample_interval=FIGURE_EIGHT_PERIOD)
    trajectory = run(figure_eight(), one_period)
    assert trajectory.times[-1] == FIGURE_EIGHT_PERIOD
    # measured about 3e-8
    np.testing.assert_allclose(trajectory.positions[-1], trajectory.positions[0], atol=1e-6)


def test_pythagorean_starts_at_rest() -> None:
    for body in pythagorean():
        assert (body.vx, body.vy) == (0.0, 0.0)


def test_pythagorean_energy_holds_through_first_close_encounters() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=20.0, sample_interval=0.01))
    positions = trajectory.positions
    closest = min(
        np.linalg.norm(positions[:, first] - positions[:, second], axis=1).min()
        for first, second in itertools.combinations(range(3), 2)
    )
    # sampled closest approach is about 0.006 at t = 15.83
    assert closest < 0.01
    # measured about 1.5e-10, almost all of it from the t = 15.83 encounter
    assert relative_energy_error(trajectory).max() < 1e-8
