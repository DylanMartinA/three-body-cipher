import hashlib
from dataclasses import dataclass

from threebody.simulation import Body

SEED_SIZE = 32
SEED_DOMAIN = b'threebody seed expansion v1'
DRAWS_PER_BODY = 5


@dataclass(frozen=True)
class SeedingConfig:
    mass_range: tuple[float, float]
    position_range: tuple[float, float]
    velocity_range: tuple[float, float]


DEFAULT_SEEDING = SeedingConfig(
    mass_range=(0.5, 1.5),
    position_range=(-1.0, 1.0),
    velocity_range=(-0.5, 0.5),
)


def unit_floats(seed: bytes, count: int) -> list[float]:
    if len(seed) != SEED_SIZE:
        raise ValueError(f'seed must be {SEED_SIZE} bytes')
    stream = hashlib.shake_256(SEED_DOMAIN + seed).digest(8 * count)
    # top 53 bits of each 8 byte chunk over 2**53, both exact, so every draw is in [0, 1)
    return [
        (int.from_bytes(stream[offset : offset + 8], 'big') >> 11) / 2.0**53
        for offset in range(0, len(stream), 8)
    ]


def scale(unit: float, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return low + (high - low) * unit


def derive_bodies(seed: bytes, config: SeedingConfig) -> list[Body]:
    units = unit_floats(seed, 3 * DRAWS_PER_BODY)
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
