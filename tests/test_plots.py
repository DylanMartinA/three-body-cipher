import hashlib
import itertools
from dataclasses import replace

import numpy as np
from matplotlib.patches import Rectangle
from mpl_toolkits.mplot3d.art3d import Line3D

from threebody.chaos import LyapunovEstimate, perturb
from threebody.config_files import DEFAULT_PARAMS
from threebody.keystream import DEFAULT_KEYSTREAM, keystream_from_run, sampling_window
from threebody.plots import (
    P_VALUE_FLOOR,
    bit_image,
    figure_png,
    plot_bit_images,
    plot_byte_histograms,
    plot_derived_orbits,
    plot_energy_error,
    plot_failing_tests,
    plot_keystream_frame,
    plot_log_stretch,
    plot_lyapunov,
    plot_orbit_frame,
    plot_p_value_against_drift,
    plot_p_value_histograms,
    plot_parting_times,
    plot_separation,
    plot_separation_sweep,
    plot_throughput,
    plot_trajectory,
    plot_twin_frame,
)
from threebody.presets import figure_eight, pythagorean
from threebody.seeding import NONCE_SIZE, derive_bodies
from threebody.simulation import RunConfig, relative_energy_error, run

SEED = bytes(range(32))
NONCE = bytes(NONCE_SIZE)
OTHER_NONCE = bytes(NONCE_SIZE - 1) + b'\x01'
# a short window derives in milliseconds
SHORT_PARAMS = replace(
    DEFAULT_PARAMS, keystream=replace(DEFAULT_KEYSTREAM, warmup=1.0, duration=2.0)
)


def test_plot_trajectory_draws_a_path_per_body() -> None:
    trajectory = run(figure_eight(), RunConfig(duration=1.0, sample_interval=0.1))
    figure = plot_trajectory(trajectory)
    (axes,) = figure.axes
    paths = [line for line in axes.get_lines() if str(line.get_label()).startswith('body')]
    assert len(paths) == 3
    for body, path in enumerate(paths):
        np.testing.assert_array_equal(path.get_xydata(), trajectory.positions[:, body, :2])


def test_plot_trajectory_renders_with_agg() -> None:
    trajectory = run(figure_eight(), RunConfig(duration=1.0, sample_interval=0.1))
    assert figure_png(plot_trajectory(trajectory)).startswith(b'\x89PNG')


def test_plot_orbit_frame_draws_each_path_up_to_the_frame_and_marks_where_it_is() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=5.0, sample_interval=0.1))
    figure = plot_orbit_frame(trajectory, 20)
    (axes,) = figure.axes
    paths = [line for line in axes.get_lines() if str(line.get_label()).startswith('body')]
    assert len(paths) == 3
    for body, path in enumerate(paths):
        np.testing.assert_array_equal(path.get_xydata(), trajectory.positions[:21, body, :2])
    markers = [line for line in axes.get_lines() if line.get_marker() == 'o']
    for body, marker in enumerate(markers):
        np.testing.assert_array_equal(marker.get_xydata(), [trajectory.positions[20, body, :2]])
    assert axes.get_title() == 't = 2.00'


def test_plot_orbit_frame_keeps_the_limits_of_the_whole_run() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=5.0, sample_interval=0.1))
    first, later = plot_orbit_frame(trajectory, 0), plot_orbit_frame(trajectory, 40)
    figure_png(first)
    figure_png(later)
    assert first.axes[0].get_xlim() == later.axes[0].get_xlim()
    assert first.axes[0].get_ylim() == later.axes[0].get_ylim()
    low_x, high_x = first.axes[0].get_xlim()
    low_y, high_y = first.axes[0].get_ylim()
    x, y = trajectory.positions[..., 0], trajectory.positions[..., 1]
    assert low_x <= x.min() and x.max() <= high_x
    assert low_y <= y.min() and y.max() <= high_y


