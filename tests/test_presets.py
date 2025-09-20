import numpy as np

from threebody.presets import FIGURE_EIGHT_PERIOD, figure_eight
from threebody.simulation import run


def test_figure_eight_returns_to_start_after_one_period() -> None:
    trajectory = run(
        figure_eight(), duration=FIGURE_EIGHT_PERIOD, sample_interval=FIGURE_EIGHT_PERIOD
    )
    assert trajectory.times[-1] == FIGURE_EIGHT_PERIOD
    # measured about 3e-8
    np.testing.assert_allclose(trajectory.positions[-1], trajectory.positions[0], atol=1e-6)
