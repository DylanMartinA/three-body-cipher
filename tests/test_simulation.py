import itertools
import math
from collections.abc import Callable

import numpy as np
import pytest
import rebound
from numpy.typing import NDArray

from threebody.chaos import BodyField, perturb
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import (
    IAS15_EPSILON,
    Body,
    IntegrationStalled,
    RunConfig,
    Trajectory,
    build_simulation,
    first_samples,
    relative_energy_error,
    run,
    sample_times,
)

BODIES = [
    Body(mass=1.0, x=1.0, y=0.0, z=0.0, vx=0.0, vy=0.5, vz=0.0),
    Body(mass=2.0, x=-0.5, y=0.25, z=0.0, vx=0.1, vy=-0.25, vz=0.0),
    Body(mass=3.0, x=0.0, y=-1.0, z=0.0, vx=-0.2, vy=0.0, vz=0.0),
]
# the candidate in results/2d/stall.json, two bodies falling together almost head on; unguarded,
# its window check never finished
STALLED_PASS = [
    Body(
        mass=1.0716464286600247,
        x=-0.693179698303548,
        y=-0.4551642604057023,
        z=0.0,
        vx=0.10852227068798481,
        vy=-0.24993651233520317,
        vz=0.0,
    ),
    Body(
        mass=1.1552757831939606,
        x=0.34339772048719286,
        y=0.29856887618500355,
        z=0.0,
        vx=-0.052305092894135874,
        vy=0.44362841763586536,
        vz=0.0,
    ),
    Body(
        mass=1.0441846540808504,
        x=0.33147822683569894,
        y=0.1368012461083547,
        z=0.0,
        vx=-0.05350652917201726,
        vy=-0.23431640738963064,
        vz=0.0,
    ),
]
WINDOW = RunConfig(duration=50.0, sample_interval=0.1, warmup=10.0)
OUT_OF_PLANE = [
    Body(mass=1.0, x=1.0, y=0.0, z=0.5, vx=0.0, vy=0.5, vz=-0.1),
    Body(mass=2.0, x=-0.5, y=0.25, z=-0.25, vx=0.1, vy=-0.25, vz=0.2),
    Body(mass=3.0, x=0.0, y=-1.0, z=0.0, vx=-0.2, vy=0.0, vz=-0.05),
]


def test_uses_unit_g_and_ias15() -> None:
    sim = build_simulation(BODIES)
    assert sim.G == 1.0
    assert sim.integrator == 'ias15'


def test_default_epsilon_is_the_one_ias15_comes_with() -> None:
    sim = rebound.Simulation()
    sim.integrator = 'ias15'
    assert build_simulation(BODIES).integrator.epsilon == sim.integrator.epsilon == IAS15_EPSILON


def test_build_simulation_sets_the_epsilon() -> None:
    assert build_simulation(BODIES, 1e-11).integrator.epsilon == 1e-11


def test_run_uses_the_configured_epsilon() -> None:
    default = run(pythagorean(), RunConfig(duration=20.0, sample_interval=1.0))
    looser = run(pythagorean(), RunConfig(duration=20.0, sample_interval=1.0, epsilon=1e-6))
    # the same start, then other steps through the close passes
    np.testing.assert_array_equal(looser.positions[0], default.positions[0])
    assert not np.array_equal(looser.positions[-1], default.positions[-1])


def test_adds_bodies_in_order() -> None:
    sim = build_simulation(OUT_OF_PLANE)
    assert sim.N == len(OUT_OF_PLANE)
    for body, particle in zip(OUT_OF_PLANE, sim.particles, strict=True):
        assert particle.m == body.mass
        assert (particle.x, particle.y, particle.z) == (body.x, body.y, body.z)
        assert (particle.vx, particle.vy, particle.vz) == (body.vx, body.vy, body.vz)


@pytest.mark.parametrize('preset', [figure_eight, pythagorean])
def test_planar_presets_stay_in_plane(preset: Callable[[], list[Body]]) -> None:
    sim = build_simulation(preset())
    sim.integrate(20.0)
    for particle in sim.particles:
        assert particle.z == 0.0
        assert particle.vz == 0.0


