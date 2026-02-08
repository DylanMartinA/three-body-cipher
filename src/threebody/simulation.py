import math
from dataclasses import dataclass

import numpy as np
import rebound
from numpy.typing import NDArray


@dataclass(frozen=True)
class Body:
    mass: float
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float


# IAS15's own default tolerance
IAS15_EPSILON = 1e-9


@dataclass(frozen=True)
class RunConfig:
    duration: float
    sample_interval: float
    warmup: float = 0.0
    epsilon: float = IAS15_EPSILON


@dataclass(frozen=True)
class Trajectory:
    times: NDArray[np.float64]
    positions: NDArray[np.float64]
    velocities: NDArray[np.float64]
    energies: NDArray[np.float64]


def build_simulation(bodies: list[Body], epsilon: float = IAS15_EPSILON) -> rebound.Simulation:
    sim = rebound.Simulation()
    sim.G = 1.0
    sim.integrator = 'ias15'
    sim.integrator.epsilon = epsilon
    for body in bodies:
        sim.add(m=body.mass, x=body.x, y=body.y, z=body.z, vx=body.vx, vy=body.vy, vz=body.vz)
    return sim


def sample_times(config: RunConfig) -> NDArray[np.float64]:
    # tolerance so 0.3 / 0.1 = 2.9999999999999996 still counts the sample at 0.3
    steps = math.floor(config.duration / config.sample_interval + 1e-9)
    return config.warmup + np.arange(steps + 1, dtype=np.float64) * config.sample_interval


def first_samples(trajectory: Trajectory, count: int) -> Trajectory:
    return Trajectory(
        times=trajectory.times[:count],
        positions=trajectory.positions[:count],
        velocities=trajectory.velocities[:count],
        energies=trajectory.energies[:count],
    )


def run(bodies: list[Body], config: RunConfig, min_distance: float = 0.0) -> Trajectory:
    sim = build_simulation(bodies, config.epsilon)
    # zero is rebound's default, which leaves the check off
    sim.exit_min_distance = min_distance
    targets = sample_times(config)
    times = np.empty_like(targets)
    positions = np.empty((len(targets), len(bodies), 3))
    velocities = np.empty_like(positions)
    energies = np.empty_like(targets)
    for index, target in enumerate(targets):
        try:
            sim.integrate(target, exact_finish_time=1)
        except rebound.Encounter:
            # a pass this close can stall ias15, so keep the samples from before it
            return first_samples(
                Trajectory(
                    times=times, positions=positions, velocities=velocities, energies=energies
                ),
                index,
            )
        times[index] = sim.t
        positions[index] = [(particle.x, particle.y, particle.z) for particle in sim.particles]
        velocities[index] = [(particle.vx, particle.vy, particle.vz) for particle in sim.particles]
        energies[index] = sim.energy()
    return Trajectory(times=times, positions=positions, velocities=velocities, energies=energies)


def relative_energy_error(trajectory: Trajectory) -> NDArray[np.float64]:
    initial = float(trajectory.energies[0])
    return np.abs((trajectory.energies - initial) / initial)
