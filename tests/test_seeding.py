import functools
import hashlib
from dataclasses import astuple, replace

import numpy as np
import pytest

from threebody.encounters import escape_flags
from threebody.keystream import DEFAULT_KEYSTREAM, sampling_window
from threebody.presets import figure_eight, pythagorean
from threebody.seeding import (
    DEFAULT_SEEDING,
    NONCE_SIZE,
    SEED_DOMAIN,
    candidate_bodies,
    derive_bodies,
    energy_drift,
    internal_energy,
    is_acceptable,
    rejection,
    scale,
    to_center_of_mass_frame,
    unit_floats,
)
from threebody.simulation import Body, Trajectory, build_simulation, run

SEED = bytes(range(32))
NONCE = bytes(NONCE_SIZE)
# the seeds below were measured with the defaults and NONCE
# counters 0 and 1 each eject a body inside the window, 2 is kept
REJECTED_FIRST = hashlib.sha256(bytes([4])).digest()
OTHER_SEED = hashlib.sha256(bytes([3])).digest()
# counter 2 passed the window check alone: body 3 is leaving at the last sample, 0.74 from the
# other two's center of mass, and is first flagged 7.3 after the window ends
LEAVING_SEED = hashlib.sha256(bytes([7])).digest()


@functools.cache
def accepted(seed: bytes, nonce: bytes = NONCE) -> tuple[Body, ...]:
    return tuple(derive_bodies(seed, nonce, DEFAULT_SEEDING, DEFAULT_KEYSTREAM))


def test_unit_floats_are_the_top_53_bits_of_each_shake_chunk() -> None:
    stream = hashlib.shake_256(SEED_DOMAIN + (3).to_bytes(4, 'big') + NONCE + SEED).digest(16)
    first = int.from_bytes(stream[:8], 'big') >> 11
    second = int.from_bytes(stream[8:], 'big') >> 11
    assert unit_floats(SEED, NONCE, 3, 2) == [first / 2**53, second / 2**53]


def test_unit_floats_change_with_the_counter() -> None:
    assert unit_floats(SEED, NONCE, 0, 4) != unit_floats(SEED, NONCE, 1, 4)


def test_unit_floats_change_with_the_nonce() -> None:
    other_nonce = bytes(NONCE_SIZE - 1) + b'\x01'
    assert unit_floats(SEED, NONCE, 0, 4) != unit_floats(SEED, other_nonce, 0, 4)


def test_unit_floats_stay_in_the_half_open_unit_interval() -> None:
    draws = unit_floats(SEED, NONCE, 0, 1000)
    assert len(draws) == 1000
    assert all(0.0 <= draw < 1.0 for draw in draws)


@pytest.mark.parametrize('length', [0, 16, 31, 33])
def test_unit_floats_reject_a_seed_of_the_wrong_length(length: int) -> None:
    with pytest.raises(ValueError, match='seed must be 32 bytes'):
        unit_floats(bytes(length), NONCE, 0, 1)


@pytest.mark.parametrize('length', [0, 15, 17, 32])
def test_unit_floats_reject_a_nonce_of_the_wrong_length(length: int) -> None:
    with pytest.raises(ValueError, match='nonce must be 16 bytes'):
        unit_floats(SEED, bytes(length), 0, 1)


def test_scale_maps_the_unit_interval_onto_the_range() -> None:
    assert scale(0.0, (-1.0, 3.0)) == -1.0
    assert scale(0.5, (-1.0, 3.0)) == 1.0
    assert scale(0.75, (2.0, 4.0)) == 3.5


def test_derived_bodies_follow_the_draw_order() -> None:
    config = replace(
        DEFAULT_SEEDING,
        mass_range=(0.0, 1.0),
        position_range=(0.0, 1.0),
        velocity_range=(0.0, 1.0),
    )
    draws = unit_floats(SEED, NONCE, 0, 21)
    bodies = candidate_bodies(SEED, NONCE, config, 0)
    assert [value for body in bodies for value in astuple(body)] == draws


