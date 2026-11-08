import contextlib
import functools
import logging
import struct
import traceback
from collections.abc import Callable
from dataclasses import astuple, replace

import pytest

from threebody import public_key_cipher
from threebody.config_files import DEFAULT_PARAMS, PublicParams
from threebody.keyed_cipher import FORMAT_TAG as KEYED_TAG
from threebody.keyed_cipher import keyed_decrypt, keyed_encrypt, keyed_xor
from threebody.keystream import capacity
from threebody.presets import DEMO_NONCES, DEMO_SEEDS
from threebody.public_key import (
    Keypair,
    new_keypair,
    recipient_secret_key,
    sender_secret_key,
    shared_secret,
)
from threebody.public_key_cipher import (
    FORMAT_TAG,
    HEADER_SIZE,
    decrypt_with_private_key,
    encrypt_to_public_key,
)
from threebody.seeding import NONCE_SIZE, derive_bodies
from threebody.simulation import Body

SPREAD = 1e-6
MESSAGE = ('Meet at the old bridge at noon. ' * 9).encode('utf-8')
TEXTS = ['', 'x', 'Meet at the old bridge at noon.', 'déjà vu, a naïve café owner']
KEY_START = len(FORMAT_TAG)
NONCE_START = KEY_START + 32
VALUES_START = NONCE_START + NONCE_SIZE


def params() -> PublicParams:
    # as in test_keyed_cipher, 21 samples give a cap of 672 hashed bytes
    short = replace(DEFAULT_PARAMS.keystream, warmup=1.0, duration=2.0)
    return replace(DEFAULT_PARAMS, keystream=short)


@functools.cache
def demo_system() -> tuple[Body, ...]:
    seed, nonce = DEMO_SEEDS['demo seed 2'], DEMO_NONCES['demo nonce 2']
    return tuple(derive_bodies(seed, nonce, DEFAULT_PARAMS.seeding, DEFAULT_PARAMS.keystream))


@functools.cache
def recipient() -> Keypair:
    return new_keypair()


def seal(plaintext: bytes) -> bytes:
    return encrypt_to_public_key(
        recipient().public, list(demo_system()), SPREAD, plaintext, params()
    )


def runs(secret: bytes) -> list[str]:
    # any 4 byte run would be a leak, not just the whole of it
    text = secret.hex()
    return [text[start : start + 8] for start in range(len(text) - 7)]


def keystream_for(secret: bytes, nonce: bytes, length: int) -> bytes:
    # xor with zeros hands back the keystream itself
    return keyed_xor(secret, nonce, list(demo_system()), SPREAD, bytes(length), params())


def xor(first: bytes, second: bytes) -> bytes:
    return bytes(
        first_byte ^ second_byte for first_byte, second_byte in zip(first, second, strict=True)
    )


def with_one_time_key(ciphertext: bytes, key: bytes) -> bytes:
    return ciphertext[:KEY_START] + key + ciphertext[NONCE_START:]


@pytest.mark.parametrize('text', TEXTS)
def test_text_survives_a_round_trip(text: str) -> None:
    opened = decrypt_with_private_key(recipient(), seal(text.encode('utf-8')), params())
    assert opened.decode('utf-8') == text


@pytest.mark.parametrize('length', [0, 1, 32, 100])
def test_bytes_survive_a_round_trip(length: int) -> None:
    plaintext = (bytes(range(256)) * 3)[:length]
    assert decrypt_with_private_key(recipient(), seal(plaintext), params()) == plaintext


def test_bytes_exactly_at_the_cap_survive_a_round_trip() -> None:
    plaintext = (bytes(range(256)) * 3)[: capacity(params().keystream)]
    assert decrypt_with_private_key(recipient(), seal(plaintext), params()) == plaintext


def test_a_message_survives_a_round_trip_with_the_default_params() -> None:
    sealed = encrypt_to_public_key(
        recipient().public, list(demo_system()), SPREAD, MESSAGE, DEFAULT_PARAMS
    )
    assert decrypt_with_private_key(recipient(), sealed, DEFAULT_PARAMS) == MESSAGE


