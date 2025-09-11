from threebody.simulation import Body, build_simulation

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
