from fastapi import FastAPI
from pydantic import BaseModel

from threebody.presets import DEMO_NONCES, DEMO_SEEDS

# every route sits under /api, which the vite dev server proxies, so no cors is needed
app = FastAPI(
    title='threebody',
    description='Local API for the three-body keystream experiment. Not a secure cipher.',
)


class DemoNonce(BaseModel):
    name: str
    nonce: str


class DemoKeys(BaseModel):
    seeds: list[str]
    nonces: list[DemoNonce]


@app.get('/api/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}


@app.get('/api/demo-keys')
def demo_keys() -> DemoKeys:
    # seeds go by name only, even the demo ones; a nonce travels in the clear anyway
    return DemoKeys(
        seeds=list(DEMO_SEEDS),
        nonces=[DemoNonce(name=name, nonce=nonce.hex()) for name, nonce in DEMO_NONCES.items()],
    )
