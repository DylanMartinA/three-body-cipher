import hashlib
import secrets
from dataclasses import dataclass, field

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey

from threebody.seeding import SEED_SIZE

KEY_DOMAIN = b'threebody x25519 secret key v1'
KEY_SIZE = 32


@dataclass(frozen=True)
class Keypair:
    # left out of the repr, so printing or logging a keypair never shows it
    private: bytes = field(repr=False)
    public: bytes


def keypair(private: bytes) -> Keypair:
    public = X25519PrivateKey.from_private_bytes(private).public_key().public_bytes_raw()
    return Keypair(private=private, public=public)


def new_keypair() -> Keypair:
    # any 32 bytes make an x25519 private key, which clamps them itself
    return keypair(secrets.token_bytes(KEY_SIZE))


def shared_secret(private: bytes, public: bytes) -> bytes:
    # never quotes either key
    if len(private) != KEY_SIZE:
        raise ValueError(f'private key must be {KEY_SIZE} bytes')
    if len(public) != KEY_SIZE:
        raise ValueError(f'public key must be {KEY_SIZE} bytes')
    own = X25519PrivateKey.from_private_bytes(private)
    theirs = X25519PublicKey.from_public_bytes(public)
    try:
        return own.exchange(theirs)
    except ValueError:
        # openssl refuses the all-zero result a low order public key gives, which anyone could
        # compute without either private key
        raise ValueError('public key gives an all-zero shared secret') from None


def secret_key(shared: bytes, sender_public: bytes, recipient_public: bytes) -> bytes:
    # both public keys go in, so the key belongs to this pair and not only to the shared point
    material = KEY_DOMAIN + shared + sender_public + recipient_public
    return hashlib.shake_256(material).digest(SEED_SIZE)


def sender_secret_key(sender: Keypair, recipient_public: bytes) -> bytes:
    shared = shared_secret(sender.private, recipient_public)
    return secret_key(shared, sender.public, recipient_public)


def recipient_secret_key(recipient: Keypair, sender_public: bytes) -> bytes:
    shared = shared_secret(recipient.private, sender_public)
    return secret_key(shared, sender_public, recipient.public)
