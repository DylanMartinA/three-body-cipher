import hashlib

import pytest

from threebody.seeding import (
    DEFAULT_SEEDING,
    SEED_DOMAIN,
    SeedingConfig,
    derive_bodies,
    scale,
    unit_floats,
)

SEED = bytes(range(32))


def test_unit_floats_are_the_top_53_bits_of_each_shake_chunk() -> None:
    stream = hashlib.shake_256(SEED_DOMAIN + SEED).digest(16)
    first = int.from_bytes(stream[:8], 'big') >> 11
    second = int.from_bytes(stream[8:], 'big') >> 11
    assert unit_floats(SEED, 2) == [first / 2**53, second / 2**53]


def test_unit_floats_stay_in_the_half_open_unit_interval() -> None:
    draws = unit_floats(SEED, 1000)
    assert len(draws) == 1000
    assert all(0.0 <= draw < 1.0 for draw in draws)


@pytest.mark.parametrize('length', [0, 16, 31, 33])
def test_unit_floats_reject_a_seed_of_the_wrong_length(length: int) -> None:
    with pytest.raises(ValueError, match='seed must be 32 bytes'):
        unit_floats(bytes(length), 1)


def test_scale_maps_the_unit_interval_onto_the_range() -> None:
    assert scale(0.0, (-1.0, 3.0)) == -1.0
    assert scale(0.5, (-1.0, 3.0)) == 1.0
    assert scale(0.75, (2.0, 4.0)) == 3.5


def test_derived_bodies_follow_the_draw_order() -> None:
    config = SeedingConfig(
        mass_range=(0.0, 1.0), position_range=(0.0, 1.0), velocity_range=(0.0, 1.0)
    )
    draws = unit_floats(SEED, 15)
    bodies = derive_bodies(SEED, config)
    assert [
        value for body in bodies for value in (body.mass, body.x, body.y, body.vx, body.vy)
    ] == draws


def test_derived_bodies_stay_inside_the_public_ranges() -> None:
    def inside(value: float, bounds: tuple[float, float]) -> bool:
        return bounds[0] <= value <= bounds[1]

    for counter in range(50):
        seed = hashlib.sha256(counter.to_bytes(4, 'big')).digest()
        for body in derive_bodies(seed, DEFAULT_SEEDING):
            assert inside(body.mass, DEFAULT_SEEDING.mass_range)
            assert inside(body.x, DEFAULT_SEEDING.position_range)
            assert inside(body.y, DEFAULT_SEEDING.position_range)
            assert inside(body.vx, DEFAULT_SEEDING.velocity_range)
            assert inside(body.vy, DEFAULT_SEEDING.velocity_range)
