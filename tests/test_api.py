from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_recovery import fake_stage

from incidentops.api import create_app
from incidentops.config import Settings
from incidentops.flow import investigate

KEY = 'local-test-token-at-least-24-characters'
HEADERS = {'X-API-Key': KEY}


@pytest.fixture
def client(tmp_path):
    settings = Settings(KEY, 'sqlite:///' + str(tmp_path / 'api.sqlite3'))
    with TestClient(create_app(settings)) as result:
        yield result


def payload():
    import json
    return json.loads(Path('fixtures/bad-deployment.json').read_text())


def test_api_submit_dedup_review_and_metrics(client):
    result = client.post('/api/incidents', json=payload(), headers=HEADERS)
    assert result.status_code == 202
    job = result.json()['id']
    assert not client.post('/api/incidents', json=payload(), headers=HEADERS).json()['created']
    investigate(client.app.state.store, job, fake_stage)
    detail = client.get('/api/incidents/' + job, headers=HEADERS).json()
    assert detail['status'] == 'awaiting_review'
    approved = client.post(f'/api/incidents/{job}/reviews', headers=HEADERS,
                           json={'decision': 'approve', 'comment': 'Proposal reviewed', 'expected_revision': 1})
    assert approved.json()['status'] == 'approved'
    assert client.post(f'/api/incidents/{job}/reviews', headers=HEADERS,
                       json={'decision': 'approve', 'comment': 'Duplicate', 'expected_revision': 1}).status_code == 409
    assert 'incidentops_stage_attempts_total' in client.get('/api/metrics', headers=HEADERS).text


def test_auth_validation_and_limits(client):
    assert client.get('/api/incidents').status_code == 401
    assert client.get('/health/ready').status_code == 200
    assert client.post('/api/incidents', json={}, headers=HEADERS).status_code == 422
    assert client.post('/api/incidents', content=b'x' * 524289, headers=HEADERS).status_code == 413
    assert client.get('/api/incidents/' + str(uuid4()), headers=HEADERS).status_code == 404


def test_conflicting_alert_and_ingest_redaction(client):
    data = payload()
    data['events'][0]['message'] += ' api_key=very-secret-value'
    job = client.post('/api/incidents', json=data, headers=HEADERS).json()['id']
    assert 'very-secret-value' not in client.get('/api/incidents/' + job, headers=HEADERS).text
    data['title'] = 'Changed alert content'
    assert client.post('/api/incidents', json=data, headers=HEADERS).status_code == 409
