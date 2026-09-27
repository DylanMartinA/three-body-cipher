import functools
import hashlib
import math
from dataclasses import replace

import numpy as np
import pytest

from threebody.chaos import perturb
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import (
    KEYED_DOMAIN,
    MAX_STEPS,
    Unkeyable,
    Verdict,
    check_apart,
    check_spread,
    check_system,
    checked_public,
    derive_keyed,
    keyed_candidate,
    offset_units,
    public_run,
)
from threebody.keystream import sampling_window
from threebody.presets import DEMO_NONCES, DEMO_SEEDS, drifting_orbit, figure_eight, pythagorean
from threebody.seeding import (
    MOTION_FIELDS,
    NONCE_SIZE,
    Rejection,
    derive_bodies,
    rejection,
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
def derived(
    name: str, spread: float, secret: bytes = SECRET, nonce: bytes = NONCE
) -> tuple[tuple[Body, ...], tuple[Rejection, ...]]:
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
        # ias15 wants a step under the stall guard's at t = 16.6
        ('drifting', 1e-7, 6, 'stall'),
        ('drifting', 1e-5, 0, 'drift'),
        ('demo', 1e-7, 1, 'escape'),
        ('demo', 1e-6, 4, 'leaving'),
    ],
)
def test_keyed_candidates_go_through_the_seeded_checks(
    name: str, spread: float, counter: int, reason: Rejection
) -> None:
    bodies = candidate(name, spread, counter)
    assert rejection(bodies, DEFAULT_PARAMS.seeding, DEFAULT_PARAMS.keystream, MAX_STEPS) == reason


def test_derivation_moves_to_the_next_counter_and_records_each_rejection() -> None:
    bodies, rejections = derived('drifting', 1e-5)
    assert rejections == ('drift', 'escape', 'escape', 'escape', 'escape', 'escape', 'escape')
    assert list(bodies) == candidate('drifting', 1e-5, 7)


def test_a_system_that_cannot_be_keyed_names_the_most_common_rejection() -> None:
    # the same candidates as above, cut off before the one that passes
    three_attempts = replace(
        DEFAULT_PARAMS, seeding=replace(DEFAULT_PARAMS.seeding, max_attempts=3)
    )
    with pytest.raises(ValueError) as error:
        derive_keyed(SECRET, NONCE, drifting_orbit(), 1e-5, three_attempts)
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
    [0.0, -SPREAD, 2.0**-40, 1e-7 * (1 - 2.0**-53), 2.0**23, 1e300, math.nan, math.inf, -math.inf],
)
def test_refuses_a_spread_too_small_to_hide_the_offsets_or_too_big_to_quantize(
    spread: float,
) -> None:
    with pytest.raises(ValueError, match='spread must be at least 1e-07 and under 2\\*\\*23'):
        check_spread(spread, DEFAULT_PARAMS.keystream)


@pytest.mark.parametrize('spread', [1e-7, 2.0**23 * (1 - 2.0**-53)])
def test_accepts_a_spread_from_the_minimum_to_just_under_the_range(spread: float) -> None:
    check_spread(spread, DEFAULT_PARAMS.keystream)


def test_the_spread_range_follows_the_fraction_bits_once_a_step_is_over_the_minimum() -> None:
    coarse = replace(DEFAULT_PARAMS.keystream, fraction_bits=20)
    check_spread(2.0**-20, coarse)
    with pytest.raises(ValueError, match='at least 9.54e-07 and under 2\\*\\*43'):
        check_spread(2.0**-21, coarse)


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
        check_system(system, DEFAULT_PARAMS.keystream)


@pytest.mark.parametrize('mass', [0.0, -1.0, math.inf, math.nan])
def test_refuses_a_public_mass_that_is_not_positive_and_finite(mass: float) -> None:
    system = demo_system()
    system[2] = replace(system[2], mass=mass)
    with pytest.raises(ValueError, match='public system masses must be positive and finite'):
        check_system(system, DEFAULT_PARAMS.keystream)


def test_derive_checks_the_public_system_before_running_anything() -> None:
    system = [replace(body, x=math.nan) for body in demo_system()]
    with pytest.raises(ValueError, match='must be finite'):
        derive_keyed(SECRET, NONCE, system, SPREAD, DEFAULT_PARAMS)


