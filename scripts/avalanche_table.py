import json
import statistics
from pathlib import Path
from typing import Any

from threebody.analysis import markdown_table

RESULTS = Path(__file__).resolve().parent.parent / 'results'
NOTE = (
    'Seed flips go through SHAKE-256 before the simulation starts, so their row measures the hash. '
    'Nudges go straight into the derived initial conditions, so their rows measure the dynamics '
    'and the integration. Identical bytes count from the start of the keystream window (t = 10); '
    'the last column samples the same runs from t = 0 instead. A random pair of streams differs '
    'in half its bits.'
)
HEADER = [
    'change',
    'measures',
    'raw identical bytes, median (max)',
    'raw bits differing, median (min)',
    'hashed identical bytes, median (max)',
    'hashed bits differing, median (min)',
    'time to part from t = 0, median (max)',
]


def bytes_cell(prefixes: list[int]) -> str:
    return f'{statistics.median(prefixes):g} ({max(prefixes)})'


def bits_cell(differences: list[float]) -> str:
    return f'{statistics.median(differences):.3f} ({min(differences):.3f})'


def seed_flip_row(seed_flips: dict[str, Any]) -> list[str]:
    cells = [f'one seed bit ({len(seed_flips["pairs"])} pairs)', 'SHAKE-256']
    for extractor in ('raw', 'hashed'):
        pairs = [pair[extractor] for pair in seed_flips['pairs']]
        cells.append(bytes_cell([pair['matching_prefix'] for pair in pairs]))
        cells.append(bits_cell([pair['bit_difference'] for pair in pairs]))
    # the initial conditions are unrelated, so there is nothing for the dynamics to amplify
    cells.append('n/a')
    return cells


def nudge_row(
    nudge: str, measured: dict[str, Any], summary: dict[str, Any], configs: int
) -> list[str]:
    cells = [f'{nudge} on x ({configs} configs)', 'dynamics']
    for extractor in ('raw', 'hashed'):
        window = measured['window'][extractor]
        cells.append(bytes_cell(window['matching_prefix']))
        cells.append(bits_cell(window['bit_difference']))
    from_start = summary['from_start']
    cells.append(
        f'{from_start["median_divergence_time"]:g} ({from_start["max_divergence_time"]:g})'
    )
    return cells


def unchanged_note(nudges: dict[str, Any]) -> str:
    differences = nudges['measured']['1 ulp']['window']['hashed']['bit_difference']
    unchanged = [index for index, difference in enumerate(differences) if difference == 0.0]
    sizes = nudges['ulp_sizes']
    return (
        f'The 1 ulp nudge left the whole window unchanged in {len(unchanged)} of '
        f'{nudges["configs"]} configs, where one ulp of x was '
        f'{", ".join(f"{sizes[index]:.2g}" for index in unchanged)} against a median of '
        f'{statistics.median(sizes):.2g}.'
    )


def main() -> None:
    seed_flips = json.loads((RESULTS / 'seed_flips.json').read_text())
    nudges = json.loads((RESULTS / 'nudges.json').read_text())
    rows = [seed_flip_row(seed_flips)]
    rows += [
        nudge_row(nudge, nudges['measured'][nudge], nudges['summary'][nudge], nudges['configs'])
        for nudge in nudges['nudges']
    ]
    table = markdown_table(HEADER, rows)
    notes = f'{NOTE}\n\n{unchanged_note(nudges)}'
    (RESULTS / 'avalanche.md').write_text(f'# Avalanche summary\n\n{notes}\n\n{table}')
    print(table)


if __name__ == '__main__':
    main()
