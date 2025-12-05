import secrets

from threebody.config_files import PublicParams
from threebody.keystream import capacity, keystream
from threebody.seeding import NONCE_SIZE, derive_bodies


def new_nonce() -> bytes:
    # kept apart from xor_keystream so the cipher stays a deterministic function of its inputs
    return secrets.token_bytes(NONCE_SIZE)


def xor_keystream(seed: bytes, nonce: bytes, message: bytes, params: PublicParams) -> bytes:
    cap = capacity(params.keystream)
    # checked before deriving, so a message that can't fit fails without paying for the derivation
    if len(message) > cap:
        raise ValueError(f'message of {len(message)} bytes is over the {cap} byte cap')
    bodies = derive_bodies(seed, nonce, params.seeding, params.keystream)
    stream = keystream(bodies, params.keystream, len(message))
    return bytes(
        message_byte ^ key_byte for message_byte, key_byte in zip(message, stream, strict=True)
    )


def encrypt(seed: bytes, nonce: bytes, plaintext: bytes, params: PublicParams) -> bytes:
    return nonce + xor_keystream(seed, nonce, plaintext, params)


def decrypt(seed: bytes, ciphertext: bytes, params: PublicParams) -> bytes:
    if len(ciphertext) < NONCE_SIZE:
        raise ValueError(f'ciphertext is shorter than the {NONCE_SIZE} byte nonce')
    nonce, body = ciphertext[:NONCE_SIZE], ciphertext[NONCE_SIZE:]
    return xor_keystream(seed, nonce, body, params)
