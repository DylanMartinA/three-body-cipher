import numpy as np
import pytest

from threebody.encounters import (
    Encounter,
    encounter_log,
    escape_flags,
    first_escape,
    min_pair_distance_at_samples,
    min_sampled_pair_distance,
    pair_distances,
)
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import RunConfig, Trajectory, run

ESCAPE_DISTANCE = 5.0
TO_ESCAPE = RunConfig(duration=70.0, sample_interval=0.1)


Vector = tuple[float, float, float]


def moving_trajectory(positions: list[list[Vector]], velocities: list[list[Vector]]) -> Trajectory:
    position_array = np.array(positions, dtype=np.float64)
    samples = len(positions)
    return Trajectory(
        times=np.arange(samples, dtype=np.float64),
        positions=position_array,
        velocities=np.array(velocities, dtype=np.float64),
        energies=np.zeros(samples),
    )


def still_trajectory(positions: list[list[Vector]]) -> Trajectory:
    return moving_trajectory(positions, [[(0.0, 0.0, 0.0)] * 3] * len(positions))


def test_pair_distances_cover_each_pair_at_each_sample() -> None:
    trajectory = still_trajectory([[(0.0, 0.0, 0.0), (3.0, 4.0, 0.0), (0.0, 1.0, 0.0)]])
    np.testing.assert_allclose(pair_distances(trajectory), [[5.0, 1.0, np.hypot(3.0, 3.0)]])


def test_pair_distances_count_the_z_offset() -> None:
    trajectory = still_trajectory([[(0.0, 0.0, 0.0), (0.0, 3.0, 4.0), (2.0, 3.0, 4.0)]])
    np.testing.assert_allclose(pair_distances(trajectory), [[5.0, np.sqrt(29.0), 2.0]])


def test_min_pair_distance_at_samples_takes_the_closest_pair() -> None:
    trajectory = still_trajectory(
        [
            [(0.0, 0.0, 0.0), (3.0, 4.0, 0.0), (0.0, 1.0, 0.0)],
            [(0.0, 0.0, 0.0), (0.0, 0.0, 0.5), (2.0, 0.0, 0.0)],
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


def test_pythagorean_flags_the_lightest_body_escaping() -> None:
    bodies = pythagorean()
    trajectory = run(bodies, TO_ESCAPE)
    escape = first_escape(bodies, trajectory, ESCAPE_DISTANCE)
    assert escape is not None
    body, time = escape
    # measured: body 0, mass 3, first flagged at t = 60.7
    assert body == 0
    assert time == pytest.approx(60.7, abs=0.5)


def test_pythagorean_escape_stays_flagged_and_the_binary_never_is() -> None:
    bodies = pythagorean()
    flags = escape_flags(bodies, run(bodies, TO_ESCAPE), ESCAPE_DISTANCE)
    onset = flags[:, 0].argmax()
    assert flags[onset:, 0].all()
    assert not flags[:, 1:].any()


@pytest.mark.parametrize(('direction', 'flagged'), [(1.0, True), (-1.0, False)], ids=['out', 'in'])
def test_a_body_leaving_along_z_is_flagged_and_one_falling_back_is_not(
    direction: float, flagged: bool
) -> None:
    bodies = pythagorean()
    # bodies 2 and 3 a bound pair in the plane, body 1 far above it and moving along z
    trajectory = moving_trajectory(
        [[(0.0, 0.0, 10.0), (-0.5, 0.0, 0.0), (0.5, 0.0, 0.0)]],
        [[(0.0, 0.0, 3.0 * direction), (0.0, -0.5, 0.0), (0.0, 0.5, 0.0)]],
    )
    np.testing.assert_array_equal(
        escape_flags(bodies, trajectory, ESCAPE_DISTANCE), [[flagged, False, False]]
    )


def test_figure_eight_never_flags_an_escape() -> None:
    bodies = figure_eight()
    trajectory = run(bodies, TO_ESCAPE)
    assert not escape_flags(bodies, trajectory, ESCAPE_DISTANCE).any()
    assert first_escape(bodies, trajectory, ESCAPE_DISTANCE) is None


def test_encounter_log_merges_consecutive_samples_into_one_encounter() -> None:
    body_one_x = [5.0, 0.5, 0.25, 0.75, 5.0, 9.5, 5.0]
    trajectory = still_trajectory(
        [[(0.0, 0.0, 0.0), (x, 0.0, 0.0), (10.0, 0.0, 0.0)] for x in body_one_x]
    )
    log = encounter_log(trajectory, threshold=1.0)
    assert log == [
        Encounter(time=2.0, pair=(0, 1), min_sampled_distance=0.25),
        Encounter(time=5.0, pair=(1, 2), min_sampled_distance=0.5),
    ]


def test_pythagorean_log_has_the_three_deep_encounters() -> None:
    log = encounter_log(run(pythagorean(), RunConfig(20.0, 0.01)), threshold=0.05)
    assert [encounter.pair for encounter in log] == [(1, 2)] * 3
    np.testing.assert_allclose([encounter.time for encounter in log], [1.88, 8.76, 15.83])


def test_figure_eight_log_is_empty() -> None:
    # closest sampled pair distance measured at 0.69
    assert encounter_log(run(figure_eight(), RunConfig(20.0, 0.01)), threshold=0.1) == []