def test_header_is_the_tag_a_one_time_key_then_the_keyed_header_after_its_tag() -> None:
    plaintext = b'Meet at the old bridge at noon.'
    ciphertext = seal(plaintext)
    public = [value for body in demo_system() for value in astuple(body)]
    assert FORMAT_TAG == b'3bp1'
    assert FORMAT_TAG != KEYED_TAG
    assert HEADER_SIZE == 4 + 32 + 16 + 22 * 8
    assert ciphertext[:KEY_START] == FORMAT_TAG
    assert ciphertext[KEY_START:NONCE_START] not in (recipient().public, bytes(32))
    assert ciphertext[VALUES_START : VALUES_START + 8] == struct.pack('<d', SPREAD)
    values = b''.join(struct.pack('<d', value) for value in public)
    assert ciphertext[VALUES_START + 8 : HEADER_SIZE] == values
    assert len(ciphertext) == HEADER_SIZE + len(plaintext)


def test_after_the_header_is_the_plaintext_xored_with_the_shared_secret_keys_keystream() -> None:
    ciphertext = seal(MESSAGE)
    one_time_public = ciphertext[KEY_START:NONCE_START]
    nonce = ciphertext[NONCE_START:VALUES_START]
    secret = recipient_secret_key(recipient(), one_time_public)
    stream = keystream_for(secret, nonce, len(MESSAGE))
    assert ciphertext[HEADER_SIZE:] == xor(MESSAGE, stream)


def test_every_message_gets_a_fresh_one_time_key_and_nonce() -> None:
    sealed = [seal(MESSAGE) for _ in range(5)]
    assert len({ciphertext[KEY_START:NONCE_START] for ciphertext in sealed}) == 5
    assert len({ciphertext[NONCE_START:VALUES_START] for ciphertext in sealed}) == 5
    assert len({ciphertext[HEADER_SIZE:] for ciphertext in sealed}) == 5
    for ciphertext in sealed:
        assert decrypt_with_private_key(recipient(), ciphertext, params()) == MESSAGE


def test_a_one_time_key_and_nonce_the_caller_makes_are_the_ones_in_the_header() -> None:
    one_time, nonce = new_keypair(), bytes(range(NONCE_SIZE))
    ciphertext = encrypt_to_public_key(
        recipient().public,
        list(demo_system()),
        SPREAD,
        MESSAGE,
        params(),
        one_time=one_time,
        nonce=nonce,
    )
    assert ciphertext[KEY_START:NONCE_START] == one_time.public
    assert ciphertext[NONCE_START:VALUES_START] == nonce
    secret = sender_secret_key(one_time, recipient().public)
    assert ciphertext[HEADER_SIZE:] == xor(MESSAGE, keystream_for(secret, nonce, len(MESSAGE)))
    assert decrypt_with_private_key(recipient(), ciphertext, params()) == MESSAGE


def test_a_wrong_private_key_gives_other_bytes_without_an_error() -> None:
    ciphertext = seal(MESSAGE)
    one_time_public = ciphertext[KEY_START:NONCE_START]
    nonce = ciphertext[NONCE_START:VALUES_START]
    other = new_keypair()
    wrong = decrypt_with_private_key(other, ciphertext, params())
    assert len(wrong) == len(MESSAGE)
    right_secret = recipient_secret_key(recipient(), one_time_public)
    right_stream = keystream_for(right_secret, nonce, len(MESSAGE))
    wrong_stream = keystream_for(recipient_secret_key(other, one_time_public), nonce, len(MESSAGE))
    # the message under both keystreams, which xor has no way to notice
    assert wrong == xor(MESSAGE, xor(right_stream, wrong_stream))
    with pytest.raises(UnicodeDecodeError):
        wrong.decode('utf-8')


def test_the_recipients_public_key_with_any_other_private_key_gives_garbage() -> None:
    posing = Keypair(private=new_keypair().private, public=recipient().public)
    assert decrypt_with_private_key(posing, seal(MESSAGE), params()) != MESSAGE


@pytest.mark.parametrize(('byte', 'bit'), [(0, 0), (7, 3), (16, 6), (31, 6)])
def test_a_tampered_one_time_key_gives_garbage(byte: int, bit: int) -> None:
    ciphertext = bytearray(seal(MESSAGE))
    ciphertext[KEY_START + byte] ^= 1 << bit
    # a flip can land on a point of low order, which is refused instead
    with contextlib.suppress(ValueError):
        assert decrypt_with_private_key(recipient(), bytes(ciphertext), params()) != MESSAGE


