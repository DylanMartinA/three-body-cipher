import numpy as np
import pytest

from threebody import widgets
from threebody.plots import figure_png, plot_orbit_frame
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import (
    Body,
    RunConfig,
    Trajectory,
    relative_energy_error,
    run,
    sample_times,
)
from threebody.widgets import (
    CONTROLS_RUN,
    FIELDS,
    FRAME_STEP,
    MIN_DISTANCE,
    PRESETS,
    SLIDER_RANGES,
    simulation_controls,
    slider_bodies,
)


def counting_runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[Body], float]]:
    calls: list[tuple[list[Body], float]] = []

    def counted(bodies: list[Body], config: RunConfig, min_distance: float = 0.0) -> Trajectory:
        calls.append((bodies, min_distance))
        return run(bodies, config, min_distance)

    monkeypatch.setattr(widgets, 'run', counted)
    return calls


def shows_frame(controls: widgets.SimulationControls, index: int) -> bool:
    return bytes(controls.image.value) == figure_png(plot_orbit_frame(controls.trajectory, index))


@pytest.mark.parametrize('preset', list(PRESETS))
def test_every_preset_fits_inside_the_slider_ranges(preset: str) -> None:
    for body in PRESETS[preset]():
        for field in FIELDS:
            low, high, _ = SLIDER_RANGES[field]
            assert low <= getattr(body, field) <= high


def test_sliders_start_at_the_preset() -> None:
    controls = simulation_controls('pythagorean')
    assert slider_bodies(controls.sliders) == pythagorean()
    assert controls.preset.value == 'pythagorean'


def test_the_first_run_is_the_presets_run_shown_to_its_last_sample() -> None:
    controls = simulation_controls('figure eight')
    expected = run(figure_eight(), CONTROLS_RUN)
    np.testing.assert_array_equal(controls.trajectory.positions, expected.positions)
    last = len(sample_times(CONTROLS_RUN)) - 1
    assert (controls.play.min, controls.play.max, controls.play.value) == (0, last, last)
    assert (controls.frame_slider.max, controls.frame_slider.value) == (last, last)
    assert controls.play.step == FRAME_STEP
    assert shows_frame(controls, last)


def test_the_status_line_reads_out_the_largest_energy_error() -> None:
    controls = simulation_controls('pythagorean')
    largest = relative_energy_error(run(pythagorean(), CONTROLS_RUN)).max()
    assert controls.status.value == f'Largest relative energy error over the run: {largest:.1e}.'


def test_moving_the_play_position_draws_that_frame() -> None:
    controls = simulation_controls('figure eight')
    controls.play.value = 100
    assert shows_frame(controls, 100)


def test_going_back_to_the_start_draws_only_the_starting_positions() -> None:
    # what the play control's stop button does
    controls = simulation_controls('pythagorean')
    controls.play.value = 700
    controls.play.value = 0
    assert shows_frame(controls, 0)


def test_a_rerun_keeps_the_play_position() -> None:
    controls = simulation_controls('figure eight')
    controls.play.value = 300
    controls.sliders[0]['mass'].value = 1.2
    assert controls.play.value == 300
    assert shows_frame(controls, 300)


def test_moving_a_slider_reruns_from_the_new_value() -> None:
    controls = simulation_controls('figure eight')
    first_image = controls.image.value
    controls.sliders[1]['vy'].value = -0.5
    assert controls.trajectory.velocities[0, 1, 1] == -0.5
    assert controls.trajectory.positions[0, 0, 0] == figure_eight()[0].x
    assert controls.image.value != first_image


def test_choosing_a_preset_loads_every_slider_and_reruns_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controls = simulation_controls('figure eight')
    calls = counting_runs(monkeypatch)
    controls.preset.value = 'pythagorean'
    assert slider_bodies(controls.sliders) == pythagorean()
    assert calls == [(pythagorean(), MIN_DISTANCE)]
    np.testing.assert_array_equal(
        controls.trajectory.positions, run(pythagorean(), CONTROLS_RUN).positions
    )


def test_a_head_on_fall_stops_the_run_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    controls = simulation_controls('pythagorean')
    calls = counting_runs(monkeypatch)
    # at rest on one line, so they fall straight into each other
    controls.sliders[2]['x'].value = 0.3
    for body_sliders in controls.sliders:
        body_sliders['y'].value = 0.0
    assert [min_distance for _, min_distance in calls] == [MIN_DISTANCE] * 4
    taken = len(controls.trajectory.times)
    assert 0 < taken < len(sample_times(CONTROLS_RUN))
    assert (controls.play.max, controls.play.value) == (taken - 1, taken - 1)
    assert controls.frame_slider.max == taken - 1
    assert shows_frame(controls, taken - 1)
    largest = relative_energy_error(controls.trajectory).max()
    assert controls.status.value.startswith(
        f'Largest relative energy error over the run: {largest:.1e}. '
        f'Stopped at t = {controls.trajectory.times[-1]:.2f}:'
    )


def test_two_bodies_starting_in_the_same_place_keep_the_last_run_on_screen() -> None:
    controls = simulation_controls('pythagorean')
    controls.sliders[2]['x'].value = 1.0
    last_run = controls.trajectory
    last_image = controls.image.value
    # body 1 starts at (1, 3)
    controls.sliders[2]['y'].value = 3.0
    assert controls.trajectory is last_run
    assert controls.image.value == last_image
    assert controls.play.max == len(last_run.times) - 1
    assert controls.status.value.startswith(f'Two bodies start within {MIN_DISTANCE:.0e}')
    controls.sliders[2]['y'].value = 2.0
    assert controls.trajectory.positions[0, 2, 1] == 2.0
    assert controls.status.value.startswith('Largest relative energy error')
