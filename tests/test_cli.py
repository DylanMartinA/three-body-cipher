import hashlib
import http.client
import json
import math
import re
import signal
import socket
import stat
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

import httpx2
import pytest
import uvicorn

from threebody.cipher import encrypt
from threebody.cli import SHUTDOWN_GRACE, main
from threebody.config_files import DEFAULT_PARAMS, PublicParams, load_seed
from threebody.keystream import DEFAULT_KEYSTREAM, capacity
from threebody.seeding import NONCE_SIZE

NONCE = bytes(NONCE_SIZE)
# derives in about 0.05 s with the defaults and NONCE
FAST_SEED = hashlib.sha256(bytes([34])).digest()
OTHER_SEED = hashlib.sha256(b'other').digest()
SHORT_PARAMS = replace(
    DEFAULT_PARAMS, keystream=replace(DEFAULT_KEYSTREAM, warmup=1.0, duration=2.0)
)
PLAINTEXTS = {
    'text': 'Meet at the old bridge at noon. Déjà vu.\n'.encode(),
    'bytes': bytes(range(256)),
}


def write_params(path: Path, params: PublicParams) -> Path:
    sections = {'keystream': asdict(params.keystream), 'seeding': asdict(params.seeding)}
    path.write_text(json.dumps(sections))
    return path


def write_seed_hex(path: Path, seed: bytes) -> Path:
    path.write_text(seed.hex() + '\n')
    return path


def cipher_args(
    name: str, seed_file: Path, source: Path, target: Path, params: Path | None = None
) -> list[str]:
    params_args = [] if params is None else ['--params', str(params)]
    return [name, '--seed-file', str(seed_file), *params_args, str(source), str(target)]


def error_from(args: list[str]) -> str:
    # sys.exit with a message exits with status 1 and the message is what reaches stderr
    with pytest.raises(SystemExit) as exit_info:
        main(args)
    message = exit_info.value.code
    assert isinstance(message, str)
    return message


def test_keygen_writes_a_hex_seed_only_the_owner_can_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / 'seed.hex'
    main(['keygen', str(path)])
    assert re.fullmatch('[0-9a-f]{64}\n', path.read_text())
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert len(load_seed(path)) == 32
    assert capsys.readouterr() == ('', '')


def test_keygen_makes_a_new_seed_each_time(tmp_path: Path) -> None:
    main(['keygen', str(tmp_path / 'first.hex')])
    main(['keygen', str(tmp_path / 'second.hex')])
    assert load_seed(tmp_path / 'first.hex') != load_seed(tmp_path / 'second.hex')


def test_keygen_refuses_to_overwrite_a_file(tmp_path: Path) -> None:
    path = tmp_path / 'seed.hex'
    path.write_text('keep me\n')
    assert 'File exists' in error_from(['keygen', str(path)])
    assert path.read_text() == 'keep me\n'


@pytest.mark.parametrize('kind', PLAINTEXTS)
def test_encrypt_then_decrypt_round_trips_through_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    params = write_params(tmp_path / 'params.json', SHORT_PARAMS)
    seed, message = tmp_path / 'seed.hex', tmp_path / 'message'
    sealed, opened = tmp_path / 'sealed', tmp_path / 'opened'
    message.write_bytes(PLAINTEXTS[kind])
    main(['keygen', str(seed)])
    main(cipher_args('encrypt', seed, message, sealed, params))
    main(cipher_args('decrypt', seed, sealed, opened, params))
    assert opened.read_bytes() == PLAINTEXTS[kind]
    assert sealed.read_bytes() != PLAINTEXTS[kind]
    assert capsys.readouterr() == ('', '')


def test_encrypt_uses_the_defaults_without_a_params_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr('threebody.cli.new_nonce', lambda: NONCE)
    seed = write_seed_hex(tmp_path / 'seed.hex', FAST_SEED)
    message, sealed = tmp_path / 'message', tmp_path / 'sealed'
    message.write_bytes(PLAINTEXTS['text'])
    main(cipher_args('encrypt', seed, message, sealed))
    assert sealed.read_bytes() == encrypt(FAST_SEED, NONCE, PLAINTEXTS['text'], DEFAULT_PARAMS)


