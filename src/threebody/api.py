import re
import secrets
import time
from dataclasses import asdict

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from threebody.chaos import BodyField, perturb, phase_space_separation, run_twins
from threebody.cipher import decrypt, encrypt, new_nonce
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import (
    DEFAULT_SPREAD,
    Unkeyable,
    checked_public,
    derive_keyed,
)
from threebody.keyed_cipher import keyed_decrypt, keyed_encrypt, read_header
from threebody.keystream import Extractor, bits_per_sample, keystream_from_run, sampling_window
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, PRESETS
from threebody.public_key import (
    KEY_SIZE,
    keypair,
    new_keypair,
    recipient_secret_key,
    sender_secret_key,
)
from threebody.public_key_cipher import encrypt_to_public_key, split_ciphertext
from threebody.seeding import (
    NONCE_SIZE,
    SEED_SIZE,
    Rejection,
    derive_bodies,
    derive_with_rejections,
)
from threebody.simulation import Body, IntegrationStalled, RunConfig, Steps, Trajectory, run

KEY_FORMS = 'a key is either demo_seed and demo_nonce, or seed and nonce as hex'
SEED_FORMS = 'a seed is either demo_seed or seed as hex'
# long enough for the pythagorean escape at about t = 60, sampled as often as the keystream
TWIN_RUN = RunConfig(duration=70.0, sample_interval=0.1)
# a step is drawn once some body is this far from where the last drawn step had it, about a
# tenth of a pixel at the starting framing, so only steps crowded closer than that are dropped
DRAWN_MOVE = 1e-3
# about what the float32 the browser draws with holds
DRAWN_DIGITS = 7
# a velocity, as in the controls notebook, since nudging the figure eight's positions by 1e-14
# stalls ias15 at t = 0
NUDGED_BODY = 0
NUDGED_FIELD: BodyField = 'vx'

# every route sits under /api, which the vite dev server proxies, so no cors is needed
app = FastAPI(
    title='threebody',
    description='Local API for the three-body keystream experiment. Not a secure cipher.',
)


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class SeedKey(Strict):
    demo_seed: str | None = None
    seed: str | None = None


class Key(SeedKey):
    demo_nonce: str | None = None
    nonce: str | None = None


class DeriveRequest(Strict):
    key: Key


class EncryptRequest(Strict):
    key: Key
    message: str


class DecryptRequest(Strict):
    # the nonce is the start of the ciphertext, so only the seed is needed
    key: SeedKey
    ciphertext: str


class DemoNonce(BaseModel):
    name: str
    nonce: str


class DemoKeys(BaseModel):
    seeds: list[str]
    nonces: list[DemoNonce]


class BodyValues(Strict):
    mass: float = Field(gt=0.0)
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float


class RunRequest(Strict):
    preset: str | None = None
    bodies: list[BodyValues] | None = Field(default=None, min_length=3, max_length=3)
    nudge: float = 1e-8


class SystemRequest(Strict):
    system: list[BodyValues] = Field(min_length=3, max_length=3)


class KeyedRequest(SystemRequest):
    # 32 bytes as hex
    secret: str
    spread: float = DEFAULT_SPREAD


class KeyedDeriveRequest(KeyedRequest):
    # 16 bytes as hex
    nonce: str


class KeyedEncryptRequest(KeyedRequest):
    # to match a keyed orbit already derived; left out, a fresh one is drawn
    nonce: str | None = None
    message: str


class KeyedDecryptRequest(Strict):
    # the nonce, spread and public system are in the ciphertext's header
    secret: str
    ciphertext: str


class PublicKeyEncryptRequest(SystemRequest):
    # the recipient's, 32 bytes as hex
    public_key: str
    spread: float = DEFAULT_SPREAD
    message: str


class PublicKeyDecryptRequest(Strict):
    # the one-time public key, nonce, spread and public system are in the ciphertext's header
    private_key: str
    ciphertext: str


class SampledPositions(BaseModel):
    times: list[float]
    # one flat list per body: x, y and z at each sample in turn
    positions: list[list[float]]


