import math
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np
import rebound
from numpy.typing import NDArray

from threebody.simulation import Body, RunConfig, Trajectory, build_simulation, run, sample_times

BodyField = Literal['mass', 'x', 'y', 'z', 'vx', 'vy', 'vz']


@dataclass(frozen=True)
class LyapunovEstimate:
    times: NDArray[np.float64]
    exponents: NDArray[np.float64]


def perturb(bodies: list[Body], body_index: int, field: BodyField, amount: float) -> list[Body]:
    target = bodies[body_index]
    nudged = replace(target, **{field: getattr(target, field) + amount})
    return [nudged if index == body_index else body for index, body in enumerate(bodies)]


def run_twins(
    original: list[Body], perturbed: list[Body], config: RunConfig
) -> tuple[Trajectory, Trajectory]:
    return run(original, config), run(perturbed, config)


def phase_space_separation(first: Trajectory, second: Trajectory) -> NDArray[np.float64]:
    offsets = np.concatenate(
        [second.positions - first.positions, second.velocities - first.velocities],
        axis=2,
        dtype=np.float64,
    )
    return np.linalg.norm(offsets, axis=(1, 2))


def phase_space_state(sim: rebound.Simulation) -> NDArray[np.float64]:
    return np.array([(p.x, p.y, p.z, p.vx, p.vy, p.vz) for p in sim.particles], dtype=np.float64)


def lyapunov_estimate(
    bodies: list[Body], config: RunConfig, initial_separation: float
) -> LyapunovEstimate:
    reference = build_simulation(bodies, config.epsilon)
    # the shadow starts at the end of the warm-up, so neither the stretch nor the clock counts it
    sampled = sample_times(config)
    start, times = float(sampled[0]), sampled[1:]
    reference.integrate(start, exact_finish_time=1)
    shadow = reference.copy()
    shadow.particles[0].x += initial_separation
    # renormalize at every sample, so sample_interval is the renormalization interval
    exponents = np.empty_like(times)
    log_stretch = 0.0
    for index, time in enumerate(times):
        reference.integrate(time, exact_finish_time=1)
        shadow.integrate(time, exact_finish_time=1)
        reference_state = phase_space_state(reference)
        offset = phase_space_state(shadow) - reference_state
        separation = float(np.linalg.norm(offset))
        log_stretch += math.log(separation / initial_separation)
        exponents[index] = log_stretch / (time - start)
        rescaled = reference_state + offset * (initial_separation / separation)
        for particle, (x, y, z, vx, vy, vz) in zip(shadow.particles, rescaled, strict=True):
            particle.x, particle.y, particle.z = x, y, z
            particle.vx, particle.vy, particle.vz = vx, vy, vz
    return LyapunovEstimate(times=times, exponents=exponents)
