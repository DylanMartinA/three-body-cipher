from threebody.config_files import PublicParams
from threebody.keyed_cipher import FORMAT_TAG as KEYED_TAG
from threebody.keyed_cipher import HEADER_SIZE as KEYED_HEADER_SIZE
from threebody.keyed_cipher import keyed_decrypt, keyed_encrypt
from threebody.public_key import (
    KEY_SIZE,
    Keypair,
    new_keypair,
    recipient_secret_key,
    sender_secret_key,
)
from threebody.simulation import Body

FORMAT_TAG = b'3bp1'
# the one-time public key, then everything the keyed format's header carries after its tag
HEADER_SIZE = len(FORMAT_TAG) + KEY_SIZE + KEYED_HEADER_SIZE - len(KEYED_TAG)


def encrypt_to_public_key(
    recipient_public: bytes,
    system: list[Body],
    spread: float,
    plaintext: bytes,
    params: PublicParams,
    *,
    one_time: Keypair | None = None,
    nonce: bytes | None = None,
) -> bytes:
    # a fresh one-time keypair and nonce for every message, unless the caller makes them to
    # derive the same keyed orbit
    sender = new_keypair() if one_time is None else one_time
    secret = sender_secret_key(sender, recipient_public)
    keyed = keyed_encrypt(secret, system, spread, plaintext, params, nonce=nonce)
    return FORMAT_TAG + sender.public + keyed[len(KEYED_TAG) :]


def split_ciphertext(ciphertext: bytes) -> tuple[bytes, bytes]:
    # the one-time public key, and the rest as a keyed ciphertext
    if not ciphertext.startswith(FORMAT_TAG):
        raise ValueError('ciphertext does not start with the public key format tag')
    if len(ciphertext) < HEADER_SIZE:
        raise ValueError(f'ciphertext is shorter than the {HEADER_SIZE} byte header')
    keyed_start = len(FORMAT_TAG) + KEY_SIZE
    return ciphertext[len(FORMAT_TAG) : keyed_start], KEYED_TAG + ciphertext[keyed_start:]


def decrypt_with_private_key(recipient: Keypair, ciphertext: bytes, params: PublicParams) -> bytes:
    one_time_public, keyed = split_ciphertext(ciphertext)
    secret = recipient_secret_key(recipient, one_time_public)
    return keyed_decrypt(secret, keyed, params)
