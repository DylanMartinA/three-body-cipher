from pathlib import Path
from typing import Any

from threebody.analysis import environment, quick_configs, results_json
from threebody.chaos import lyapunov_estimate
from threebody.keystream import DEFAULT_KEYSTREAM, sampling_window
from threebody.presets import figure_eight, pythagorean
from threebody.seeding import energy_drift
from threebody.simulation import Body, run

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    "Finite-time Lyapunov estimates over each accepted config's keystream window, from a shadow "
    'run 1e-7 away that is pulled back at every sample. The two presets over the same window '
    'set the scale: the figure eight is regular and the Pythagorean problem is chaotic.'
)
CONFIGS = 100
MAX_ATTEMPTS = 4
# well above the integration error, as in chaos.ipynb
INITIAL_SEPARATION = 1e-7
WINDOW = sampling_window(DEFAULT_KEYSTREAM)
# a relative energy error above this means the run no longer follows the three-body motion
BROKEN_DRIFT = 1e-2


def log_stretch(bodies: list[Body]) -> float:
    # the total log growth of the separation over the window, exponent times window length
    exponents = lyapunov_estimate(bodies, WINDOW, INITIAL_SEPARATION).exponents
    return float(exponents[-1]) * WINDOW.duration


def main() -> None:
    references = {
        'figure eight': log_stretch(figure_eight()),
        'pythagorean': log_stretch(pythagorean()),
    }
    stretches = []
    drifts = []
    for _, bodies in quick_configs('evaluation', CONFIGS, MAX_ATTEMPTS):
        stretches.append(log_stretch(bodies))
        drifts.append(energy_drift(bodies, run(bodies, WINDOW)))
    regular = references['figure eight']
    chaotic = references['pythagorean']
    classes: dict[str, list[int]] = {
        'at or below the figure eight': [i for i, s in enumerate(stretches) if s <= regular],
        'between the presets': [i for i, s in enumerate(stretches) if regular < s < chaotic],
        'at or above the pythagorean': [i for i, s in enumerate(stretches) if s >= chaotic],
    }
    summary: dict[str, Any] = {
        name: {
            'configs': len(members),
            'broken_by_energy_drift': sum(drifts[i] > BROKEN_DRIFT for i in members),
        }
        for name, members in classes.items()
    }
    report = {
        'note': NOTE,
        'environment': environment(),
        'configs': CONFIGS,
        'max_attempts': MAX_ATTEMPTS,
        'initial_separation': INITIAL_SEPARATION,
        'window': {'warmup': WINDOW.warmup, 'duration': WINDOW.duration},
        'broken_drift': BROKEN_DRIFT,
        'references': references,
        'summary': summary,
        'log_stretch': [round(stretch, 3) for stretch in stretches],
        'energy_drift': [float(f'{drift:.3g}') for drift in drifts],
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / 'lyapunov_survey.json').write_text(results_json(report))
    print(NOTE)
    print(results_json({'references': references, 'summary': summary}))


if __name__ == '__main__':
    main()
