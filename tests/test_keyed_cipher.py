import contextlib
import functools
import hashlib
import json
import math
import struct
from dataclasses import astuple, replace
from pathlib import Path

import pytest

from threebody.cipher import encrypt
from threebody.config_files import DEFAULT_PARAMS, PublicParams
from threebody.keyed import derive_keyed
from threebody.keyed_cipher import (
    FORMAT_TAG,
    HEADER_SIZE,
    keyed_decrypt,
    keyed_encrypt,
    keyed_xor,
)
from threebody.keystream import Extractor, capacity, keystream
from threebody.presets import DEMO_NONCES, DEMO_SEEDS
from threebody.seeding import NONCE_SIZE, derive_bodies
from threebody.simulation import Body

SECRET = hashlib.sha256(b'keyed cipher test secret').digest()
OTHER_SECRET = hashlib.sha256(b'other keyed cipher test secret').digest()
NONCE = bytes(NONCE_SIZE)
SPREAD = 1e-6
MESSAGE = ('Meet at the old bridge at noon. ' * 9).encode('utf-8')
TEXTS = ['', 'x', 'Meet at the old bridge at noon.', 'déjà vu, a naïve café owner']
# where the spread and the public values start, each 8 bytes
VALUES_START = len(FORMAT_TAG) + NONCE_SIZE
WEB = Path(__file__).resolve().parent.parent / 'web'


def params(extractor: Extractor = 'hashed') -> PublicParams:
    # as in test_cipher, 21 samples give a cap of 672 hashed or 441 raw
    short = replace(DEFAULT_PARAMS.keystream, warmup=1.0, duration=2.0, extractor=extractor)
    return replace(DEFAULT_PARAMS, keystream=short)


@functools.cache
def demo_system() -> tuple[Body, ...]:
    seed, nonce = DEMO_SEEDS['demo seed 2'], DEMO_NONCES['demo nonce 2']
    return tuple(derive_bodies(seed, nonce, DEFAULT_PARAMS.seeding, DEFAULT_PARAMS.keystream))


def seal(plaintext: bytes, extractor: Extractor = 'hashed') -> bytes:
    return keyed_encrypt(
        SECRET, list(demo_system()), SPREAD, plaintext, params(extractor), nonce=NONCE
    )


def round_trip(plaintext: bytes, extractor: Extractor = 'hashed') -> bytes:
    return keyed_decrypt(SECRET, seal(plaintext, extractor), params(extractor))


def keystream_for(secret: bytes, nonce: bytes) -> bytes:
    # xor with zeros hands back the keystream itself
    return keyed_xor(secret, nonce, list(demo_system()), SPREAD, bytes(len(MESSAGE)), params())


def xor(first: bytes, second: bytes) -> bytes:
    return bytes(
        first_byte ^ second_byte for first_byte, second_byte in zip(first, second, strict=True)
    )


def with_value(ciphertext: bytes, index: int, value: float) -> bytes:
    # index 0 is the spread, then mass, x, y, z, vx, vy and vz for each body in turn
    offset = VALUES_START + 8 * index
    return ciphertext[:offset] + struct.pack('<d', value) + ciphertext[offset + 8 :]