class Derivation(BaseModel):
    bodies: list[BodyValues]
    # the keystream's samples, which every ias15 step of the same run from the first one on
    # passes through, to draw
    sample_times: list[float]
    steps: SampledPositions
    keystream: str
    extractor: Extractor
    # sample i made keystream bytes i * bytes_per_sample up to the next sample's
    bytes_per_sample: int
    rejections: list[Rejection]
    derive_seconds: float


class Nudge(BaseModel):
    # counted from 0, so body_index 0 is the first body
    body_index: int
    field: BodyField
    amount: float


class TwinRun(BaseModel):
    bodies: list[BodyValues]
    nudge: Nudge
    original: SampledPositions
    nudged: SampledPositions
    # phase space distance between the two at each sample
    separation: list[float]


class StartingSystem(BaseModel):
    name: str
    system: list[BodyValues]


class Verdict(BaseModel):
    # null when the system passes every check a keyed orbit has to
    reason: Rejection | None
    # counted from 0, where the checks can tell which body and when
    body_index: int | None
    time: float | None


class Validation(BaseModel):
    # the recentered system on the keystream's schedule, as keyed derivation runs it, up to any
    # stall
    sample_times: list[float]
    steps: SampledPositions
    verdict: Verdict


class KeyedDerivation(BaseModel):
    # both on the keystream's schedule, the public one recentered as keyed derivation runs it
    sample_times: list[float]
    public_steps: SampledPositions
    keyed_steps: SampledPositions
    # phase space distance between the two at each sample
    separation: list[float]
    keystream: str
    extractor: Extractor
    # sample i made keystream bytes i * bytes_per_sample up to the next sample's
    bytes_per_sample: int
    rejections: list[Rejection]
    derive_seconds: float


class Sealed(BaseModel):
    # hex of the nonce, or the keyed or public key format's whole header, then the message xored
    # with the keystream
    ciphertext: str


class PublicKeySealed(Sealed):
    # from the secret key the one-time key makes, which never leaves the server
    orbit: KeyedDerivation


class Opened(BaseModel):
    plaintext: str
    # true when the bytes aren't utf-8, as a wrong seed almost always gives, and plaintext is
    # their hex
    hex: bool


class KeyedOpened(Opened):
    # from the ciphertext's header, so the app can show the orbits it came from
    system: list[BodyValues]
    spread: float
    nonce: str


class PublicKeyOpened(KeyedOpened):
    # from the secret key the private key makes, which never leaves the server
    orbit: KeyedDerivation


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    # pydantic's own report quotes what was sent, which can hold a seed, so only say where and what
    problems = [
        # its location is the character the parser stopped at, not a field
        'body: not valid JSON'
        if problem['type'] == 'json_invalid'
        else f'{".".join(str(part) for part in problem["loc"][1:]) or "body"}: {problem["msg"]}'
        for problem in error.errors()
    ]
    return JSONResponse({'detail': '; '.join(problems)}, status_code=400)


@app.exception_handler(IntegrationStalled)
def stalled(request: Request, error: IntegrationStalled) -> JSONResponse:
    return JSONResponse({'detail': str(error)}, status_code=422)


def from_hex(text: str, name: str) -> bytes:
    # never quotes the text, which may be a seed
    if not re.fullmatch('(?:[0-9a-fA-F]{2})*', text):
        raise HTTPException(400, f'{name} must be hex, two digits a byte')
    return bytes.fromhex(text)


def fixed_hex(text: str, size: int, name: str) -> bytes:
    value = from_hex(text, name)
    if len(value) != size:
        raise HTTPException(400, f'{name} must be {size} bytes')
    return value


def demo_value(values: dict[str, bytes], name: str, kind: str) -> bytes:
    # never quotes the name either, in case a seed went in the wrong field
    if name not in values:
        raise HTTPException(400, f'unknown demo {kind}, GET /api/demo-keys lists them')
    return values[name]


def key_bytes(key: Key) -> tuple[bytes, bytes]:
    demo_seed, demo_nonce, seed, nonce = key.demo_seed, key.demo_nonce, key.seed, key.nonce
    if demo_seed is not None and demo_nonce is not None and seed is None and nonce is None:
        return demo_value(DEMO_SEEDS, demo_seed, 'seed'), demo_value(
            DEMO_NONCES, demo_nonce, 'nonce'
        )
    if seed is not None and nonce is not None and demo_seed is None and demo_nonce is None:
        return fixed_hex(seed, SEED_SIZE, 'seed'), fixed_hex(nonce, NONCE_SIZE, 'nonce')
    raise HTTPException(400, KEY_FORMS)


