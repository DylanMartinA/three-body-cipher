import numpy as np

from threebody.simulation import Body, build_simulation, run, sample_times

BODIES = [
    Body(mass=1.0, x=1.0, y=0.0, vx=0.0, vy=0.5),
    Body(mass=2.0, x=-0.5, y=0.25, vx=0.1, vy=-0.25),
    Body(mass=3.0, x=0.0, y=-1.0, vx=-0.2, vy=0.0),
]


def test_uses_unit_g_and_ias15() -> None:
    sim = build_simulation(BODIES)
    assert sim.G == 1.0
    assert sim.integrator == 'ias15'


def test_adds_bodies_in_order() -> None:
    sim = build_simulation(BODIES)
    assert sim.N == len(BODIES)
    for body, particle in zip(BODIES, sim.particles, strict=True):
        assert particle.m == body.mass
        assert (particle.x, particle.y) == (body.x, body.y)
        assert (particle.vx, particle.vy) == (body.vx, body.vy)


def test_stays_in_plane() -> None:
    sim = build_simulation(BODIES)
    for particle in sim.particles:
        assert particle.z == 0.0
        assert particle.vz == 0.0


def test_starts_at_time_zero() -> None:
    sim = build_simulation(BODIES)
    assert sim.t == 0.0


def test_sample_times_cover_duration_on_grid() -> None:
    np.testing.assert_array_equal(sample_times(1.0, 0.25), [0.0, 0.25, 0.5, 0.75, 1.0])


def test_sample_times_keep_last_sample_despite_rounding() -> None:
    times = sample_times(0.3, 0.1)
    assert len(times) == 4
    assert times[-1] == 3 * 0.1


def test_sample_times_stop_before_partial_interval() -> None:
    np.testing.assert_array_equal(sample_times(1.1, 0.5), [0.0, 0.5, 1.0])


def test_run_returns_arrays_per_sample_body_and_axis() -> None:
    trajectory = run(BODIES, duration=2.0, sample_interval=0.1)
    assert trajectory.times.shape == (21,)
    assert trajectory.positions.shape == (21, 3, 2)
    assert trajectory.velocities.shape == (21, 3, 2)


def test_run_lands_exactly_on_sample_times() -> None:
    trajectory = run(BODIES, duration=2.0, sample_interval=0.1)
    np.testing.assert_array_equal(trajectory.times, sample_times(2.0, 0.1))


def test_run_first_sample_is_initial_state() -> None:
    trajectory = run(BODIES, duration=1.0, sample_interval=0.5)
    np.testing.assert_array_equal(trajectory.positions[0], [(body.x, body.y) for body in BODIES])
    np.testing.assert_array_equal(trajectory.velocities[0], [(body.vx, body.vy) for body in BODIES])


def test_run_moves_the_bodies() -> None:
    trajectory = run(BODIES, duration=1.0, sample_interval=0.5)
    assert not np.array_equal(trajectory.positions[-1], trajectory.positions[0])