def test_plot_twin_frame_draws_each_run_in_its_own_panel_up_to_the_frame() -> None:
    config = RunConfig(duration=5.0, sample_interval=0.1)
    original = run(pythagorean(), config)
    nudged = run(perturb(pythagorean(), 0, 'vx', 0.1), config)
    figure = plot_twin_frame(original, nudged, 20, 'nudged')
    assert [axes.get_title() for axes in figure.axes] == ['original', 'nudged']
    assert figure.get_suptitle() == 't = 2.00'
    for axes, trajectory in zip(figure.axes, (original, nudged), strict=True):
        paths = [line for line in axes.get_lines() if str(line.get_label()).startswith('body')]
        for body, path in enumerate(paths):
            np.testing.assert_array_equal(path.get_xydata(), trajectory.positions[:21, body, :2])


def test_plot_twin_frame_gives_both_panels_the_limits_of_both_runs() -> None:
    config = RunConfig(duration=5.0, sample_interval=0.1)
    original = run(pythagorean(), config)
    nudged = run(perturb(pythagorean(), 0, 'vx', 0.1), config)
    figure = plot_twin_frame(original, nudged, 0, 'nudged')
    figure_png(figure)
    left, right = figure.axes
    np.testing.assert_allclose(
        [left.get_xlim(), left.get_ylim()], [right.get_xlim(), right.get_ylim()], rtol=1e-12
    )
    both = np.concatenate([original.positions, nudged.positions])
    low_x, high_x = left.get_xlim()
    low_y, high_y = left.get_ylim()
    assert low_x <= both[..., 0].min() and both[..., 0].max() <= high_x
    assert low_y <= both[..., 1].min() and both[..., 1].max() <= high_y


def test_plot_keystream_frame_shows_the_orbit_and_only_the_bits_taken_so_far() -> None:
    window = run(pythagorean(), RunConfig(duration=2.0, sample_interval=0.1))
    stream = keystream_from_run(window, DEFAULT_KEYSTREAM)
    figure = plot_keystream_frame(window, stream, 256, 5)
    orbit, bits = figure.axes
    assert orbit.get_title() == 't = 0.50'
    paths = [line for line in orbit.get_lines() if str(line.get_label()).startswith('body')]
    np.testing.assert_array_equal(paths[0].get_xydata(), window.positions[:6, 0, :2])
    (image,) = bits.get_images()
    shown = image.get_array()
    assert isinstance(shown, np.ma.MaskedArray)
    assert shown.shape == (len(window.times), 256)
    np.testing.assert_array_equal(shown[:6], bit_image(stream, 256)[:6])
    not_taken = np.ma.getmaskarray(shown)
    assert not_taken[6:].all() and not not_taken[:6].any()


def test_plot_derived_orbits_draws_the_window_each_seed_and_nonce_derive_in_3d() -> None:
    orbits = {'first': (SEED, NONCE), 'second': (SEED, OTHER_NONCE)}
    figure = plot_derived_orbits(orbits, SHORT_PARAMS)
    assert [axes.get_title() for axes in figure.axes] == ['first', 'second']
    assert [axes.name for axes in figure.axes] == ['3d', '3d']
    for axes, (seed, nonce) in zip(figure.axes, orbits.values(), strict=True):
        bodies = derive_bodies(seed, nonce, SHORT_PARAMS.seeding, SHORT_PARAMS.keystream)
        window = run(bodies, sampling_window(SHORT_PARAMS.keystream))
        lines = axes.get_lines()
        paths = [line for line in lines if str(line.get_label()).startswith('body')]
        starts = [line for line in lines if line not in paths]
        for body, (path, start) in enumerate(zip(paths, starts, strict=True)):
            assert isinstance(path, Line3D) and isinstance(start, Line3D)
            np.testing.assert_array_equal(path.get_data_3d(), window.positions[:, body].T)
            np.testing.assert_array_equal(start.get_data_3d(), window.positions[:1, body].T)


def test_plot_derived_orbits_has_one_legend_entry_per_body() -> None:
    orbits = {'first': (SEED, NONCE), 'second': (SEED, OTHER_NONCE)}
    (legend,) = plot_derived_orbits(orbits, SHORT_PARAMS).legends
    assert [text.get_text() for text in legend.get_texts()] == ['body 1', 'body 2', 'body 3']


