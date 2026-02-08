import math
from collections.abc import Callable
from dataclasses import replace

import numpy as np
import pytest

from threebody.chaos import lyapunov_estimate, perturb, phase_space_separation, run_twins
from threebody.presets import figure_eight, pythagorean
from threebody.simulation import Body, RunConfig, Trajectory, build_simulation, run

SAME_RUN = RunConfig(duration=70.0, sample_interval=0.1)
# well above the ias15 error at the t = 15.83 encounter, about 1e-10
INITIAL_SEPARATION = 1e-7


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


def test_run_twins_share_a_time_grid() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-6), RunConfig(2.0, 0.1))
    np.testing.assert_array_equal(original.times, nudged.times)
    assert original.positions.shape == nudged.positions.shape


def test_run_twins_start_apart_by_the_nudge() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-6), RunConfig(2.0, 0.1))
    expected = original.positions[0].copy()
    expected[0, 0] = bodies[0].x + 1e-6
    np.testing.assert_array_equal(nudged.positions[0], expected)
    np.testing.assert_array_equal(nudged.velocities[0], original.velocities[0])


def test_phase_space_separation_combines_positions_and_velocities() -> None:
    times = np.array([0.0, 1.0])
    zeros = np.zeros((2, 3, 3))
    first = Trajectory(times=times, positions=zeros, velocities=zeros, energies=np.zeros(2))
    positions = zeros.copy()
    velocities = zeros.copy()
    positions[1, 0] = (0.0, 3.0, 4.0)
    velocities[1, 2] = (0.0, 0.0, 12.0)
    second = Trajectory(
        times=times, positions=positions, velocities=velocities, energies=np.zeros(2)
    )
    np.testing.assert_array_equal(phase_space_separation(first, second), [0.0, 13.0])


def test_phase_space_separation_starts_at_the_nudge() -> None:
    bodies = pythagorean()
    original, nudged = run_twins(bodies, perturb(bodies, 2, 'vx', 1e-6), RunConfig(1.0, 0.1))
    separation = phase_space_separation(original, nudged)
    assert separation.shape == original.times.shape
    assert separation[0] == pytest.approx(1e-6, rel=1e-9)


def peak_separation_growth(bodies: list[Body]) -> float:
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-8), SAME_RUN)
    separation = phase_space_separation(original, nudged)
    return float(separation.max() / separation[0])


def test_identical_runs_have_exactly_zero_separation() -> None:
    bodies = pythagorean()
    first, second = run_twins(bodies, bodies, SAME_RUN)
    assert not phase_space_separation(first, second).any()


def test_pythagorean_separation_grows_by_orders_of_magnitude() -> None:
    # measured about 1e9 by t = 70
    assert peak_separation_growth(pythagorean()) > 1e7


def test_figure_eight_separation_stays_small() -> None:
    # measured about 460, roughly linear in time
    assert peak_separation_growth(figure_eight()) < 1e4


def test_lyapunov_estimate_reports_one_value_per_renormalization() -> None:
    estimate = lyapunov_estimate(pythagorean(), RunConfig(2.0, 0.1), 1e-7)
    np.testing.assert_allclose(estimate.times, np.arange(1, 21) * 0.1)
    assert estimate.exponents.shape == estimate.times.shape


def tilted_pythagorean() -> list[Body]:
    return [
        replace(body, z=0.3 * index, vz=0.1 * index) for index, body in enumerate(pythagorean())
    ]


@pytest.mark.parametrize('preset', [pythagorean, tilted_pythagorean])
def test_lyapunov_estimate_first_interval_matches_twin_runs(
    preset: Callable[[], list[Body]],
) -> None:
    bodies = preset()
    original, nudged = run_twins(bodies, perturb(bodies, 0, 'x', 1e-7), RunConfig(0.1, 0.1))
    stretch = phase_space_separation(original, nudged)[1] / 1e-7
    estimate = lyapunov_estimate(bodies, RunConfig(0.1, 0.1), 1e-7)
    assert estimate.exponents[0] == pytest.approx(math.log(stretch) / 0.1, rel=1e-12)


