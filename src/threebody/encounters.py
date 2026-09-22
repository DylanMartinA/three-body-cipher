from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from threebody.simulation import Body, Trajectory

PAIRS = ((0, 1), (0, 2), (1, 2))
# head-on falls stall ias15, which the controls' sliders made easy to set up; the closest pass of
# either preset is above 1e-4
MIN_DISTANCE = 1e-5


@dataclass(frozen=True)
class Encounter:
    time: float
    pair: tuple[int, int]
    min_sampled_distance: float


def pair_distances(trajectory: Trajectory) -> NDArray[np.float64]:
    positions = trajectory.positions
    return np.stack(
        [
            np.linalg.norm(positions[:, first] - positions[:, second], axis=1)
            for first, second in PAIRS
        ],
        axis=1,
    )


def min_pair_distance_at_samples(trajectory: Trajectory) -> NDArray[np.float64]:
    return pair_distances(trajectory).min(axis=1)


def min_sampled_pair_distance(trajectory: Trajectory) -> float:
    return float(min_pair_distance_at_samples(trajectory).min())


def is_bound(
    offsets: NDArray[np.float64], velocity_offsets: NDArray[np.float64], total_mass: float
) -> NDArray[np.bool_]:
    # two-body energy below zero, multiplied through by the distance so it can be zero
    distance = np.linalg.norm(offsets, axis=1)
    speed = np.linalg.norm(velocity_offsets, axis=1)
    return 0.5 * speed**2 * distance < total_mass


def escape_flags(
    bodies: list[Body], trajectory: Trajectory, min_distance: float
) -> NDArray[np.bool_]:
    positions = trajectory.positions
    velocities = trajectory.velocities
    flags = np.zeros((len(trajectory.times), len(bodies)), dtype=np.bool_)
    for body in range(len(bodies)):
        first, second = [other for other in range(len(bodies)) if other != body]
        first_mass, second_mass = bodies[first].mass, bodies[second].mass
        pair_mass = first_mass + second_mass
        pair_center = (
            first_mass * positions[:, first] + second_mass * positions[:, second]
        ) / pair_mass
        pair_velocity = (
            first_mass * velocities[:, first] + second_mass * velocities[:, second]
        ) / pair_mass
        offsets = positions[:, body] - pair_center
        velocity_offsets = velocities[:, body] - pair_velocity
        far = np.linalg.norm(offsets, axis=1) > min_distance
        moving_away = np.einsum('ij,ij->i', offsets, velocity_offsets) > 0.0
        unbound = ~is_bound(offsets, velocity_offsets, bodies[body].mass + pair_mass)
        # without this, the binary left behind looks unbound from a pair that includes the escaper
        pair_bound = is_bound(
            positions[:, first] - positions[:, second],
            velocities[:, first] - velocities[:, second],
            pair_mass,
        )
        flags[:, body] = far & moving_away & unbound & pair_bound
    return flags


def first_escape(
    bodies: list[Body], trajectory: Trajectory, min_distance: float
) -> tuple[int, float] | None:
    flagged = np.argwhere(escape_flags(bodies, trajectory, min_distance))
    if len(flagged) == 0:
        return None
    sample, body = flagged[0]
    return int(body), float(trajectory.times[sample])


def encounter_log(trajectory: Trajectory, threshold: float) -> list[Encounter]:
    distances = pair_distances(trajectory)
    encounters = []
    for column, pair in enumerate(PAIRS):
        below = np.concatenate([[False], distances[:, column] < threshold, [False]])
        edges = np.flatnonzero(below[1:] != below[:-1])
        for start, end in zip(edges[::2], edges[1::2], strict=True):
            closest = start + int(np.argmin(distances[start:end, column]))
            encounters.append(
                Encounter(
                    time=float(trajectory.times[closest]),
                    pair=pair,
                    min_sampled_distance=float(distances[closest, column]),
                )
            )
    return sorted(encounters, key=lambda encounter: encounter.time)
