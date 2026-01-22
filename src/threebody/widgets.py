import socket
from collections.abc import Callable
from dataclasses import dataclass

import ipywidgets as widgets
import numpy as np
import rebound
from numpy.typing import NDArray

from threebody.chaos import BodyField, perturb, phase_space_separation
from threebody.plots import figure_png, plot_twin_frame
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import (
    Body,
    RunConfig,
    Trajectory,
    build_simulation,
    first_samples,
    relative_energy_error,
    run,
    sample_times,
)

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
# a two panel frame takes about 140 ms to draw here, and frames sent faster than they draw queue
# up and keep playing after pause
PLAY_INTERVAL = 250
# 0.25 time units a frame
FRAME_STEP = 5
# a velocity, since nudging the figure eight's positions or masses by 1e-14 or 1e-15 stalls ias15
# at t = 0
NUDGED_FIELD: BodyField = 'vx'
DEFAULT_NUDGE = 1e-8


@dataclass
class SimulationControls:
    preset: widgets.Dropdown
    sliders: list[dict[BodyField, widgets.FloatSlider]]
    nudge: widgets.FloatLogSlider
    play: widgets.Play
    frame_slider: widgets.IntSlider
    status: widgets.Label
    separation_readout: widgets.Label
    image: widgets.Image
    view: widgets.VBox
    bodies: list[Body]
    original: Trajectory
    nudged: Trajectory
    separation: NDArray[np.float64]
    viewer: rebound.Simulation | None = None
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


def twin_runs(bodies: list[Body], nudge: float) -> tuple[Trajectory, Trajectory]:
    nudged = perturb(bodies, 0, NUDGED_FIELD, nudge)
    return run(bodies, CONTROLS_RUN, MIN_DISTANCE), run(nudged, CONTROLS_RUN, MIN_DISTANCE)


def twin_separation(original: Trajectory, nudged: Trajectory) -> NDArray[np.float64]:
    shared = min(len(original.times), len(nudged.times))
    return phase_space_separation(first_samples(original, shared), first_samples(nudged, shared))


def nudged_title(nudge: float) -> str:
    return f'body 1 {NUDGED_FIELD} nudged by {nudge:.0e}'


def run_note(original: Trajectory, nudged: Trajectory) -> str:
    original_error, nudged_error = (
        float(relative_energy_error(trajectory).max()) for trajectory in (original, nudged)
    )
    note = (
        f'Largest relative energy error: {original_error:.1e} in the original, '
        f'{nudged_error:.1e} in the nudged copy.'
    )
    shared = min(len(original.times), len(nudged.times))
    if shared == len(sample_times(CONTROLS_RUN)):
        return note
    stopped = ' and '.join(
        name
        for name, trajectory in (('the original', original), ('the nudged copy', nudged))
        if len(trajectory.times) == shared
    )
    return (
        f'{note} Stopped at t = {original.times[shared - 1]:.2f}: two bodies in {stopped} came '
        f'within {MIN_DISTANCE:.0e} just after, and a pass that close can stall the integrator.'
    )


def recompute(controls: SimulationControls) -> None:
    if controls.loading_preset:
        return
    bodies = slider_bodies(controls.sliders)
    original, nudged = twin_runs(bodies, controls.nudge.value)
    if len(original.times) == 0:
        controls.status.value = (
            f'Two bodies start within {MIN_DISTANCE:.0e} of each other, so there is nothing to '
            'run. The plot still shows the last run.'
        )
        return
    controls.bodies = bodies
    controls.original = original
    controls.nudged = nudged
    show_run(controls)


def show_run(controls: SimulationControls) -> None:
    controls.separation = twin_separation(controls.original, controls.nudged)
    last = len(controls.separation) - 1
    # a shorter run pulls the play position back to its last sample
    controls.play.max = last
    controls.frame_slider.max = last
    controls.status.value = run_note(controls.original, controls.nudged)
    show_frame(controls)


def show_frame(controls: SimulationControls) -> None:
    index = controls.play.value
    frame = plot_twin_frame(
        controls.original, controls.nudged, index, nudged_title(controls.nudge.value)
    )
    controls.image.value = figure_png(frame)
    controls.separation_readout.value = (
        f'Phase space separation at t = {controls.original.times[index]:.2f}: '
        f'{controls.separation[index]:.2e}'
    )
    if controls.viewer is not None:
        show_sample(controls.viewer, controls.bodies, controls.original, index)


def show_sample(
    viewer: rebound.Simulation, bodies: list[Body], trajectory: Trajectory, index: int
) -> None:
    # the viewer serves whatever state the simulation holds, so this shows without integrating
    viewer.t = float(trajectory.times[index])
    for particle, body, (x, y), (vx, vy) in zip(
        viewer.particles,
        bodies,
        trajectory.positions[index],
        trajectory.velocities[index],
        strict=True,
    ):
        particle.m = body.mass
        particle.x, particle.y = float(x), float(y)
        particle.vx, particle.vy = float(vx), float(vy)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return int(probe.getsockname()[1])


def start_viewer(controls: SimulationControls) -> rebound.Simulation:
    viewer = build_simulation(controls.bodies)
    show_sample(viewer, controls.bodies, controls.original, controls.play.value)
    # a fresh port each time, so running the cell again never meets a server still running
    viewer.start_server(port=free_port())
    controls.viewer = viewer
    return viewer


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
    nudge = widgets.FloatLogSlider(
        value=DEFAULT_NUDGE,
        base=10,
        min=-15,
        max=-1,
        step=1,
        description='nudge',
        readout_format='.0e',
        continuous_update=False,
    )
    bodies = slider_bodies(sliders)
    original, nudged = twin_runs(bodies, DEFAULT_NUDGE)
    separation = twin_separation(original, nudged)
    last = len(separation) - 1
    # the play control steps in the browser, so its own stop button resets; a reset sent from
    # here could land before steps the browser had already sent
    play = widgets.Play(
        value=last,
        min=0,
        max=last,
        step=FRAME_STEP,
        interval=PLAY_INTERVAL,
        show_repeat=False,
    )
    frame_slider = widgets.IntSlider(value=last, min=0, max=last, description='sample')
    widgets.jslink((play, 'value'), (frame_slider, 'value'))
    status = widgets.Label()
    separation_readout = widgets.Label()
    image = widgets.Image(format='png')
    controls = SimulationControls(
        preset=dropdown,
        sliders=sliders,
        nudge=nudge,
        play=play,
        frame_slider=frame_slider,
        status=status,
        separation_readout=separation_readout,
        image=image,
        view=widgets.VBox(
            [
                widgets.HBox([dropdown, nudge]),
                widgets.HBox(columns),
                widgets.HBox([play, frame_slider]),
                status,
                separation_readout,
                image,
            ]
        ),
        bodies=bodies,
        original=original,
        nudged=nudged,
        separation=separation,
    )
    show_run(controls)
    dropdown.observe(lambda change: load_preset(controls), names='value')
    nudge.observe(lambda change: recompute(controls), names='value')
    play.observe(lambda change: show_frame(controls), names='value')
    for body_sliders in sliders:
        for slider in body_sliders.values():
            slider.observe(lambda change: recompute(controls), names='value')
    return controls