def seed_bytes(key: SeedKey) -> bytes:
    if key.demo_seed is not None and key.seed is None:
        return demo_value(DEMO_SEEDS, key.demo_seed, 'seed')
    if key.seed is not None and key.demo_seed is None:
        return fixed_hex(key.seed, SEED_SIZE, 'seed')
    raise HTTPException(400, SEED_FORMS)


def requested_bodies(request: RunRequest) -> list[Body]:
    if request.preset is not None and request.bodies is None:
        if request.preset not in PRESETS:
            raise HTTPException(400, f'unknown preset, one of: {", ".join(PRESETS)}')
        return PRESETS[request.preset]()
    if request.bodies is not None and request.preset is None:
        return [Body(**body.model_dump()) for body in request.bodies]
    raise HTTPException(400, 'give either preset or bodies')


def refused(error: ValueError) -> HTTPException:
    # a system the physics can't serve, as opposed to a request that is malformed
    return HTTPException(422 if isinstance(error, Unkeyable) else 400, str(error))


def body_values(bodies: list[Body]) -> list[BodyValues]:
    return [BodyValues(**asdict(body)) for body in bodies]


def finite(*values: NDArray[np.float64]) -> None:
    # bodies that start on top of each other, or extreme values, give nan, which json can't carry
    if not all(np.isfinite(array).all() for array in values):
        raise HTTPException(422, 'the integration broke down: some values are not finite')


def sampled_positions(trajectory: Trajectory | Steps) -> SampledPositions:
    # bodies first, so each body's track is one list the frontend can draw as it is
    samples, bodies, _ = trajectory.positions.shape
    tracks = trajectory.positions.transpose(1, 0, 2).reshape(bodies, 3 * samples)
    return SampledPositions(times=trajectory.times.tolist(), positions=tracks.tolist())


def drawn_steps(trajectory: Trajectory) -> SampledPositions:
    steps = trajectory.steps
    flat = steps.positions.reshape(len(steps.times), -1)
    last = len(steps.times) - 1
    kept: list[int] = []
    for index in range(len(steps.times)):
        if not kept or index == last or np.abs(flat[index] - flat[kept[-1]]).max() >= DRAWN_MOVE:
            kept.append(index)
    return sampled_positions(
        Steps(times=steps.times[kept], positions=rounded(steps.positions[kept]))
    )


def message_bytes(message: str) -> bytes:
    try:
        return message.encode()
    except UnicodeEncodeError:
        # json can carry a lone surrogate, which utf-8 can't
        raise HTTPException(400, 'message is not valid unicode text') from None


def opened_text(plaintext: bytes) -> tuple[str, bool]:
    # hex, and true, when the bytes aren't utf-8
    try:
        return plaintext.decode(), False
    except UnicodeDecodeError:
        return plaintext.hex(), True


def keyed_orbit(secret: bytes, nonce: bytes, system: list[Body], spread: float) -> KeyedDerivation:
    params = DEFAULT_PARAMS
    start = time.perf_counter()
    try:
        bodies, rejections = derive_keyed(secret, nonce, system, spread, params)
    except ValueError as error:
        raise refused(error) from None
    seconds = time.perf_counter() - start
    # both again, recording their steps; derive_keyed has already run the public system to the
    # end
    public, _ = checked_public(system, params)
    keyed = run(bodies, sampling_window(params.keystream), record_steps=True)
    return KeyedDerivation(
        sample_times=keyed.times.tolist(),
        public_steps=drawn_steps(public),
        keyed_steps=drawn_steps(keyed),
        separation=phase_space_separation(public, keyed).tolist(),
        keystream=keystream_from_run(keyed, params.keystream).hex(),
        extractor=params.keystream.extractor,
        bytes_per_sample=bits_per_sample(params.keystream) // 8,
        rejections=rejections,
        derive_seconds=seconds,
    )


