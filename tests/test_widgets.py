import io
import socket
from dataclasses import astuple
from pathlib import Path

import numpy as np
import pytest
import rebound

from threebody import widgets
from threebody.chaos import perturb, phase_space_separation
from threebody.cipher import decrypt, encrypt
from threebody.config_files import DEFAULT_PARAMS
from threebody.encounters import MIN_DISTANCE
from threebody.keystream import bits_per_sample, capacity, keystream, sampling_window
from threebody.plots import figure_png, plot_keystream_frame, plot_twin_frame
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, PRESETS, figure_eight, pythagorean
from threebody.seeding import NONCE_SIZE, derive_bodies
from threebody.simulation import (
    Body,
    RunConfig,
    Trajectory,
    first_samples,
    relative_energy_error,
    run,
    sample_times,
)
from threebody.widgets import (
    CONTROLS_RUN,
    DEFAULT_MESSAGE,
    DEFAULT_NUDGE,
    FIELDS,
    FRAME_STEP,
    PLAY_INTERVAL,
    SLIDER_RANGES,
    VIEWER_PAGE,
    demo_panel,
    nudged_title,
    preformatted,
    simulation_controls,
    slider_bodies,
    start_viewer,
)


def counting_runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[Body], float]]:
    calls: list[tuple[list[Body], float]] = []

    def counted(bodies: list[Body], config: RunConfig, min_distance: float = 0.0) -> Trajectory:
        calls.append((bodies, min_distance))
        return run(bodies, config, min_distance)

    monkeypatch.setattr(widgets, 'run', counted)
    return calls


def shows_frame(controls: widgets.SimulationControls, index: int) -> bool:
    frame = plot_twin_frame(
        controls.original, controls.nudged, index, nudged_title(controls.nudge.value)
    )
    return bytes(controls.image.value) == figure_png(frame)


def nudged_run(bodies: list[Body], nudge: float) -> Trajectory:
    return run(perturb(bodies, 0, 'vx', nudge), CONTROLS_RUN, MIN_DISTANCE)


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


def test_the_first_runs_are_the_preset_and_its_nudged_copy_shown_to_the_last_sample() -> None:
    controls = simulation_controls('figure eight')
    np.testing.assert_array_equal(
        controls.original.positions, run(figure_eight(), CONTROLS_RUN).positions
    )
    np.testing.assert_array_equal(
        controls.nudged.positions, nudged_run(figure_eight(), DEFAULT_NUDGE).positions
    )
    assert controls.nudge.value == DEFAULT_NUDGE
    last = len(sample_times(CONTROLS_RUN)) - 1
    assert (controls.play.min, controls.play.max, controls.play.value) == (0, last, last)
    assert (controls.frame_slider.max, controls.frame_slider.value) == (last, last)
    assert (controls.play.step, controls.play.interval) == (FRAME_STEP, PLAY_INTERVAL)
    assert shows_frame(controls, last)


def test_the_nudged_panel_says_what_was_nudged_and_by_how_much() -> None:
    assert nudged_title(1e-8) == 'body 1 vx nudged by 1e-08'


def test_the_status_line_reads_out_the_largest_energy_error_of_each_run() -> None:
    controls = simulation_controls('pythagorean')
    original = relative_energy_error(run(pythagorean(), CONTROLS_RUN)).max()
    nudged = relative_energy_error(nudged_run(pythagorean(), DEFAULT_NUDGE)).max()
    assert controls.status.value == (
        f'Largest relative energy error: {original:.1e} in the original, '
        f'{nudged:.1e} in the nudged copy.'
    )


def test_the_separation_readout_follows_the_play_position() -> None:
    controls = simulation_controls('pythagorean')
    separation = phase_space_separation(controls.original, controls.nudged)
    controls.play.value = 0
    # only the velocity was nudged, so the runs start apart by exactly the nudge
    assert controls.separation_readout.value == f'Phase space separation at t = 0.00: {1e-8:.2e}'
    controls.play.value = 1000
    assert controls.separation_readout.value == (
        f'Phase space separation at t = 50.00: {separation[1000]:.2e}'
    )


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