def test_lyapunov_estimate_follows_an_orbit_out_of_the_plane() -> None:
    # every interval after the first starts from the renormalized shadow, so this only matches the
    # variational equations if the rescaling carries z and vz along; measured 0.2802 and 0.2801
    estimate = lyapunov_estimate(tilted_pythagorean(), SAME_RUN, INITIAL_SEPARATION)
    assert estimate.exponents[-1] == pytest.approx(
        variational_exponent(tilted_pythagorean(), 70.0), abs=0.02
    )


def test_lyapunov_estimate_starts_after_the_warmup() -> None:
    warmup = run(pythagorean(), RunConfig(duration=0.0, sample_interval=0.1, warmup=5.0))
    at_warmup = [
        Body(
            mass=body.mass,
            x=float(x),
            y=float(y),
            z=float(z),
            vx=float(vx),
            vy=float(vy),
            vz=float(vz),
        )
        for body, (x, y, z), (vx, vy, vz) in zip(
            pythagorean(), warmup.positions[0], warmup.velocities[0], strict=True
        )
    ]
    estimate = lyapunov_estimate(pythagorean(), RunConfig(0.1, 0.1, warmup=5.0), 1e-7)
    from_warmup_state = lyapunov_estimate(at_warmup, RunConfig(0.1, 0.1), 1e-7)
    np.testing.assert_allclose(estimate.times, [5.1])
    # one interval of 0.1 from the state at t = 5, not the stretch from t = 0 over 5.1;
    # a fresh run from that state takes other steps, measured 2e-9 apart
    assert estimate.exponents[0] == pytest.approx(from_warmup_state.exponents[0], rel=1e-6)


def test_figure_eight_lyapunov_trends_toward_zero() -> None:
    early = lyapunov_estimate(figure_eight(), RunConfig(20.0, 0.1), INITIAL_SEPARATION)
    late = lyapunov_estimate(figure_eight(), SAME_RUN, INITIAL_SEPARATION)
    # measured 0.217 at t = 20 and 0.081 at t = 70, falling roughly like 1 / t
    assert late.exponents[-1] < 0.5 * early.exponents[-1]
    assert late.exponents[-1] < 0.15


def test_pythagorean_lyapunov_is_clearly_positive() -> None:
    estimate = lyapunov_estimate(pythagorean(), SAME_RUN, INITIAL_SEPARATION)
    # measured 0.294 at t = 70
    assert estimate.exponents[-1] > 0.2


def variational_exponent(bodies: list[Body], duration: float) -> float:
    sim = build_simulation(bodies)
    variation = sim.add_variation()
    variation.particles[0].x = 1.0
    sim.integrate(duration, exact_finish_time=1)
    tangent = [(p.x, p.y, p.z, p.vx, p.vy, p.vz) for p in variation.particles]
    return math.log(float(np.linalg.norm(tangent))) / duration


@pytest.mark.parametrize('preset', [figure_eight, pythagorean])
def test_lyapunov_estimate_matches_rebound_variational_equations(
    preset: Callable[[], list[Body]],
) -> None:
    estimate = lyapunov_estimate(preset(), SAME_RUN, INITIAL_SEPARATION)
    # same starting direction as the shadow, measured within 0.003 at t = 70
    assert estimate.exponents[-1] == pytest.approx(variational_exponent(preset(), 70.0), abs=0.02)


def rebound_megno_and_lyapunov(bodies: list[Body], duration: float) -> tuple[float, float]:
    sim = build_simulation(bodies)
    sim.init_megno(seed=1)
    sim.integrate(duration, exact_finish_time=1)
    return sim.megno(), sim.lyapunov()


def test_rebound_megno_agrees_on_which_preset_is_chaotic() -> None:
    # rebound fits its lyapunov number to the megno slope, so only the verdicts are comparable
    figure_eight_megno, figure_eight_lyapunov = rebound_megno_and_lyapunov(figure_eight(), 70.0)
    pythagorean_megno, pythagorean_lyapunov = rebound_megno_and_lyapunov(pythagorean(), 70.0)
    # measured megno 1.96 and 10.2, lyapunov 0.003 and 0.141
    assert figure_eight_megno == pytest.approx(2.0, abs=0.3)
    assert pythagorean_megno > 5.0
    assert pythagorean_lyapunov > 10 * figure_eight_lyapunov
