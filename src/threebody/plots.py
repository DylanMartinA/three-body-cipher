import io

import numpy as np
from matplotlib import colormaps, rc_context
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from mpl_toolkits.mplot3d.axes3d import Axes3D
from numpy.typing import NDArray

from threebody.chaos import LyapunovEstimate
from threebody.config_files import PublicParams
from threebody.keystream import sampling_window
from threebody.seeding import derive_bodies
from threebody.simulation import Trajectory, relative_energy_error, run

# first three slots of a categorical palette checked for colorblind separation
SERIES_COLORS = ('#2a78d6', '#eb6834', '#1baf7a')
# steps of one blue ramp checked as ordinal on white, darkest for the largest nudge
NUDGE_COLORS = ('#104281', '#256abf', '#5598e7', '#86b6ef')
GRID_COLOR = '#e6e6e3'
REFERENCE_COLOR = '#6b6b66'


def figure_png(figure: Figure) -> bytes:
    # a bare Figure saves png through the agg canvas whatever the default backend is
    buffer = io.BytesIO()
    figure.savefig(buffer, format='png')
    return buffer.getvalue()


def style(axes: Axes) -> None:
    axes.grid(color=GRID_COLOR, linewidth=0.5)
    axes.spines[['top', 'right']].set_visible(False)


def styled_axes(figure: Figure) -> Axes:
    axes = figure.add_subplot()
    style(axes)
    return axes


def draw_trajectory(axes: Axes, trajectory: Trajectory) -> None:
    for body, color in enumerate(SERIES_COLORS):
        x = trajectory.positions[:, body, 0]
        y = trajectory.positions[:, body, 1]
        axes.plot(x, y, color=color, linewidth=1.0, label=f'body {body + 1}')
        axes.plot(x[0], y[0], 'o', color=color, markersize=6)
        axes.annotate(str(body + 1), (x[0], y[0]), xytext=(6, 6), textcoords='offset points')
    axes.set_aspect('equal', adjustable='datalim')
    axes.set_xlabel('x')
    axes.set_ylabel('y')


def plot_trajectory(trajectory: Trajectory) -> Figure:
    figure = Figure(layout='constrained')
    draw_trajectory(styled_axes(figure), trajectory)
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def draw_frame(axes: Axes, trajectory: Trajectory, index: int) -> None:
    for body, color in enumerate(SERIES_COLORS):
        x = trajectory.positions[: index + 1, body, 0]
        y = trajectory.positions[: index + 1, body, 1]
        axes.plot(x, y, color=color, linewidth=1.0, label=f'body {body + 1}')
        axes.plot(x[-1], y[-1], 'o', color=color, markersize=6)
        axes.annotate(str(body + 1), (x[-1], y[-1]), xytext=(6, 6), textcoords='offset points')
    axes.set_aspect('equal', adjustable='datalim')
    axes.set_xlabel('x')
    axes.set_ylabel('y')


def plot_orbit_frame(trajectory: Trajectory, index: int) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    # the whole run sets the limits, so they hold still from frame to frame
    axes.update_datalim(trajectory.positions[..., :2].reshape(-1, 2))
    draw_frame(axes, trajectory, index)
    axes.set_title(f't = {trajectory.times[index]:.2f}')
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_twin_frame(
    original: Trajectory, nudged: Trajectory, index: int, nudged_title: str
) -> Figure:
    figure = Figure(figsize=(10, 4.8), layout='constrained')
    panels = figure.subplots(1, 2)
    # both whole runs set the limits of both panels, so they match and hold still; sharing the
    # axes instead would rule out the datalim aspect
    reach = np.concatenate([original.positions, nudged.positions])[..., :2].reshape(-1, 2)
    for axes, trajectory, title in zip(
        panels, (original, nudged), ('original', nudged_title), strict=True
    ):
        style(axes)
        axes.update_datalim(reach)
        draw_frame(axes, trajectory, index)
        axes.set_title(title)
    figure.suptitle(f't = {original.times[index]:.2f}')
    figure.legend(*panels[0].get_legend_handles_labels(), loc='outside right upper', frameon=False)
    return figure


def draw_trajectory_3d(axes: Axes3D, trajectory: Trajectory) -> None:
    for body, color in enumerate(SERIES_COLORS):
        x, y, z = trajectory.positions[:, body].T
        axes.plot(x, y, z, color=color, linewidth=1.0, label=f'body {body + 1}')
        axes.plot(x[:1], y[:1], z[:1], 'o', color=color, markersize=6)
        axes.text(x[0], y[0], z[0], f'  {body + 1}')
    for axis in (axes.xaxis, axes.yaxis, axes.zaxis):
        axis.set_pane_color('white')
        axis.set_major_locator(MaxNLocator(4))
    axes.set_aspect('equal')
    axes.set_xlabel('x')
    axes.set_ylabel('y')
    axes.set_zlabel('z')