def test_moving_a_slider_reruns_both_from_the_new_value() -> None:
    controls = simulation_controls('figure eight')
    first_image = controls.image.value
    controls.sliders[1]['vy'].value = -0.5
    for trajectory in (controls.original, controls.nudged):
        assert trajectory.velocities[0, 1, 1] == -0.5
        assert trajectory.positions[0, 0, 0] == figure_eight()[0].x
    assert controls.image.value != first_image


def test_moving_the_nudge_slider_reruns_the_nudged_copy_with_the_new_nudge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controls = simulation_controls('figure eight')
    calls = counting_runs(monkeypatch)
    controls.nudge.value = 1e-5
    assert calls[1] == (perturb(figure_eight(), 0, 'vx', 1e-5), MIN_DISTANCE)
    assert controls.nudged.velocities[0, 0, 0] == figure_eight()[0].vx + 1e-5
    assert shows_frame(controls, controls.play.value)


def test_choosing_a_preset_loads_every_slider_and_reruns_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controls = simulation_controls('figure eight')
    calls = counting_runs(monkeypatch)
    controls.preset.value = 'pythagorean'
    assert slider_bodies(controls.sliders) == pythagorean()
    assert calls == [
        (pythagorean(), MIN_DISTANCE),
        (perturb(pythagorean(), 0, 'vx', DEFAULT_NUDGE), MIN_DISTANCE),
    ]
    np.testing.assert_array_equal(
        controls.original.positions, run(pythagorean(), CONTROLS_RUN).positions
    )


def test_a_head_on_fall_stops_the_run_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    controls = simulation_controls('pythagorean')
    calls = counting_runs(monkeypatch)
    # at rest on one line, so they fall straight into each other
    controls.sliders[2]['x'].value = 0.3
    for body_sliders in controls.sliders:
        body_sliders['y'].value = 0.0
    assert [min_distance for _, min_distance in calls] == [MIN_DISTANCE] * 8
    shown = min(len(controls.original.times), len(controls.nudged.times))
    assert 0 < shown < len(sample_times(CONTROLS_RUN))
    assert (controls.play.max, controls.play.value) == (shown - 1, shown - 1)
    assert controls.frame_slider.max == shown - 1
    assert shows_frame(controls, shown - 1)
    assert f'Stopped at t = {controls.original.times[shown - 1]:.2f}: two bodies in' in (
        controls.status.value
    )


def test_a_stop_in_the_nudged_copy_alone_ends_both_panels_there() -> None:
    controls = simulation_controls('pythagorean')
    # measured: a 0.1 nudge sends body 1 into a pass the original never makes
    controls.nudge.value = 0.1
    assert len(controls.original.times) == len(sample_times(CONTROLS_RUN))
    shown = len(controls.nudged.times)
    assert 0 < shown < len(controls.original.times)
    assert controls.play.max == shown - 1
    np.testing.assert_array_equal(
        controls.separation,
        phase_space_separation(first_samples(controls.original, shown), controls.nudged),
    )
    assert f'two bodies in the nudged copy came within {MIN_DISTANCE:.0e}' in controls.status.value


def test_two_bodies_starting_in_the_same_place_keep_the_last_run_on_screen() -> None:
    controls = simulation_controls('pythagorean')
    controls.sliders[2]['x'].value = 1.0
    last_run = controls.original
    last_image = controls.image.value
    # body 1 starts at (1, 3)
    controls.sliders[2]['y'].value = 3.0
    assert controls.original is last_run
    assert controls.image.value == last_image
    assert controls.play.max == len(last_run.times) - 1
    assert controls.status.value.startswith(f'Two bodies start within {MIN_DISTANCE:.0e}')
    controls.sliders[2]['y'].value = 2.0
    assert controls.original.positions[0, 2, 1] == 2.0
    assert controls.status.value.startswith('Largest relative energy error')


