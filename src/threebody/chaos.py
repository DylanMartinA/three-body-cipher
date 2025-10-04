from dataclasses import replace
from typing import Literal

from threebody.simulation import Body, RunConfig, Trajectory, run

BodyField = Literal['mass', 'x', 'y', 'vx', 'vy']


def perturb(bodies: list[Body], body_index: int, field: BodyField, amount: float) -> list[Body]:
    target = bodies[body_index]
    nudged = replace(target, **{field: getattr(target, field) + amount})
    return [nudged if index == body_index else body for index, body in enumerate(bodies)]


def run_twins(
    original: list[Body], perturbed: list[Body], config: RunConfig
) -> tuple[Trajectory, Trajectory]:
    return run(original, config), run(perturbed, config)
