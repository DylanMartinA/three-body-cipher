from collections.abc import Callable
from dataclasses import dataclass

import ipywidgets as widgets

from threebody.chaos import BodyField
from threebody.plots import figure_png, plot_trajectory
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import Body, RunConfig, Trajectory, run, sample_times

PRESETS: dict[str, Callable[[], list[Body]]] = {
    'figure eight': figure_eight,
    'pythagorean': pythagorean,
}
FIELDS: tuple[BodyField, ...] = ('mass', 'x', 'y', 'vx', 'vy')
# min, max and step, wide enough to hold both presets
SLIDER_RANGES: dict[BodyField, tuple[float, float, float]] = {
    'mass': (0.1, 6.0, 0.01),
    'x': (-3.0, 3.0, 0.01),
    'y': (-3.0, 3.0, 0.01),
    'vx': (-2.0, 2.0, 0.01),
    'vy': (-2.0, 2.0, 0.01),
}
# long enough for the pythagorean escape at about t = 60
CONTROLS_RUN = RunConfig(duration=70.0, sample_interval=0.05)
# sliders make head-on falls easy to set up, and those stall ias15; the closest pass of either
# preset is above 1e-4
MIN_DISTANCE = 1e-5


@dataclass
class SimulationControls:
    preset: widgets.Dropdown
    sliders: list[dict[BodyField, widgets.FloatSlider]]
    status: widgets.Label
    image: widgets.Image
    view: widgets.VBox
    trajectory: Trajectory
    loading_preset: bool = False


def body_slider(field: BodyField, value: float) -> widgets.FloatSlider:
    low, high, step = SLIDER_RANGES[field]
    # off, so a drag reruns once on release, and the slider never sends back a value it rounded
    # to the step on its own
    return widgets.FloatSlider(
        value=value,
        min=low,
        max=high,
        step=step,
        description=field,
        continuous_update=False,
        readout_format='.3f',
    )


def slider_bodies(sliders: list[dict[BodyField, widgets.FloatSlider]]) -> list[Body]:
    return [Body(**{field: body[field].value for field in FIELDS}) for body in sliders]


def run_note(trajectory: Trajectory) -> str:
    if len(trajectory.times) == len(sample_times(CONTROLS_RUN)):
        return ''
    return (
        f'Stopped at t = {trajectory.times[-1]:.2f}: two bodies came within '
        f'{MIN_DISTANCE:.0e} just after, and a pass that close can stall the integrator.'
    )


def recompute(controls: SimulationControls) -> None:
    if controls.loading_preset:
        return
    controls.trajectory = run(slider_bodies(controls.sliders), CONTROLS_RUN, MIN_DISTANCE)
    show_run(controls)


def show_run(controls: SimulationControls) -> None:
    controls.status.value = run_note(controls.trajectory)
    controls.image.value = figure_png(plot_trajectory(controls.trajectory))


def load_preset(controls: SimulationControls) -> None:
    # one rerun for the whole preset instead of one per slider
    controls.loading_preset = True
    for body_sliders, body in zip(controls.sliders, PRESETS[controls.preset.value](), strict=True):
        for field in FIELDS:
            body_sliders[field].value = getattr(body, field)
    controls.loading_preset = False
    recompute(controls)


def simulation_controls(preset: str) -> SimulationControls:
    sliders = [
        {field: body_slider(field, getattr(body, field)) for field in FIELDS}
        for body in PRESETS[preset]()
    ]
    columns = [
        widgets.VBox([widgets.Label(f'body {index + 1}'), *body_sliders.values()])
        for index, body_sliders in enumerate(sliders)
    ]
    dropdown = widgets.Dropdown(options=list(PRESETS), value=preset, description='preset')
    status = widgets.Label()
    image = widgets.Image(format='png')
    controls = SimulationControls(
        preset=dropdown,
        sliders=sliders,
        status=status,
        image=image,
        view=widgets.VBox([dropdown, widgets.HBox(columns), status, image]),
        trajectory=run(slider_bodies(sliders), CONTROLS_RUN, MIN_DISTANCE),
    )
    show_run(controls)
    dropdown.observe(lambda change: load_preset(controls), names='value')
    for body_sliders in sliders:
        for slider in body_sliders.values():
            slider.observe(lambda change: recompute(controls), names='value')
    return controls
