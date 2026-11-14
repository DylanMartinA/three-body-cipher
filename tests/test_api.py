import ast
import functools
import hashlib
import inspect
import itertools
import json
import logging
import math
import struct
from collections.abc import Iterator
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import httpx2
import numpy as np
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from numpy.typing import NDArray

from threebody.api import DRAWN_MOVE, KEY_FORMS, SEED_FORMS, TWIN_RUN, app, rounded
from threebody.chaos import perturb, phase_space_separation
from threebody.cipher import decrypt, encrypt
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import derive_keyed, keyed_candidate
from threebody.keyed_cipher import FORMAT_TAG, HEADER_SIZE, keyed_decrypt, keyed_encrypt
from threebody.keystream import DEFAULT_KEYSTREAM, capacity, keystream_from_run, sampling_window
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, drifting_orbit, figure_eight, pythagorean
from threebody.public_key import Keypair, keypair, sender_secret_key
from threebody.public_key_cipher import HEADER_SIZE as PUBLIC_KEY_HEADER_SIZE
from threebody.public_key_cipher import decrypt_with_private_key, encrypt_to_public_key
from threebody.seeding import DEFAULT_SEEDING, NONCE_SIZE, derive_bodies, to_center_of_mass_frame
from threebody.simulation import Body, Steps, first_samples, run

NONCE = bytes(NONCE_SIZE)
# derives in about 0.05 s with the defaults and NONCE
FAST_SEED = hashlib.sha256(bytes([34])).digest()
# the first two candidates with NONCE each eject a body inside the window
REJECTED_FIRST = hashlib.sha256(bytes([4])).digest()
SECRET = hashlib.sha256(b'api keyed secret').digest()
OTHER_SECRET = hashlib.sha256(b'api other keyed secret').digest()
RECIPIENT = keypair(hashlib.sha256(b'api recipient private key').digest())
OTHER_RECIPIENT = keypair(hashlib.sha256(b'api other recipient private key').digest())
# what the api draws for each public key message in turn, so every keystream it sends back is fixed
ONE_TIME_KEYS = [
    keypair(hashlib.sha256(b'api one-time key %d' % index).digest()) for index in range(2)
]
ONE_TIME_NONCES = [
    hashlib.sha256(b'api one-time nonce %d' % index).digest()[:NONCE_SIZE] for index in range(2)
]
# a wrong private key's secret key is the one the one-time key makes with its public key
DERIVED_SECRETS = [
    sender_secret_key(one_time, recipient.public)
    for one_time in ONE_TIME_KEYS
    for recipient in (RECIPIENT, OTHER_RECIPIENT)
]
TEST_SECRETS = [
    FAST_SEED,
    REJECTED_FIRST,
    *DEMO_SEEDS.values(),
    SECRET,
    OTHER_SECRET,
    RECIPIENT.private,
    OTHER_RECIPIENT.private,
    *(one_time.private for one_time in ONE_TIME_KEYS),
    *DERIVED_SECRETS,
]
DEMO_KEY = {'demo_seed': 'demo seed 2', 'demo_nonce': 'demo nonce 2'}
HEX_KEY = {'seed': FAST_SEED.hex(), 'nonce': NONCE.hex()}
MESSAGE = 'Meet at the old bridge at noon. Déjà vu.'
# body 1's x moved by 1e-14 stalls ias15 at the first step
STALLING = perturb(figure_eight(), 0, 'x', 1e-14)
# bodies 1 and 3 a little under the 1e-5 that stalls a head-on fall
NEARLY_COINCIDENT = [
    *figure_eight()[:2],
    Body(mass=1.0, x=0.97000436 + 9e-6, y=-0.24308753, z=0.0, vx=0.0, vy=0.0, vz=0.0),
]
UNBOUND = [replace(body, vx=10.0 * (index - 1)) for index, body in enumerate(pythagorean())]
# off the drifting orbit as keyed derivation would put it, with the secret test_keyed measured it
# with, but not recentered, which validate does
STALLING_CANDIDATE = keyed_candidate(
    hashlib.sha256(b'keyed test secret').digest(), NONCE, drifting_orbit(), 1e-7, 6
)
WINDOW = sampling_window(DEFAULT_KEYSTREAM)


def secret_runs() -> list[str]:
    # any 4 byte run of a seed, secret key or private key would be a leak, not just the whole of it
    return [secret.hex()[start : start + 8] for secret in TEST_SECRETS for start in range(57)]


def texts(value: Any) -> Iterator[str]:
    # strings and keys only, since a float's digits can match a run of a secret's hex that
    # happens to be all digits, and the orbits hold over a million of them
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from texts(item)


@pytest.fixture
def client(caplog: pytest.LogCaptureFixture) -> Iterator[TestClient]:
    responses: list[str] = []

    def keep(response: httpx2.Response) -> None:
        response.read()
        # every response the api sends is json, errors included
        responses.append('\n'.join(texts(response.json())))

    caplog.set_level(logging.DEBUG)
    with TestClient(app) as test_client:
        test_client.event_hooks = {'request': [], 'response': [keep]}
        yield test_client
    seen = '\n'.join([*responses, *(record.getMessage() for record in caplog.records)]).lower()
    assert responses
    assert [piece for piece in secret_runs() if piece in seen] == []


@pytest.fixture
def one_time_keys(monkeypatch: pytest.MonkeyPatch) -> list[Keypair]:
    keys, nonces = iter(ONE_TIME_KEYS), iter(ONE_TIME_NONCES)
    monkeypatch.setattr('threebody.api.new_keypair', lambda: next(keys))
    monkeypatch.setattr('threebody.api.new_nonce', lambda: next(nonces))
    return ONE_TIME_KEYS


def body_dicts(bodies: list[Body]) -> list[dict[str, float]]:
    return [asdict(body) for body in bodies]


def tracks(positions: list[list[float]]) -> NDArray[np.float64]:
    # back to samples, bodies, xyz
    return np.array(positions).reshape(len(positions), -1, 3).transpose(1, 0, 2)


@functools.cache
def demo_system(seed_name: str, nonce_name: str) -> tuple[Body, ...]:
    seed, nonce = DEMO_SEEDS[seed_name], DEMO_NONCES[nonce_name]
    return tuple(derive_bodies(seed, nonce, DEFAULT_SEEDING, DEFAULT_KEYSTREAM))


def keyed_request(bodies: list[Body], **fields: Any) -> dict[str, Any]:
    return {'system': body_dicts(bodies), 'secret': SECRET.hex(), **fields}


