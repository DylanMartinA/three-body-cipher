import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib import rc_context
from matplotlib.axes import Axes
from matplotlib.axis import Axis
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator
from numpy.typing import NDArray

from threebody.chaos import lyapunov_estimate, perturb, phase_space_separation, run_twins
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import RunConfig, run

ROOT = Path(__file__).resolve().parent.parent
FIGURES = ROOT / 'web' / 'public' / 'figures'
RESULTS = ROOT / 'results'

# the page's tokens from web/src/style.css. Only the bodies get saturated colors on the page, so
# the figures stay in its grays
BACKGROUND = '#0b0c0e'
TEXT = '#ebe9e4'
MUTED = '#9b9ea4'
LINE = '#2c2f36'
GRID = '#1e2126'
SMALL = 11
MEDIUM = 13
# numbers in monospace, as on the page
MONOSPACE = 'DejaVu Sans Mono'
# the article column is 582px wide; at 72 dpi a point is a css pixel, so saving at twice that
# draws the text at the page's sizes on a 2x screen
COLUMN = 582 / 72
DPI = 144
PAGE_STYLE = {
    'figure.facecolor': BACKGROUND,
    'axes.facecolor': BACKGROUND,
    'savefig.facecolor': BACKGROUND,
    'axes.edgecolor': LINE,
    'axes.labelcolor': MUTED,
    'axes.labelsize': SMALL,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'axes.grid': True,
    'grid.color': GRID,
    'grid.linewidth': 0.75,
    'xtick.color': LINE,
    'ytick.color': LINE,
    'xtick.labelcolor': MUTED,
    'ytick.labelcolor': MUTED,
    'xtick.labelsize': SMALL,
    'ytick.labelsize': SMALL,
    'font.family': 'DejaVu Sans',
    'font.size': MEDIUM,
    'text.color': TEXT,
    'lines.linewidth': 1.25,
}

PRESET_LINES = (
    (pythagorean, 'Pythagorean', TEXT),
    (figure_eight, 'Figure eight', MUTED),
)
# offset in points, then horizontal and vertical alignment
LABEL_SIDES = {
    'above': ((0, 6), 'right', 'bottom'),
    'below': ((0, -6), 'center', 'top'),
    'left': ((-6, 0), 'right', 'center'),
    'right': ((6, 0), 'left', 'center'),
}
NUDGE = 1e-8
NUDGE_SIZES = (1e-4, 1e-7, 1e-10, 1e-13)
SHADOW_SEPARATION = 1e-7
# the window the derivation samples, t = 10 to 60
WINDOW_LENGTH = 50.0


def power_label(value: float, _position: float) -> str:
    power = round(math.log10(value))
    return f'{10**power:g}' if -2 <= power <= 2 else f'1e{power}'


def numbers_monospace(axes: Axes) -> None:
    axes.tick_params(labelfontfamily=MONOSPACE)


def log_axis(axis: Axis, every: int = 1) -> None:
    axis.set_major_locator(LogLocator(base=10.0**every))
    axis.set_major_formatter(FuncFormatter(power_label))
    axis.set_minor_locator(NullLocator())


def page_figure(height: float) -> Figure:
    return Figure(figsize=(COLUMN, height / 72), layout='constrained')


def label(axes: Axes, text: str, at: tuple[float, float], color: str, side: str) -> None:
    offset, horizontal, vertical = LABEL_SIDES[side]
    axes.annotate(
        text,
        at,
        xytext=offset,
        textcoords='offset points',
        horizontalalignment=horizontal,
        verticalalignment=vertical,
        color=color,
        fontsize=SMALL,
    )


def separation_figure() -> Figure:
    config = RunConfig(duration=100.0, sample_interval=0.01)
    figure = page_figure(300)
    axes = figure.add_subplot()
    for preset, name, color in PRESET_LINES:
        bodies = preset()
        original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', NUDGE), config)
        separation = phase_space_separation(original, nudged)
        axes.plot(original.times, separation, color=color)
        # above the curve's peaks over the last stretch, so the label stays clear of it
        late = separation[original.times >= 90.0]
        label(axes, name, (100.0, float(late.max())), color, 'above')
    axes.set_yscale('log')
    log_axis(axes.yaxis, every=2)
    axes.set_xlim(0, 100)
    axes.set_xlabel('time')
    axes.set_ylabel('separation of the twin runs')
    numbers_monospace(axes)
    return figure


def nudge_sweep_figure() -> Figure:
    config = RunConfig(duration=100.0, sample_interval=0.01)
    reference = run(pythagorean(), config)
    figure = page_figure(320)
    axes = figure.add_subplot()
    # off-white for the largest nudge down to the darkest gray that still reads on the background
    shades = (TEXT, '#c3c4c6', MUTED, '#6f7278')
    for size, shade in zip(NUDGE_SIZES, shades, strict=True):
        nudged = run(perturb(pythagorean(), 0, 'x', size), config)
        separation = phase_space_separation(reference, nudged)
        axes.plot(reference.times, separation, color=shade, label=power_label(size, 0.0))
    axes.legend(
        loc='lower right',
        frameon=False,
        title='nudge',
        title_fontsize=SMALL,
        prop={'family': MONOSPACE, 'size': SMALL},
        labelcolor=MUTED,
    ).get_title().set_color(MUTED)
    axes.set_yscale('log')
    log_axis(axes.yaxis, every=2)
    axes.set_xlim(0, 100)
    axes.set_xlabel('time')
    axes.set_ylabel('separation from the unnudged run')
    numbers_monospace(axes)
    return figure


