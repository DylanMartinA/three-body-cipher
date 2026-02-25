import hashlib
from collections.abc import Callable

from threebody.seeding import NONCE_SIZE
from threebody.simulation import Body

FIGURE_EIGHT_PERIOD = 6.32591398


def figure_eight() -> list[Body]:
    return [
        Body(mass=1.0, x=0.97000436, y=-0.24308753, z=0.0, vx=0.466203685, vy=0.43236573, vz=0.0),
        Body(mass=1.0, x=0.0, y=0.0, z=0.0, vx=-0.93240737, vy=-0.86473146, vz=0.0),
        Body(mass=1.0, x=-0.97000436, y=0.24308753, z=0.0, vx=0.466203685, vy=0.43236573, vz=0.0),
    ]


def pythagorean() -> list[Body]:
    return [
        Body(mass=3.0, x=1.0, y=3.0, z=0.0, vx=0.0, vy=0.0, vz=0.0),
        Body(mass=4.0, x=-2.0, y=-1.0, z=0.0, vx=0.0, vy=0.0, vz=0.0),
        Body(mass=5.0, x=1.0, y=-1.0, z=0.0, vx=0.0, vy=0.0, vz=0.0),
    ]


PRESETS: dict[str, Callable[[], list[Body]]] = {
    'figure eight': figure_eight,
    'pythagorean': pythagorean,
}


# config 83 of the 2d evaluation, recorded before derivation moved to 3d. The 2d derivation
# accepted it, but its energy error jumps to 0.041 at a close pass near t = 22.7, so the drift
# check rejects it now
def drifting_orbit() -> list[Body]:
    return [
        Body(
            mass=1.4470364496562802,
            x=0.4973356581283479,
            y=0.27677902378807206,
            z=0.0,
            vx=0.36873138757066054,
            vy=0.2538672449611482,
            vz=0.0,
        ),
        Body(
            mass=1.0483028720831231,
            x=-0.8715890475155812,
            y=-0.9809345096733195,
            z=0.0,
            vx=-0.5400174745926567,
            vy=-0.2987209543265146,
            vz=0.0,
        ),
        Body(
            mass=1.4330411438004442,
            x=0.13539491004892046,
            y=0.4380942798539722,
            z=0.0,
            vx=0.022702845472526698,
            vy=-0.037825238092572655,
            vz=0.0,
        ),
    ]


# fixed and plainly not secret; every pairing of these derived in under 0.1 s, while some pairings
# of other numbers took over 1 s
DEMO_SEED_NUMBERS = (2, 3, 5)
DEMO_NONCE_NUMBERS = (2, 3)
DEMO_SEEDS = {
    f'demo seed {number}': hashlib.sha256(f'demo panel seed {number}'.encode()).digest()
    for number in DEMO_SEED_NUMBERS
}
DEMO_NONCES = {
    f'demo nonce {number}': hashlib.sha256(f'demo panel nonce {number}'.encode()).digest()[
        :NONCE_SIZE
    ]
    for number in DEMO_NONCE_NUMBERS
}