def plot_derived_orbits(orbits: dict[str, tuple[bytes, bytes]], params: PublicParams) -> Figure:
    figure = Figure(figsize=(4.5 * len(orbits) + 1.5, 4.5), layout='constrained')
    # 3d axes take their grid style from rcParams when they are made, and ignore grid() arguments
    with rc_context({'grid.color': GRID_COLOR, 'grid.linewidth': 0.5}):
        panels = figure.subplots(1, len(orbits), squeeze=False, subplot_kw={'projection': '3d'})[0]
    for axes, (title, (seed, nonce)) in zip(panels, orbits.items(), strict=True):
        bodies = derive_bodies(seed, nonce, params.seeding, params.keystream)
        # the run the keystream samples, which starts after the warm-up; drawing the warm-up too
        # would add stops, and those change the orbit
        draw_trajectory_3d(axes, run(bodies, sampling_window(params.keystream)))
        axes.set_title(title)
    # every panel has the same three bodies, so one panel's handles cover the legend
    figure.legend(*panels[0].get_legend_handles_labels(), loc='outside right upper', frameon=False)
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


def bit_image(stream: bytes, row_bits: int) -> NDArray[np.uint8]:
    bits = np.unpackbits(np.frombuffer(stream, dtype=np.uint8))
    rows = len(bits) // row_bits
    return bits[: rows * row_bits].reshape(rows, row_bits)


def plot_bit_images(streams: dict[str, tuple[bytes, int]], rows: int) -> Figure:
    figure = Figure(figsize=(10, 4), layout='constrained')
    # panel widths follow the row widths so every bit is drawn as a square
    widths = [row_bits for _, row_bits in streams.values()]
    panels = figure.subplots(1, len(streams), squeeze=False, width_ratios=widths)[0]
    for axes, (title, (stream, row_bits)) in zip(panels, streams.items(), strict=True):
        axes.imshow(bit_image(stream, row_bits)[:rows], cmap='binary', interpolation='nearest')
        axes.set_title(title)
        axes.set_xlabel('bit within row')
    figure.axes[0].set_ylabel('row')
    return figure


def plot_keystream_frame(
    trajectory: Trajectory, stream: bytes, row_bits: int, index: int
) -> Figure:
    figure = Figure(figsize=(10, 4.8), layout='constrained')
    orbit, bits = figure.subplots(1, 2, width_ratios=(3, 2))
    style(orbit)
    orbit.update_datalim(trajectory.positions[..., :2].reshape(-1, 2))
    draw_frame(orbit, trajectory, index)
    orbit.set_title(f't = {trajectory.times[index]:.2f}')
    rows = bit_image(stream, row_bits)
    not_taken = np.broadcast_to(np.arange(len(rows))[:, np.newaxis] > index, rows.shape)
    # rows from samples not taken yet show in the grid color, apart from both bit values
    palette = colormaps['binary'].with_extremes(bad=GRID_COLOR)
    bits.imshow(
        np.ma.masked_array(rows, mask=not_taken),
        cmap=palette,
        vmin=0,
        vmax=1,
        interpolation='nearest',
        aspect='auto',
    )
    bits.set_title('keystream bits')
    bits.set_xlabel('bit within sample')
    bits.set_ylabel('sample')
    figure.legend(*orbit.get_legend_handles_labels(), loc='outside right upper', frameon=False)
    return figure


def plot_byte_histograms(streams: dict[str, bytes]) -> Figure:
    figure = Figure(figsize=(10, 4), layout='constrained')
    for axes, (title, stream) in zip(
        figure.subplots(1, len(streams), sharey=True, squeeze=False)[0],
        streams.items(),
        strict=True,
    ):
        style(axes)
        counts = np.bincount(np.frombuffer(stream, dtype=np.uint8), minlength=256)
        axes.bar(np.arange(256), counts, width=1.0, color=SERIES_COLORS[0])
        axes.axhline(
            len(stream) / 256, color=REFERENCE_COLOR, linestyle='--', linewidth=1.0, label='uniform'
        )
        axes.set_title(title)
        axes.set_xlabel('byte value')
    figure.axes[0].set_ylabel('count')
    figure.axes[0].legend(frameon=False, loc='upper right')
    return figure


def plot_p_value_histograms(p_values: dict[str, dict[str, list[float]]]) -> Figure:
    # one row per run in that run's color, one column per source
    figure = Figure(figsize=(10, 2.8 * len(p_values)), layout='constrained')
    columns = max(len(by_source) for by_source in p_values.values())
    panels = figure.subplots(len(p_values), columns, sharex=True, sharey=True, squeeze=False)
    for row, (label, by_source), color in zip(
        panels, p_values.items(), SERIES_COLORS, strict=False
    ):
        for axes, (source, values) in zip(row, by_source.items(), strict=True):
            style(axes)
            axes.hist(values, bins=10, range=(0.0, 1.0), color=color, rwidth=0.9)
            # the count every bin would hold if the p-values were spread evenly
            axes.axhline(len(values) / 10, color=REFERENCE_COLOR, linewidth=1.0)
            axes.set_title(f'{source}, {label}')
        row[0].set_ylabel('streams')
    for axes in panels[-1]:
        axes.set_xlabel('p-value')
    return figure