def test_derived_bodies_stay_inside_the_public_ranges() -> None:
    def inside(value: float, bounds: tuple[float, float]) -> bool:
        return bounds[0] <= value <= bounds[1]

    for counter in range(50):
        seed = hashlib.sha256(counter.to_bytes(4, 'big')).digest()
        for body in candidate_bodies(seed, NONCE, DEFAULT_SEEDING, 0):
            assert inside(body.mass, DEFAULT_SEEDING.mass_range)
            assert inside(body.x, DEFAULT_SEEDING.position_range)
            assert inside(body.y, DEFAULT_SEEDING.position_range)
            assert inside(body.z, DEFAULT_SEEDING.position_range)
            assert inside(body.vx, DEFAULT_SEEDING.velocity_range)
            assert inside(body.vy, DEFAULT_SEEDING.velocity_range)
            assert inside(body.vz, DEFAULT_SEEDING.velocity_range)


def test_candidates_are_drawn_out_of_the_plane() -> None:
    for counter in range(20):
        for body in candidate_bodies(SEED, NONCE, DEFAULT_SEEDING, counter):
            assert body.z != 0.0
            assert body.vz != 0.0


def test_accepted_orbits_move_out_of_the_plane() -> None:
    for seed in (REJECTED_FIRST, OTHER_SEED):
        window = run(list(accepted(seed)), sampling_window(DEFAULT_KEYSTREAM))
        # measured spreads in z of 1.1 to 3.5 across the bodies of both
        assert (np.ptp(window.positions[..., 2], axis=0) > 0.1).all()


def test_internal_energy_matches_rebound_in_the_center_of_mass_frame() -> None:
    bodies = [
        Body(mass=1.0, x=1.0, y=0.0, z=0.5, vx=0.3, vy=0.5, vz=-0.2),
        Body(mass=2.0, x=-0.5, y=0.25, z=-0.25, vx=0.4, vy=-0.25, vz=0.1),
        Body(mass=3.0, x=0.0, y=-1.0, z=0.0, vx=0.1, vy=0.0, vz=0.3),
    ]
    sim = build_simulation(bodies)
    sim.move_to_com()
    assert internal_energy(bodies) == pytest.approx(sim.energy(), rel=1e-12)


def test_internal_energy_ignores_bulk_motion() -> None:
    bodies = pythagorean()
    drifting = [
        replace(body, vx=body.vx + 7.0, vy=body.vy - 3.0, vz=body.vz + 2.0) for body in bodies
    ]
    assert internal_energy(drifting) == pytest.approx(internal_energy(bodies), rel=1e-12)


def trajectory_with_energies(energies: list[float]) -> Trajectory:
    samples = len(energies)
    zeros = np.zeros((samples, 3, 3))
    return Trajectory(
        times=np.arange(samples, dtype=np.float64),
        positions=zeros,
        velocities=zeros,
        energies=np.array(energies),
    )


def test_energy_drift_is_the_largest_relative_change() -> None:
    initial = internal_energy(pythagorean())
    trajectory = trajectory_with_energies([initial, 1.5 * initial, 0.9 * initial])
    assert energy_drift(pythagorean(), trajectory) == pytest.approx(0.5)


def test_energy_drift_counts_a_change_before_the_first_sample() -> None:
    # a window that starts after the warm-up, already at twice the starting energy
    initial = internal_energy(pythagorean())
    trajectory = trajectory_with_energies([2 * initial, 2 * initial])
    assert energy_drift(pythagorean(), trajectory) == pytest.approx(1.0)


def test_rejects_a_config_that_is_not_bound() -> None:
    fast = [replace(body, vx=10.0 * (index - 1)) for index, body in enumerate(pythagorean())]
    assert internal_energy(fast) > 0.0
    assert not is_acceptable(fast, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)


