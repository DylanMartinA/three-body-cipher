from matplotlib.figure import Figure

from threebody.simulation import Trajectory, relative_energy_error

# first three slots of a categorical palette checked for colorblind separation
SERIES_COLORS = ('#2a78d6', '#eb6834', '#1baf7a')
GRID_COLOR = '#e6e6e3'


def plot_trajectory(trajectory: Trajectory) -> Figure:
    figure = Figure(layout='constrained')
    axes = figure.add_subplot()
    for body, color in enumerate(SERIES_COLORS):
        x = trajectory.positions[:, body, 0]
        y = trajectory.positions[:, body, 1]
        axes.plot(x, y, color=color, linewidth=1.0, label=f'body {body + 1}')
        axes.plot(x[0], y[0], 'o', color=color, markersize=6)
        axes.annotate(str(body + 1), (x[0], y[0]), xytext=(6, 6), textcoords='offset points')
    axes.set_aspect('equal', adjustable='datalim')
    axes.set_xlabel('x')
    axes.set_ylabel('y')
    axes.grid(color=GRID_COLOR, linewidth=0.5)
    axes.spines[['top', 'right']].set_visible(False)
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_energy_error(trajectory: Trajectory) -> Figure:
    figure = Figure(layout='constrained')
    axes = figure.add_subplot()
    axes.plot(
        trajectory.times, relative_energy_error(trajectory), color=SERIES_COLORS[0], linewidth=1.0
    )
    # the first sample is exactly zero, mask it instead of clipping it to the bottom of the axis
    axes.set_yscale('log', nonpositive='mask')
    axes.set_xlabel('time')
    axes.set_ylabel('relative energy error')
    axes.grid(color=GRID_COLOR, linewidth=0.5)
    axes.spines[['top', 'right']].set_visible(False)
    return figure