def test_a_one_time_key_with_its_ignored_top_bit_flipped_still_gives_garbage() -> None:
    ciphertext = seal(MESSAGE)
    one_time_public = ciphertext[KEY_START:NONCE_START]
    flipped = one_time_public[:31] + bytes([one_time_public[31] ^ 0x80])
    # x25519 masks the top bit, so the shared point is the same and only the key derivation,
    # which takes the public key's bytes as sent, tells the two apart
    shared = shared_secret(recipient().private, one_time_public)
    assert shared_secret(recipient().private, flipped) == shared
    tampered = with_one_time_key(ciphertext, flipped)
    assert decrypt_with_private_key(recipient(), tampered, params()) != MESSAGE


def test_another_valid_one_time_key_gives_garbage() -> None:
    tampered = with_one_time_key(seal(MESSAGE), new_keypair().public)
    assert decrypt_with_private_key(recipient(), tampered, params()) != MESSAGE


def test_refuses_a_one_time_key_of_low_order() -> None:
    tampered = with_one_time_key(seal(MESSAGE), bytes(32))
    with pytest.raises(ValueError, match='^public key gives an all-zero shared secret$'):
        decrypt_with_private_key(recipient(), tampered, params())


@pytest.mark.parametrize('index', range(len(FORMAT_TAG)))
def test_refuses_a_tampered_format_tag(index: int) -> None:
    tampered = bytearray(seal(MESSAGE))
    tampered[index] ^= 0x01
    with pytest.raises(ValueError, match='does not start with the public key format tag'):
        decrypt_with_private_key(recipient(), bytes(tampered), params())


def test_neither_format_opens_as_the_other() -> None:
    secret = sender_secret_key(new_keypair(), recipient().public)
    keyed = keyed_encrypt(secret, list(demo_system()), SPREAD, MESSAGE, params())
    with pytest.raises(ValueError, match='does not start with the public key format tag'):
        decrypt_with_private_key(recipient(), keyed, params())
    with pytest.raises(ValueError, match='does not start with the keyed format tag'):
        keyed_decrypt(secret, seal(MESSAGE), params())


@pytest.mark.parametrize('length', [len(FORMAT_TAG), NONCE_START, HEADER_SIZE - 1])
def test_refuses_a_header_cut_short(length: int) -> None:
    with pytest.raises(ValueError, match='shorter than the 228 byte header'):
        decrypt_with_private_key(recipient(), seal(MESSAGE)[:length], params())


def test_no_private_key_or_shared_secret_shows_in_a_repr_log_line_or_error(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    one_time_keys: list[Keypair] = []

    def kept_keypair() -> Keypair:
        keypair = new_keypair()
        one_time_keys.append(keypair)
        return keypair

    monkeypatch.setattr(public_key_cipher, 'new_keypair', kept_keypair)
    caplog.set_level(logging.DEBUG)
    ciphertext = seal(MESSAGE)
    decrypt_with_private_key(recipient(), ciphertext, params())
    one_time = one_time_keys[0]
    attempts: list[Callable[[], object]] = [
        lambda: decrypt_with_private_key(recipient(), ciphertext[: HEADER_SIZE - 1], params()),
        lambda: decrypt_with_private_key(
            recipient(), with_one_time_key(ciphertext, bytes(32)), params()
        ),
        lambda: decrypt_with_private_key(
            replace(recipient(), private=recipient().private[:31]), ciphertext, params()
        ),
        lambda: encrypt_to_public_key(
            recipient().public[:31], list(demo_system()), SPREAD, MESSAGE, params()
        ),
        lambda: encrypt_to_public_key(
            recipient().public,
            list(demo_system()),
            SPREAD,
            bytes(capacity(params().keystream) + 1),
            params(),
        ),
        lambda: encrypt_to_public_key(
            recipient().public, list(demo_system()), 0.0, MESSAGE, params()
        ),
    ]
    errors = []
    for attempt in attempts:
        with pytest.raises(ValueError) as error:
            attempt()
        errors.append(''.join(traceback.format_exception(error.value)))
    shown = '\n'.join([*errors, caplog.text, repr(recipient()), *map(repr, one_time_keys)])
    secrets = [
        recipient().private,
        *(keypair.private for keypair in one_time_keys),
        shared_secret(recipient().private, one_time.public),
        recipient_secret_key(recipient(), one_time.public),
    ]
    leaked = [run for secret in secrets for run in runs(secret) if run in shown.lower()]
    assert len(errors) == len(attempts)
    assert leaked == []
    assert [secret for secret in secrets if repr(secret) in shown] == []