def test_accepts_the_figure_eight() -> None:
    assert is_acceptable(figure_eight(), DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    assert rejection(figure_eight(), DEFAULT_SEEDING, DEFAULT_KEYSTREAM) is None


def test_rejection_names_an_unbound_config() -> None:
    fast = [replace(body, vx=10.0 * (index - 1)) for index, body in enumerate(pythagorean())]
    assert rejection(fast, DEFAULT_SEEDING, DEFAULT_KEYSTREAM) == 'unbound'


def test_rejection_names_an_escape_inside_the_window() -> None:
    window = replace(DEFAULT_KEYSTREAM, warmup=55.0, duration=15.0)
    assert rejection(pythagorean(), DEFAULT_SEEDING, window) == 'escape'


@pytest.mark.parametrize(
    ('warmup', 'duration', 'acceptable'),
    [(0.0, 20.0, True), (55.0, 15.0, False), (65.0, 5.0, False)],
    ids=['window ends before the escape', 'escape inside the window', 'escape during warm-up'],
)
def test_pythagorean_is_rejected_once_the_window_reaches_its_escape(
    warmup: float, duration: float, acceptable: bool
) -> None:
    # body 1 is first flagged at t = 60.7
    window = replace(DEFAULT_KEYSTREAM, warmup=warmup, duration=duration)
    assert is_acceptable(pythagorean(), DEFAULT_SEEDING, window) is acceptable


def test_derive_bodies_gives_up_after_max_attempts() -> None:
    # every candidate is unbound at these speeds
    hopeless = replace(DEFAULT_SEEDING, velocity_range=(50.0, 60.0), max_attempts=3)
    with pytest.raises(ValueError, match='no acceptable config in 3 attempts'):
        derive_bodies(SEED, NONCE, hopeless, DEFAULT_KEYSTREAM)


def test_center_of_mass_frame_has_no_offset_or_momentum() -> None:
    bodies = candidate_bodies(SEED, NONCE, DEFAULT_SEEDING, 0)
    shifted = to_center_of_mass_frame(bodies)
    for field in ('x', 'y', 'z', 'vx', 'vy', 'vz'):
        weighted = sum(body.mass * getattr(body, field) for body in shifted)
        assert weighted == pytest.approx(0.0, abs=1e-15)


def test_center_of_mass_frame_keeps_relative_positions_velocities_and_energy() -> None:
    bodies = candidate_bodies(SEED, NONCE, DEFAULT_SEEDING, 0)
    shifted = to_center_of_mass_frame(bodies)
    for field in ('x', 'y', 'z', 'vx', 'vy', 'vz'):
        before = getattr(bodies[1], field) - getattr(bodies[0], field)
        after = getattr(shifted[1], field) - getattr(shifted[0], field)
        assert after == pytest.approx(before, rel=1e-12)
    assert internal_energy(shifted) == pytest.approx(internal_energy(bodies), rel=1e-12)


def test_same_seed_gives_the_same_config() -> None:
    first = derive_bodies(REJECTED_FIRST, NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    assert derive_bodies(REJECTED_FIRST, NONCE, DEFAULT_SEEDING, DEFAULT_KEYSTREAM) == first


def test_different_seeds_give_different_configs() -> None:
    assert accepted(REJECTED_FIRST) != accepted(OTHER_SEED)


def test_different_nonces_give_different_configs() -> None:
    other_nonce = bytes(NONCE_SIZE - 1) + b'\x05'
    assert accepted(OTHER_SEED) != accepted(OTHER_SEED, other_nonce)


@pytest.mark.parametrize('seed', [REJECTED_FIRST, OTHER_SEED], ids=['sha256 of 4', 'sha256 of 3'])
def test_accepted_configs_are_bound_and_centered_with_no_momentum(seed: bytes) -> None:
    bodies = list(accepted(seed))
    assert internal_energy(bodies) < 0.0
    for field in ('x', 'y', 'z', 'vx', 'vy', 'vz'):
        weighted = sum(body.mass * getattr(body, field) for body in bodies)
        assert weighted == pytest.approx(0.0, abs=1e-15)


def test_rejected_candidates_are_regenerated_with_the_next_counter() -> None:
    for counter in range(2):
        candidate = to_center_of_mass_frame(
            candidate_bodies(REJECTED_FIRST, NONCE, DEFAULT_SEEDING, counter)
        )
        assert not is_acceptable(candidate, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    kept = to_center_of_mass_frame(candidate_bodies(REJECTED_FIRST, NONCE, DEFAULT_SEEDING, 2))
    assert list(accepted(REJECTED_FIRST)) == kept


def test_rejects_a_body_already_leaving_at_the_end_of_the_window() -> None:
    bodies = to_center_of_mass_frame(candidate_bodies(LEAVING_SEED, NONCE, DEFAULT_SEEDING, 2))
    window = sampling_window(DEFAULT_KEYSTREAM)
    in_window = escape_flags(bodies, run(bodies, window), DEFAULT_SEEDING.escape_distance)
    assert not in_window.any()
    past = run(bodies, replace(window, duration=window.duration + 10.0))
    assert escape_flags(bodies, past, DEFAULT_SEEDING.escape_distance)[-1, 2]
    assert not is_acceptable(bodies, DEFAULT_SEEDING, DEFAULT_KEYSTREAM)
    assert rejection(bodies, DEFAULT_SEEDING, DEFAULT_KEYSTREAM) == 'leaving'
