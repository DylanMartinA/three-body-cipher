import math
from dataclasses import dataclass

import rebound


@dataclass(frozen=True)
class Body:
    mass: float
    x: float
    y: float
    vx: float
    vy: float


@dataclass(frozen=True)
class Sample:
    time: float
    positions: list[tuple[float, float]]
    velocities: list[tuple[float, float]]


def build_simulation(bodies: list[Body]) -> rebound.Simulation:
    sim = rebound.Simulation()
    sim.G = 1.0
    sim.integrator = 'ias15'
    for body in bodies:
        sim.add(m=body.mass, x=body.x, y=body.y, vx=body.vx, vy=body.vy)
    return sim


def sample_times(duration: float, sample_interval: float) -> list[float]:
    # tolerance so 0.3 / 0.1 = 2.9999999999999996 still counts the sample at 0.3
    steps = math.floor(duration / sample_interval + 1e-9)
    return [step * sample_interval for step in range(steps + 1)]


def run(bodies: list[Body], duration: float, sample_interval: float) -> list[Sample]:
    sim = build_simulation(bodies)
    samples = []
    for time in sample_times(duration, sample_interval):
        sim.integrate(time, exact_finish_time=1)
        samples.append(
            Sample(
                time=sim.t,
                positions=[(particle.x, particle.y) for particle in sim.particles],
                velocities=[(particle.vx, particle.vy) for particle in sim.particles],
            )
        )
    return samples
