import ast
import hashlib
import inspect
import logging
from collections.abc import Iterator
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from numpy.typing import NDArray

from threebody.api import KEY_FORMS, SEED_FORMS, TWIN_RUN, app
from threebody.chaos import perturb, phase_space_separation
from threebody.cipher import decrypt, encrypt
from threebody.config_files import DEFAULT_PARAMS
from threebody.keystream import DEFAULT_KEYSTREAM, capacity, keystream_from_run, sampling_window
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, figure_eight, pythagorean
from threebody.seeding import DEFAULT_SEEDING, NONCE_SIZE, derive_bodies
from threebody.simulation import Body, first_samples, run

NONCE = bytes(NONCE_SIZE)
# derives in about 0.05 s with the defaults and NONCE
FAST_SEED = hashlib.sha256(bytes([34])).digest()
# the first two candidates with NONCE each eject a body inside the window
REJECTED_FIRST = hashlib.sha256(bytes([4])).digest()
TEST_SEEDS = [FAST_SEED, REJECTED_FIRST, *DEMO_SEEDS.values()]
DEMO_KEY = {'demo_seed': 'demo seed 2', 'demo_nonce': 'demo nonce 2'}
HEX_KEY = {'seed': FAST_SEED.hex(), 'nonce': NONCE.hex()}
MESSAGE = 'Meet at the old bridge at noon. Déjà vu.'
# body 1's x moved by 1e-14 stalls ias15 at the first step
STALLING = perturb(figure_eight(), 0, 'x', 1e-14)


def seed_runs() -> list[str]:
    # any 4 byte run of a seed would be a leak, not just the whole of it
    return [seed.hex()[start : start + 8] for seed in TEST_SEEDS for start in range(57)]


@pytest.fixture
def client(caplog: pytest.LogCaptureFixture) -> Iterator[TestClient]:
    responses: list[str] = []

    def keep(response: httpx.Response) -> None:
        responses.append(response.read().decode())

    caplog.set_level(logging.DEBUG)
    with TestClient(app) as test_client:
        test_client.event_hooks = {'request': [], 'response': [keep]}
        yield test_client
    seen = '\n'.join([*responses, *(record.getMessage() for record in caplog.records)]).lower()
    assert responses
    assert [piece for piece in seed_runs() if piece in seen] == []


def body_dicts(bodies: list[Body]) -> list[dict[str, float]]:
    return [asdict(body) for body in bodies]


def tracks(positions: list[list[float]]) -> NDArray[np.float64]:
    # back to samples, bodies, xyz
    return np.array(positions).reshape(len(positions), -1, 3).transpose(1, 0, 2)


def detail(response: httpx.Response, status: int) -> str:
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
        '/api/validate',
        '/api/keyed/derive',
        '/api/keyed/encrypt',
        '/api/keyed/decrypt',
        '/api/encrypt',
        '/api/decrypt',
    }
    assert not any(inspect.iscoroutinefunction(route.endpoint) for route in routes)


def test_core_modules_never_import_the_api() -> None:
    package = Path(__file__).parent.parent / 'src' / 'threebody'
    importers = []
    for module in package.glob('*.py'):
        if module.name in ('api.py', 'cli.py'):
            continue
        for node in ast.walk(ast.parse(module.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module == 'threebody.api':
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
    np.testing.assert_array_equal(derived['trajectory']['times'], window.times)
    np.testing.assert_array_equal(tracks(derived['trajectory']['positions']), window.positions)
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
    assert len(stream) == len(derived['trajectory']['times']) * per_sample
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
