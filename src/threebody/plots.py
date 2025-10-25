import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from numpy.typing import NDArray

from threebody.chaos import LyapunovEstimate
from threebody.simulation import Trajectory, relative_energy_error

# first three slots of a categorical palette checked for colorblind separation
SERIES_COLORS = ('#2a78d6', '#eb6834', '#1baf7a')
# steps of one blue ramp checked as ordinal on white, darkest for the largest nudge
NUDGE_COLORS = ('#104281', '#256abf', '#5598e7', '#86b6ef')
GRID_COLOR = '#e6e6e3'


def styled_axes(figure: Figure) -> Axes:
    axes = figure.add_subplot()
    axes.grid(color=GRID_COLOR, linewidth=0.5)
    axes.spines[['top', 'right']].set_visible(False)
    return axes


def plot_trajectory(trajectory: Trajectory) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    for body, color in enumerate(SERIES_COLORS):
        x = trajectory.positions[:, body, 0]
        y = trajectory.positions[:, body, 1]
        axes.plot(x, y, color=color, linewidth=1.0, label=f'body {body + 1}')
        axes.plot(x[0], y[0], 'o', color=color, markersize=6)
        axes.annotate(str(body + 1), (x[0], y[0]), xytext=(6, 6), textcoords='offset points')
    axes.set_aspect('equal', adjustable='datalim')
    axes.set_xlabel('x')
    axes.set_ylabel('y')
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_energy_error(trajectory: Trajectory) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    axes.plot(
        trajectory.times, relative_energy_error(trajectory), color=SERIES_COLORS[0], linewidth=1.0
    )
    # the first sample is exactly zero, mask it instead of clipping it to the bottom of the axis
    axes.set_yscale('log', nonpositive='mask')
    axes.set_xlabel('time')
    axes.set_ylabel('relative energy error')
    return figure


def plot_separation(times: NDArray[np.float64], separation: NDArray[np.float64]) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    axes.plot(times, separation, color=SERIES_COLORS[0], linewidth=1.0)
    axes.set_yscale('log')
    axes.set_xlabel('time')
    axes.set_ylabel('phase space separation')
    return figure


def plot_separation_sweep(
    times: NDArray[np.float64], separations: dict[float, NDArray[np.float64]]
) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    for nudge, color in zip(sorted(separations, reverse=True), NUDGE_COLORS, strict=True):
        axes.plot(times, separations[nudge], color=color, linewidth=1.0, label=f'{nudge:.0e}')
    axes.set_yscale('log')
    axes.set_xlabel('time')
    axes.set_ylabel('phase space separation')
    figure.legend(title='nudge', loc='outside right upper', frameon=False)
    return figure


def plot_lyapunov(estimate: LyapunovEstimate) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    axes.axhline(0.0, color=GRID_COLOR, linewidth=1.0)
    axes.plot(estimate.times, estimate.exponents, color=SERIES_COLORS[0], linewidth=1.0)
    axes.set_xlabel('time')
    axes.set_ylabel('finite time lyapunov estimate')
    return figure
