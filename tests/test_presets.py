from collections.abc import Callable

import numpy as np
import pytest

from threebody.encounters import min_sampled_pair_distance
from threebody.keystream import state_vectors
from threebody.presets import (
    DEMO_NONCES,
    DEMO_SEEDS,
    FIGURE_EIGHT_PERIOD,
    drifting_orbit,
    figure_eight,
    pythagorean,
)
from threebody.seeding import NONCE_SIZE, SEED_SIZE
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


@pytest.mark.parametrize('preset', [figure_eight, pythagorean, drifting_orbit])
def test_preset_is_planar(preset: Callable[[], list[Body]]) -> None:
    for body in preset():
        assert (body.z, body.vz) == (0.0, 0.0)


@pytest.mark.parametrize('preset', [figure_eight, pythagorean])
def test_preset_runs_stay_exactly_in_the_plane(preset: Callable[[], list[Body]]) -> None:
    trajectory = run(preset(), RunConfig(duration=70.0, sample_interval=0.1))
    assert not trajectory.positions[..., 2].any()
    assert not trajectory.velocities[..., 2].any()
    # so the z and vz slots of every state vector are zero too
    states = state_vectors(trajectory)
    assert not states[:, [2, 5, 8, 11, 14, 17]].any()


def test_pythagorean_starts_at_rest() -> None:
    for body in pythagorean():
        assert (body.vx, body.vy) == (0.0, 0.0)


def test_pythagorean_energy_holds_through_first_close_encounters() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=20.0, sample_interval=0.01))
    # sampled closest approach is about 0.006 at t = 15.83
    assert min_sampled_pair_distance(trajectory) < 0.01
    # measured about 1.5e-10, almost all of it from the t = 15.83 encounter
    assert relative_energy_error(trajectory).max() < 1e-8


def test_demo_keys_are_distinct_and_the_sizes_the_cipher_takes() -> None:
    seeds, nonces = list(DEMO_SEEDS.values()), list(DEMO_NONCES.values())
    assert {len(seed) for seed in seeds} == {SEED_SIZE}
    assert {len(nonce) for nonce in nonces} == {NONCE_SIZE}
    assert len(set(seeds)) == len(seeds) and len(set(nonces)) == len(nonces)