def lyapunov_figure() -> Figure:
    config = RunConfig(duration=100.0, sample_interval=0.1)
    figure = page_figure(300)
    axes = figure.add_subplot()
    for preset, name, color in PRESET_LINES:
        estimate = lyapunov_estimate(preset(), config, SHADOW_SEPARATION)
        axes.plot(estimate.times, estimate.exponents, color=color)
        late = estimate.exponents[estimate.times >= 90.0]
        label(axes, name, (100.0, float(late.max())), color, 'above')
    axes.axhline(0.0, color=LINE, linewidth=1.0)
    axes.set_xlim(0, 100)
    axes.set_xlabel('time')
    axes.set_ylabel('finite-time Lyapunov estimate')
    numbers_monospace(axes)
    return figure


def flow_exchange_figure(results: dict[str, Any]) -> Figure:
    columns = results['exchange_columns']
    gap_column, total_column = columns.index('gap'), columns.index('total')
    totals = [float(total) for total in results['totals']]
    by_total = [results['agreement_by_total'][f'{total:g}'] for total in totals]
    figure = page_figure(420)
    gaps, matches = figure.subplots(2, 1, sharex=True, height_ratios=(2, 1))
    for total in totals:
        values = np.sort(
            [row[gap_column] for row in results['exchanges'] if row[total_column] == total]
        )
        # sorted and spread across a column, so equal gaps stay visible without random jitter
        spread = total + np.linspace(-0.6, 0.6, len(values))
        gaps.scatter(spread, values, s=6, color=MUTED, linewidths=0)
    medians = [agreement['median_gap'] for agreement in by_total]
    gaps.plot(totals, medians, color=TEXT)
    # between the columns at 40 and 50, where no points are
    label(gaps, 'median', (45.0, math.sqrt(medians[-3] * medians[-2])), TEXT, 'below')
    gaps.set_yscale('log')
    log_axis(gaps.yaxis, every=4)
    gaps.set_ylabel("gap between Alice's\nand Bob's final states")
    exchanges = by_total[0]['exchanges']
    matching = [agreement['quantized_states_match'] for agreement in by_total]
    matches.plot(totals, matching, color=TEXT, marker='o', markersize=4)
    matches.set_ylim(-1, exchanges + 1)
    matches.set_yticks([0, exchanges // 2, exchanges])
    matches.set_ylabel(f'40-bit states\nmatching, of {exchanges}')
    matches.set_xlabel('a + b')
    matches.set_xlim(-1, 61)
    for axes in (gaps, matches):
        numbers_monospace(axes)
    return figure


def exponents(survey: dict[str, Any]) -> NDArray[np.float64]:
    # the orbits that kept their energy, the ones EVALUATION.md's medians count
    kept = [
        stretch
        for stretch, drift in zip(survey['log_stretch'], survey['energy_drift'], strict=True)
        if drift < survey['broken_drift']
    ]
    return np.array(kept) / WINDOW_LENGTH


def share_curve(
    axes: Axes, values: NDArray[np.float64], color: str, style: str
) -> tuple[float, float]:
    ordered = np.sort(values)
    share = np.arange(1, len(ordered) + 1) / len(ordered)
    axes.step(ordered, share, where='post', color=color, linestyle=style)
    return float(np.median(ordered)), 0.5


def dimensions_figure() -> Figure:
    figure = page_figure(280)
    times, chaos = figure.subplots(1, 2, sharey=True)
    survey = json.loads((RESULTS / 'lyapunov_survey.json').read_text())
    # the presets stay planar, so they are the same references in 2D and 3D; each label sits left
    # of its line, at a height where no curve passes
    for (name, stretch), height in zip(survey['references'].items(), (0.75, 0.95), strict=True):
        chaos.axvline(stretch / WINDOW_LENGTH, color=LINE, linewidth=1.0)
        label(chaos, sentence(name), (stretch / WINDOW_LENGTH, height), MUTED, 'left')
    # 3D is to the left of 2D in both panels, so each label goes on its outer side
    for folder, name, color, style, side in (
        ('.', '3D', TEXT, '-', 'left'),
        ('2d', '2D', MUTED, '--', 'right'),
    ):
        rejections = json.loads((RESULTS / folder / 'rejections.json').read_text())
        lyapunov = json.loads((RESULTS / folder / 'lyapunov_survey.json').read_text())
        for axes, values in (
            (times, np.array(rejections['derive_seconds_each'])),
            (chaos, exponents(lyapunov)),
        ):
            label(axes, name, share_curve(axes, values, color, style), color, side)
    times.set_xlabel('seconds to derive an orbit')
    times.set_ylabel('share of orbits')
    chaos.set_xlabel('Lyapunov estimate, t = 10 to 60')
    # room for the figure eight's label left of its line
    chaos.set_xlim(0.005, 100)
    for axes in (times, chaos):
        axes.set_xscale('log')
        log_axis(axes.xaxis)
        axes.set_ylim(0, 1.0)
        axes.set_yticks([0, 0.5, 1])
        numbers_monospace(axes)
    return figure


def sentence(text: str) -> str:
    return text[0].upper() + text[1:]


def figures() -> dict[str, Figure]:
    flow_exchange = json.loads((RESULTS / 'flow_exchange.json').read_text())
    return {
        'separation': separation_figure(),
        'nudge-sweep': nudge_sweep_figure(),
        'lyapunov': lyapunov_figure(),
        'flow-exchange': flow_exchange_figure(flow_exchange),
        'dimensions': dimensions_figure(),
    }


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    with rc_context(PAGE_STYLE):
        for name, figure in figures().items():
            # no version stamp, so a rerun only changes a file when the drawing changes
            figure.savefig(FIGURES / f'{name}.png', dpi=DPI, metadata={'Software': None})


if __name__ == '__main__':
    main()