def test_plot_derived_orbits_keeps_start_labels_apart_where_starts_land_close() -> None:
    # the cipher notebook's orbit, where bodies 1 and 3 start close together on screen
    seed = hashlib.sha256(b'cipher notebook demo seed').digest()
    nonce = hashlib.sha256(b'cipher notebook demo nonce').digest()[:NONCE_SIZE]
    figure = plot_derived_orbits({'only': (seed, nonce)}, DEFAULT_PARAMS)
    # drawn once, so the layout and the label positions are settled
    figure_png(figure)
    (axes,) = figure.axes
    assert [text.get_text() for text in axes.texts] == ['1', '2', '3']
    # at least half a line apart
    boxes = [text.get_window_extent() for text in axes.texts]
    padded = [box.padded(box.height / 4) for box in boxes]
    assert not any(first.overlaps(second) for first, second in itertools.combinations(padded, 2))


def test_plot_derived_orbits_renders_with_agg() -> None:
    figure = plot_derived_orbits({'only': (SEED, NONCE)}, SHORT_PARAMS)
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_energy_error_draws_error_against_time_on_a_log_scale() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=20.0, sample_interval=0.1))
    figure = plot_energy_error(trajectory)
    (axes,) = figure.axes
    (line,) = axes.get_lines()
    np.testing.assert_array_equal(line.get_xdata(), trajectory.times)
    np.testing.assert_array_equal(line.get_ydata(), relative_energy_error(trajectory))
    assert axes.get_yscale() == 'log'


def test_plot_energy_error_renders_with_agg() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=20.0, sample_interval=0.1))
    assert figure_png(plot_energy_error(trajectory)).startswith(b'\x89PNG')


def test_plot_separation_draws_separation_on_a_log_scale() -> None:
    times = np.linspace(0.0, 10.0, 11)
    separation = 1e-8 * np.exp(times)
    (axes,) = plot_separation(times, separation).axes
    (line,) = axes.get_lines()
    np.testing.assert_array_equal(line.get_xdata(), times)
    np.testing.assert_array_equal(line.get_ydata(), separation)
    assert axes.get_yscale() == 'log'


def test_plot_separation_renders_with_agg() -> None:
    times = np.linspace(0.0, 10.0, 11)
    assert figure_png(plot_separation(times, 1e-8 * np.exp(times))).startswith(b'\x89PNG')


def test_plot_separation_sweep_draws_each_nudge_largest_first() -> None:
    times = np.linspace(0.0, 10.0, 11)
    nudges = [1e-13, 1e-10, 1e-7, 1e-4]
    separations = {nudge: nudge * np.exp(times) for nudge in nudges}
    (axes,) = plot_separation_sweep(times, separations).axes
    lines = axes.get_lines()
    assert [line.get_label() for line in lines] == ['1e-04', '1e-07', '1e-10', '1e-13']
    for line, nudge in zip(lines, reversed(nudges), strict=True):
        np.testing.assert_array_equal(line.get_xdata(), times)
        np.testing.assert_array_equal(line.get_ydata(), separations[nudge])
    assert axes.get_yscale() == 'log'


def test_plot_separation_sweep_renders_with_agg() -> None:
    times = np.linspace(0.0, 10.0, 11)
    separations = {nudge: nudge * np.exp(times) for nudge in [1e-13, 1e-10, 1e-7, 1e-4]}
    assert figure_png(plot_separation_sweep(times, separations)).startswith(b'\x89PNG')


def test_plot_lyapunov_draws_the_estimate_against_time() -> None:
    times = np.linspace(0.1, 2.0, 20)
    estimate = LyapunovEstimate(times=times, exponents=1.0 / times)
    (axes,) = plot_lyapunov(estimate).axes
    zero_line, line = axes.get_lines()
    np.testing.assert_array_equal(zero_line.get_ydata(), [0.0, 0.0])
    np.testing.assert_array_equal(line.get_xdata(), times)
    np.testing.assert_array_equal(line.get_ydata(), 1.0 / times)


def test_plot_lyapunov_renders_with_agg() -> None:
    times = np.linspace(0.1, 2.0, 20)
    estimate = LyapunovEstimate(times=times, exponents=1.0 / times)
    assert figure_png(plot_lyapunov(estimate)).startswith(b'\x89PNG')