def test_encrypt_uses_a_params_file_when_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr('threebody.cli.new_nonce', lambda: NONCE)
    params = write_params(tmp_path / 'params.json', SHORT_PARAMS)
    seed = write_seed_hex(tmp_path / 'seed.hex', FAST_SEED)
    message, sealed = tmp_path / 'message', tmp_path / 'sealed'
    message.write_bytes(PLAINTEXTS['text'])
    main(cipher_args('encrypt', seed, message, sealed, params))
    expected = encrypt(FAST_SEED, NONCE, PLAINTEXTS['text'], SHORT_PARAMS)
    assert sealed.read_bytes() == expected
    assert expected != encrypt(FAST_SEED, NONCE, PLAINTEXTS['text'], DEFAULT_PARAMS)


def test_decrypt_with_a_wrong_seed_writes_other_bytes_and_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr('threebody.cli.new_nonce', lambda: NONCE)
    params = write_params(tmp_path / 'params.json', SHORT_PARAMS)
    seed = write_seed_hex(tmp_path / 'seed.hex', FAST_SEED)
    wrong_seed = write_seed_hex(tmp_path / 'wrong.hex', OTHER_SEED)
    message, sealed, opened = tmp_path / 'message', tmp_path / 'sealed', tmp_path / 'opened'
    message.write_bytes(PLAINTEXTS['text'])
    main(cipher_args('encrypt', seed, message, sealed, params))
    main(cipher_args('decrypt', wrong_seed, sealed, opened, params))
    assert len(opened.read_bytes()) == len(PLAINTEXTS['text'])
    assert opened.read_bytes() != PLAINTEXTS['text']
    with pytest.raises(UnicodeDecodeError):
        opened.read_bytes().decode('utf-8')


def test_no_output_or_error_contains_the_seed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    params = write_params(tmp_path / 'params.json', SHORT_PARAMS)
    seed, message, out = tmp_path / 'seed.hex', tmp_path / 'message', tmp_path / 'out'
    main(['keygen', str(seed)])
    seed_hex = seed.read_text().strip()
    message.write_bytes(PLAINTEXTS['text'])
    (tmp_path / 'too_long').write_bytes(bytes(capacity(SHORT_PARAMS.keystream) + 1))
    (tmp_path / 'too_short').write_bytes(bytes(NONCE_SIZE - 1))
    (tmp_path / 'long_seed.hex').write_text(seed_hex + 'ab\n')
    (tmp_path / 'raw_seed.bin').write_bytes(bytes.fromhex(seed_hex))
    main(cipher_args('encrypt', seed, message, tmp_path / 'sealed', params))
    main(cipher_args('decrypt', seed, tmp_path / 'sealed', tmp_path / 'opened', params))
    errors = [
        error_from(['keygen', str(seed)]),
        error_from(cipher_args('encrypt', seed, tmp_path / 'too_long', out, params)),
        error_from(cipher_args('decrypt', seed, tmp_path / 'too_short', out, params)),
        error_from(cipher_args('encrypt', tmp_path / 'long_seed.hex', message, out)),
        error_from(cipher_args('encrypt', tmp_path / 'raw_seed.bin', message, out)),
    ]
    printed = capsys.readouterr()
    everything = '\n'.join([printed.out, printed.err, *errors]).lower()
    # any 4 byte run of the seed would be a leak, not just the whole of it
    assert not any(seed_hex[start : start + 8] in everything for start in range(len(seed_hex) - 7))
    assert errors[-2:] == ['threebody: error: seed file must hold 32 bytes as hex'] * 2


def test_console_script_is_installed() -> None:
    script = Path(sys.executable).parent / 'threebody'
    result = subprocess.run([script, '--help'], capture_output=True, text=True, check=True)
    for command in ('keygen', 'encrypt', 'decrypt', 'serve'):
        assert command in result.stdout


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port: int = probe.getsockname()[1]
        return port


def test_serve_binds_to_localhost_and_prints_the_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    port = free_port()
    bound = []

    def bind_instead_of_serving(server: uvicorn.Server) -> None:
        # the socket uvicorn would listen on, from the same config, without serving
        listener = server.config.bind_socket()
        bound.append(listener.getsockname())
        listener.close()

    monkeypatch.setattr('threebody.cli.run_until_signal', bind_instead_of_serving)
    main(['serve', '--port', str(port)])
    assert bound == [('127.0.0.1', port)]
    url = f'http://127.0.0.1:{port}'
    assert capsys.readouterr().out == f'threebody api at {url}/api, docs at {url}/docs\n'