def assert_drawn_from(drawn: dict[str, Any], recorded: Steps) -> None:
    # every drawn step is one the run took, from its first to its last
    times = np.array(drawn['times'])
    kept = np.searchsorted(recorded.times, times)
    np.testing.assert_array_equal(recorded.times[kept], times)
    np.testing.assert_array_equal(rounded(recorded.positions[kept]), tracks(drawn['positions']))
    assert (kept[0], kept[-1]) == (0, len(recorded.times) - 1)
    # and a step is left out only while every body stays within DRAWN_MOVE of the last drawn one
    for start, end in itertools.pairwise(kept):
        offsets = np.abs(recorded.positions[start + 1 : end + 1] - recorded.positions[start])
        moves = offsets.max(axis=(1, 2))
        assert np.all(moves[:-1] < DRAWN_MOVE)
        assert moves[-1] >= DRAWN_MOVE or end == kept[-1]


def public_key_request(bodies: list[Body], **fields: Any) -> dict[str, Any]:
    return {
        'system': body_dicts(bodies),
        'public_key': RECIPIENT.public.hex(),
        'message': MESSAGE,
        **fields,
    }


def sealed_to_recipient(bodies: list[Body]) -> bytes:
    return encrypt_to_public_key(
        RECIPIENT.public,
        bodies,
        1e-6,
        MESSAGE.encode(),
        DEFAULT_PARAMS,
        one_time=ONE_TIME_KEYS[0],
        nonce=ONE_TIME_NONCES[0],
    )


def without_seconds(orbit: dict[str, Any]) -> dict[str, Any]:
    return {name: value for name, value in orbit.items() if name != 'derive_seconds'}


def detail(response: httpx2.Response, status: int) -> str:
    assert response.status_code == status
    message = response.json()['detail']
    assert isinstance(message, str)
    return message


def test_every_endpoint_is_a_plain_function_so_it_runs_in_the_threadpool() -> None:
    routes = [route for route in app.routes if isinstance(route, APIRoute)]
    assert {route.path for route in routes} == {
        '/api/health',
        '/api/demo-keys',
        '/api/derive',
        '/api/run',
        '/api/systems',
        '/api/systems/random',
        '/api/validate',
        '/api/keyed/derive',
        '/api/keyed/encrypt',
        '/api/keyed/decrypt',
        '/api/public-key/encrypt',
        '/api/public-key/decrypt',
        '/api/encrypt',
        '/api/decrypt',
    }
    assert not any(inspect.iscoroutinefunction(route.endpoint) for route in routes)


