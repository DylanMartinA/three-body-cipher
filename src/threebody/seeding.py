import hashlib
import itertools
import math
from dataclasses import dataclass, replace
from typing import Literal

from threebody.encounters import escape_flags
from threebody.keystream import KeystreamConfig, sampling_window
from threebody.simulation import Body, run

SEED_SIZE = 32
NONCE_SIZE = 16
SEED_DOMAIN = b'threebody seed expansion v1'
DRAWS_PER_BODY = 5

Rejection = Literal['unbound', 'escape', 'leaving']


@dataclass(frozen=True)
class SeedingConfig:
    mass_range: tuple[float, float]
    position_range: tuple[float, float]
    velocity_range: tuple[float, float]
    escape_distance: float
    max_attempts: int


DEFAULT_SEEDING = SeedingConfig(
    mass_range=(0.5, 1.5),
    position_range=(-1.0, 1.0),
    velocity_range=(-0.5, 0.5),
    escape_distance=5.0,
    # measured: 87% of candidates rejected over 300 seeds with the default window, all for an
    # escape, so running out of 256 attempts has a chance of about 1e-15
    max_attempts=256,
)


def unit_floats(seed: bytes, nonce: bytes, counter: int, count: int) -> list[float]:
    if len(seed) != SEED_SIZE:
        raise ValueError(f'seed must be {SEED_SIZE} bytes')
    if len(nonce) != NONCE_SIZE:
        raise ValueError(f'nonce must be {NONCE_SIZE} bytes')
    expansion_input = SEED_DOMAIN + counter.to_bytes(4, 'big') + nonce + seed
    stream = hashlib.shake_256(expansion_input).digest(8 * count)
    # top 53 bits of each 8 byte chunk over 2**53, both exact, so every draw is in [0, 1)
    return [
        (int.from_bytes(stream[offset : offset + 8], 'big') >> 11) / 2.0**53
        for offset in range(0, len(stream), 8)
    ]


def scale(unit: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return low + (high - low) * unit


def candidate_bodies(seed: bytes, nonce: bytes, config: SeedingConfig, counter: int) -> list[Body]:
    units = unit_floats(seed, nonce, counter, 3 * DRAWS_PER_BODY)
    bodies = []
    for offset in range(0, len(units), DRAWS_PER_BODY):
        mass, x, y, vx, vy = units[offset : offset + DRAWS_PER_BODY]
        bodies.append(
            Body(
                mass=scale(mass, config.mass_range),
                x=scale(x, config.position_range),
                y=scale(y, config.position_range),
                vx=scale(vx, config.velocity_range),
                vy=scale(vy, config.velocity_range),
            )
        )
    return bodies


def to_center_of_mass_frame(bodies: list[Body]) -> list[Body]:
    total_mass = sum(body.mass for body in bodies)
    center_x = sum(body.mass * body.x for body in bodies) / total_mass
    center_y = sum(body.mass * body.y for body in bodies) / total_mass
    center_vx = sum(body.mass * body.vx for body in bodies) / total_mass
    center_vy = sum(body.mass * body.vy for body in bodies) / total_mass
    return [
        replace(
            body,
            x=body.x - center_x,
            y=body.y - center_y,
            vx=body.vx - center_vx,
            vy=body.vy - center_vy,
        )
        for body in bodies
    ]


def internal_energy(bodies: list[Body]) -> float:
    kinetic = sum(
        0.5 * body.mass * (body.vx**2 + body.vy**2) for body in to_center_of_mass_frame(bodies)
    )
    potential = -sum(
        first.mass * second.mass / math.hypot(first.x - second.x, first.y - second.y)
        for first, second in itertools.combinations(bodies, 2)
    )
    return kinetic + potential


def rejection(
    bodies: list[Body], seeding: SeedingConfig, keystream: KeystreamConfig
) -> Rejection | None:
    if internal_energy(bodies) >= 0.0:
        return 'unbound'
    # the same run the keystream samples, since a run with other stops drifts away from it;
    # a body that escaped during the warm-up is still flagged at the first sample
    trajectory = run(bodies, sampling_window(keystream))
    if escape_flags(bodies, trajectory, seeding.escape_distance).any():
        return 'escape'
    # nothing past the window can flag a body that is already leaving at the last sample but
    # hasn't reached the escape distance yet, so there it counts at any distance
    if escape_flags(bodies, trajectory, 0.0)[-1].any():
        return 'leaving'
    return None


def is_acceptable(bodies: list[Body], seeding: SeedingConfig, keystream: KeystreamConfig) -> bool:
    return rejection(bodies, seeding, keystream) is None


def derive_bodies(
    seed: bytes, nonce: bytes, seeding: SeedingConfig, keystream: KeystreamConfig
) -> list[Body]:
    for counter in range(seeding.max_attempts):
        bodies = to_center_of_mass_frame(candidate_bodies(seed, nonce, seeding, counter))
        if is_acceptable(bodies, seeding, keystream):
            return bodies
    raise ValueError(f'no acceptable config in {seeding.max_attempts} attempts')
