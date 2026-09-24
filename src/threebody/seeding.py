import hashlib
import itertools
import math
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from threebody.encounters import escape_flags
from threebody.keystream import KeystreamConfig, sampling_window
from threebody.simulation import Body, IntegrationStalled, Trajectory, run

SEED_SIZE = 32
NONCE_SIZE = 16
SEED_DOMAIN = b'threebody seed expansion v2'
DRAWS_PER_BODY = 7
MOTION_FIELDS = ('x', 'y', 'z', 'vx', 'vy', 'vz')

Rejection = Literal['unbound', 'stall', 'drift', 'escape', 'leaving']


@dataclass(frozen=True)
class SeedingConfig:
    mass_range: tuple[float, float]
    position_range: tuple[float, float]
    velocity_range: tuple[float, float]
    escape_distance: float
    max_energy_drift: float
    max_attempts: int


DEFAULT_SEEDING = SeedingConfig(
    mass_range=(0.5, 1.5),
    position_range=(-1.0, 1.0),
    velocity_range=(-0.5, 0.5),
    escape_distance=5.0,
    # measured over 3300 seeds: no candidate that passed the escape checks drifted past 1.7e-4,
    # while every broken run in the 2d evaluation was past 1e-2
    max_energy_drift=1e-3,
    # measured: 68% of candidates rejected over 100 seeds with the default window, all for an
    # escape or a body leaving, so running out of 256 attempts has a chance of about 1e-43
    max_attempts=256,
)


def shake_units(expansion_input: bytes, count: int) -> list[float]:
    stream = hashlib.shake_256(expansion_input).digest(8 * count)
    # top 53 bits of each 8 byte chunk over 2**53, both exact, so every draw is in [0, 1)
    return [
        (int.from_bytes(stream[offset : offset + 8], 'big') >> 11) / 2.0**53
        for offset in range(0, len(stream), 8)
    ]


def unit_floats(seed: bytes, nonce: bytes, counter: int, count: int) -> list[float]:
    if len(seed) != SEED_SIZE:
        raise ValueError(f'seed must be {SEED_SIZE} bytes')
    if len(nonce) != NONCE_SIZE:
        raise ValueError(f'nonce must be {NONCE_SIZE} bytes')
    return shake_units(SEED_DOMAIN + counter.to_bytes(4, 'big') + nonce + seed, count)


def scale(unit: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return low + (high - low) * unit


def candidate_bodies(seed: bytes, nonce: bytes, config: SeedingConfig, counter: int) -> list[Body]:
    units = unit_floats(seed, nonce, counter, 3 * DRAWS_PER_BODY)
    bodies = []
    for offset in range(0, len(units), DRAWS_PER_BODY):
        mass, x, y, z, vx, vy, vz = units[offset : offset + DRAWS_PER_BODY]
        bodies.append(
            Body(
                mass=scale(mass, config.mass_range),
                x=scale(x, config.position_range),
                y=scale(y, config.position_range),
                z=scale(z, config.position_range),
                vx=scale(vx, config.velocity_range),
                vy=scale(vy, config.velocity_range),
                vz=scale(vz, config.velocity_range),
            )
        )
    return bodies


def to_center_of_mass_frame(bodies: list[Body]) -> list[Body]:
    total_mass = sum(body.mass for body in bodies)
    center = {
        field: sum(body.mass * getattr(body, field) for body in bodies) / total_mass
        for field in MOTION_FIELDS
    }
    return [
        replace(body, **{field: getattr(body, field) - center[field] for field in MOTION_FIELDS})
        for body in bodies
    ]


def internal_energy(bodies: list[Body]) -> float:
    kinetic = sum(
        0.5 * body.mass * (body.vx**2 + body.vy**2 + body.vz**2)
        for body in to_center_of_mass_frame(bodies)
    )
    potential = -sum(
        first.mass
        * second.mass
        / math.dist((first.x, first.y, first.z), (second.x, second.y, second.z))
        for first, second in itertools.combinations(bodies, 2)
    )
    return kinetic + potential


def energy_drifts(bodies: list[Body], trajectory: Trajectory) -> NDArray[np.float64]:
    # against the energy at t = 0, so a blow-up during the warm-up still counts
    initial = internal_energy(bodies)
    return np.abs((trajectory.energies - initial) / initial)


def energy_drift(bodies: list[Body], trajectory: Trajectory) -> float:
    return float(energy_drifts(bodies, trajectory).max())


def checked_window(
    bodies: list[Body],
    seeding: SeedingConfig,
    keystream: KeystreamConfig,
    max_steps: int | None = None,
) -> Trajectory | Rejection:
    if internal_energy(bodies) >= 0.0:
        return 'unbound'
    # the same run the keystream samples, since a run with other stops drifts away from it;
    # a body that escaped during the warm-up is still flagged at the first sample
    try:
        trajectory = run(bodies, sampling_window(keystream), max_steps=max_steps)
    except IntegrationStalled:
        return 'stall'
    return window_rejection(bodies, trajectory, seeding) or trajectory


def window_rejection(
    bodies: list[Body], trajectory: Trajectory, seeding: SeedingConfig
) -> Rejection | None:
    # first, since once the integration has broken the escape checks read motion that isn't there
    if energy_drift(bodies, trajectory) > seeding.max_energy_drift:
        return 'drift'
    if escape_flags(bodies, trajectory, seeding.escape_distance).any():
        return 'escape'
    # nothing past the window can flag a body that is already leaving at the last sample but
    # hasn't reached the escape distance yet, so there it counts at any distance
    if escape_flags(bodies, trajectory, 0.0)[-1].any():
        return 'leaving'
    return None


def rejection(
    bodies: list[Body],
    seeding: SeedingConfig,
    keystream: KeystreamConfig,
    max_steps: int | None = None,
) -> Rejection | None:
    checked = checked_window(bodies, seeding, keystream, max_steps)
    return None if isinstance(checked, Trajectory) else checked


def is_acceptable(bodies: list[Body], seeding: SeedingConfig, keystream: KeystreamConfig) -> bool:
    return rejection(bodies, seeding, keystream) is None


def derive_with_rejections(
    seed: bytes, nonce: bytes, seeding: SeedingConfig, keystream: KeystreamConfig
) -> tuple[list[Body], list[Rejection]]:
    rejections: list[Rejection] = []
    for counter in range(seeding.max_attempts):
        bodies = to_center_of_mass_frame(candidate_bodies(seed, nonce, seeding, counter))
        reason = rejection(bodies, seeding, keystream)
        if reason is None:
            return bodies, rejections
        rejections.append(reason)
    raise ValueError(f'no acceptable config in {seeding.max_attempts} attempts')


def derive_bodies(
    seed: bytes, nonce: bytes, seeding: SeedingConfig, keystream: KeystreamConfig
) -> list[Body]:
    bodies, _ = derive_with_rejections(seed, nonce, seeding, keystream)
    return bodies