def test_serve_has_no_option_to_listen_anywhere_else(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(['serve', '--host', '0.0.0.0'])
    assert exit_info.value.code == 2
    assert 'unrecognized arguments: --host 0.0.0.0' in capsys.readouterr().err


def started_server(port: int) -> subprocess.Popen[str]:
    script = Path(sys.executable).parent / 'threebody'
    server = subprocess.Popen(
        [script, 'serve', '--port', str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    # polling only, the server starts in about a second
    deadline = time.monotonic() + 30.0
    while True:
        try:
            httpx2.get(f'http://127.0.0.1:{port}/api/health')
            return server
        except httpx2.ConnectError:
            if time.monotonic() > deadline:
                server.kill()
                raise
            time.sleep(0.1)


def test_served_api_answers_on_localhost_and_its_log_holds_no_seed() -> None:
    port = free_port()
    server = started_server(port)
    api = f'http://127.0.0.1:{port}/api'
    try:
        health = httpx2.get(f'{api}/health')
        key = {'seed': FAST_SEED.hex(), 'nonce': NONCE.hex()}
        derived = httpx2.post(f'{api}/derive', json={'key': key}, timeout=30.0)
        refused = httpx2.post(f'{api}/derive', json={'key': {'demo_seed': FAST_SEED.hex()}})
    finally:
        server.terminate()
        log, _ = server.communicate(timeout=30.0)
    assert health.json() == {'status': 'ok'}
    assert (derived.status_code, refused.status_code) == (200, 400)
    assert f'docs at http://127.0.0.1:{port}/docs' in log
    assert '"POST /api/derive HTTP/1.1" 200' in log
    seed_hex = FAST_SEED.hex()
    assert not any(seed_hex[start : start + 8] in log.lower() for start in range(57))


def test_ctrl_c_stops_the_server_after_it_has_integrated() -> None:
    port = free_port()
    server = started_server(port)
    try:
        # rebound's own sigint handler goes in with this run's first integration
        httpx2.post(f'http://127.0.0.1:{port}/api/run', json={'preset': 'figure eight'})
        server.send_signal(signal.SIGINT)
        server.communicate(timeout=10.0)
    finally:
        server.kill()
    assert server.returncode == 0


def tight_binary() -> list[dict[str, float]]:
    # two bodies on a circular orbit this tight take just under the step limit over the window,
    # so a keyed orbit from them takes about 14 s to derive here
    gap = 0.0065
    speed = math.sqrt(2.0 / gap) / 2.0
    return [
        {'mass': 1.0, 'x': -gap / 2, 'y': 0.0, 'z': 0.0, 'vx': 0.0, 'vy': -speed, 'vz': 0.0},
        {'mass': 1.0, 'x': gap / 2, 'y': 0.0, 'z': 0.0, 'vx': 0.0, 'vy': speed, 'vz': 0.0},
        {'mass': 0.5, 'x': 3.0, 'y': 0.0, 'z': 0.0, 'vx': 0.0, 'vy': 0.4, 'vz': 0.0},
    ]


def test_ctrl_c_leaves_a_request_still_running_after_the_grace() -> None:
    port = free_port()
    server = started_server(port)
    request = {'system': tight_binary(), 'secret': bytes(32).hex(), 'nonce': NONCE.hex()}
    connection = http.client.HTTPConnection('127.0.0.1', port)
    try:
        # sent without waiting for the answer
        connection.request(
            'POST',
            '/api/keyed/derive',
            json.dumps(request),
            {'content-type': 'application/json'},
        )
        time.sleep(1.0)
        signalled = time.monotonic()
        server.send_signal(signal.SIGINT)
        log, _ = server.communicate(timeout=30.0)
        stopped = time.monotonic() - signalled
    finally:
        server.kill()
        connection.close()
    assert server.returncode == 1
    assert SHUTDOWN_GRACE <= stopped < SHUTDOWN_GRACE + 1.0
    assert f'stopped with a request still running after {SHUTDOWN_GRACE:g} s' in log
