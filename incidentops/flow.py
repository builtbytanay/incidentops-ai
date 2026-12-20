import os
import time

from crewai.flow.flow import Flow, listen, start
from pydantic import BaseModel

from .agents import run_stage
from .schemas import STAGES, IncidentInput, validate_references
from .telemetry import estimate_cost, tracer


class InvestigationState(BaseModel):
    incident_id: str = ''
    last_stage: str = ''


class InvestigationFlow(Flow[InvestigationState]):
    """CrewAI controls stage order; transactional DB checkpoints control durable recovery."""

    def __init__(self, store, job_id, token, executor=run_stage):
        super().__init__()
        self.store, self.job_id, self.token, self.executor = store, job_id, token, executor
        self.state.incident_id = job_id

    def execute(self, stage):
        job = self.store.get(self.job_id)
        if stage in job['checkpoints']:
            return job['checkpoints'][stage]
        attempt = self.store.start_stage(self.job_id, self.token, stage)
        incident = IncidentInput.model_validate(job['payload'])
        with tracer().start_as_current_span('incident.' + stage, record_exception=False,
                                           set_status_on_exception=False, attributes={
            'incident.id': self.job_id, 'incident.revision': job['revision'], 'incident.mode': job['mode'],
        }):
            output, metrics = self.executor(stage, incident, job['checkpoints'], mode=job['mode'],
                                            model=job['model'], feedback=job['feedback'])
        validate_references(STAGES[stage].model_validate(output), incident)
        metrics['estimated_cost_usd'] = estimate_cost(metrics, job['mode'])
        self.store.checkpoint(self.job_id, self.token, stage, output, metrics, attempt)
        if stage == 'triage' and job['mode'] == 'demo' and os.getenv('DEMO_PAUSE_AFTER_TRIAGE'):
            time.sleep(min(120, max(0, float(os.environ['DEMO_PAUSE_AFTER_TRIAGE']))))
        self.state.last_stage = stage
        return output

    @start()
    def triage(self):
        return self.execute('triage')

    @listen(triage)
    def investigate(self):
        return self.execute('investigation')

    @listen(investigate)
    def review(self):
        return self.execute('review')

    @listen(review)
    def report(self):
        return self.execute('report')


def investigate(store, job_id, executor=run_stage):
    token = store.claim(job_id)
    if token is None:
        return False
    try:
        InvestigationFlow(store, job_id, token, executor).kickoff()
        return True
    except Exception:
        store.fail(job_id, token)
        raise
