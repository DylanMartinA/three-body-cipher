import json
from pathlib import Path

import pytest

from threebody.config_files import PublicParams, load_params, load_seed
from threebody.keystream import DEFAULT_KEYSTREAM
from threebody.seeding import DEFAULT_SEEDING

DEFAULT_PARAMS_JSON = """
{
    "keystream": {
        "warmup": 10.0,
        "duration": 50.0,
        "sample_interval": 0.1,
        "fraction_bits": 40,
        "extractor": "hashed",
        "low_bits": 8
    },
    "seeding": {
        "mass_range": [0.5, 1.5],
        "position_range": [-1.0, 1.0],
        "velocity_range": [-0.5, 0.5],
        "escape_distance": 5.0,
        "max_energy_drift": 0.001,
        "max_attempts": 256
    }
}
"""
SEED_HEX = '000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f'


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_load_params_matches_the_defaults(tmp_path: Path) -> None:
    params = load_params(write(tmp_path, 'params.json', DEFAULT_PARAMS_JSON))
    assert params == PublicParams(keystream=DEFAULT_KEYSTREAM, seeding=DEFAULT_SEEDING)


def test_load_params_refuses_a_seed_field(tmp_path: Path) -> None:
    document = json.loads(DEFAULT_PARAMS_JSON)
    document['keystream']['seed'] = SEED_HEX
    with pytest.raises(TypeError, match="unexpected keyword argument 'seed'"):
        load_params(write(tmp_path, 'params.json', json.dumps(document)))


def test_load_params_refuses_an_unknown_extractor(tmp_path: Path) -> None:
    document = json.loads(DEFAULT_PARAMS_JSON)
    document['keystream']['extractor'] = 'Raw'
    with pytest.raises(ValueError, match="unknown extractor 'Raw'"):
        load_params(write(tmp_path, 'params.json', json.dumps(document)))


def test_load_seed_reads_hex_with_a_trailing_newline(tmp_path: Path) -> None:
    assert load_seed(write(tmp_path, 'seed.hex', SEED_HEX + '\n')) == bytes(range(32))


@pytest.mark.parametrize('text', [SEED_HEX[:-2], SEED_HEX + 'ab', SEED_HEX[:-1] + 'g'])
def test_load_seed_errors_never_quote_the_file(tmp_path: Path, text: str) -> None:
    with pytest.raises(ValueError) as error:
        load_seed(write(tmp_path, 'seed.hex', text))
    assert SEED_HEX[:8] not in str(error.value)


def test_load_seed_errors_never_quote_a_byte_of_a_binary_file(tmp_path: Path) -> None:
    path = tmp_path / 'seed.bin'
    path.write_bytes(bytes(range(0xA3, 0xA3 + 32)))
    with pytest.raises(ValueError) as error:
        load_seed(path)
    assert str(error.value) == 'seed file must hold 32 bytes as hex'
