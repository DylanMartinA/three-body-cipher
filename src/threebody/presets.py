from threebody.simulation import Body

FIGURE_EIGHT_PERIOD = 6.32591398


def figure_eight() -> list[Body]:
    return [
        Body(mass=1.0, x=0.97000436, y=-0.24308753, vx=0.466203685, vy=0.43236573),
        Body(mass=1.0, x=0.0, y=0.0, vx=-0.93240737, vy=-0.86473146),
        Body(mass=1.0, x=-0.97000436, y=0.24308753, vx=0.466203685, vy=0.43236573),
    ]
