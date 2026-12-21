import time

import pytest
from sqlalchemy import update

from incidentops.agents import scripted_outputs
from incidentops.db import Conflict, Incident, LostLease, Store
from incidentops.flow import InvestigationFlow, investigate
from incidentops.schemas import Feedback, IncidentInput


@pytest.fixture
def store(tmp_path):
    result = Store('sqlite:///' + str(tmp_path / 'test.sqlite3'))
    yield result
    result.engine.dispose()


@pytest.fixture
def incident():
    from pathlib import Path
    return IncidentInput.model_validate_json(Path('fixtures/bad-deployment.json').read_text())


def fake_stage(stage, incident, prior, **kwargs):
    return scripted_outputs(incident)[stage], {'elapsed_ms': 1, 'prompt_tokens': 0, 'completion_tokens': 0}


def test_duplicate_alert_and_conflict(store, incident):
    first, created = store.submit(incident)
    assert created
    assert store.submit(incident) == (first, False)
    with pytest.raises(Conflict):
        store.submit(incident.model_copy(update={'title': 'different title'}))


def test_expired_lease_resumes_checkpoint_and_fences_old_worker(store, incident):
    job, _ = store.submit(incident)
    old = store.claim(job)
    flow = InvestigationFlow(store, job, old, fake_stage)
    flow.execute('triage')
    assert store.claim(job) is None
    with store.session.begin() as session:
        session.execute(update(Incident).where(Incident.id == job).values(lease_until=time.time() - 1))
    called = []

    def record(stage, *args, **kwargs):
        called.append(stage)
        return fake_stage(stage, *args, **kwargs)
    assert investigate(store, job, record)
    assert called == ['investigation', 'review', 'report']
    assert store.get(job)['status'] == 'awaiting_review'
    with pytest.raises(LostLease):
        store.checkpoint(job, old, 'triage', {}, {}, 1)
    assert not investigate(store, job, record)


def test_review_revision_and_approval(store, incident):
    job, _ = store.submit(incident)
    investigate(store, job, fake_stage)
    store.feedback(job, Feedback(decision='revise', comment='Discuss alternatives', expected_revision=1))
    assert store.get(job)['revision'] == 2
    assert set(store.get(job)['checkpoints']) == {'triage', 'investigation'}
    investigate(store, job, fake_stage)
    with pytest.raises(Conflict):
        store.feedback(job, Feedback(decision='approve', comment='stale review', expected_revision=1))
    store.feedback(job, Feedback(decision='approve', comment='Reviewed proposal only', expected_revision=2))
    assert store.get(job)['status'] == 'approved'


def test_failed_stage_is_retryable_without_repeating_saved_work(store, incident):
    job, _ = store.submit(incident)
    def fail_second(stage, *args, **kwargs):
        if stage == 'investigation':
            raise RuntimeError('simulated provider failure')
        return fake_stage(stage, *args, **kwargs)
    with pytest.raises(RuntimeError):
        investigate(store, job, fail_second)
    assert store.get(job)['status'] == 'failed'
    store.retry(job)
    investigate(store, job, fake_stage)
    assert store.get(job)['status'] == 'awaiting_review'
