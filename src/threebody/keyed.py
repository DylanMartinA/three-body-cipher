import itertools
import math
from collections import Counter
from dataclasses import astuple, replace

from threebody.config_files import PublicParams
from threebody.seeding import (
    MOTION_FIELDS,
    NONCE_SIZE,
    SEED_SIZE,
    Rejection,
    rejection,
    scale,
    shake_units,
    to_center_of_mass_frame,
)
from threebody.simulation import Body

KEYED_DOMAIN = b'threebody keyed offsets v1'


def offset_units(secret: bytes, nonce: bytes, counter: int, count: int) -> list[float]:
    if len(secret) != SEED_SIZE:
        raise ValueError(f'secret key must be {SEED_SIZE} bytes')
    if len(nonce) != NONCE_SIZE:
        raise ValueError(f'nonce must be {NONCE_SIZE} bytes')
    return shake_units(KEYED_DOMAIN + counter.to_bytes(4, 'big') + nonce + secret, count)


def keyed_candidate(
    secret: bytes, nonce: bytes, system: list[Body], spread: float, counter: int
) -> list[Body]:
    units = offset_units(secret, nonce, counter, len(system) * len(MOTION_FIELDS))
    return [
        replace(
            body,
            **{
                field: getattr(body, field) + scale(unit, (-spread, spread))
                for field, unit in zip(MOTION_FIELDS, body_units, strict=True)
            },
        )
        for body, body_units in zip(
            system, itertools.batched(units, len(MOTION_FIELDS), strict=True), strict=True
        )
    ]


def check_public(system: list[Body], spread: float) -> None:
    if not (math.isfinite(spread) and spread > 0.0):
        raise ValueError('spread must be a positive finite number')
    if not all(math.isfinite(value) for body in system for value in astuple(body)):
        raise ValueError('public system values must be finite')
    if not all(body.mass > 0.0 for body in system):
        raise ValueError('public system masses must be positive')


def derive_keyed(
    secret: bytes, nonce: bytes, system: list[Body], spread: float, params: PublicParams
) -> tuple[list[Body], list[Rejection]]:
    check_public(system, spread)
    rejections: list[Rejection] = []
    for counter in range(params.seeding.max_attempts):
        bodies = to_center_of_mass_frame(keyed_candidate(secret, nonce, system, spread, counter))
        reason = rejection(bodies, params.seeding, params.keystream)
        if reason is None:
            return bodies, rejections
        rejections.append(reason)
    reason, count = Counter(rejections).most_common(1)[0]
    raise ValueError(
        f'no acceptable keyed orbit in {len(rejections)} attempts, '
        f'the most common rejection was {reason} ({count})'
    )
