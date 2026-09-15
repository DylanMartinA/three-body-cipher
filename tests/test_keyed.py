import functools
import hashlib
import math
from dataclasses import replace

import numpy as np
import pytest
from numpy.typing import NDArray

from threebody.chaos import perturb
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import (
    KEYED_DOMAIN,
    KeyedRejection,
    check_public,
    derive_keyed,
    keyed_candidate,
    keyed_rejection,
    offset_units,
    public_states,
)
from threebody.keystream import quantize, sampling_window, state_vectors
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, drifting_orbit, figure_eight, pythagorean
from threebody.seeding import (
    MOTION_FIELDS,
    NONCE_SIZE,
    derive_bodies,
    scale,
    to_center_of_mass_frame,
    unit_floats,
)
from threebody.simulation import Body, run

SECRET = hashlib.sha256(b'keyed test secret').digest()
OTHER_SECRET = hashlib.sha256(b'other keyed test secret').digest()
NONCE = bytes(NONCE_SIZE)
OTHER_NONCE = bytes(NONCE_SIZE - 1) + b'\x01'
SPREAD = 1e-6
ZEROS = [Body(mass=1.0, x=0.0, y=0.0, z=0.0, vx=0.0, vy=0.0, vz=0.0)] * 3


def demo_system() -> list[Body]:
    seed, nonce = DEMO_SEEDS['demo seed 2'], DEMO_NONCES['demo nonce 2']
    return derive_bodies(seed, nonce, DEFAULT_PARAMS.seeding, DEFAULT_PARAMS.keystream)


def unbound_system() -> list[Body]:
    return [replace(body, vx=10.0 * (index - 1)) for index, body in enumerate(pythagorean())]


SYSTEMS = {
    'demo': demo_system,
    'drifting': drifting_orbit,
    'figure eight': figure_eight,
    'unbound': unbound_system,
}


@functools.cache
def public(name: str) -> NDArray[np.int64]:
    return public_states(SYSTEMS[name](), DEFAULT_PARAMS.keystream)


@functools.cache
def derived(
    name: str, spread: float, secret: bytes = SECRET, nonce: bytes = NONCE
) -> tuple[tuple[Body, ...], tuple[KeyedRejection, ...]]:
    bodies, rejections = derive_keyed(secret, nonce, SYSTEMS[name](), spread, DEFAULT_PARAMS)
    return tuple(bodies), tuple(rejections)


def candidate(name: str, spread: float, counter: int) -> list[Body]:
    return to_center_of_mass_frame(keyed_candidate(SECRET, NONCE, SYSTEMS[name](), spread, counter))


def test_offset_units_are_the_top_53_bits_of_each_keyed_shake_chunk() -> None:
    stream = hashlib.shake_256(KEYED_DOMAIN + (3).to_bytes(4, 'big') + NONCE + SECRET).digest(16)
    first = int.from_bytes(stream[:8], 'big') >> 11
    second = int.from_bytes(stream[8:], 'big') >> 11
    assert offset_units(SECRET, NONCE, 3, 2) == [first / 2**53, second / 2**53]


def test_offset_units_differ_from_the_seed_expansion_of_the_same_bytes() -> None:
    assert offset_units(SECRET, NONCE, 0, 18) != unit_floats(SECRET, NONCE, 0, 18)


@pytest.mark.parametrize('length', [0, 16, 31, 33])
def test_offset_units_reject_a_secret_of_the_wrong_length(length: int) -> None:
    secret = bytes(range(0xA3, 0xA3 + length))
    with pytest.raises(ValueError) as error:
        offset_units(secret, NONCE, 0, 1)
    assert str(error.value) == 'secret key must be 32 bytes'


@pytest.mark.parametrize('length', [0, 15, 17, 32])
def test_offset_units_reject_a_nonce_of_the_wrong_length(length: int) -> None:
    with pytest.raises(ValueError, match='nonce must be 16 bytes'):
        offset_units(SECRET, bytes(length), 0, 1)


def test_offsets_follow_the_draw_order() -> None:
    units = offset_units(SECRET, NONCE, 0, 18)
    offsets = keyed_candidate(SECRET, NONCE, ZEROS, 1.0, 0)
    values = [getattr(body, field) for body in offsets for field in MOTION_FIELDS]
    assert values == [scale(unit, (-1.0, 1.0)) for unit in units]