def test_starts_at_time_zero() -> None:
    sim = build_simulation(BODIES)
    assert sim.t == 0.0


def test_sample_times_cover_duration_on_grid() -> None:
    times = sample_times(RunConfig(duration=1.0, sample_interval=0.25))
    np.testing.assert_array_equal(times, [0.0, 0.25, 0.5, 0.75, 1.0])


def test_sample_times_keep_last_sample_despite_rounding() -> None:
    times = sample_times(RunConfig(duration=0.3, sample_interval=0.1))
    assert len(times) == 4
    assert times[-1] == 3 * 0.1


def test_sample_times_stop_before_partial_interval() -> None:
    times = sample_times(RunConfig(duration=1.1, sample_interval=0.5))
    np.testing.assert_array_equal(times, [0.0, 0.5, 1.0])


def test_sample_times_start_after_warmup() -> None:
    times = sample_times(RunConfig(duration=1.0, sample_interval=0.25, warmup=2.0))
    np.testing.assert_array_equal(times, [2.0, 2.25, 2.5, 2.75, 3.0])


def test_run_integrates_through_warmup_before_the_first_sample() -> None:
    trajectory = run(OUT_OF_PLANE, RunConfig(duration=1.0, sample_interval=0.5, warmup=2.0))
    sim = build_simulation(OUT_OF_PLANE)
    sim.integrate(2.0, exact_finish_time=1)
    assert trajectory.times[0] == 2.0
    np.testing.assert_array_equal(trajectory.positions[0], [(p.x, p.y, p.z) for p in sim.particles])
    np.testing.assert_array_equal(
        trajectory.velocities[0], [(p.vx, p.vy, p.vz) for p in sim.particles]
    )


def test_run_returns_arrays_per_sample_body_and_axis() -> None:
    trajectory = run(BODIES, RunConfig(duration=2.0, sample_interval=0.1))
    assert trajectory.times.shape == (21,)
    assert trajectory.positions.shape == (21, 3, 3)
    assert trajectory.velocities.shape == (21, 3, 3)


def test_run_lands_exactly_on_sample_times() -> None:
    config = RunConfig(duration=2.0, sample_interval=0.1)
    trajectory = run(BODIES, config)
    np.testing.assert_array_equal(trajectory.times, sample_times(config))


def test_run_takes_an_exact_finish_that_lands_one_ulp_past_the_sample() -> None:
    # from rest the steps grow fourfold, so the last one starts at t = 0.085, under halfway to
    # 0.2466, and 0.085 + (0.2466 - 0.085) rounds up
    sim = build_simulation(pythagorean())
    sim.integrate(0.2466, exact_finish_time=1)
    assert sim.t == math.nextafter(0.2466, math.inf)
    trajectory = run(pythagorean(), RunConfig(duration=0.2466, sample_interval=0.2466))
    assert trajectory.times[-1] == sim.t
    np.testing.assert_array_equal(
        trajectory.positions[-1], [(p.x, p.y, p.z) for p in sim.particles]
    )
    np.testing.assert_array_equal(
        trajectory.velocities[-1], [(p.vx, p.vy, p.vz) for p in sim.particles]
    )


def test_run_first_sample_is_initial_state() -> None:
    trajectory = run(OUT_OF_PLANE, RunConfig(duration=1.0, sample_interval=0.5))
    np.testing.assert_array_equal(
        trajectory.positions[0], [(body.x, body.y, body.z) for body in OUT_OF_PLANE]
    )
    np.testing.assert_array_equal(
        trajectory.velocities[0], [(body.vx, body.vy, body.vz) for body in OUT_OF_PLANE]
    )


def test_run_moves_the_bodies_in_every_direction() -> None:
    trajectory = run(OUT_OF_PLANE, RunConfig(duration=1.0, sample_interval=0.5))
    moved = trajectory.positions[-1] != trajectory.positions[0]
    assert moved.all()


