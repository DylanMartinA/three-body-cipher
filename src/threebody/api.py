from fastapi import FastAPI

# every route sits under /api, which the vite dev server proxies, so no cors is needed
app = FastAPI(
    title='threebody',
    description='Local API for the three-body keystream experiment. Not a secure cipher.',
)


@app.get('/api/health')
def health() -> dict[str, str]:
    return {'status': 'ok'}