def test_offsets_stay_within_the_spread_and_reach_both_ends() -> None:
    offsets = [
        getattr(body, field)
        for counter in range(50)
        for body in keyed_candidate(SECRET, NONCE, ZEROS, 0.25, counter)
        for field in MOTION_FIELDS
    ]
    assert all(-0.25 <= offset < 0.25 for offset in offsets)
    assert min(offsets) < -0.24
    assert max(offsets) > 0.24


def test_offsets_move_every_position_and_velocity_but_no_mass() -> None:
    system = demo_system()
    for body, keyed in zip(system, keyed_candidate(SECRET, NONCE, system, SPREAD, 0), strict=True):
        assert keyed.mass == body.mass
        for field in MOTION_FIELDS:
            assert 0.0 < abs(getattr(keyed, field) - getattr(body, field)) < SPREAD


def test_same_secret_nonce_and_system_give_the_same_orbit() -> None:
    first = derive_keyed(SECRET, NONCE, demo_system(), SPREAD, DEFAULT_PARAMS)
    assert derive_keyed(SECRET, NONCE, demo_system(), SPREAD, DEFAULT_PARAMS) == first


def test_different_secrets_give_different_orbits() -> None:
    assert derived('demo', SPREAD)[0] != derived('demo', SPREAD, OTHER_SECRET)[0]


def test_different_nonces_give_different_orbits() -> None:
    assert derived('demo', SPREAD)[0] != derived('demo', SPREAD, SECRET, OTHER_NONCE)[0]


def test_derived_orbit_is_the_recentered_candidate() -> None:
    bodies, rejections = derived('demo', SPREAD)
    assert list(bodies) == candidate('demo', SPREAD, len(rejections))
    for field in MOTION_FIELDS:
        weighted = sum(body.mass * getattr(body, field) for body in bodies)
        assert weighted == pytest.approx(0.0, abs=1e-15)


def test_derived_orbit_stays_near_the_recentered_public_system() -> None:
    # recentering moves every body by the mass weighted mean offset, so up to twice the spread
    bodies, _ = derived('demo', SPREAD)
    reference = to_center_of_mass_frame(demo_system())
    for body, public_body in zip(bodies, reference, strict=True):
        for field in MOTION_FIELDS:
            assert abs(getattr(body, field) - getattr(public_body, field)) < 2 * SPREAD


# each measured with SECRET and NONCE
@pytest.mark.parametrize(
    ('name', 'spread', 'counter', 'reason'),
    [
        ('unbound', SPREAD, 0, 'unbound'),
        # the middle body starts where the other two pulls cancel, and offsets this small leave
        # it so little acceleration that ias15 stalls at t = 2e-13
        ('figure eight', 1e-12, 1, 'stall'),
        ('drifting', 1e-9, 1, 'drift'),
        ('demo', 1e-9, 3, 'escape'),
        ('demo', 1e-6, 4, 'leaving'),
    ],
)
def test_keyed_candidates_go_through_the_seeded_checks(
    name: str, spread: float, counter: int, reason: KeyedRejection
) -> None:
    bodies = candidate(name, spread, counter)
    assert keyed_rejection(bodies, public(name), DEFAULT_PARAMS) == reason


def test_rejects_a_candidate_on_the_public_run_itself() -> None:
    bodies = to_center_of_mass_frame(demo_system())
    assert keyed_rejection(bodies, public('demo'), DEFAULT_PARAMS) == 'unseparated'


def test_rejects_a_candidate_matching_the_public_run_at_one_sample() -> None:
    bodies = candidate('demo', SPREAD, 0)
    assert keyed_rejection(bodies, public('demo'), DEFAULT_PARAMS) is None
    keyed_states = quantize(
        state_vectors(run(bodies, sampling_window(DEFAULT_PARAMS.keystream))),
        DEFAULT_PARAMS.keystream,
    )
    one_match = public('demo').copy()
    one_match[250] = keyed_states[250]
    assert keyed_rejection(bodies, one_match, DEFAULT_PARAMS) == 'unseparated'


def test_derivation_moves_to_the_next_counter_and_records_each_rejection() -> None:
    bodies, rejections = derived('drifting', 1e-9)
    assert rejections == ('escape', 'drift', 'escape')
    assert list(bodies) == candidate('drifting', 1e-9, 3)


