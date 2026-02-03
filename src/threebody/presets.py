import hashlib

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


# fixed and plainly not secret; every pairing of these derived in under 0.6 s, while some pairings
# of other numbers took over 15 s
DEMO_SEED_NUMBERS = (1, 2, 3)
DEMO_NONCE_NUMBERS = (1, 4)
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