def test_planar_bodies_keep_z_at_zero() -> None:
    trajectory = run(BODIES, RunConfig(duration=10.0, sample_interval=0.5))
    assert not trajectory.positions[..., 2].any()
    assert not trajectory.velocities[..., 2].any()


def test_run_with_a_min_distance_keeps_the_samples_before_a_head_on_fall() -> None:
    # at rest on one line, so they fall straight into each other; unguarded, this run stalls
    head_on = [
        Body(mass=1.0, x=-1.0, y=0.0, z=0.0, vx=0.0, vy=0.0, vz=0.0),
        Body(mass=1.0, x=0.3, y=0.0, z=0.0, vx=0.0, vy=0.0, vz=0.0),
        Body(mass=1.0, x=1.0, y=0.0, z=0.0, vx=0.0, vy=0.0, vz=0.0),
    ]
    config = RunConfig(duration=2.0, sample_interval=0.05)
    trajectory = run(head_on, config, min_distance=1e-5)
    taken = len(trajectory.times)
    assert 0 < taken < len(sample_times(config))
    np.testing.assert_array_equal(trajectory.times, sample_times(config)[:taken])
    assert trajectory.positions.shape == (taken, 3, 3)
    assert trajectory.energies.shape == (taken,)


def test_run_with_a_min_distance_it_never_reaches_matches_an_unguarded_run() -> None:
    # the closest pass of the pythagorean problem is above 1e-4
    config = RunConfig(duration=20.0, sample_interval=0.1)
    guarded = run(pythagorean(), config, min_distance=1e-5)
    unguarded = run(pythagorean(), config)
    np.testing.assert_array_equal(guarded.positions, unguarded.positions)
    np.testing.assert_array_equal(guarded.velocities, unguarded.velocities)


def test_run_raises_at_the_recorded_close_pass_instead_of_hanging() -> None:
    with pytest.raises(
        IntegrationStalled, match='stalled at t = 0.460172 on the way to the sample'
    ):
        run(STALLED_PASS, WINDOW)


def test_a_stall_keeps_where_it_stopped_and_the_samples_before_it() -> None:
    config = RunConfig(duration=1.0, sample_interval=0.1)
    with pytest.raises(IntegrationStalled) as error:
        run(STALLED_PASS, config)
    assert error.value.time == pytest.approx(0.460172, abs=1e-6)
    before = run(STALLED_PASS, RunConfig(duration=0.4, sample_interval=0.1))
    for name in ('times', 'positions', 'velocities', 'energies'):
        np.testing.assert_array_equal(getattr(error.value.samples, name), getattr(before, name))


@pytest.mark.parametrize('field', ['x', 'y'])
def test_run_raises_on_the_figure_eight_nudged_by_1e_14(field: BodyField) -> None:
    # under ias15's default step rule the first step already shrinks to about 4e-18
    nudged = perturb(figure_eight(), 0, field, 1e-14)
    with pytest.raises(IntegrationStalled, match='ias15 wanted a step under 1e-14'):
        run(nudged, RunConfig(duration=10.0, sample_interval=0.1))


def unguarded_states(bodies: list[Body], config: RunConfig) -> NDArray[np.float64]:
    sim = build_simulation(bodies)
    states = []
    for target in sample_times(config):
        sim.integrate(target, exact_finish_time=1)
        states.append([(p.x, p.y, p.z, p.vx, p.vy, p.vz) for p in sim.particles])
    return np.array(states)


def test_the_guard_leaves_a_run_that_never_stalls_unchanged() -> None:
    # through the pythagorean problem's close passes, the closest about 4e-4
    trajectory = run(pythagorean(), WINDOW)
    np.testing.assert_array_equal(
        np.concatenate([trajectory.positions, trajectory.velocities], axis=2),
        unguarded_states(pythagorean(), WINDOW),
    )


def test_run_raises_once_it_takes_max_steps() -> None:
    # the figure eight takes 1621 steps to t = 10
    with pytest.raises(IntegrationStalled, match='took 500 steps without reaching the sample'):
        run(figure_eight(), RunConfig(duration=10.0, sample_interval=0.1), max_steps=500)


