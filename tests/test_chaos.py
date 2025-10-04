from threebody.chaos import perturb
from threebody.presets import pythagorean


def test_perturb_nudges_one_field_of_one_body() -> None:
    bodies = pythagorean()
    nudged = perturb(bodies, 1, 'vy', 1e-6)
    assert nudged[1].vy == bodies[1].vy + 1e-6
    assert (nudged[1].mass, nudged[1].x, nudged[1].y, nudged[1].vx) == (
        bodies[1].mass,
        bodies[1].x,
        bodies[1].y,
        bodies[1].vx,
    )
    assert nudged[0] == bodies[0]
    assert nudged[2] == bodies[2]


def test_perturb_leaves_input_untouched() -> None:
    bodies = pythagorean()
    perturb(bodies, 0, 'x', 0.5)
    assert bodies == pythagorean()


def test_perturb_returns_a_new_list() -> None:
    bodies = pythagorean()
    assert perturb(bodies, 2, 'mass', 0.0) is not bodies
