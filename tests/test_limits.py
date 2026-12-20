import time

from sqlalchemy import update
from test_recovery import fake_stage

from incidentops.db import MAX_CLAIMS, Incident
from incidentops.schemas import Feedback


def test_claim_budget_stops_crash_loop(store, incident):
    job, _ = store.submit(incident)
    for _ in range(MAX_CLAIMS):
        assert store.claim(job)
        with store.session.begin() as session:
            session.execute(update(Incident).where(Incident.id == job).values(lease_until=time.time() - 1))
    assert job not in store.pending()
    assert store.get(job)['status'] == 'failed'


def test_human_revision_retains_original_report_in_audit(store, incident):
    from incidentops.flow import investigate
    job, _ = store.submit(incident)
    investigate(store, job, fake_stage)
    store.feedback(job, Feedback(decision='revise', comment='Need alternatives', expected_revision=1))
    record = store.get(job)['audit'][-1]
    assert record['detail']['revision'] == 1
    assert record['detail']['report']['probable_cause']['statement'] == 'deployment config timeout regression'


def test_live_lease_ignores_demo_fault_settings(monkeypatch):
    from incidentops.db import LEASE_SECONDS, lease_seconds
    monkeypatch.setenv('DEMO_LEASE_SECONDS', '3')
    assert lease_seconds('live') == LEASE_SECONDS


def test_sample_checkout_export_validates():
    from fastapi.testclient import TestClient

    from incidentops.sample_checkout import app
    from incidentops.schemas import IncidentInput
    with TestClient(app) as client:
        assert client.post('/deploy/v2').status_code == 200
        assert client.post('/checkout').status_code == 500
        incident = IncidentInput.model_validate(client.get('/incident').json())
        assert len(incident.events) >= 3
        client.post('/deploy/v1')
        assert client.post('/checkout').status_code == 200