def test_a_step_limit_the_run_never_reaches_leaves_it_unchanged() -> None:
    limited = run(pythagorean(), WINDOW, max_steps=1_000_000)
    unlimited = run(pythagorean(), WINDOW)
    np.testing.assert_array_equal(limited.positions, unlimited.positions)
    np.testing.assert_array_equal(limited.velocities, unlimited.velocities)


def test_first_samples_cuts_every_array_to_the_count() -> None:
    trajectory = run(pythagorean(), RunConfig(duration=1.0, sample_interval=0.1))
    first = first_samples(trajectory, 4)
    for name in ('times', 'positions', 'velocities', 'energies'):
        np.testing.assert_array_equal(getattr(first, name), getattr(trajectory, name)[:4])


def test_initial_energy_matches_kinetic_plus_potential() -> None:
    kinetic = sum(0.5 * body.mass * (body.vx**2 + body.vy**2) for body in BODIES)
    potential = -sum(
        first.mass * second.mass / math.hypot(first.x - second.x, first.y - second.y)
        for first, second in itertools.combinations(BODIES, 2)
    )
    trajectory = run(BODIES, RunConfig(duration=1.0, sample_interval=0.5))
    assert trajectory.energies[0] == pytest.approx(kinetic + potential, rel=1e-12)


def test_relative_energy_error_against_initial_energy() -> None:
    empty = np.zeros((3, 3, 3))
    trajectory = Trajectory(
        times=np.array([0.0, 1.0, 2.0]),
        positions=empty,
        velocities=empty,
        energies=np.array([-2.0, -2.0, -1.9]),
    )
    np.testing.assert_allclose(relative_energy_error(trajectory), [0.0, 0.0, 0.05])


def test_energy_is_conserved_over_a_run() -> None:
    trajectory = run(BODIES, RunConfig(duration=100.0, sample_interval=0.1))
    # measured max about 5e-8, picked up at pericenters of the tight pair (bodies 2 and 3)
    assert relative_energy_error(trajectory).max() < 1e-6


def test_recording_steps_leaves_the_run_bit_for_bit_as_it_was() -> None:
    plain = run(pythagorean(), WINDOW)
    recorded = run(pythagorean(), WINDOW, record_steps=True)
    for name in ('times', 'positions', 'velocities', 'energies'):
        np.testing.assert_array_equal(getattr(recorded, name), getattr(plain, name))
    assert len(plain.steps.times) == 0


def test_steps_run_from_the_first_sample_to_the_last_through_every_sample() -> None:
    recorded = run(pythagorean(), WINDOW, record_steps=True)
    steps = recorded.steps
    assert (steps.times[0], steps.times[-1]) == (recorded.times[0], recorded.times[-1])
    assert np.all(np.diff(steps.times) > 0)
    at_samples = np.searchsorted(steps.times, recorded.times)
    np.testing.assert_array_equal(steps.times[at_samples], recorded.times)
    np.testing.assert_array_equal(steps.positions[at_samples], recorded.positions)


def test_steps_hold_every_step_ias15_took_from_the_first_sample_on() -> None:
    sim = build_simulation(pythagorean())
    times = sample_times(WINDOW)
    sim.integrate(times[0], exact_finish_time=1)
    first = sim.steps_done
    for target in times[1:]:
        sim.integrate(target, exact_finish_time=1)
    steps = run(pythagorean(), WINDOW, record_steps=True).steps
    assert len(steps.times) == sim.steps_done - first + 1


def test_a_stall_keeps_the_steps_up_to_where_it_stopped() -> None:
    with pytest.raises(IntegrationStalled) as error:
        run(STALLED_PASS, RunConfig(duration=1.0, sample_interval=0.1), record_steps=True)
    steps = error.value.samples.steps
    assert (steps.times[0], steps.times[-1]) == (0.0, error.value.time)
    assert steps.positions.shape == (len(steps.times), 3, 3)