def test_the_public_run_is_the_recentered_public_system() -> None:
    window = sampling_window(DEFAULT_PARAMS.keystream)
    shifted = [replace(body, x=body.x + 3.0, vy=body.vy - 0.5) for body in demo_system()]
    recentered = run(to_center_of_mass_frame(shifted), window)
    public = public_run(shifted, DEFAULT_PARAMS.keystream)
    assert np.array_equal(public.positions, recentered.positions)
    assert not np.array_equal(public.positions, run(shifted, window).positions)


@pytest.mark.parametrize(
    ('first', 'second'), [(0, 1), (0, 2), (1, 2)], ids=['1 and 2', '1 and 3', '2 and 3']
)
def test_bodies_that_start_within_1e_5_are_named(first: int, second: int) -> None:
    system = demo_system()
    system[second] = replace(system[first], z=system[first].z + 0.99e-5, mass=0.5)
    with pytest.raises(Unkeyable) as error:
        check_apart(system)
    named = f'bodies {first + 1} and {second + 1}'
    assert str(error.value) == f'{named} start within 1e-05 of each other'


def test_bodies_just_over_1e_5_apart_are_far_enough() -> None:
    system = demo_system()
    system[2] = replace(system[0], x=system[0].x + 1.01e-5)
    check_apart(system)


def test_derive_refuses_bodies_on_top_of_each_other_before_running_anything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_runs(*args: object, **kwargs: object) -> None:
        raise AssertionError('ran a simulation')

    system = [replace(body, x=0.0, y=0.0, z=0.0) for body in demo_system()]
    monkeypatch.setattr('threebody.keyed.run', no_runs)
    monkeypatch.setattr('threebody.seeding.run', no_runs)
    with pytest.raises(Unkeyable, match='bodies 1 and 2 start within 1e-05'):
        derive_keyed(SECRET, NONCE, system, SPREAD, DEFAULT_PARAMS)


def test_a_public_system_that_passes_runs_as_derivation_runs_it() -> None:
    trajectory, verdict = checked_public(demo_system(), DEFAULT_PARAMS)
    assert verdict == Verdict(None)
    public = public_run(demo_system(), DEFAULT_PARAMS.keystream)
    np.testing.assert_array_equal(trajectory.positions, public.positions)


# each measured with SECRET and NONCE, offset as derivation offsets but not recentered, which
# checked_public does
@pytest.mark.parametrize(
    ('name', 'spread', 'counter', 'reason', 'body_index', 'time'),
    [
        ('drifting', 1e-7, 6, 'stall', None, 16.6214),
        # the energy is already off by the first sample, so it drifted during the warm-up
        ('drifting', 1e-5, 0, 'drift', None, None),
        ('demo', 1e-7, 1, 'escape', 2, 33.3),
        ('demo', 1e-6, 4, 'leaving', 0, 60.0),
    ],
)
def test_a_public_system_that_fails_says_which_check_and_where(
    name: str,
    spread: float,
    counter: int,
    reason: Rejection,
    body_index: int | None,
    time: float | None,
) -> None:
    system = keyed_candidate(SECRET, NONCE, SYSTEMS[name](), spread, counter)
    verdict = checked_public(system, DEFAULT_PARAMS)[1]
    assert (verdict.reason, verdict.body_index) == (reason, body_index)
    if time is None:
        assert verdict.time is None
    else:
        assert verdict.time == pytest.approx(time, abs=1e-4)


def test_an_unbound_public_system_still_shows_its_run() -> None:
    trajectory, verdict = checked_public(unbound_system(), DEFAULT_PARAMS)
    assert verdict == Verdict('unbound')
    assert len(trajectory.times) == 501


def test_checking_a_public_system_refuses_values_out_of_range_first() -> None:
    system = demo_system()
    system[0] = replace(system[0], vx=math.inf)
    with pytest.raises(ValueError, match='must be finite') as error:
        checked_public(system, DEFAULT_PARAMS)
    assert not isinstance(error.value, Unkeyable)
