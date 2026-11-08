import hashlib
import logging

import pytest
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey

from threebody.public_key import (
    KEY_DOMAIN,
    Keypair,
    keypair,
    new_keypair,
    recipient_secret_key,
    secret_key,
    sender_secret_key,
    shared_secret,
)

# u-coordinates of small order, as little-endian bytes: 0, 1, the two points of order 8, and
# p - 1, p and p + 1, which reduce to points of order 2, 1 and 4
LOW_ORDER_POINTS = [
    '00' * 32,
    '01' + '00' * 31,
    'e0eb7a7c3b41b8ae1656e3faf19fc46ada098deb9c32b1fd866205165f49b800',
    '5f9c95bca3508c24b1d0b1559c83ef5b04445cc4581c8e86d8224eddd09f1157',
    'ec' + 'ff' * 30 + '7f',
    'ed' + 'ff' * 30 + '7f',
    'ee' + 'ff' * 30 + '7f',
]


def runs(secret: bytes) -> list[str]:
    # any 4 byte run would be a leak, not just the whole of it
    text = secret.hex()
    return [text[start : start + 8] for start in range(len(text) - 7)]


def x25519(private: bytes, public: bytes) -> bytes:
    own = X25519PrivateKey.from_private_bytes(private)
    return own.exchange(X25519PublicKey.from_public_bytes(public))


def test_a_keypair_is_32_private_bytes_and_their_x25519_public_key() -> None:
    keypair = new_keypair()
    assert len(keypair.private) == len(keypair.public) == 32
    expected = X25519PrivateKey.from_private_bytes(keypair.private).public_key().public_bytes_raw()
    assert keypair.public == expected


def test_a_given_private_key_gets_its_x25519_public_key() -> None:
    private = hashlib.sha256(b'a given private key').digest()
    expected = X25519PrivateKey.from_private_bytes(private).public_key().public_bytes_raw()
    assert keypair(private) == Keypair(private=private, public=expected)


def test_every_keypair_is_fresh() -> None:
    privates = {new_keypair().private for _ in range(20)}
    assert len(privates) == 20


def test_both_sides_derive_the_same_32_byte_secret_key() -> None:
    sender, recipient = new_keypair(), new_keypair()
    key = sender_secret_key(sender, recipient.public)
    assert len(key) == 32
    assert recipient_secret_key(recipient, sender.public) == key


def test_the_secret_key_is_shake256_of_the_domain_shared_secret_and_both_public_keys() -> None:
    sender, recipient = new_keypair(), new_keypair()
    shared = x25519(sender.private, recipient.public)
    material = KEY_DOMAIN + shared + sender.public + recipient.public
    assert sender_secret_key(sender, recipient.public) == hashlib.shake_256(material).digest(32)


def test_the_secret_key_depends_on_which_public_key_is_whose() -> None:
    sender, recipient = new_keypair(), new_keypair()
    shared = shared_secret(sender.private, recipient.public)
    assert secret_key(shared, sender.public, recipient.public) != secret_key(
        shared, recipient.public, sender.public
    )


def test_a_third_keypair_derives_some_other_key() -> None:
    sender, recipient, eavesdropper = new_keypair(), new_keypair(), new_keypair()
    key = sender_secret_key(sender, recipient.public)
    assert recipient_secret_key(eavesdropper, sender.public) != key
    # holding the recipient's public key doesn't help without its private key
    posing = Keypair(private=eavesdropper.private, public=recipient.public)
    assert recipient_secret_key(posing, sender.public) != key


@pytest.mark.parametrize('point', LOW_ORDER_POINTS)
def test_refuses_a_public_key_that_gives_an_all_zero_shared_secret(point: str) -> None:
    with pytest.raises(ValueError, match='^public key gives an all-zero shared secret$'):
        sender_secret_key(new_keypair(), bytes.fromhex(point))


@pytest.mark.parametrize('size', [0, 31, 33])
def test_keys_of_the_wrong_length_are_refused_without_quoting_them(size: int) -> None:
    keypair = new_keypair()
    with pytest.raises(ValueError) as private_error:
        shared_secret(keypair.private[:size] + bytes(max(0, size - 32)), keypair.public)
    with pytest.raises(ValueError) as public_error:
        shared_secret(keypair.private, (keypair.public * 2)[:size])
    assert str(private_error.value) == 'private key must be 32 bytes'
    assert str(public_error.value) == 'public key must be 32 bytes'


def test_a_keypair_shows_its_public_key_but_never_its_private_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    keypair = new_keypair()
    caplog.set_level(logging.DEBUG)
    logging.getLogger('threebody.test').info('made %s', keypair)
    shown = '\n'.join([repr(keypair), str(keypair), f'{keypair}', caplog.text])
    assert repr(keypair.public) in shown
    assert repr(keypair.private) not in shown
    assert [run for run in runs(keypair.private) if run in shown.lower()] == []
