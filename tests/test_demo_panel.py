from dataclasses import astuple

import numpy as np
import pytest

from threebody.cipher import decrypt, encrypt
from threebody.config_files import DEFAULT_PARAMS
from threebody.demo_panel import DEFAULT_MESSAGE, DemoPanel, demo_panel, preformatted
from threebody.keystream import bits_per_sample, capacity, keystream, sampling_window
from threebody.plots import figure_png, plot_keystream_frame
from threebody.presets import DEMO_NONCES, DEMO_SEEDS
from threebody.seeding import NONCE_SIZE, derive_bodies
from threebody.simulation import run


def shows_key_frame(panel: DemoPanel, index: int) -> bool:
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