def test_core_modules_never_import_the_api() -> None:
    package = Path(__file__).parent.parent / 'src' / 'threebody'
    importers = []
    for module in package.glob('*.py'):
        if module.name in ('api.py', 'api_models.py', 'cli.py'):
            continue
        for node in ast.walk(ast.parse(module.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module in (
                'threebody.api',
                'threebody.api_models',
            ):
                importers.append(module.name)
    assert importers == []


def test_health_says_ok(client: TestClient) -> None:
    response = client.get('/api/health')
    assert (response.status_code, response.json()) == (200, {'status': 'ok'})


def test_demo_keys_name_the_seeds_and_show_the_public_nonces(client: TestClient) -> None:
    response = client.get('/api/demo-keys')
    assert response.status_code == 200
    assert response.json() == {
        'seeds': list(DEMO_SEEDS),
        'nonces': [{'name': name, 'nonce': nonce.hex()} for name, nonce in DEMO_NONCES.items()],
    }


def test_derive_gives_the_orbit_and_keystream_a_demo_key_makes(client: TestClient) -> None:
    response = client.post('/api/derive', json={'key': DEMO_KEY})
    assert response.status_code == 200
    derived = response.json()
    seed, nonce = DEMO_SEEDS['demo seed 2'], DEMO_NONCES['demo nonce 2']
    bodies = derive_bodies(seed, nonce, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    window = run(bodies, sampling_window(DEFAULT_KEYSTREAM))
    assert derived['bodies'] == body_dicts(bodies)
    np.testing.assert_array_equal(derived['sample_times'], window.times)
    assert derived['keystream'] == keystream_from_run(window, DEFAULT_KEYSTREAM).hex()
    assert (derived['extractor'], derived['bytes_per_sample']) == ('hashed', 32)
    assert derived['derive_seconds'] > 0.0


def test_derive_takes_a_seed_and_nonce_as_hex(client: TestClient) -> None:
    derived = client.post('/api/derive', json={'key': HEX_KEY}).json()
    bodies = derive_bodies(FAST_SEED, NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    assert derived['bodies'] == body_dicts(bodies)


def test_derive_lists_why_each_earlier_candidate_was_rejected(client: TestClient) -> None:
    key = {'seed': REJECTED_FIRST.hex(), 'nonce': NONCE.hex()}
    derived = client.post('/api/derive', json={'key': key}).json()
    assert derived['rejections'] == ['escape', 'escape']


def test_each_sample_makes_bytes_per_sample_of_the_keystream(client: TestClient) -> None:
    derived = client.post('/api/derive', json={'key': DEMO_KEY}).json()
    stream = bytes.fromhex(derived['keystream'])
    per_sample = derived['bytes_per_sample']
    assert len(stream) == len(derived['sample_times']) * per_sample
    bodies = [Body(**body) for body in derived['bodies']]
    first = first_samples(run(bodies, sampling_window(DEFAULT_KEYSTREAM)), 1)
    assert stream[:per_sample] == keystream_from_run(first, DEFAULT_KEYSTREAM)


@pytest.mark.parametrize(
    ('key', 'message'),
    [
        ({'seed': 'zz' * 32, 'nonce': NONCE.hex()}, 'seed must be hex, two digits a byte'),
        ({'seed': FAST_SEED.hex()[:-2], 'nonce': NONCE.hex()}, 'seed must be 32 bytes'),
        ({'seed': FAST_SEED.hex(), 'nonce': NONCE.hex() + '00'}, 'nonce must be 16 bytes'),
        (
            {'seed': FAST_SEED.hex() + ' ', 'nonce': NONCE.hex()},
            'seed must be hex, two digits a byte',
        ),
        ({'demo_seed': 'demo seed 2'}, KEY_FORMS),
        ({'demo_seed': 'demo seed 2', 'nonce': NONCE.hex()}, KEY_FORMS),
        ({}, KEY_FORMS),
        (
            {'demo_seed': 'demo seed 9', 'demo_nonce': 'demo nonce 2'},
            'unknown demo seed, GET /api/demo-keys lists them',
        ),
        (
            {'demo_seed': 'demo seed 2', 'demo_nonce': 'demo nonce 9'},
            'unknown demo nonce, GET /api/demo-keys lists them',
        ),
        ({'seed': 5, 'nonce': NONCE.hex()}, 'key.seed: Input should be a valid string'),
        ({**DEMO_KEY, 'salt': 'x'}, 'key.salt: Extra inputs are not permitted'),
    ],
    ids=[
        'not hex',
        'short seed',
        'long nonce',
        'trailing space',
        'demo seed alone',
        'mixed forms',
        'empty',
        'unknown seed',
        'unknown nonce',
        'not a string',
        'extra field',
    ],
)
def test_derive_refuses_a_bad_key_with_a_clear_message(
    client: TestClient, key: dict[str, Any], message: str
) -> None:
    assert detail(client.post('/api/derive', json={'key': key}), 400) == message


def test_a_body_that_is_not_json_gets_a_clear_message(client: TestClient) -> None:
    response = client.post(
        '/api/derive', content=b'{"key": ', headers={'content-type': 'application/json'}
    )
    assert detail(response, 400) == 'body: not valid JSON'


def test_a_missing_field_is_named(client: TestClient) -> None:
    assert detail(client.post('/api/derive', json={}), 400) == 'key: Field required'


def test_derive_reports_a_key_whose_every_candidate_is_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # every candidate is unbound at these speeds
    hopeless = replace(DEFAULT_SEEDING, velocity_range=(50.0, 60.0), max_attempts=3)
    monkeypatch.setattr('threebody.api.DEFAULT_PARAMS', replace(DEFAULT_PARAMS, seeding=hopeless))
    response = client.post('/api/derive', json={'key': DEMO_KEY})
    assert detail(response, 422) == 'no acceptable config in 3 attempts'


def test_run_gives_a_preset_its_nudged_copy_and_their_separation(client: TestClient) -> None:
    response = client.post('/api/run', json={'preset': 'pythagorean'})
    assert response.status_code == 200
    twins = response.json()
    nudged_bodies = perturb(pythagorean(), 0, 'vx', 1e-8)
    original, nudged = run(pythagorean(), TWIN_RUN), run(nudged_bodies, TWIN_RUN)
    assert twins['bodies'] == body_dicts(pythagorean())
    assert twins['nudge'] == {'body_index': 0, 'field': 'vx', 'amount': 1e-8}
    np.testing.assert_array_equal(tracks(twins['original']['positions']), original.positions)
    np.testing.assert_array_equal(tracks(twins['nudged']['positions']), nudged.positions)
    np.testing.assert_array_equal(twins['original']['times'], original.times)
    separation = phase_space_separation(original, nudged)
    np.testing.assert_array_equal(twins['separation'], separation)
    # the pythagorean problem is chaotic, so the copies part
    assert twins['separation'][-1] > 1e4 * twins['separation'][0]


def test_run_takes_explicit_bodies_and_a_nudge(client: TestClient) -> None:
    request = {'bodies': body_dicts(figure_eight()), 'nudge': 1e-6}
    twins = client.post('/api/run', json=request).json()
    nudged = run(perturb(figure_eight(), 0, 'vx', 1e-6), TWIN_RUN)
    np.testing.assert_array_equal(tracks(twins['nudged']['positions']), nudged.positions)
    assert twins['nudge']['amount'] == 1e-6


def test_run_reports_a_stall_as_its_own_error(client: TestClient) -> None:
    response = client.post('/api/run', json={'bodies': body_dicts(STALLING)})
    message = detail(response, 422)
    assert message.startswith('integration stalled at t = ')
    assert message.endswith('ias15 wanted a step under 1e-14')


@pytest.mark.filterwarnings('ignore:At least 10 predictor corrector loops')
def test_run_reports_bodies_that_start_on_top_of_each_other(client: TestClient) -> None:
    stacked = [replace(body, x=0.0, y=0.0) for body in figure_eight()]
    response = client.post('/api/run', json={'bodies': body_dicts(stacked)})
    assert detail(response, 422) == 'the integration broke down: some values are not finite'


@pytest.mark.parametrize(
    ('request_body', 'message'),
    [
        ({'preset': 'lagrange'}, 'unknown preset, one of: figure eight, pythagorean'),
        (
            {'preset': 'pythagorean', 'bodies': body_dicts(pythagorean())},
            'give either preset or bodies',
        ),
        ({}, 'give either preset or bodies'),
        (
            {'bodies': body_dicts(pythagorean())[:2]},
            'bodies: List should have at least 3 items after validation, not 2',
        ),
        (
            {'bodies': body_dicts([replace(pythagorean()[0], mass=0.0), *pythagorean()[1:]])},
            'bodies.0.mass: Input should be greater than 0',
        ),
        (
            {'bodies': [{key: 1.0 for key in ('mass', 'x', 'y')}, *body_dicts(pythagorean())[1:]]},
            'bodies.0.z: Field required; bodies.0.vx: Field required; '
            'bodies.0.vy: Field required; bodies.0.vz: Field required',
        ),
        (
            {'preset': 'pythagorean', 'nudge': 'big'},
            'nudge: Input should be a valid number, unable to parse string as a number',
        ),
    ],
    ids=[
        'unknown preset',
        'both',
        'neither',
        'two bodies',
        'zero mass',
        'missing values',
        'bad nudge',
    ],
)
def test_run_refuses_bad_input_with_a_clear_message(
    client: TestClient, request_body: dict[str, Any], message: str
) -> None:
    assert detail(client.post('/api/run', json=request_body), 400) == message


def test_run_refuses_a_nudge_that_is_not_finite(client: TestClient) -> None:
    body = b'{"preset": "pythagorean", "nudge": NaN}'
    response = client.post('/api/run', content=body, headers={'content-type': 'application/json'})
    assert detail(response, 400) == 'nudge: Input should be a finite number'


def test_encrypt_matches_the_cipher_and_decrypt_brings_the_text_back(client: TestClient) -> None:
    sealed = client.post('/api/encrypt', json={'key': DEMO_KEY, 'message': MESSAGE}).json()
    seed, nonce = DEMO_SEEDS['demo seed 2'], DEMO_NONCES['demo nonce 2']
    ciphertext = encrypt(seed, nonce, MESSAGE.encode(), DEFAULT_PARAMS)
    assert sealed == {'ciphertext': ciphertext.hex()}
    request = {'key': {'demo_seed': 'demo seed 2'}, 'ciphertext': sealed['ciphertext']}
    opened = client.post('/api/decrypt', json=request).json()
    assert opened == {'plaintext': MESSAGE, 'hex': False}


def test_a_hex_key_round_trips_too(client: TestClient) -> None:
    sealed = client.post('/api/encrypt', json={'key': HEX_KEY, 'message': MESSAGE}).json()
    request = {'key': {'seed': FAST_SEED.hex().upper()}, 'ciphertext': sealed['ciphertext']}
    opened = client.post('/api/decrypt', json=request).json()
    assert opened == {'plaintext': MESSAGE, 'hex': False}


def test_an_empty_message_seals_to_the_nonce_alone(client: TestClient) -> None:
    sealed = client.post('/api/encrypt', json={'key': HEX_KEY, 'message': ''}).json()
    assert sealed == {'ciphertext': NONCE.hex()}
    request = {'key': {'seed': FAST_SEED.hex()}, 'ciphertext': sealed['ciphertext']}
    assert client.post('/api/decrypt', json=request).json() == {'plaintext': '', 'hex': False}


def test_decrypting_with_the_wrong_seed_gives_flagged_hex(client: TestClient) -> None:
    sealed = client.post('/api/encrypt', json={'key': DEMO_KEY, 'message': MESSAGE}).json()
    request = {'key': {'demo_seed': 'demo seed 3'}, 'ciphertext': sealed['ciphertext']}
    opened = client.post('/api/decrypt', json=request).json()
    garbage = decrypt(
        DEMO_SEEDS['demo seed 3'], bytes.fromhex(sealed['ciphertext']), DEFAULT_PARAMS
    )
    assert opened == {'plaintext': garbage.hex(), 'hex': True}


def test_encrypt_refuses_a_message_over_the_cap(client: TestClient) -> None:
    cap = capacity(DEFAULT_KEYSTREAM)
    response = client.post('/api/encrypt', json={'key': DEMO_KEY, 'message': 'x' * (cap + 1)})
    assert detail(response, 400) == f'message of {cap + 1} bytes is over the {cap} byte cap'


def test_encrypt_refuses_text_that_is_not_unicode(client: TestClient) -> None:
    body = (
        b'{"key": {"demo_seed": "demo seed 2", "demo_nonce": "demo nonce 2"}, "message": "\\ud800"}'
    )
    response = client.post(
        '/api/encrypt', content=body, headers={'content-type': 'application/json'}
    )
    assert detail(response, 400) == 'message is not valid unicode text'


@pytest.mark.parametrize(
    ('request_body', 'message'),
    [
        (
            {'key': {'demo_seed': 'demo seed 2'}, 'ciphertext': 'abc'},
            'ciphertext must be hex, two digits a byte',
        ),
        (
            {'key': {'demo_seed': 'demo seed 2'}, 'ciphertext': '00' * 15},
            'ciphertext is shorter than the 16 byte nonce',
        ),
        ({'key': {}, 'ciphertext': '00' * 16}, SEED_FORMS),
        (
            {'key': {'demo_seed': 'demo seed 2', 'seed': FAST_SEED.hex()}, 'ciphertext': '00' * 16},
            SEED_FORMS,
        ),
        (
            {'key': DEMO_KEY, 'ciphertext': '00' * 16},
            'key.demo_nonce: Extra inputs are not permitted',
        ),
    ],
    ids=['odd hex', 'shorter than a nonce', 'no seed', 'both seeds', 'with a nonce'],
)
def test_decrypt_refuses_bad_input_with_a_clear_message(
    client: TestClient, request_body: dict[str, Any], message: str
) -> None:
    assert detail(client.post('/api/decrypt', json=request_body), 400) == message


def test_a_seed_sent_where_it_doesnt_belong_never_comes_back(client: TestClient) -> None:
    # the fixture checks every response and log record; these put a seed in the way of an error
    seed = FAST_SEED.hex()
    requests = [
        ('/api/derive', {'key': {'demo_seed': seed, 'demo_nonce': 'demo nonce 2'}}),
        ('/api/derive', {'key': {'seed': seed + 'ab', 'nonce': NONCE.hex()}}),
        ('/api/derive', {'key': {'seed': seed[:-1] + 'g', 'nonce': NONCE.hex()}}),
        ('/api/derive', {'key': {'seed': seed, 'nonce': seed}}),
        ('/api/derive', {'key': {'seed': seed}, 'salt': seed}),
        ('/api/derive', {'key': {'seed': [seed], 'nonce': NONCE.hex()}}),
        ('/api/encrypt', {'key': {'seed': seed, 'nonce': NONCE.hex()}, 'message': 5}),
        ('/api/decrypt', {'key': {'seed': seed, 'nonce': NONCE.hex()}, 'ciphertext': seed}),
        ('/api/decrypt', {'key': {'demo_seed': seed}, 'ciphertext': '00' * 16}),
        ('/api/run', {'preset': seed}),
    ]
    for path, request_body in requests:
        assert client.post(path, json=request_body).status_code == 400


def test_systems_lists_the_presets_and_each_demo_keys_derived_system(client: TestClient) -> None:
    response = client.get('/api/systems')
    assert response.status_code == 200
    demo_names = [(seed, nonce) for seed in DEMO_SEEDS for nonce in DEMO_NONCES]
    assert response.json() == [
        {'name': 'figure eight', 'system': body_dicts(figure_eight())},
        {'name': 'pythagorean', 'system': body_dicts(pythagorean())},
        *(
            {'name': f'{seed}, {nonce}', 'system': body_dicts(list(demo_system(seed, nonce)))}
            for seed, nonce in demo_names
        ),
    ]


def test_a_random_system_is_fresh_each_time_and_usable(client: TestClient) -> None:
    first, second = (client.get('/api/systems/random').json() for _ in range(2))
    assert first != second
    for system in (first, second):
        assert len(system) == 3
        validated = client.post('/api/validate', json={'system': system}).json()
        assert validated['verdict']['reason'] is None


def test_a_random_system_is_drawn_again_until_validate_passes_and_its_seed_is_kept_back(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # recentered again, the first seed's system has a body leaving at the end of the window
    seeds = iter([hashlib.sha256(bytes([13])).digest(), FAST_SEED])

    def drawn(size: int) -> bytes:
        return next(seeds) if size == 32 else NONCE

    monkeypatch.setattr('secrets.token_bytes', drawn)
    system = client.get('/api/systems/random').json()
    assert system == body_dicts(derive_bodies(FAST_SEED, NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM))


def test_validate_runs_the_recentered_system_on_the_keystream_schedule(
    client: TestClient,
) -> None:
    # off center, so recentering shows; the figure eight would pick up rounding and stall
    demo = demo_system('demo seed 2', 'demo nonce 2')
    shifted = [replace(body, x=body.x + 1.0, vy=body.vy + 0.25) for body in demo]
    response = client.post('/api/validate', json={'system': body_dicts(shifted)})
    assert response.status_code == 200
    validated = response.json()
    window = run(to_center_of_mass_frame(shifted), WINDOW, record_steps=True)
    np.testing.assert_array_equal(validated['sample_times'], window.times)
    assert_drawn_from(validated['steps'], window.steps)
    assert validated['verdict'] == {'reason': None, 'body_index': None, 'time': None}


@pytest.mark.parametrize(
    ('bodies', 'verdict', 'samples'),
    [
        (UNBOUND, {'reason': 'unbound', 'body_index': None, 'time': None}, 501),
        (
            STALLING_CANDIDATE,
            {'reason': 'stall', 'body_index': None, 'time': pytest.approx(16.6214, abs=1e-4)},
            67,
        ),
        (drifting_orbit(), {'reason': 'escape', 'body_index': 0, 'time': 32.8}, 501),
        (pythagorean(), {'reason': 'leaving', 'body_index': 0, 'time': 60.0}, 501),
    ],
    ids=['unbound', 'stall', 'escape', 'leaving'],
)
def test_validate_says_why_a_system_is_no_starting_point(
    client: TestClient, bodies: list[Body], verdict: dict[str, Any], samples: int
) -> None:
    validated = client.post('/api/validate', json={'system': body_dicts(bodies)}).json()
    assert validated['verdict'] == verdict
    assert len(validated['sample_times']) == samples
    steps = len(validated['steps']['times'])
    assert {len(track) for track in validated['steps']['positions']} == {3 * steps}


def test_validate_names_the_bodies_that_start_too_close(client: TestClient) -> None:
    response = client.post('/api/validate', json={'system': body_dicts(NEARLY_COINCIDENT)})
    assert detail(response, 422) == 'bodies 1 and 3 start within 1e-05 of each other'


@pytest.mark.parametrize(
    ('request_body', 'message'),
    [
        (
            {'system': body_dicts(figure_eight())[:2]},
            'system: List should have at least 3 items after validation, not 2',
        ),
        (
            {'system': body_dicts([replace(figure_eight()[0], mass=0.0), *figure_eight()[1:]])},
            'system.0.mass: Input should be greater than 0',
        ),
        (
            {'system': body_dicts([*figure_eight()[:2], replace(figure_eight()[2], vz=2.0**23)])},
            'public system positions and velocities must be finite and under 2**23',
        ),
        (
            {'bodies': body_dicts(figure_eight())},
            'system: Field required; bodies: Extra inputs are not permitted',
        ),
    ],
    ids=['two bodies', 'zero mass', 'too fast', 'wrong field'],
)
def test_validate_refuses_bad_input_with_a_clear_message(
    client: TestClient, request_body: dict[str, Any], message: str
) -> None:
    assert detail(client.post('/api/validate', json=request_body), 400) == message


def test_keyed_derive_gives_both_orbits_their_separation_and_the_keystream(
    client: TestClient,
) -> None:
    system = list(demo_system('demo seed 3', 'demo nonce 2'))
    response = client.post('/api/keyed/derive', json=keyed_request(system, nonce=NONCE.hex()))
    assert response.status_code == 200
    derived = response.json()
    bodies, rejections = derive_keyed(SECRET, NONCE, system, 1e-6, DEFAULT_PARAMS)
    public, keyed = run(to_center_of_mass_frame(system), WINDOW), run(bodies, WINDOW)
    np.testing.assert_array_equal(derived['sample_times'], keyed.times)
    np.testing.assert_array_equal(derived['separation'], phase_space_separation(public, keyed))
    assert derived['keystream'] == keystream_from_run(keyed, DEFAULT_KEYSTREAM).hex()
    assert (derived['extractor'], derived['bytes_per_sample']) == ('hashed', 32)
    assert derived['rejections'] == rejections == ['leaving', 'escape', 'escape', 'escape']
    assert derived['derive_seconds'] > 0.0


def test_keyed_derive_spreads_by_1e_6_unless_told_otherwise(client: TestClient) -> None:
    def keystream_at(**spread: float) -> str:
        request = keyed_request(figure_eight(), nonce=NONCE.hex(), **spread)
        return str(client.post('/api/keyed/derive', json=request).json()['keystream'])

    assert keystream_at() == keystream_at(spread=1e-6) != keystream_at(spread=1e-5)


@pytest.mark.parametrize(
    ('fields', 'message'),
    [
        ({'secret': 'zz' * 32}, 'secret key must be hex, two digits a byte'),
        ({'secret': SECRET.hex()[:-2]}, 'secret key must be 32 bytes'),
        ({'nonce': NONCE.hex() + '00'}, 'nonce must be 16 bytes'),
        (
            {'spread': 9e-8},
            'spread must be at least 1e-07 and under 2**23, the largest value the quantization '
            'holds',
        ),
        ({'spread': 'wide'}, 'spread: Input should be a valid number, unable to parse string'),
        ({'seed': FAST_SEED.hex()}, 'seed: Extra inputs are not permitted'),
    ],
    ids=['secret not hex', 'short secret', 'long nonce', 'small spread', 'bad spread', 'a seed'],
)
def test_keyed_derive_refuses_bad_input_with_a_clear_message(
    client: TestClient, fields: dict[str, Any], message: str
) -> None:
    request = keyed_request(figure_eight(), nonce=NONCE.hex()) | fields
    assert detail(client.post('/api/keyed/derive', json=request), 400).startswith(message)


def test_keyed_derive_needs_a_nonce_and_a_secret(client: TestClient) -> None:
    response = client.post('/api/keyed/derive', json={'system': body_dicts(figure_eight())})
    assert detail(response, 400) == 'secret: Field required; nonce: Field required'


@pytest.mark.parametrize(
    ('bodies', 'message'),
    [
        (NEARLY_COINCIDENT, 'bodies 1 and 3 start within 1e-05 of each other'),
        (UNBOUND, 'no acceptable keyed orbit in 256 attempts, the most common rejection was '),
        (STALLING, 'the public system has no run to key against: integration stalled at t = '),
    ],
    ids=['nearly coincident', 'unbound', 'stalling'],
)
def test_keyed_derive_says_why_a_system_cannot_be_keyed(
    client: TestClient, bodies: list[Body], message: str
) -> None:
    response = client.post('/api/keyed/derive', json=keyed_request(bodies, nonce=NONCE.hex()))
    assert detail(response, 422).startswith(message)


def test_keyed_derive_stops_a_public_run_at_the_step_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the figure eight takes 1621 steps to t = 10; the real limit takes seconds to reach
    monkeypatch.setattr('threebody.keyed.MAX_STEPS', 1000)
    request = keyed_request(figure_eight(), nonce=NONCE.hex())
    assert detail(client.post('/api/keyed/derive', json=request), 422) == (
        'the public system has no run to key against: integration took 1000 steps without '
        'reaching the sample at t = 10'
    )


def test_keyed_encrypt_matches_the_cipher_and_decrypt_gives_back_the_header(
    client: TestClient,
) -> None:
    system = list(demo_system('demo seed 2', 'demo nonce 2'))
    request = keyed_request(system, nonce=NONCE.hex(), spread=1e-5, message=MESSAGE)
    sealed = client.post('/api/keyed/encrypt', json=request).json()
    ciphertext = keyed_encrypt(SECRET, system, 1e-5, MESSAGE.encode(), DEFAULT_PARAMS, nonce=NONCE)
    assert sealed == {'ciphertext': ciphertext.hex()}
    opened = client.post(
        '/api/keyed/decrypt', json={'secret': SECRET.hex(), 'ciphertext': sealed['ciphertext']}
    ).json()
    assert opened == {
        'plaintext': MESSAGE,
        'hex': False,
        'system': body_dicts(system),
        'spread': 1e-5,
        'nonce': NONCE.hex(),
    }


def test_keyed_encrypt_with_the_shown_nonce_uses_the_shown_keystream(client: TestClient) -> None:
    derived = client.post(
        '/api/keyed/derive', json=keyed_request(figure_eight(), nonce=NONCE.hex())
    ).json()
    request = keyed_request(figure_eight(), nonce=NONCE.hex(), message=MESSAGE)
    ciphertext = bytes.fromhex(client.post('/api/keyed/encrypt', json=request).json()['ciphertext'])
    plaintext = MESSAGE.encode()
    stream = bytes.fromhex(derived['keystream'])[: len(plaintext)]
    assert ciphertext[HEADER_SIZE:] == bytes(a ^ b for a, b in zip(plaintext, stream, strict=True))


def test_keyed_encrypt_draws_a_fresh_nonce_when_none_is_given(client: TestClient) -> None:
    request = keyed_request(figure_eight(), message=MESSAGE)
    first, second = (
        bytes.fromhex(client.post('/api/keyed/encrypt', json=request).json()['ciphertext'])
        for _ in range(2)
    )
    nonces = {first[4:20], second[4:20]}
    assert len(nonces) == 2
    assert NONCE not in nonces
    assert first[:4] == second[:4] == FORMAT_TAG
    # spread and public system as little-endian floats, the spread at its 1e-6 default
    assert struct.unpack_from('<d', first, 20) == (1e-6,)
    for ciphertext in (first, second):
        opened = client.post(
            '/api/keyed/decrypt', json={'secret': SECRET.hex(), 'ciphertext': ciphertext.hex()}
        ).json()
        assert (opened['plaintext'], opened['nonce']) == (MESSAGE, ciphertext[4:20].hex())


def test_keyed_decrypt_with_the_wrong_secret_gives_flagged_hex(client: TestClient) -> None:
    request = keyed_request(figure_eight(), nonce=NONCE.hex(), message=MESSAGE)
    ciphertext = client.post('/api/keyed/encrypt', json=request).json()['ciphertext']
    opened = client.post(
        '/api/keyed/decrypt', json={'secret': OTHER_SECRET.hex(), 'ciphertext': ciphertext}
    ).json()
    garbage = keyed_decrypt(OTHER_SECRET, bytes.fromhex(ciphertext), DEFAULT_PARAMS)
    assert (opened['plaintext'], opened['hex']) == (garbage.hex(), True)


@pytest.mark.parametrize(
    ('fields', 'status', 'message'),
    [
        ({'message': 'x' * 16033}, 400, 'message of 16033 bytes is over the 16032 byte cap'),
        ({'nonce': NONCE.hex()[:-2]}, 400, 'nonce must be 16 bytes'),
        ({'secret': SECRET.hex() + '00'}, 400, 'secret key must be 32 bytes'),
        ({'spread': 2.0**23}, 400, 'spread must be at least 1e-07 and under 2**23'),
        ({'system': body_dicts(NEARLY_COINCIDENT)}, 422, 'bodies 1 and 3 start within 1e-05'),
        ({'system': body_dicts(UNBOUND)}, 422, 'no acceptable keyed orbit in 256 attempts'),
    ],
    ids=['over the cap', 'short nonce', 'long secret', 'wide spread', 'too close', 'unbound'],
)
def test_keyed_encrypt_refuses_what_it_cannot_seal(
    client: TestClient, fields: dict[str, Any], status: int, message: str
) -> None:
    request = keyed_request(figure_eight(), message=MESSAGE) | fields
    assert detail(client.post('/api/keyed/encrypt', json=request), status).startswith(message)


def test_keyed_encrypt_refuses_text_that_is_not_unicode(client: TestClient) -> None:
    # json.dumps escapes the lone surrogate, where httpx2 would fail to encode it
    body = json.dumps(keyed_request(figure_eight(), message='\ud800'))
    response = client.post(
        '/api/keyed/encrypt', content=body, headers={'content-type': 'application/json'}
    )
    assert detail(response, 400) == 'message is not valid unicode text'


def sealed_header(values: dict[int, float]) -> str:
    # index 0 is the spread, then mass, x, y, z, vx, vy and vz for each body in turn
    ciphertext = bytearray(
        keyed_encrypt(SECRET, figure_eight(), 1e-6, MESSAGE.encode(), DEFAULT_PARAMS, nonce=NONCE)
    )
    for index, value in values.items():
        struct.pack_into('<d', ciphertext, len(FORMAT_TAG) + NONCE_SIZE + 8 * index, value)
    return ciphertext.hex()


@pytest.mark.parametrize(
    ('ciphertext', 'status', 'message'),
    [
        ('abc', 400, 'ciphertext must be hex, two digits a byte'),
        (
            encrypt(SECRET, NONCE, MESSAGE.encode(), DEFAULT_PARAMS).hex(),
            400,
            'ciphertext does not start with the keyed format tag',
        ),
        (sealed_header({})[: 2 * (HEADER_SIZE - 1)], 400, 'ciphertext is shorter than the 196'),
        (sealed_header({0: 1e-9}), 400, 'spread must be at least 1e-07'),
        (sealed_header({0: math.inf}), 400, 'spread must be at least 1e-07'),
        (sealed_header({1: 0.0}), 400, 'public system masses must be positive and finite'),
        (sealed_header({16: math.nan}), 400, 'public system positions and velocities must be'),
        # body 3 moved onto body 1
        (
            sealed_header({16: 0.97000436 + 9e-6, 17: -0.24308753}),
            422,
            'bodies 1 and 3 start within 1e-05 of each other',
        ),
        (sealed_header({5: 50.0}), 422, 'no acceptable keyed orbit in 256 attempts'),
    ],
    ids=[
        'not hex',
        'seed cipher',
        'cut short',
        'small spread',
        'infinite spread',
        'zero mass',
        'nan position',
        'bodies together',
        'body flung out',
    ],
)
def test_keyed_decrypt_refuses_a_tampered_header(
    client: TestClient, ciphertext: str, status: int, message: str
) -> None:
    request = {'secret': SECRET.hex(), 'ciphertext': ciphertext}
    assert detail(client.post('/api/keyed/decrypt', json=request), status).startswith(message)


def test_a_secret_key_sent_where_it_doesnt_belong_never_comes_back(client: TestClient) -> None:
    # the fixture checks every response and log record; these put a secret in the way of an error
    secret, nonce = SECRET.hex(), NONCE.hex()
    system = body_dicts(figure_eight())
    requests = [
        ('/api/keyed/derive', {'system': system, 'secret': secret + 'ab', 'nonce': nonce}),
        ('/api/keyed/derive', {'system': system, 'secret': secret[:-1] + 'g', 'nonce': nonce}),
        ('/api/keyed/derive', {'system': system, 'secret': secret, 'nonce': secret}),
        ('/api/keyed/derive', {'system': system, 'secret': [secret], 'nonce': nonce}),
        ('/api/keyed/derive', {'system': system, 'secret': secret, 'spread': secret}),
        ('/api/keyed/derive', {'system': secret, 'secret': secret, 'nonce': nonce}),
        ('/api/keyed/encrypt', {'system': system, 'secret': secret, 'message': 5}),
        ('/api/keyed/encrypt', {'system': system, 'secret': secret, 'nonce': secret}),
        ('/api/keyed/decrypt', {'secret': secret, 'ciphertext': secret}),
        ('/api/keyed/decrypt', {'secret': secret + '0', 'ciphertext': ''}),
        ('/api/keyed/decrypt', {'secret': secret, 'ciphertext': '', 'nonce': secret}),
        ('/api/validate', {'system': system, 'secret': secret}),
    ]
    for path, request_body in requests:
        assert client.post(path, json=request_body).status_code == 400


def test_public_key_encrypt_matches_the_cipher_with_the_one_time_key_it_made(
    client: TestClient, one_time_keys: list[Keypair]
) -> None:
    system = list(demo_system('demo seed 2', 'demo nonce 2'))
    request = public_key_request(system, spread=1e-5)
    sealed = client.post('/api/public-key/encrypt', json=request).json()
    ciphertext = encrypt_to_public_key(
        RECIPIENT.public,
        system,
        1e-5,
        MESSAGE.encode(),
        DEFAULT_PARAMS,
        one_time=one_time_keys[0],
        nonce=ONE_TIME_NONCES[0],
    )
    assert sealed['ciphertext'] == ciphertext.hex()
    assert decrypt_with_private_key(RECIPIENT, ciphertext, DEFAULT_PARAMS) == MESSAGE.encode()


def test_public_key_encrypt_sends_back_the_keyed_orbit_its_keystream_came_from(
    client: TestClient, one_time_keys: list[Keypair]
) -> None:
    sealed = client.post('/api/public-key/encrypt', json=public_key_request(figure_eight())).json()
    # the same orbit through the keyed endpoint, given the secret key the server kept to itself
    secret = sender_secret_key(one_time_keys[0], RECIPIENT.public)
    request = keyed_request(figure_eight(), secret=secret.hex(), nonce=ONE_TIME_NONCES[0].hex())
    derived = client.post('/api/keyed/derive', json=request).json()
    assert without_seconds(sealed['orbit']) == without_seconds(derived)
    plaintext = MESSAGE.encode()
    stream = bytes.fromhex(sealed['orbit']['keystream'])[: len(plaintext)]
    body = bytes.fromhex(sealed['ciphertext'])[PUBLIC_KEY_HEADER_SIZE:]
    assert body == bytes(a ^ b for a, b in zip(plaintext, stream, strict=True))


def test_each_public_key_message_gets_its_own_one_time_key_and_nonce(
    client: TestClient, one_time_keys: list[Keypair]
) -> None:
    request = public_key_request(figure_eight())
    first, second = (
        bytes.fromhex(client.post('/api/public-key/encrypt', json=request).json()['ciphertext'])
        for _ in range(2)
    )
    for ciphertext, one_time, nonce in zip(
        (first, second), one_time_keys, ONE_TIME_NONCES, strict=True
    ):
        assert ciphertext[4:36] == one_time.public
        assert ciphertext[36:52] == nonce


def test_public_key_decrypt_gives_back_the_text_the_header_and_the_message_orbit(
    client: TestClient, one_time_keys: list[Keypair]
) -> None:
    system = list(demo_system('demo seed 2', 'demo nonce 2'))
    request = public_key_request(system, spread=1e-5)
    sealed = client.post('/api/public-key/encrypt', json=request).json()
    opened = client.post(
        '/api/public-key/decrypt',
        json={'private_key': RECIPIENT.private.hex(), 'ciphertext': sealed['ciphertext']},
    ).json()
    orbit = opened.pop('orbit')
    assert opened == {
        'plaintext': MESSAGE,
        'hex': False,
        'system': body_dicts(system),
        'spread': 1e-5,
        'nonce': ONE_TIME_NONCES[0].hex(),
    }
    assert without_seconds(orbit) == without_seconds(sealed['orbit'])


def test_public_key_decrypt_with_the_wrong_private_key_gives_flagged_hex_and_another_orbit(
    client: TestClient, one_time_keys: list[Keypair]
) -> None:
    sealed = client.post('/api/public-key/encrypt', json=public_key_request(figure_eight())).json()
    opened = client.post(
        '/api/public-key/decrypt',
        json={'private_key': OTHER_RECIPIENT.private.hex(), 'ciphertext': sealed['ciphertext']},
    ).json()
    ciphertext = bytes.fromhex(sealed['ciphertext'])
    garbage = decrypt_with_private_key(OTHER_RECIPIENT, ciphertext, DEFAULT_PARAMS)
    assert (opened['plaintext'], opened['hex']) == (garbage.hex(), True)
    assert opened['orbit']['public_steps'] == sealed['orbit']['public_steps']
    assert opened['orbit']['keyed_steps'] != sealed['orbit']['keyed_steps']
    assert opened['orbit']['keystream'] != sealed['orbit']['keystream']


@pytest.mark.parametrize(
    ('fields', 'status', 'message'),
    [
        ({'public_key': 'zz' * 32}, 400, 'public key must be hex, two digits a byte'),
        ({'public_key': RECIPIENT.public.hex()[:-2]}, 400, 'public key must be 32 bytes'),
        ({'public_key': '00' * 32}, 400, 'public key gives an all-zero shared secret'),
        ({'message': 'x' * 16033}, 400, 'message of 16033 bytes is over the 16032 byte cap'),
        ({'spread': 2.0**23}, 400, 'spread must be at least 1e-07 and under 2**23'),
        ({'system': body_dicts(NEARLY_COINCIDENT)}, 422, 'bodies 1 and 3 start within 1e-05'),
        ({'secret': SECRET.hex()}, 400, 'secret: Extra inputs are not permitted'),
    ],
    ids=[
        'not hex',
        'short key',
        'low order key',
        'over the cap',
        'wide spread',
        'too close',
        'a secret',
    ],
)
def test_public_key_encrypt_refuses_what_it_cannot_seal(
    client: TestClient,
    one_time_keys: list[Keypair],
    fields: dict[str, Any],
    status: int,
    message: str,
) -> None:
    request = public_key_request(figure_eight()) | fields
    assert detail(client.post('/api/public-key/encrypt', json=request), status).startswith(message)


def sealed_with(changes: dict[int, bytes]) -> str:
    # byte offsets into a message for the recipient, each overwritten with its bytes
    ciphertext = bytearray(sealed_to_recipient(figure_eight()))
    for start, replacement in changes.items():
        ciphertext[start : start + len(replacement)] = replacement
    return ciphertext.hex()


@pytest.mark.parametrize(
    ('fields', 'status', 'message'),
    [
        ({'private_key': 'zz' * 32}, 400, 'private key must be hex, two digits a byte'),
        ({'private_key': RECIPIENT.private.hex() + '00'}, 400, 'private key must be 32 bytes'),
        ({'ciphertext': 'abc'}, 400, 'ciphertext must be hex, two digits a byte'),
        (
            {'ciphertext': sealed_header({})},
            400,
            'ciphertext does not start with the public key format tag',
        ),
        (
            {'ciphertext': sealed_with({})[: 2 * (PUBLIC_KEY_HEADER_SIZE - 1)]},
            400,
            'ciphertext is shorter than the 228 byte header',
        ),
        ({'ciphertext': sealed_with({4: bytes(32)})}, 400, 'public key gives an all-zero shared'),
        (
            {'ciphertext': sealed_with({52: struct.pack('<d', 1e-9)})},
            400,
            'spread must be at least 1e-07',
        ),
        # body 3 moved onto body 1
        (
            {'ciphertext': sealed_with({180: struct.pack('<2d', 0.97000436 + 9e-6, -0.24308753)})},
            422,
            'bodies 1 and 3 start within 1e-05 of each other',
        ),
    ],
    ids=[
        'key not hex',
        'long key',
        'not hex',
        'keyed format',
        'cut short',
        'low order one-time key',
        'small spread',
        'bodies together',
    ],
)
def test_public_key_decrypt_refuses_what_it_cannot_open(
    client: TestClient, fields: dict[str, Any], status: int, message: str
) -> None:
    request = {'private_key': RECIPIENT.private.hex(), 'ciphertext': sealed_with({})} | fields
    assert detail(client.post('/api/public-key/decrypt', json=request), status).startswith(message)


def test_a_private_key_sent_where_it_doesnt_belong_never_comes_back(client: TestClient) -> None:
    # the fixture checks every response and log record; these put a private key in the way of an
    # error
    private, public = RECIPIENT.private.hex(), RECIPIENT.public.hex()
    system = body_dicts(figure_eight())
    requests = [
        ('/api/public-key/decrypt', {'private_key': private + 'ab', 'ciphertext': ''}),
        ('/api/public-key/decrypt', {'private_key': private[:-1] + 'g', 'ciphertext': ''}),
        ('/api/public-key/decrypt', {'private_key': [private], 'ciphertext': ''}),
        ('/api/public-key/decrypt', {'private_key': private, 'ciphertext': private}),
        ('/api/public-key/decrypt', {'private_key': private, 'ciphertext': '', 'key': private}),
        ('/api/public-key/encrypt', {'system': system, 'public_key': private, 'message': 5}),
        ('/api/public-key/encrypt', {'system': system, 'public_key': private + '0', 'message': ''}),
        (
            '/api/public-key/encrypt',
            {'system': system, 'public_key': public, 'private_key': private, 'message': ''},
        ),
        ('/api/keyed/decrypt', {'secret': private, 'ciphertext': private}),
    ]
    for path, request_body in requests:
        assert client.post(path, json=request_body).status_code == 400


def test_derive_draws_every_step_of_the_run_the_keystream_comes_from(client: TestClient) -> None:
    derived = client.post('/api/derive', json={'key': DEMO_KEY}).json()
    bodies = [Body(**body) for body in derived['bodies']]
    recorded = run(bodies, WINDOW, record_steps=True)
    assert_drawn_from(derived['steps'], recorded.steps)
    assert len(derived['steps']['times']) > 2 * len(derived['sample_times'])


def test_keyed_derive_draws_both_runs_and_thins_where_steps_crowd(client: TestClient) -> None:
    derived = client.post(
        '/api/keyed/derive', json=keyed_request(figure_eight(), nonce=NONCE.hex())
    ).json()
    bodies, _ = derive_keyed(SECRET, NONCE, figure_eight(), 1e-6, DEFAULT_PARAMS)
    public = run(to_center_of_mass_frame(figure_eight()), WINDOW, record_steps=True)
    keyed = run(bodies, WINDOW, record_steps=True)
    assert_drawn_from(derived['public_steps'], public.steps)
    assert_drawn_from(derived['keyed_steps'], keyed.steps)
    # the figure eight's steps crowd to about 1e-5 apart
    assert len(derived['public_steps']['times']) < len(public.steps.times) / 2


def test_validate_draws_the_steps_up_to_a_stall(client: TestClient) -> None:
    validated = client.post('/api/validate', json={'system': body_dicts(STALLING_CANDIDATE)}).json()
    times = validated['steps']['times']
    assert times[0] == 10.0
    assert times[-1] == validated['verdict']['time'] > validated['sample_times'][-1]


def test_drawn_positions_keep_7_significant_digits_in_their_shortest_form() -> None:
    values = np.array([0.97000436, -0.24308753, 1.2345678912, 0.0, 1.23456789e-5, 123456.789])
    assert json.dumps(rounded(values).tolist()) == (
        '[0.9700044, -0.2430875, 1.234568, 0.0, 1.234568e-05, 123456.8]'
    )
