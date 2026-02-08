from dataclasses import replace

import pytest

from threebody.cipher import decrypt, encrypt, xor_keystream
from threebody.config_files import PublicParams
from threebody.keystream import DEFAULT_KEYSTREAM, Extractor, capacity
from threebody.seeding import DEFAULT_SEEDING, NONCE_SIZE

SEED = bytes(range(32))
NONCE = bytes(NONCE_SIZE)
OTHER_NONCE = bytes(NONCE_SIZE - 1) + b'\x01'
OTHER_SEED = bytes(range(1, 33))
MESSAGE = ('Meet at the old bridge at noon. ' * 9).encode('utf-8')
TEXTS = ['', 'x', 'Meet at the old bridge at noon.', 'déjà vu, a naïve café owner']


def params(extractor: Extractor = 'hashed') -> PublicParams:
    # a short window derives in milliseconds; 21 samples give a cap of 672 hashed or 441 raw
    short = replace(DEFAULT_KEYSTREAM, warmup=1.0, duration=2.0, extractor=extractor)
    return PublicParams(keystream=short, seeding=DEFAULT_SEEDING)


def cap(extractor: Extractor) -> int:
    return capacity(params(extractor).keystream)


def xor(first: bytes, second: bytes) -> bytes:
    return bytes(
        first_byte ^ second_byte for first_byte, second_byte in zip(first, second, strict=True)
    )


def keystream_for(seed: bytes, nonce: bytes, extractor: Extractor) -> bytes:
    # xor with zeros hands back the keystream itself
    return xor_keystream(seed, nonce, bytes(len(MESSAGE)), params(extractor))


def round_trip(plaintext: bytes, extractor: Extractor = 'hashed') -> bytes:
    ciphertext = encrypt(SEED, NONCE, plaintext, params(extractor))
    return decrypt(SEED, ciphertext, params(extractor))


@pytest.mark.parametrize('text', TEXTS)
def test_text_survives_a_round_trip(text: str) -> None:
    assert round_trip(text.encode('utf-8')).decode('utf-8') == text


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_text_exactly_at_the_cap_survives_a_round_trip(extractor: Extractor) -> None:
    text = ('the quick brown fox jumps over the lazy dog ' * 20)[: cap(extractor)]
    assert len(text.encode('utf-8')) == cap(extractor)
    assert round_trip(text.encode('utf-8'), extractor).decode('utf-8') == text


@pytest.mark.parametrize('length', [0, 1, 15, 16, 17, 31, 32, 33, 100])
def test_bytes_survive_a_round_trip(length: int) -> None:
    plaintext = (bytes(range(256)) * 3)[:length]
    assert round_trip(plaintext) == plaintext


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_bytes_exactly_at_the_cap_survive_a_round_trip(extractor: Extractor) -> None:
    plaintext = (bytes(range(256)) * 3)[: cap(extractor)]
    assert len(plaintext) == cap(extractor)
    assert round_trip(plaintext, extractor) == plaintext


def test_ciphertext_is_the_nonce_then_one_byte_per_plaintext_byte() -> None:
    plaintext = b'Meet at the old bridge at noon.'
    ciphertext = encrypt(SEED, NONCE, plaintext, params())
    assert ciphertext[:NONCE_SIZE] == NONCE
    assert ciphertext[NONCE_SIZE:] == xor_keystream(SEED, NONCE, plaintext, params())
    assert len(ciphertext) == NONCE_SIZE + len(plaintext)


def test_decryption_is_the_same_xor_as_encryption() -> None:
    plaintext = b'Meet at the old bridge at noon.'
    ciphertext = encrypt(SEED, NONCE, plaintext, params())
    assert decrypt(SEED, NONCE + plaintext, params()) == ciphertext[NONCE_SIZE:]


def test_same_seed_and_nonce_give_the_same_ciphertext() -> None:
    plaintext = b'Meet at the old bridge at noon.'
    assert encrypt(SEED, NONCE, plaintext, params()) == encrypt(SEED, NONCE, plaintext, params())


def test_different_nonces_give_different_ciphertexts() -> None:
    plaintext = b'Meet at the old bridge at noon.'
    first = encrypt(SEED, NONCE, plaintext, params())
    second = encrypt(SEED, OTHER_NONCE, plaintext, params())
    # compare past the nonces, which differ by construction
    assert first[NONCE_SIZE:] != second[NONCE_SIZE:]
    assert decrypt(SEED, first, params()) == decrypt(SEED, second, params()) == plaintext


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_encrypt_refuses_a_message_over_the_cap(extractor: Extractor) -> None:
    with pytest.raises(ValueError, match=f'over the {cap(extractor)} byte cap'):
        encrypt(SEED, NONCE, bytes(cap(extractor) + 1), params(extractor))


def test_decrypt_refuses_a_ciphertext_over_the_cap() -> None:
    with pytest.raises(ValueError, match='over the 672 byte cap'):
        decrypt(SEED, NONCE + bytes(cap('hashed') + 1), params())


@pytest.mark.parametrize('length', [0, 1, NONCE_SIZE - 1])
def test_decrypt_refuses_a_ciphertext_shorter_than_the_nonce(length: int) -> None:
    with pytest.raises(ValueError, match='shorter than the 16 byte nonce'):
        decrypt(SEED, bytes(length), params())


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_wrong_seed_gives_other_bytes_without_an_error(
    extractor: Extractor,
) -> None:
    ciphertext = encrypt(SEED, NONCE, MESSAGE, params(extractor))
    wrong = decrypt(OTHER_SEED, ciphertext, params(extractor))
    assert len(wrong) == len(MESSAGE)
    assert wrong != MESSAGE
    # what comes back is the message under both keystreams, which xor has no way to notice
    both = xor(keystream_for(SEED, NONCE, extractor), keystream_for(OTHER_SEED, NONCE, extractor))
    assert wrong == xor(MESSAGE, both)
    with pytest.raises(UnicodeDecodeError):
        wrong.decode('utf-8')


@pytest.mark.parametrize('extractor', ['hashed', 'raw'])
def test_wrong_nonce_gives_other_bytes_without_an_error(
    extractor: Extractor,
) -> None:
    ciphertext = encrypt(SEED, NONCE, MESSAGE, params(extractor))
    flipped_nonce = bytes([NONCE[0] ^ 1]) + NONCE[1:]
    wrong = decrypt(SEED, flipped_nonce + ciphertext[NONCE_SIZE:], params(extractor))
    assert len(wrong) == len(MESSAGE)
    assert wrong != MESSAGE
    both = xor(keystream_for(SEED, NONCE, extractor), keystream_for(SEED, flipped_nonce, extractor))
    assert wrong == xor(MESSAGE, both)
    with pytest.raises(UnicodeDecodeError):
        wrong.decode('utf-8')
