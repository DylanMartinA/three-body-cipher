from dataclasses import dataclass

import rebound


@dataclass(frozen=True)
class Body:
    mass: float
    x: float
    y: float
    vx: float
    vy: float


def build_simulation(bodies: list[Body]) -> rebound.Simulation:
    sim = rebound.Simulation()
    sim.G = 1.0
    sim.integrator = 'ias15'
    for body in bodies:
        sim.add(m=body.mass, x=body.x, y=body.y, vx=body.vx, vy=body.vy)
    return sim
