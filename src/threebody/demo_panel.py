import html
from dataclasses import dataclass

import ipywidgets as widgets

from threebody.chaos import BodyField
from threebody.cipher import decrypt, encrypt
from threebody.config_files import DEFAULT_PARAMS
from threebody.keystream import (
    bits_per_sample,
    keystream_from_run,
    samples_needed,
    sampling_window,
)
from threebody.plots import figure_png, plot_keystream_frame
from threebody.presets import DEMO_NONCES, DEMO_SEEDS
from threebody.seeding import NONCE_SIZE, derive_bodies
from threebody.simulation import Body, Trajectory, run

# frames sent faster than they draw queue up and keep playing after pause
PLAY_INTERVAL = 250
# samples a frame, 0.5 time units at the keystream's sample interval
FRAME_STEP = 5
DEFAULT_MESSAGE = 'Meet at the old bridge at noon. Bring the map.'
# derived bodies are 3D, unlike the controls' sliders, so all seven values
DERIVED_FIELDS: tuple[BodyField, ...] = ('mass', 'x', 'y', 'z', 'vx', 'vy', 'vz')


@dataclass
class DemoPanel:
    seed: widgets.Dropdown
    nonce: widgets.Dropdown
    derived: widgets.HTML
    play: widgets.Play
    frame_slider: widgets.IntSlider
    image: widgets.Image
    message: widgets.Textarea
    usage: widgets.Label
    encrypt_button: widgets.Button
    decrypt_button: widgets.Button
    ciphertext: widgets.HTML
    decrypted: widgets.HTML
    view: widgets.VBox
    bodies: list[Body]
    window: Trajectory
    stream: bytes
    sealed: bytes = b''


def derived_table(bodies: list[Body]) -> str:
    header = ''.join(f'<th>{name}</th>' for name in ('body', *DERIVED_FIELDS))
    rows = ''.join(
        f'<tr><td>{number}</td>'
        + ''.join(f'<td>{getattr(body, field):.6f}</td>' for field in DERIVED_FIELDS)
        + '</tr>'
        for number, body in enumerate(bodies, start=1)
    )
    return f'<table><tr>{header}</tr>{rows}</table>'


def derive_window(seed: bytes, nonce: bytes) -> tuple[list[Body], Trajectory, bytes]:
    keystream = DEFAULT_PARAMS.keystream
    bodies = derive_bodies(seed, nonce, DEFAULT_PARAMS.seeding, keystream)
    window = run(bodies, sampling_window(keystream))
    return bodies, window, keystream_from_run(window, keystream)


def derive_demo(panel: DemoPanel) -> None:
    panel.bodies, panel.window, panel.stream = derive_window(panel.seed.value, panel.nonce.value)
    show_derivation(panel)


def show_derivation(panel: DemoPanel) -> None:
    panel.derived.value = derived_table(panel.bodies)
    show_key_frame(panel)
    show_usage(panel)


def show_key_frame(panel: DemoPanel) -> None:
    row_bits = bits_per_sample(DEFAULT_PARAMS.keystream)
    frame = plot_keystream_frame(panel.window, panel.stream, row_bits, panel.play.value)
    panel.image.value = figure_png(frame)


def usage_note(message: bytes, window: Trajectory) -> str:
    samples = samples_needed(DEFAULT_PARAMS.keystream, len(message))
    if samples == 0:
        return 'An empty message takes no keystream.'
    first, last = window.times[0], window.times[samples - 1]
    return (
        f'The {len(message)} byte message takes its keystream from the first {samples} of '
        f'{len(window.times)} samples, t = {first:.1f} to {last:.1f}.'
    )


def show_usage(panel: DemoPanel) -> None:
    message = panel.message.value.encode()
    over_cap = len(message) > len(panel.stream)
    panel.encrypt_button.disabled = over_cap
    if over_cap:
        panel.usage.value = (
            f'The message is {len(message)} bytes, over the {len(panel.stream)} byte cap.'
        )
    else:
        panel.usage.value = usage_note(message, panel.window)


def preformatted(text: str) -> str:
    escaped = html.escape(text)
    return f'<pre style="white-space: pre-wrap; word-break: break-all">{escaped}</pre>'


def encrypt_message(panel: DemoPanel) -> None:
    message = panel.message.value.encode()
    panel.sealed = encrypt(panel.seed.value, panel.nonce.value, message, DEFAULT_PARAMS)
    nonce, body = panel.sealed[:NONCE_SIZE], panel.sealed[NONCE_SIZE:]
    panel.ciphertext.value = preformatted(
        f'encrypted with {panel.seed.label} and {panel.nonce.label}\n'
        f'nonce {nonce.hex()}\nbody  {body.hex()}'
    )
    panel.decrypted.value = ''


def decrypt_message(panel: DemoPanel) -> None:
    # the nonce comes off the front of the ciphertext, whatever nonce is selected now
    plaintext = decrypt(panel.seed.value, panel.sealed, DEFAULT_PARAMS)
    try:
        shown = f'as text:\n{plaintext.decode()}'
    except UnicodeDecodeError:
        shown = f'not valid UTF-8, so as a repr:\n{plaintext!r}'
    panel.decrypted.value = preformatted(f'decrypted with {panel.seed.label}, {shown}')


def demo_panel() -> DemoPanel:
    seed = widgets.Dropdown(options=list(DEMO_SEEDS.items()), description='seed')
    nonce = widgets.Dropdown(options=list(DEMO_NONCES.items()), description='nonce')
    bodies, window, stream = derive_window(seed.value, nonce.value)
    last = len(window.times) - 1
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
    derived = widgets.HTML()
    image = widgets.Image(format='png')
    message = widgets.Textarea(value=DEFAULT_MESSAGE, description='message')
    usage = widgets.Label()
    encrypt_button = widgets.Button(description='encrypt')
    decrypt_button = widgets.Button(description='decrypt')
    ciphertext = widgets.HTML()
    decrypted = widgets.HTML()
    panel = DemoPanel(
        seed=seed,
        nonce=nonce,
        derived=derived,
        play=play,
        frame_slider=frame_slider,
        image=image,
        message=message,
        usage=usage,
        encrypt_button=encrypt_button,
        decrypt_button=decrypt_button,
        ciphertext=ciphertext,
        decrypted=decrypted,
        view=widgets.VBox(
            [
                widgets.HBox([seed, nonce]),
                derived,
                widgets.HBox([play, frame_slider]),
                image,
                message,
                usage,
                widgets.HBox([encrypt_button, decrypt_button]),
                ciphertext,
                decrypted,
            ]
        ),
        bodies=bodies,
        window=window,
        stream=stream,
    )
    show_derivation(panel)
    encrypt_message(panel)
    seed.observe(lambda change: derive_demo(panel), names='value')
    nonce.observe(lambda change: derive_demo(panel), names='value')
    play.observe(lambda change: show_key_frame(panel), names='value')
    message.observe(lambda change: show_usage(panel), names='value')
    encrypt_button.on_click(lambda button: encrypt_message(panel))
    decrypt_button.on_click(lambda button: decrypt_message(panel))
    return panel
