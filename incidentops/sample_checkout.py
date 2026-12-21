"""Local failure simulator. Not a real checkout or payment processor."""
from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

app = FastAPI(title='Synthetic checkout failure simulator')
events = deque(maxlen=180)
lock = Lock()
version = 'v1'


def record(kind, message):
    events.append({'id': kind + '-' + uuid4().hex[:12], 'service': 'checkout',
                   'timestamp': datetime.now(timezone.utc).isoformat(), 'kind': kind, 'message': message})


@app.post('/deploy/{release}')
def deploy(release: str):
    global version
    if release not in ('v1', 'v2'):
        raise HTTPException(422, 'Only synthetic v1 and v2 releases exist')
    with lock:
        version = release
        record('deployment', f'Release {release}: PAYMENT_TIMEOUT_MS set to {30 if release == "v2" else 3000}.')
    return {'release': release, 'synthetic': True}


@app.post('/checkout')
def checkout():
    with lock:
        if version == 'v2':
            record('log', 'Payment request failed: timeout after 30ms.')
            record('metric', 'Synthetic checkout error rate is 100% for the current single request.')
            return JSONResponse(status_code=500, content={'error': 'synthetic payment timeout', 'release': version})
        record('log', 'Synthetic checkout completed successfully.')
    return {'status': 'ok', 'release': version}


@app.get('/incident')
def export_incident():
    now = datetime.now(timezone.utc)
    with lock:
        rows = [row.copy() for row in events if datetime.fromisoformat(row['timestamp']) >= now - timedelta(minutes=20)]
    if not rows:
        raise HTTPException(409, 'Deploy a release and make a checkout request first')
    return {'alert_id': 'checkout-' + uuid4().hex, 'service': 'checkout',
            'title': 'Synthetic checkout deployment failure', 'start': (now - timedelta(minutes=20)).isoformat(),
            'end': now.isoformat(), 'events': rows}