def plot_p_value_against_drift(
    drifts: dict[str, list[float]], p_values: dict[str, list[float]], broken_drift: float
) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    for (label, run_drifts), color in zip(drifts.items(), SERIES_COLORS, strict=False):
        axes.scatter(run_drifts, p_values[label], s=16, color=color, label=label)
    axes.axvline(broken_drift, color=REFERENCE_COLOR, linewidth=1.0)
    axes.set_xscale('log')
    axes.set_yscale('log')
    axes.set_xlabel('largest relative energy error')
    axes.set_ylabel('p-value')
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_log_stretch(
    stretches: dict[str, list[float]], broken: dict[str, list[bool]], references: dict[str, float]
) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    for (label, run_stretches), color in zip(stretches.items(), SERIES_COLORS, strict=False):
        order = np.argsort(run_stretches, kind='stable')
        ranks = np.arange(len(run_stretches))
        ordered = np.asarray(run_stretches)[order]
        ordered_broken = np.asarray(broken[label], dtype=np.bool_)[order]
        axes.scatter(
            ranks[~ordered_broken], ordered[~ordered_broken], s=16, color=color, label=label
        )
        if ordered_broken.any():
            axes.scatter(
                ranks[ordered_broken],
                ordered[ordered_broken],
                s=28,
                color=color,
                marker='x',
                label=f'{label}, energy broken',
            )
    right = max(len(run_stretches) for run_stretches in stretches.values()) - 1
    for name, value in references.items():
        axes.axhline(value, color=REFERENCE_COLOR, linewidth=1.0)
        # at the right end, where the sorted points are well above both lines
        axes.annotate(
            name,
            (right, value),
            xytext=(0, 3),
            textcoords='offset points',
            horizontalalignment='right',
        )
    # linear near zero so the runs with no stretch at all still show
    axes.set_yscale('symlog', linthresh=1.0)
    axes.set_ylim(bottom=-0.5)
    axes.set_xlabel('config, sorted by log stretch')
    axes.set_ylabel('log stretch over the window')
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_parting_times(times: dict[str, dict[str, list[float]]]) -> Figure:
    figure = Figure(figsize=(8, 4.8), layout='constrained')
    axes = styled_axes(figure)
    # each nudge gets a column per run, side by side
    width = 0.8 / len(times)
    for slot, ((label, by_nudge), color) in enumerate(
        zip(times.items(), SERIES_COLORS, strict=False)
    ):
        x, y = [], []
        for position, values in enumerate(by_nudge.values()):
            center = position - 0.4 + width * (slot + 0.5)
            # sorted and spread across the column, so equal times stay visible without random jitter
            ordered = np.sort(values)
            x.append(center + np.linspace(-0.35, 0.35, len(ordered)) * width)
            y.append(ordered)
            median = float(np.median(ordered))
            axes.plot(
                [center - 0.45 * width, center + 0.45 * width],
                [median, median],
                color=REFERENCE_COLOR,
            )
        axes.scatter(np.concatenate(x), np.concatenate(y), s=8, color=color, label=label)
    nudges = list(next(iter(times.values())))
    axes.set_xticks(range(len(nudges)), nudges)
    axes.set_xlabel('nudge to x')
    axes.set_ylabel('time the outputs part')
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_failing_tests(bits: list[int], failing: dict[str, list[int]], tests: int) -> Figure:
    figure = Figure(layout='constrained')
    axes = styled_axes(figure)
    for (label, counts), color in zip(failing.items(), SERIES_COLORS, strict=False):
        axes.plot(bits, counts, color=color, linewidth=2.0, marker='o', markersize=5, label=label)
    axes.set_ylim(-0.5, tests + 0.5)
    axes.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes.set_xticks(bits)
    axes.set_xlabel('fraction bits')
    axes.set_ylabel(f'tests failed, of {tests}')
    figure.legend(loc='outside right upper', frameon=False)
    return figure


def plot_throughput(rates: dict[str, dict[str, float]]) -> Figure:
    names = list(next(iter(rates.values())))
    figure = Figure(figsize=(7, 1.0 + 0.35 * len(names) * len(rates)), layout='constrained')
    axes = styled_axes(figure)
    # each source gets a bar per run, side by side
    height = 0.7 / len(rates)
    for slot, ((label, run_rates), color) in enumerate(
        zip(rates.items(), SERIES_COLORS, strict=False)
    ):
        positions = np.arange(len(names)) - 0.35 + height * (slot + 0.5)
        widths = [run_rates[name] for name in names]
        axes.barh(positions, widths, height=0.9 * height, color=color, label=label)
    axes.set_yticks(range(len(names)), names)
    axes.invert_yaxis()
    axes.set_xscale('log')
    axes.set_xlabel('keystream bytes per second')
    # one run needs no key
    if len(rates) > 1:
        figure.legend(loc='outside right upper', frameon=False)
    return figure
