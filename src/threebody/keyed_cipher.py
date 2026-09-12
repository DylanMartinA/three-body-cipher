from threebody.cipher import new_nonce
from threebody.config_files import PublicParams
from threebody.keyed import derive_keyed
from threebody.keystream import capacity, keystream
from threebody.seeding import NONCE_SIZE
from threebody.simulation import Body


def keyed_xor(
    secret: bytes,
    nonce: bytes,
    system: list[Body],
    spread: float,
    message: bytes,
    params: PublicParams,
) -> bytes:
    cap = capacity(params.keystream)
    if len(message) > cap:
        raise ValueError(f'message of {len(message)} bytes is over the {cap} byte cap')
    bodies, _ = derive_keyed(secret, nonce, system, spread, params)
    stream = keystream(bodies, params.keystream, len(message))
    return bytes(
        message_byte ^ key_byte for message_byte, key_byte in zip(message, stream, strict=True)
    )


def keyed_encrypt(
    secret: bytes,
    system: list[Body],
    spread: float,
    plaintext: bytes,
    params: PublicParams,
    *,
    nonce: bytes | None = None,
) -> bytes:
    # a fresh nonce for every message, unless a test pins one
    message_nonce = new_nonce() if nonce is None else nonce
    return message_nonce + keyed_xor(secret, message_nonce, system, spread, plaintext, params)


def keyed_decrypt(
    secret: bytes, system: list[Body], spread: float, ciphertext: bytes, params: PublicParams
) -> bytes:
    if len(ciphertext) < NONCE_SIZE:
        raise ValueError(f'ciphertext is shorter than the {NONCE_SIZE} byte nonce')
    nonce, body = ciphertext[:NONCE_SIZE], ciphertext[NONCE_SIZE:]
    return keyed_xor(secret, nonce, system, spread, body, params)
