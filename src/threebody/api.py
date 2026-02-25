import re
import time
from dataclasses import asdict

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from threebody.chaos import BodyField, perturb, phase_space_separation, run_twins
from threebody.config_files import DEFAULT_PARAMS
from threebody.keystream import Extractor, bits_per_sample, keystream_from_run, sampling_window
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, PRESETS
from threebody.seeding import NONCE_SIZE, SEED_SIZE, Rejection, derive_with_rejections
from threebody.simulation import Body, IntegrationStalled, RunConfig, Trajectory, run

KEY_FORMS = 'a key is either demo_seed and demo_nonce, or seed and nonce as hex'
# long enough for the pythagorean escape at about t = 60, sampled as often as the keystream
TWIN_RUN = RunConfig(duration=70.0, sample_interval=0.1)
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


class Key(Strict):
    demo_seed: str | None = None
    demo_nonce: str | None = None
    seed: str | None = None
    nonce: str | None = None


class DeriveRequest(Strict):
    key: Key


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


class SampledPositions(BaseModel):
    times: list[float]
    # one flat list per body: x, y and z at each sample in turn
    positions: list[list[float]]


class Derivation(BaseModel):
    bodies: list[BodyValues]
    trajectory: SampledPositions
    keystream: str
    extractor: Extractor
    # sample i made keystream bytes i * bytes_per_sample up to the next sample's
    bytes_per_sample: int
    rejections: list[Rejection]
    derive_seconds: float


class Nudge(BaseModel):
    # counted from 1, as the notebooks label them
    body: int
    field: BodyField
    amount: float


class TwinRun(BaseModel):
    bodies: list[BodyValues]
    nudge: Nudge
    original: SampledPositions
    nudged: SampledPositions
    # phase space distance between the two at each sample
    separation: list[float]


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


def from_hex(text: str, size: int, name: str) -> bytes:
    # never quotes the text, which may be a seed
    if not re.fullmatch(f'[0-9a-fA-F]{{{2 * size}}}', text):
        raise HTTPException(400, f'{name} must be {size} bytes as hex')
    return bytes.fromhex(text)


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
        return from_hex(seed, SEED_SIZE, 'seed'), from_hex(nonce, NONCE_SIZE, 'nonce')
    raise HTTPException(400, KEY_FORMS)


def requested_bodies(request: RunRequest) -> list[Body]:
    if request.preset is not None and request.bodies is None:
        if request.preset not in PRESETS:
            raise HTTPException(400, f'unknown preset, one of: {", ".join(PRESETS)}')
        return PRESETS[request.preset]()
    if request.bodies is not None and request.preset is None:
        return [Body(**body.model_dump()) for body in request.bodies]
    raise HTTPException(400, 'give either preset or bodies')


def sampled_positions(trajectory: Trajectory) -> SampledPositions:
    # bodies first, so each body's track is one list the frontend can draw as it is
    samples, bodies, _ = trajectory.positions.shape
    tracks = trajectory.positions.transpose(1, 0, 2).reshape(bodies, 3 * samples)
    return SampledPositions(times=trajectory.times.tolist(), positions=tracks.tolist())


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
    window = run(bodies, sampling_window(params.keystream))
    return Derivation(
        bodies=[BodyValues(**asdict(body)) for body in bodies],
        trajectory=sampled_positions(window),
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
    # bodies that start on top of each other, or extreme values, give nan, which json can't carry
    returned = (original.positions, nudged.positions, separation)
    if not all(np.isfinite(values).all() for values in returned):
        raise HTTPException(422, 'the integration broke down: some values are not finite')
    return TwinRun(
        bodies=[BodyValues(**asdict(body)) for body in bodies],
        nudge=Nudge(body=NUDGED_BODY + 1, field=NUDGED_FIELD, amount=request.nudge),
        original=sampled_positions(original),
        nudged=sampled_positions(nudged),
        separation=separation.tolist(),
    )
