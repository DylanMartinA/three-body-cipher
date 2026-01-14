import numpy as np
import pytest

from threebody import widgets
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import Body, RunConfig, Trajectory, run, sample_times
from threebody.widgets import (
    CONTROLS_RUN,
    FIELDS,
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


def test_the_first_run_is_the_presets_run() -> None:
    controls = simulation_controls('figure eight')
    expected = run(figure_eight(), CONTROLS_RUN)
    np.testing.assert_array_equal(controls.trajectory.positions, expected.positions)
    assert bytes(controls.image.value).startswith(b'\x89PNG')
    assert controls.status.value == ''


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
    assert controls.status.value.startswith(f'Stopped at t = {controls.trajectory.times[-1]:.2f}')