def test_a_system_that_cannot_be_keyed_names_the_most_common_rejection() -> None:
    # the same candidates as above, cut off before the one that passes
    three_attempts = replace(
        DEFAULT_PARAMS, seeding=replace(DEFAULT_PARAMS.seeding, max_attempts=3)
    )
    with pytest.raises(ValueError) as error:
        derive_keyed(SECRET, NONCE, drifting_orbit(), 1e-9, three_attempts)
    message = str(error.value)
    assert message == (
        'no acceptable keyed orbit in 3 attempts, the most common rejection was escape (2)'
    )
    assert SECRET.hex()[:8] not in message


def test_an_unbound_system_cannot_be_keyed_at_any_attempt() -> None:
    with pytest.raises(ValueError, match='the most common rejection was unbound \\(256\\)'):
        derive_keyed(SECRET, NONCE, unbound_system(), SPREAD, DEFAULT_PARAMS)


def test_a_public_system_that_stalls_cannot_be_keyed() -> None:
    # nudging the figure eight's positions by 1e-14 stalls ias15 at t = 0, as in api.py
    stalling = perturb(figure_eight(), 0, 'x', 1e-14)
    with pytest.raises(ValueError, match='no run to key against: integration stalled at t = '):
        derive_keyed(SECRET, NONCE, stalling, SPREAD, DEFAULT_PARAMS)


@pytest.mark.parametrize(
    'spread',
    [0.0, -SPREAD, 2.0**-41, 1e-13, 2.0**23, 1e300, math.nan, math.inf, -math.inf],
)
def test_refuses_a_spread_the_quantization_cannot_resolve_or_hold(spread: float) -> None:
    with pytest.raises(
        ValueError, match='spread must be at least 2\\*\\*-40, .* and under 2\\*\\*23'
    ):
        check_public(demo_system(), spread, DEFAULT_PARAMS.keystream)


@pytest.mark.parametrize('spread', [2.0**-40, 2.0**23 * (1 - 2.0**-53)])
def test_accepts_a_spread_from_one_quantization_step_to_just_under_the_range(
    spread: float,
) -> None:
    check_public(demo_system(), spread, DEFAULT_PARAMS.keystream)


def test_the_spread_range_follows_the_fraction_bits() -> None:
    coarse = replace(DEFAULT_PARAMS.keystream, fraction_bits=20)
    check_public(demo_system(), 2.0**-20, coarse)
    with pytest.raises(ValueError, match='at least 2\\*\\*-20, .* under 2\\*\\*43'):
        check_public(demo_system(), 2.0**-21, coarse)


@pytest.mark.parametrize(
    ('field', 'value'),
    [('x', math.nan), ('vz', math.inf), ('y', -(2.0**23)), ('vx', 1e300)],
)
def test_refuses_a_public_position_or_velocity_the_quantization_cannot_hold(
    field: str, value: float
) -> None:
    system = demo_system()
    system[1] = replace(system[1], **{field: value})
    with pytest.raises(ValueError, match='positions and velocities must be finite and under 2'):
        check_public(system, SPREAD, DEFAULT_PARAMS.keystream)


@pytest.mark.parametrize('mass', [0.0, -1.0, math.inf, math.nan])
def test_refuses_a_public_mass_that_is_not_positive_and_finite(mass: float) -> None:
    system = demo_system()
    system[2] = replace(system[2], mass=mass)
    with pytest.raises(ValueError, match='public system masses must be positive and finite'):
        check_public(system, SPREAD, DEFAULT_PARAMS.keystream)


def test_derive_checks_the_public_system_before_running_anything() -> None:
    system = [replace(body, x=math.nan) for body in demo_system()]
    with pytest.raises(ValueError, match='must be finite'):
        derive_keyed(SECRET, NONCE, system, SPREAD, DEFAULT_PARAMS)


def test_public_states_come_from_the_recentered_public_system() -> None:
    keystream = DEFAULT_PARAMS.keystream
    window = sampling_window(keystream)
    shifted = [replace(body, x=body.x + 3.0, vy=body.vy - 0.5) for body in demo_system()]
    recentered = quantize(state_vectors(run(to_center_of_mass_frame(shifted), window)), keystream)
    as_given = quantize(state_vectors(run(shifted, window)), keystream)
    states = public_states(shifted, keystream)
    assert np.array_equal(states, recentered)
    assert not np.array_equal(states, as_given)
