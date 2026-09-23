import itertools
import struct
from dataclasses import astuple, fields

from threebody.cipher import new_nonce
from threebody.config_files import PublicParams
from threebody.keyed import derive_keyed
from threebody.keystream import capacity, keystream
from threebody.seeding import NONCE_SIZE
from threebody.simulation import Body

FORMAT_TAG = b'3bk1'
# the spread, then mass, x, y, z, vx, vy and vz for each of the three bodies
PUBLIC_VALUES = struct.Struct('<22d')
HEADER_SIZE = len(FORMAT_TAG) + NONCE_SIZE + PUBLIC_VALUES.size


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
    public = PUBLIC_VALUES.pack(spread, *(value for body in system for value in astuple(body)))
    body = keyed_xor(secret, message_nonce, system, spread, plaintext, params)
    return FORMAT_TAG + message_nonce + public + body


def read_header(ciphertext: bytes) -> tuple[bytes, float, list[Body]]:
    if not ciphertext.startswith(FORMAT_TAG):
        raise ValueError('ciphertext does not start with the keyed format tag')
    if len(ciphertext) < HEADER_SIZE:
        raise ValueError(f'ciphertext is shorter than the {HEADER_SIZE} byte header')
    nonce = ciphertext[len(FORMAT_TAG) : len(FORMAT_TAG) + NONCE_SIZE]
    spread, *values = PUBLIC_VALUES.unpack_from(ciphertext, len(FORMAT_TAG) + NONCE_SIZE)
    system = [Body(*body) for body in itertools.batched(values, len(fields(Body)), strict=True)]
    return nonce, spread, system


def keyed_decrypt(secret: bytes, ciphertext: bytes, params: PublicParams) -> bytes:
    nonce, spread, system = read_header(ciphertext)
    return keyed_xor(secret, nonce, system, spread, ciphertext[HEADER_SIZE:], params)
