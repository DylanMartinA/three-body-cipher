import itertools
import math
from collections import Counter
from dataclasses import astuple, replace
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from threebody.config_files import PublicParams
from threebody.keystream import KeystreamConfig, quantize, sampling_window, state_vectors
from threebody.seeding import (
    MOTION_FIELDS,
    NONCE_SIZE,
    SEED_SIZE,
    Rejection,
    checked_window,
    scale,
    shake_units,
    to_center_of_mass_frame,
)
from threebody.simulation import Body, IntegrationStalled, Trajectory, run

KEYED_DOMAIN = b'threebody keyed offsets v1'

KeyedRejection = Rejection | Literal['unseparated']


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


def check_public(system: list[Body], spread: float, keystream: KeystreamConfig) -> None:
    # offsets under one quantization step can leave the first samples on the public run's
    if not (math.isfinite(spread) and spread >= 2.0**-keystream.fraction_bits):
        raise ValueError(
            f'spread must be finite and at least 2**-{keystream.fraction_bits}, '
            'the quantization step'
        )
    if not all(math.isfinite(value) for body in system for value in astuple(body)):
        raise ValueError('public system values must be finite')
    if not all(body.mass > 0.0 for body in system):
        raise ValueError('public system masses must be positive')


def public_states(system: list[Body], keystream: KeystreamConfig) -> NDArray[np.int64]:
    # recentered, since that is the keyed orbit with every offset at zero
    try:
        trajectory = run(to_center_of_mass_frame(system), sampling_window(keystream))
    except IntegrationStalled:
        raise ValueError('the public system stalls, so it has no run to key against') from None
    return quantize(state_vectors(trajectory), keystream)


def keyed_rejection(
    bodies: list[Body], public: NDArray[np.int64], params: PublicParams
) -> KeyedRejection | None:
    checked = checked_window(bodies, params.seeding, params.keystream)
    if not isinstance(checked, Trajectory):
        return checked
    # a sample that quantizes the same as the public run gives its block of keystream to
    # anyone who runs the public system
    if (quantize(state_vectors(checked), params.keystream) == public).all(axis=1).any():
        return 'unseparated'
    return None


def derive_keyed(
    secret: bytes, nonce: bytes, system: list[Body], spread: float, params: PublicParams
) -> tuple[list[Body], list[KeyedRejection]]:
    check_public(system, spread, params.keystream)
    public = public_states(system, params.keystream)
    rejections: list[KeyedRejection] = []
    for counter in range(params.seeding.max_attempts):
        bodies = to_center_of_mass_frame(keyed_candidate(secret, nonce, system, spread, counter))
        reason = keyed_rejection(bodies, public, params)
        if reason is None:
            return bodies, rejections
        rejections.append(reason)
    reason, count = Counter(rejections).most_common(1)[0]
    raise ValueError(
        f'no acceptable keyed orbit in {len(rejections)} attempts, '
        f'the most common rejection was {reason} ({count})'
    )
