import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .config import Settings
from .db import Conflict, Store
from .evidence import redact, sanitized
from .middleware import BodyLimit
from .schemas import Feedback, IncidentInput
from .telemetry import metrics_text


def create_app(settings=None):
    @asynccontextmanager
    async def lifespan(app):
        config = settings or Settings.from_env()
        config.validate()
        app.state.settings = config
        app.state.store = Store(config.database_url)
        yield
        app.state.store.engine.dispose()

    app = FastAPI(title='IncidentOps AI', version='1.0.0', lifespan=lifespan)
    app.add_middleware(BodyLimit)

    def auth(request: Request, x_api_key: str = Header(default='')):
        if not secrets.compare_digest(x_api_key.encode(), request.app.state.settings.api_key.encode()):
            raise HTTPException(401, 'Invalid API key')

    def require_job(job_id, request):
        job = request.app.state.store.get(str(job_id))
        if job is None:
            raise HTTPException(404, 'Incident not found')
        return job

    @app.get('/health/live')
    def live():
        return {'status': 'alive'}

    @app.get('/health/ready')
    def ready(request: Request):
        try:
            with request.app.state.store.engine.connect() as connection:
                connection.execute(text('SELECT 1'))
        except Exception:
            raise HTTPException(503, 'Database unavailable') from None
        return {'status': 'ready', 'mode': request.app.state.settings.mode}

    @app.post('/api/incidents', status_code=202, dependencies=[Depends(auth)])
    def submit(payload: IncidentInput, request: Request):
        config = request.app.state.settings
        try:
            job_id, created = request.app.state.store.submit(sanitized(payload), config.mode, config.model)
        except Conflict as error:
            raise HTTPException(409, str(error)) from None
        return {'id': job_id, 'created': created}

    @app.get('/api/incidents', dependencies=[Depends(auth)])
    def list_incidents(request: Request):
        return request.app.state.store.list()

    @app.get('/api/incidents/{job_id}', dependencies=[Depends(auth)])
    def get_incident(job_id: UUID, request: Request):
        return require_job(job_id, request)

    @app.post('/api/incidents/{job_id}/reviews', dependencies=[Depends(auth)])
    def review(job_id: UUID, feedback: Feedback, request: Request):
        require_job(job_id, request)
        try:
            request.app.state.store.feedback(str(job_id), feedback.model_copy(update={'comment': redact(feedback.comment)}))
        except Conflict as error:
            raise HTTPException(409, str(error)) from None
        return require_job(job_id, request)

    @app.post('/api/incidents/{job_id}/retry', dependencies=[Depends(auth)])
    def retry(job_id: UUID, request: Request):
        require_job(job_id, request)
        try:
            request.app.state.store.retry(str(job_id))
        except Conflict as error:
            raise HTTPException(409, str(error)) from None
        return {'status': 'queued'}

    @app.get('/api/fixtures', dependencies=[Depends(auth)])
    def fixtures():
        return [json.loads(path.read_text()) for path in sorted(Path('fixtures').glob('*.json'))
                if path.name != 'golden.json']

    @app.get('/api/metrics', dependencies=[Depends(auth)])
    def metrics(request: Request):
        return Response(metrics_text(request.app.state.store), media_type='text/plain; version=0.0.4')

    if Path('frontend/dist').is_dir():
        app.mount('/', StaticFiles(directory='frontend/dist', html=True), name='dashboard')
    return app


app = create_app()