def fetching_pages(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    # the page lands in the working directory, and nothing in tests downloads it
    monkeypatch.chdir(tmp_path)
    urls: list[str] = []

    def fetched(url: str) -> io.BytesIO:
        urls.append(url)
        return io.BytesIO(b'<h1>viewer</h1>')

    monkeypatch.setattr(widgets, 'urlopen', fetched)
    return urls


def started_viewer(
    controls: widgets.SimulationControls, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[rebound.Simulation, list[int]]:
    # no server in tests, since it listens on the network
    fetching_pages(monkeypatch, tmp_path)
    ports: list[int] = []
    monkeypatch.setattr(rebound.Simulation, 'start_server', lambda viewer, port: ports.append(port))
    return start_viewer(controls), ports


def viewer_matches(
    viewer: rebound.Simulation, controls: widgets.SimulationControls, index: int
) -> bool:
    state = [(p.m, p.x, p.y, p.z, p.vx, p.vy, p.vz) for p in viewer.particles]
    expected = [
        (
            body.mass,
            *controls.original.positions[index, number],
            *controls.original.velocities[index, number],
        )
        for number, body in enumerate(slider_bodies(controls.sliders))
    ]
    return viewer.t == controls.original.times[index] and state == expected


def test_the_viewer_starts_on_a_free_port_at_the_current_sample(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    controls = simulation_controls('pythagorean')
    controls.play.value = 200
    viewer, ports = started_viewer(controls, monkeypatch, tmp_path)
    assert controls.viewer is viewer
    assert viewer_matches(viewer, controls, 200)
    (port,) = ports
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', port))


def test_the_viewer_follows_the_play_position_and_reruns(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    controls = simulation_controls('pythagorean')
    viewer, _ = started_viewer(controls, monkeypatch, tmp_path)
    controls.play.value = 500
    assert viewer_matches(viewer, controls, 500)
    controls.sliders[0]['mass'].value = 3.5
    assert viewer.particles[0].m == 3.5
    assert viewer_matches(viewer, controls, 500)


def test_the_viewer_page_comes_from_the_installed_release_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    urls = fetching_pages(monkeypatch, tmp_path)
    widgets.pin_viewer_page()
    widgets.pin_viewer_page()
    assert urls == [
        f'https://github.com/hannorein/rebound/releases/download/{rebound.__version__}/rebound.html'
    ]
    assert VIEWER_PAGE.read_bytes() == b'<h1>viewer</h1>'


def test_a_page_left_from_another_release_is_replaced(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fetching_pages(monkeypatch, tmp_path)
    VIEWER_PAGE.write_text('<h1>latest</h1>')
    widgets.pin_viewer_page()
    assert VIEWER_PAGE.read_bytes() == b'<h1>viewer</h1>'


def shows_key_frame(panel: widgets.DemoPanel, index: int) -> bool:
    row_bits = bits_per_sample(DEFAULT_PARAMS.keystream)
    frame = plot_keystream_frame(panel.window, panel.stream, row_bits, index)
    return bytes(panel.image.value) == figure_png(frame)


def test_the_panel_starts_on_the_first_demo_pair_shown_to_the_last_sample() -> None:
    panel = demo_panel()
    seed, nonce = next(iter(DEMO_SEEDS.values())), next(iter(DEMO_NONCES.values()))
    assert (panel.seed.value, panel.nonce.value) == (seed, nonce)
    config = DEFAULT_PARAMS.keystream
    bodies = derive_bodies(seed, nonce, DEFAULT_PARAMS.seeding, config)
    assert panel.bodies == bodies
    np.testing.assert_array_equal(
        panel.window.positions, run(bodies, sampling_window(config)).positions
    )
    # the whole window, as the cipher's own keystream gives it
    assert panel.stream == keystream(bodies, config, capacity(config))
    last = len(panel.window.times) - 1
    assert (panel.play.max, panel.play.value, panel.frame_slider.max) == (last, last, last)
    assert shows_key_frame(panel, last)
    for body in bodies:
        for value in astuple(body):
            assert f'<td>{value:.6f}</td>' in panel.derived.value


@pytest.mark.parametrize('nonce', list(DEMO_NONCES))
@pytest.mark.parametrize('seed', list(DEMO_SEEDS))
def test_choosing_a_demo_pair_derives_it(seed: str, nonce: str) -> None:
    panel = demo_panel()
    panel.seed.value = DEMO_SEEDS[seed]
    panel.nonce.value = DEMO_NONCES[nonce]
    expected = derive_bodies(
        DEMO_SEEDS[seed], DEMO_NONCES[nonce], DEFAULT_PARAMS.seeding, DEFAULT_PARAMS.keystream
    )
    assert panel.bodies == expected
    assert shows_key_frame(panel, panel.play.value)


def ciphertext_text(seed: str, nonce: str, ciphertext: bytes) -> str:
    return preformatted(
        f'encrypted with {seed} and {nonce}\n'
        f'nonce {ciphertext[:NONCE_SIZE].hex()}\nbody  {ciphertext[NONCE_SIZE:].hex()}'
    )


def test_the_panel_starts_with_the_default_message_encrypted() -> None:
    panel = demo_panel()
    expected = encrypt(
        panel.seed.value, panel.nonce.value, DEFAULT_MESSAGE.encode(), DEFAULT_PARAMS
    )
    assert panel.sealed == expected
    assert panel.ciphertext.value == ciphertext_text('demo seed 2', 'demo nonce 2', expected)
    assert panel.decrypted.value == ''


def test_typing_a_message_says_what_it_takes_and_encrypt_encrypts_it() -> None:
    panel = demo_panel()
    first = panel.ciphertext.value
    panel.message.value = 'x' * 100
    # 32 bytes a sample from the hashed extractor
    assert panel.usage.value == (
        'The 100 byte message takes its keystream from the first 4 of 501 samples, '
        't = 10.0 to 10.3.'
    )
    assert panel.ciphertext.value == first
    panel.encrypt_button.click()
    expected = encrypt(panel.seed.value, panel.nonce.value, b'x' * 100, DEFAULT_PARAMS)
    assert panel.sealed == expected
    assert panel.ciphertext.value == ciphertext_text('demo seed 2', 'demo nonce 2', expected)


def test_an_empty_message_takes_no_keystream() -> None:
    panel = demo_panel()
    panel.message.value = ''
    assert panel.usage.value == 'An empty message takes no keystream.'
    panel.encrypt_button.click()
    assert panel.sealed == panel.nonce.value


def test_a_message_over_the_cap_cannot_be_encrypted() -> None:
    panel = demo_panel()
    panel.message.value = 'x' * (len(panel.stream) + 1)
    assert panel.usage.value == (
        f'The message is {len(panel.stream) + 1} bytes, over the 16032 byte cap.'
    )
    assert panel.encrypt_button.disabled
    panel.message.value = 'x' * len(panel.stream)
    assert not panel.encrypt_button.disabled


def test_decrypting_with_the_same_seed_gives_the_message_back_as_text() -> None:
    panel = demo_panel()
    panel.decrypt_button.click()
    assert panel.decrypted.value == preformatted(
        f'decrypted with demo seed 2, as text:\n{DEFAULT_MESSAGE}'
    )


def test_decrypting_takes_the_nonce_from_the_ciphertext_not_the_dropdown() -> None:
    panel = demo_panel()
    panel.nonce.value = DEMO_NONCES['demo nonce 3']
    panel.decrypt_button.click()
    assert DEFAULT_MESSAGE in panel.decrypted.value


def test_decrypting_with_another_seed_shows_bytes_that_are_not_text_as_a_repr() -> None:
    panel = demo_panel()
    panel.seed.value = DEMO_SEEDS['demo seed 3']
    panel.decrypt_button.click()
    wrong = decrypt(DEMO_SEEDS['demo seed 3'], panel.sealed, DEFAULT_PARAMS)
    with pytest.raises(UnicodeDecodeError):
        wrong.decode()
    assert panel.decrypted.value == preformatted(
        f'decrypted with demo seed 3, not valid UTF-8, so as a repr:\n{wrong!r}'
    )


def test_decrypted_text_is_escaped_before_it_reaches_the_page() -> None:
    panel = demo_panel()
    panel.message.value = '<b>bold</b>'
    panel.encrypt_button.click()
    panel.decrypt_button.click()
    assert '&lt;b&gt;bold&lt;/b&gt;' in panel.decrypted.value
    assert '<b>' not in panel.decrypted.value


def test_encrypting_again_clears_the_last_decryption() -> None:
    panel = demo_panel()
    panel.decrypt_button.click()
    panel.encrypt_button.click()
    assert panel.decrypted.value == ''


def test_moving_the_panels_play_position_draws_that_frame() -> None:
    panel = demo_panel()
    panel.play.value = 120
    assert shows_key_frame(panel, 120)