def rounded(values: NDArray[np.float64]) -> NDArray[np.float64]:
    # as the double closest to the rounded decimal, so json writes the short form
    nonzero = values != 0.0
    magnitudes = np.floor(np.log10(np.abs(values), where=nonzero, out=np.zeros_like(values)))
    scales = 10.0 ** (DRAWN_DIGITS - 1 - magnitudes)
    return np.rint(values * scales) / scales


@app.get('/api/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}


@app.get('/api/demo-keys')
def demo_keys() -> DemoKeys:
    # seeds go by name only, even the demo ones; a nonce travels in the clear anyway
    return DemoKeys(
        seeds=list(DEMO_SEEDS),
        nonces=[DemoNonce(name=name, nonce=nonce.hex()) for name, nonce in DEMO_NONCES.items()],
    )


@app.post('/api/derive')
def derive(request: DeriveRequest) -> Derivation:
    seed, nonce = key_bytes(request.key)
    params = DEFAULT_PARAMS
    start = time.perf_counter()
    try:
        bodies, rejections = derive_with_rejections(seed, nonce, params.seeding, params.keystream)
    except ValueError as error:
        # every candidate rejected, which the default max_attempts makes vanishingly unlikely
        raise HTTPException(422, str(error)) from None
    seconds = time.perf_counter() - start
    # the accepted candidate again, recording its steps, which leaves its run as it was
    window = run(bodies, sampling_window(params.keystream), record_steps=True)
    return Derivation(
        bodies=body_values(bodies),
        sample_times=window.times.tolist(),
        steps=drawn_steps(window),
        keystream=keystream_from_run(window, params.keystream).hex(),
        extractor=params.keystream.extractor,
        bytes_per_sample=bits_per_sample(params.keystream) // 8,
        rejections=rejections,
        derive_seconds=seconds,
    )


@app.post('/api/run')
def twin_run(request: RunRequest) -> TwinRun:
    bodies = requested_bodies(request)
    nudged_bodies = perturb(bodies, NUDGED_BODY, NUDGED_FIELD, request.nudge)
    original, nudged = run_twins(bodies, nudged_bodies, TWIN_RUN)
    separation = phase_space_separation(original, nudged)
    finite(original.positions, nudged.positions, separation)
    return TwinRun(
        bodies=body_values(bodies),
        nudge=Nudge(body_index=NUDGED_BODY, field=NUDGED_FIELD, amount=request.nudge),
        original=sampled_positions(original),
        nudged=sampled_positions(nudged),
        separation=separation.tolist(),
    )


@app.get('/api/systems')
def starting_systems() -> list[StartingSystem]:
    params = DEFAULT_PARAMS
    named = {name: preset() for name, preset in PRESETS.items()}
    for seed_name, seed in DEMO_SEEDS.items():
        for nonce_name, nonce in DEMO_NONCES.items():
            bodies = derive_bodies(seed, nonce, params.seeding, params.keystream)
            named[f'{seed_name}, {nonce_name}'] = bodies
    return [StartingSystem(name=name, system=body_values(bodies)) for name, bodies in named.items()]


@app.get('/api/systems/random')
def random_system() -> list[BodyValues]:
    params = DEFAULT_PARAMS
    # the seed and nonce never leave here; validate recenters again, and the rounding that moves
    # changes a chaotic run enough that about 1 in 8 derived systems escapes there, so those are
    # drawn again
    while True:
        seed = secrets.token_bytes(SEED_SIZE)
        bodies = derive_bodies(seed, new_nonce(), params.seeding, params.keystream)
        if checked_public(bodies, params)[1].reason is None:
            return body_values(bodies)


@app.post('/api/validate')
def validate(request: SystemRequest) -> Validation:
    params = DEFAULT_PARAMS
    system = [Body(**body.model_dump()) for body in request.system]
    try:
        trajectory, verdict = checked_public(system, params)
    except ValueError as error:
        raise refused(error) from None
    finite(trajectory.positions)
    return Validation(
        sample_times=trajectory.times.tolist(),
        steps=drawn_steps(trajectory),
        verdict=Verdict(**asdict(verdict)),
    )


@app.post('/api/keyed/derive')
def keyed_derive(request: KeyedDeriveRequest) -> KeyedDerivation:
    secret = fixed_hex(request.secret, SEED_SIZE, 'secret key')
    nonce = fixed_hex(request.nonce, NONCE_SIZE, 'nonce')
    system = [Body(**body.model_dump()) for body in request.system]
    return keyed_orbit(secret, nonce, system, request.spread)


@app.post('/api/encrypt')
def encrypt_message(request: EncryptRequest) -> Sealed:
    seed, nonce = key_bytes(request.key)
    plaintext = message_bytes(request.message)
    try:
        ciphertext = encrypt(seed, nonce, plaintext, DEFAULT_PARAMS)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    return Sealed(ciphertext=ciphertext.hex())


@app.post('/api/decrypt')
def decrypt_message(request: DecryptRequest) -> Opened:
    seed = seed_bytes(request.key)
    ciphertext = from_hex(request.ciphertext, 'ciphertext')
    try:
        plaintext = decrypt(seed, ciphertext, DEFAULT_PARAMS)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None
    text, is_hex = opened_text(plaintext)
    return Opened(plaintext=text, hex=is_hex)


@app.post('/api/keyed/encrypt')
def keyed_encrypt_message(request: KeyedEncryptRequest) -> Sealed:
    secret = fixed_hex(request.secret, SEED_SIZE, 'secret key')
    nonce = None if request.nonce is None else fixed_hex(request.nonce, NONCE_SIZE, 'nonce')
    system = [Body(**body.model_dump()) for body in request.system]
    plaintext = message_bytes(request.message)
    try:
        ciphertext = keyed_encrypt(
            secret, system, request.spread, plaintext, DEFAULT_PARAMS, nonce=nonce
        )
    except ValueError as error:
        raise refused(error) from None
    return Sealed(ciphertext=ciphertext.hex())


@app.post('/api/keyed/decrypt')
def keyed_decrypt_message(request: KeyedDecryptRequest) -> KeyedOpened:
    secret = fixed_hex(request.secret, SEED_SIZE, 'secret key')
    ciphertext = from_hex(request.ciphertext, 'ciphertext')
    try:
        nonce, spread, system = read_header(ciphertext)
        plaintext = keyed_decrypt(secret, ciphertext, DEFAULT_PARAMS)
    except ValueError as error:
        raise refused(error) from None
    text, is_hex = opened_text(plaintext)
    return KeyedOpened(
        plaintext=text, hex=is_hex, system=body_values(system), spread=spread, nonce=nonce.hex()
    )


@app.post('/api/public-key/encrypt')
def public_key_encrypt_message(request: PublicKeyEncryptRequest) -> PublicKeySealed:
    recipient = fixed_hex(request.public_key, KEY_SIZE, 'public key')
    system = [Body(**body.model_dump()) for body in request.system]
    plaintext = message_bytes(request.message)
    # made here rather than inside the cipher, so the keyed orbit below is the message's own
    one_time, nonce = new_keypair(), new_nonce()
    try:
        ciphertext = encrypt_to_public_key(
            recipient,
            system,
            request.spread,
            plaintext,
            DEFAULT_PARAMS,
            one_time=one_time,
            nonce=nonce,
        )
    except ValueError as error:
        raise refused(error) from None
    secret = sender_secret_key(one_time, recipient)
    return PublicKeySealed(
        ciphertext=ciphertext.hex(), orbit=keyed_orbit(secret, nonce, system, request.spread)
    )


@app.post('/api/public-key/decrypt')
def public_key_decrypt_message(request: PublicKeyDecryptRequest) -> PublicKeyOpened:
    recipient = keypair(fixed_hex(request.private_key, KEY_SIZE, 'private key'))
    ciphertext = from_hex(request.ciphertext, 'ciphertext')
    try:
        one_time_public, keyed = split_ciphertext(ciphertext)
        nonce, spread, system = read_header(keyed)
        secret = recipient_secret_key(recipient, one_time_public)
        plaintext = keyed_decrypt(secret, keyed, DEFAULT_PARAMS)
    except ValueError as error:
        raise refused(error) from None
    text, is_hex = opened_text(plaintext)
    return PublicKeyOpened(
        plaintext=text,
        hex=is_hex,
        system=body_values(system),
        spread=spread,
        nonce=nonce.hex(),
        orbit=keyed_orbit(secret, nonce, system, spread),
    )
