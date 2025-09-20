import io

import numpy as np
from matplotlib.figure import Figure

from threebody.plots import plot_trajectory
from threebody.presets import figure_eight
from threebody.simulation import run


def render_png(figure: Figure) -> bytes:
    # a bare Figure saves png through the agg canvas whatever the default backend is
    buffer = io.BytesIO()
    figure.savefig(buffer, format='png')
    return buffer.getvalue()


def test_plot_trajectory_draws_a_path_per_body() -> None:
    trajectory = run(figure_eight(), duration=1.0, sample_interval=0.1)
    figure = plot_trajectory(trajectory)
    (axes,) = figure.axes
    paths = [line for line in axes.get_lines() if str(line.get_label()).startswith('body')]
    assert len(paths) == 3
    for body, path in enumerate(paths):
        np.testing.assert_array_equal(path.get_xydata(), trajectory.positions[:, body])


def test_plot_trajectory_renders_with_agg() -> None:
    trajectory = run(figure_eight(), duration=1.0, sample_interval=0.1)
    assert render_png(plot_trajectory(trajectory)).startswith(b'\x89PNG')
