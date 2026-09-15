import math
from dataclasses import dataclass
from typing import Any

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
# a stalled ias15 run keeps stepping with ever smaller steps; the shortest step any of 10220
# derived candidates took was 1.7e-12, and both known stalls fall below 1e-17
MIN_STEP = 1e-14


class IntegrationStalled(RuntimeError):
    pass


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


def run(
    bodies: list[Body],
    config: RunConfig,
    min_distance: float = 0.0,
    max_steps: int | None = None,
) -> Trajectory:
    sim = build_simulation(bodies, config.epsilon)
    # zero is rebound's default, which leaves the check off
    sim.exit_min_distance = min_distance
    targets = sample_times(config)

    def stop_if_stalled(pointer: Any) -> None:
        state = pointer.contents
        # the step onto a sample is cut short to land on it, so the next one it proposes can be
        # any size; it only watches the step sizes, so a run that never stalls is unchanged
        if state.dt < MIN_STEP and state.t != target:
            sim.stop()
        # a tight binary never stalls, but its steps stay small enough to take hours
        if max_steps is not None and state.steps_done >= max_steps:
            sim.stop()

    sim.heartbeat = stop_if_stalled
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
        if sim.t != target and max_steps is not None and sim.steps_done >= max_steps:
            raise IntegrationStalled(
                f'integration took {max_steps} steps without reaching the sample at '
                f't = {target:.6g}'
            )
        if sim.t != target:
            raise IntegrationStalled(
                f'integration stalled at t = {sim.t:.6g} on the way to the sample at '
                f't = {target:.6g}: ias15 wanted a step under {MIN_STEP:g}'
            )
        times[index] = sim.t
        positions[index] = [(particle.x, particle.y, particle.z) for particle in sim.particles]
        velocities[index] = [(particle.vx, particle.vy, particle.vz) for particle in sim.particles]
        energies[index] = sim.energy()
    return Trajectory(times=times, positions=positions, velocities=velocities, energies=energies)


def relative_energy_error(trajectory: Trajectory) -> NDArray[np.float64]:
    initial = float(trajectory.energies[0])
    return np.abs((trajectory.energies - initial) / initial)
