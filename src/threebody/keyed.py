import itertools
import math
from collections import Counter
from dataclasses import dataclass, replace

import numpy as np

from threebody.config_files import PublicParams
from threebody.encounters import MIN_DISTANCE, escape_flags
from threebody.keystream import KeystreamConfig, sampling_window
from threebody.seeding import (
    MOTION_FIELDS,
    NONCE_SIZE,
    SEED_SIZE,
    Rejection,
    energy_drifts,
    internal_energy,
    rejection,
    scale,
    shake_units,
    to_center_of_mass_frame,
    window_rejection,
)
from threebody.simulation import Body, IntegrationStalled, Trajectory, run

KEYED_DOMAIN = b'threebody keyed offsets v1'
# about 3 s a run here, and about 3x the most steps any of 952 seed candidates took; a public
# system can put two bodies close enough to take hours without ever stalling
MAX_STEPS = 1_000_000
# from 1e-7 up, scripts/keyed_spreads.py found no value at the first sample within 2**-32 of the
# public run's, where the raw extractor's low bits would still follow it; the offsets also span
# about 213 bits by phase space volume, far too many to search
MIN_SPREAD = 1e-7
# about 253 bits by the same count, and in 86% of the measured runs the keyed orbit parted
# visibly from the public one during the window, not before it
DEFAULT_SPREAD = 1e-6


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


class Unkeyable(ValueError):
    pass


@dataclass(frozen=True)
class Verdict:
    # None when the system passes every check a keyed candidate goes through
    reason: Rejection | None
    # where the checks can tell which body and when; a drift or escape already there at the
    # first sample happened somewhere in the warm-up, which has no samples, so it has no time
    body_index: int | None = None
    time: float | None = None


def check_spread(spread: float, keystream: KeystreamConfig) -> None:
    bits = keystream.fraction_bits
    # offsets under one quantization step can leave the first samples on the public run's
    lowest, limit = max(MIN_SPREAD, 2.0**-bits), 2.0 ** (63 - bits)
    if not lowest <= spread < limit:
        raise ValueError(
            f'spread must be at least {lowest:.3g} and under 2**{63 - bits}, '
            'the largest value the quantization holds'
        )


def check_system(system: list[Body], keystream: KeystreamConfig) -> None:
    limit = 2.0 ** (63 - keystream.fraction_bits)
    if not all(0.0 < body.mass < math.inf for body in system):
        raise ValueError('public system masses must be positive and finite')
    if not all(abs(getattr(body, field)) < limit for body in system for field in MOTION_FIELDS):
        raise ValueError(
            'public system positions and velocities must be finite and under '
            f'2**{63 - keystream.fraction_bits}'
        )


def check_apart(system: list[Body]) -> None:
    # bodies this close give a run that stalls or overflows instead of a clear reason
    for (first, one), (second, other) in itertools.combinations(enumerate(system), 2):
        if math.dist((one.x, one.y, one.z), (other.x, other.y, other.z)) < MIN_DISTANCE:
            raise Unkeyable(
                f'bodies {first + 1} and {second + 1} start within {MIN_DISTANCE:.0e} of each other'
            )


def window_time(trajectory: Trajectory, sample: int) -> float | None:
    return None if sample == 0 else float(trajectory.times[sample])


def checked_public(system: list[Body], params: PublicParams) -> tuple[Trajectory, Verdict]:
    check_system(system, params.keystream)
    check_apart(system)
    # recentered, since that is the keyed orbit with every offset at zero
    bodies = to_center_of_mass_frame(system)
    stall = None
    try:
        trajectory = run(
            bodies, sampling_window(params.keystream), max_steps=MAX_STEPS, record_steps=True
        )
    except IntegrationStalled as error:
        trajectory, stall = error.samples, Verdict('stall', time=error.time)
    # in the order checked_window takes them, but run even when unbound, to show what it does
    if internal_energy(bodies) >= 0.0:
        return trajectory, Verdict('unbound')
    if stall is not None:
        return trajectory, stall
    reason = window_rejection(bodies, trajectory, params.seeding)
    if reason == 'drift':
        drifts = energy_drifts(bodies, trajectory)
        sample = int(np.argmax(drifts > params.seeding.max_energy_drift))
        return trajectory, Verdict(reason, time=window_time(trajectory, sample))
    if reason == 'escape':
        flags = escape_flags(bodies, trajectory, params.seeding.escape_distance)
        sample, body = (int(index) for index in np.argwhere(flags)[0])
        return trajectory, Verdict(reason, body, window_time(trajectory, sample))
    if reason == 'leaving':
        body = int(np.argmax(escape_flags(bodies, trajectory, 0.0)[-1]))
        return trajectory, Verdict(reason, body, float(trajectory.times[-1]))
    return trajectory, Verdict(None)


def public_run(system: list[Body], keystream: KeystreamConfig) -> Trajectory:
    # recentered, since that is the keyed orbit with every offset at zero
    try:
        return run(to_center_of_mass_frame(system), sampling_window(keystream), max_steps=MAX_STEPS)
    except IntegrationStalled as error:
        raise Unkeyable(f'the public system has no run to key against: {error}') from None


def derive_keyed(
    secret: bytes, nonce: bytes, system: list[Body], spread: float, params: PublicParams
) -> tuple[list[Body], list[Rejection]]:
    check_spread(spread, params.keystream)
    check_system(system, params.keystream)
    check_apart(system)
    # a public system that takes the step limit would put every candidate near it through it too
    public_run(system, params.keystream)
    rejections: list[Rejection] = []
    for counter in range(params.seeding.max_attempts):
        bodies = to_center_of_mass_frame(keyed_candidate(secret, nonce, system, spread, counter))
        reason = rejection(bodies, params.seeding, params.keystream, MAX_STEPS)
        if reason is None:
            return bodies, rejections
        rejections.append(reason)
    reason, count = Counter(rejections).most_common(1)[0]
    raise Unkeyable(
        f'no acceptable keyed orbit in {len(rejections)} attempts, '
        f'the most common rejection was {reason} ({count})'
    )