def test_bit_image_lays_bits_out_in_rows_and_drops_a_partial_row() -> None:
    image = bit_image(bytes([0b1010_0000, 0b1111_0110]), row_bits=12)
    np.testing.assert_array_equal(image, [[1, 0, 1, 0, 0, 0, 0, 0, 1, 1, 1, 1]])


def test_plot_bit_images_shows_each_stream_in_its_own_panel() -> None:
    streams = {'first': (bytes(range(30)), 24), 'second': (bytes(range(128)), 256)}
    figure = plot_bit_images(streams, rows=3)
    assert [axes.get_title() for axes in figure.axes] == ['first', 'second']
    for axes, (stream, row_bits) in zip(figure.axes, streams.values(), strict=True):
        (image,) = axes.get_images()
        np.testing.assert_array_equal(image.get_array(), bit_image(stream, row_bits)[:3])
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_byte_histograms_counts_every_byte_value() -> None:
    streams = {'first': bytes([0, 0, 255]), 'second': bytes(range(256)) * 2}
    figure = plot_byte_histograms(streams)
    for axes, stream in zip(figure.axes, streams.values(), strict=True):
        heights = [bar.get_height() for bar in axes.patches if isinstance(bar, Rectangle)]
        np.testing.assert_array_equal(heights, np.bincount(list(stream), minlength=256))
        (uniform,) = axes.get_lines()
        np.testing.assert_array_equal(uniform.get_ydata(), [len(stream) / 256] * 2)
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_p_value_histograms_bins_each_source_in_tenths_with_a_row_per_run() -> None:
    p_values = {
        'first run': {'raw': [0.05, 0.15, 0.95, 0.99], 'hashed': [0.5] * 20},
        'second run': {'raw': [0.25] * 10, 'hashed': [0.75, 0.85]},
    }
    figure = plot_p_value_histograms(p_values)
    panels = [
        (f'{source}, {run}', values)
        for run, by_source in p_values.items()
        for source, values in by_source.items()
    ]
    assert [axes.get_title() for axes in figure.axes] == [title for title, _ in panels]
    for axes, (_, values) in zip(figure.axes, panels, strict=True):
        heights = [bar.get_height() for bar in axes.patches if isinstance(bar, Rectangle)]
        np.testing.assert_array_equal(heights, np.histogram(values, bins=10, range=(0, 1))[0])
        (even,) = axes.get_lines()
        np.testing.assert_array_equal(even.get_ydata(), [len(values) / 10] * 2)
    colors = [axes.patches[0].get_facecolor() for axes in figure.axes]
    assert colors[0] == colors[1] != colors[2] == colors[3]
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_p_value_against_drift_overlays_the_runs_on_log_scales() -> None:
    drifts = {'2D': [1e-12, 1e-3, 2e5], '3D': [1e-14, 1e-11]}
    p_values = {'2D': [0.4, 0.02, 1e-80], '3D': [0.5, 0.3]}
    figure = plot_p_value_against_drift(drifts, p_values, 1e-2)
    (axes,) = figure.axes
    kept, under, other_run = axes.collections
    np.testing.assert_array_equal(kept.get_offsets(), [[1e-12, 0.4], [1e-3, 0.02]])
    np.testing.assert_array_equal(other_run.get_offsets(), [[1e-14, 0.5], [1e-11, 0.3]])
    # a p-value far under the healthy spread sits on the floor, so it can't squash the rest
    np.testing.assert_array_equal(under.get_offsets(), [[2e5, P_VALUE_FLOOR]])
    assert axes.get_ylim()[0] < P_VALUE_FLOOR
    (threshold,) = axes.get_lines()
    np.testing.assert_array_equal(threshold.get_xdata(), [1e-2, 1e-2])
    assert (axes.get_xscale(), axes.get_yscale()) == ('log', 'log')
    (legend,) = figure.legends
    assert [text.get_text() for text in legend.get_texts()] == ['2D', '2D, p under 1e-04', '3D']
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_log_stretch_sorts_each_run_and_marks_its_broken_configs() -> None:
    stretches = {'2D': [30.0, 0.0, 12.0, 2500.0], '3D': [8.0, 1.0]}
    broken = {'2D': [False, True, False, True], '3D': [False, False]}
    figure = plot_log_stretch(stretches, broken, {'regular': 5.0, 'chaotic': 20.0})
    (axes,) = figure.axes
    kept, failed, other_run = axes.collections
    np.testing.assert_array_equal(kept.get_offsets(), [[1, 12.0], [2, 30.0]])
    np.testing.assert_array_equal(failed.get_offsets(), [[0, 0.0], [3, 2500.0]])
    np.testing.assert_array_equal(other_run.get_offsets(), [[0, 1.0], [1, 8.0]])
    assert [np.asarray(line.get_ydata())[0] for line in axes.get_lines()] == [5.0, 20.0]
    (legend,) = figure.legends
    assert [text.get_text() for text in legend.get_texts()] == ['2D', '2D, energy broken', '3D']
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_parting_times_gives_each_nudge_a_sorted_column_and_median_per_run() -> None:
    times = {
        '2D': {'1 ulp': [3.0, 1.0, 2.0], '1e-12': [0.0, 0.0, 0.0]},
        '3D': {'1 ulp': [5.0, 4.0], '1e-12': [0.1, 0.0]},
    }
    figure = plot_parting_times(times)
    (axes,) = figure.axes
    for points, by_nudge in zip(axes.collections, times.values(), strict=True):
        expected = np.concatenate([sorted(values) for values in by_nudge.values()])
        np.testing.assert_array_equal(np.asarray(points.get_offsets())[:, 1], expected)
    medians = [
        (
            float(np.mean(np.asarray(line.get_xdata(), dtype=np.float64))),
            np.asarray(line.get_ydata())[0],
        )
        for line in axes.get_lines()
    ]
    # the first run's columns sit left of each tick and the second's right of it
    np.testing.assert_allclose(medians, [(-0.2, 2.0), (0.8, 0.0), (0.2, 4.5), (1.2, 0.05)])
    assert [label.get_text() for label in axes.get_xticklabels()] == ['1 ulp', '1e-12']
    (legend,) = figure.legends
    assert [text.get_text() for text in legend.get_texts()] == ['2D', '3D']
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_failing_tests_draws_one_line_per_group() -> None:
    bits = [8, 16, 24]
    failing = {'all configs': [21, 16, 7], 'healthy configs': [15, 1, 0]}
    figure = plot_failing_tests(bits, failing, 21)
    (axes,) = figure.axes
    lines = axes.get_lines()
    for line, counts in zip(lines, failing.values(), strict=True):
        np.testing.assert_array_equal(line.get_xydata(), np.column_stack([bits, counts]))
    # where the counts agree the later line is smaller and dashed, so the earlier one shows
    assert lines[0].get_markersize() > lines[1].get_markersize()
    assert (lines[0].get_linestyle(), lines[1].get_linestyle()) == ('-', '--')
    (legend,) = figure.legends
    assert [text.get_text() for text in legend.get_texts()] == list(failing)
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_throughput_draws_a_bar_per_source_and_run_on_a_log_scale() -> None:
    rates = {'2D': {'slow': 3e4, 'fast': 2e9}, '3D': {'slow': 1e5, 'fast': 1e9}}
    figure = plot_throughput(rates)
    (axes,) = figure.axes
    widths = [bar.get_width() for bar in axes.patches if isinstance(bar, Rectangle)]
    assert widths == [3e4, 2e9, 1e5, 1e9]
    assert [label.get_text() for label in axes.get_yticklabels()] == ['slow', 'fast']
    assert axes.get_xscale() == 'log'
    (legend,) = figure.legends
    assert [text.get_text() for text in legend.get_texts()] == ['2D', '3D']
    assert figure_png(figure).startswith(b'\x89PNG')


def test_plot_throughput_of_a_single_run_has_no_legend() -> None:
    figure = plot_throughput({'3D': {'slow': 3e4, 'fast': 2e9}})
    assert figure.legends == []