def with_bit_flipped(ciphertext: bytes, index: int, bit: int) -> bytes:
    # bit 63 is the sign, 62 to 52 the exponent and 51 down the mantissa
    flipped = bytearray(ciphertext)
    flipped[VALUES_START + 8 * index + bit // 8] ^= 1 << (bit % 8)
    return bytes(flipped)


def assert_error_or_garbage(ciphertext: bytes) -> None:
    with contextlib.suppress(ValueError):
        assert keyed_decrypt(SECRET, ciphertext, params()) != MESSAGE


@pytest.mark.parametrize('text', TEXTS)
def test_text_survives_a_round_trip(text: str) -> None:
    assert round_trip(text.encode('utf-8')).decode('utf-8') == text


@pytest.mark.parametrize('length', [0, 1, 31, 32, 33, 100])
def test_bytes_survive_a_round_trip(length: int) -> None:
    plaintext = (bytes(range(256)) * 3)[:length]
    assert round_trip(plaintext) == plaintext


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_bytes_exactly_at_the_cap_survive_a_round_trip(extractor: Extractor) -> None:
    plaintext = (bytes(range(256)) * 3)[: capacity(params(extractor).keystream)]
    assert round_trip(plaintext, extractor) == plaintext


def test_header_is_the_tag_nonce_spread_and_public_system_as_little_endian_floats() -> None:
    plaintext = b'Meet at the old bridge at noon.'
    ciphertext = seal(plaintext)
    public = [value for body in demo_system() for value in astuple(body)]
    assert FORMAT_TAG == b'3bk1'
    assert HEADER_SIZE == 4 + 16 + 22 * 8
    assert ciphertext[:4] == FORMAT_TAG
    assert ciphertext[4:20] == NONCE
    assert ciphertext[20:28] == struct.pack('<d', SPREAD)
    assert ciphertext[28:HEADER_SIZE] == b''.join(struct.pack('<d', value) for value in public)
    assert len(ciphertext) == HEADER_SIZE + len(plaintext)


def test_after_the_header_is_the_plaintext_xored_with_the_keyed_keystream() -> None:
    bodies, _ = derive_keyed(SECRET, NONCE, list(demo_system()), SPREAD, params())
    stream = keystream(bodies, params().keystream, len(MESSAGE))
    assert seal(MESSAGE)[HEADER_SIZE:] == xor(MESSAGE, stream)


def test_opens_a_ciphertext_the_static_site_sealed_in_the_browser() -> None:
    # web/src/site/__tests__/cipher.test.ts seals it from a prepared keystream, with no simulation
    sealed = json.loads((WEB / 'src/site/__tests__/browser-ciphertext.json').read_text())
    index = json.loads((WEB / 'public/static-data/index.json').read_text())
    ciphertext = bytes.fromhex(sealed['ciphertext'])
    opened = keyed_decrypt(bytes.fromhex(index['demo_key']), ciphertext, DEFAULT_PARAMS)
    assert opened == sealed['message'].encode()


def test_same_nonce_gives_the_same_ciphertext() -> None:
    assert seal(MESSAGE) == seal(MESSAGE)


def test_every_message_gets_a_fresh_nonce_unless_one_is_pinned() -> None:
    first, second = (
        keyed_encrypt(SECRET, list(demo_system()), SPREAD, MESSAGE, params()) for _ in range(2)
    )
    nonces = (first[4:20], second[4:20])
    assert nonces[0] != nonces[1]
    assert NONCE not in nonces
    assert first[HEADER_SIZE:] != second[HEADER_SIZE:]
    assert keyed_decrypt(SECRET, first, params()) == keyed_decrypt(SECRET, second, params())


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_refuses_a_message_over_the_cap(extractor: Extractor) -> None:
    cap = capacity(params(extractor).keystream)
    with pytest.raises(ValueError, match=f'over the {cap} byte cap'):
        seal(bytes(cap + 1), extractor)
    oversized = seal(b'') + bytes(cap + 1)
    with pytest.raises(ValueError, match=f'over the {cap} byte cap'):
        keyed_decrypt(SECRET, oversized, params(extractor))


def test_wrong_secret_gives_other_bytes_without_an_error() -> None:
    wrong = keyed_decrypt(OTHER_SECRET, seal(MESSAGE), params())
    assert len(wrong) == len(MESSAGE)
    # the message under both keystreams, which xor has no way to notice
    assert wrong == xor(
        MESSAGE, xor(keystream_for(SECRET, NONCE), keystream_for(OTHER_SECRET, NONCE))
    )
    with pytest.raises(UnicodeDecodeError):
        wrong.decode('utf-8')


def test_secret_of_the_wrong_length_is_refused_without_quoting_it() -> None:
    short = SECRET[:31]
    with pytest.raises(ValueError) as error:
        keyed_decrypt(short, seal(MESSAGE), params())
    assert str(error.value) == 'secret key must be 32 bytes'


@pytest.mark.parametrize('index', range(len(FORMAT_TAG)))
def test_refuses_a_tampered_format_tag(index: int) -> None:
    tampered = bytearray(seal(MESSAGE))
    tampered[index] ^= 0x01
    with pytest.raises(ValueError, match='does not start with the keyed format tag'):
        keyed_decrypt(SECRET, bytes(tampered), params())


def test_refuses_a_ciphertext_from_the_seed_cipher() -> None:
    seeded = encrypt(SECRET, NONCE, MESSAGE, params())
    with pytest.raises(ValueError, match='does not start with the keyed format tag'):
        keyed_decrypt(SECRET, seeded, params())


@pytest.mark.parametrize('length', [len(FORMAT_TAG), VALUES_START, HEADER_SIZE - 1])
def test_refuses_a_header_cut_short(length: int) -> None:
    with pytest.raises(ValueError, match='shorter than the 196 byte header'):
        keyed_decrypt(SECRET, seal(MESSAGE)[:length], params())


@pytest.mark.parametrize('spread', [0.0, -SPREAD, 1e-13, 1e300, math.nan, math.inf])
def test_refuses_a_tampered_spread_out_of_range(spread: float) -> None:
    with pytest.raises(ValueError, match='spread must be at least'):
        keyed_decrypt(SECRET, with_value(seal(MESSAGE), 0, spread), params())


@pytest.mark.parametrize(
    ('index', 'value', 'message'),
    [
        (1, 0.0, 'masses must be positive and finite'),
        (8, -1.0, 'masses must be positive and finite'),
        (15, math.nan, 'masses must be positive and finite'),
        (2, math.inf, 'positions and velocities must be finite and under'),
        (13, 1e300, 'positions and velocities must be finite and under'),
    ],
    ids=['mass zero', 'mass negative', 'mass nan', 'x infinite', 'vy huge'],
)
def test_refuses_a_tampered_public_value_out_of_range(
    index: int, value: float, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        keyed_decrypt(SECRET, with_value(seal(MESSAGE), index, value), params())


@pytest.mark.parametrize(
    'bit', [63, 62, 52, 51], ids=['sign', 'top exponent', 'low exponent', 'top mantissa']
)
@pytest.mark.parametrize('index', range(22))
# a mass under 1 with its top exponent bit flipped is near 1e308, and rebound warns before the
# stall guard stops it
@pytest.mark.filterwarnings('ignore:At least 10 predictor corrector loops:RuntimeWarning')
def test_a_tampered_spread_or_public_value_gives_an_error_or_garbage(index: int, bit: int) -> None:
    # flips in the low mantissa bits can round away entirely, leaving the same orbit
    assert_error_or_garbage(with_bit_flipped(seal(MESSAGE), index, bit))


def test_a_tampered_nonce_gives_garbage() -> None:
    tampered = bytearray(seal(MESSAGE))
    tampered[len(FORMAT_TAG)] ^= 0x01
    assert keyed_decrypt(SECRET, bytes(tampered), params()) != MESSAGE


def test_a_tampered_header_with_two_bodies_close_together_stops_at_the_step_limit() -> None:
    # a binary 1e-3 wide would take hours over the window without ever stalling
    ciphertext = seal(MESSAGE)
    for field in range(1, 4):
        first_body_value = struct.unpack_from('<d', ciphertext, VALUES_START + 8 * (1 + field))[0]
        gap = 1e-3 if field == 1 else 0.0
        ciphertext = with_value(ciphertext, 8 + field, first_body_value + gap)
    with pytest.raises(ValueError, match='no run to key against: integration took 1000000 steps'):
        keyed_decrypt(SECRET, ciphertext, params())
