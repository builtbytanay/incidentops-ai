from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Identifier = Annotated[str, StringConstraints(pattern=r'^[a-zA-Z0-9_.-]{1,80}$')]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Event(StrictModel):
    id: Identifier
    service: Identifier
    timestamp: datetime
    kind: Literal['log', 'metric', 'deployment', 'runbook']
    message: Text

    @model_validator(mode='after')
    def timezone_required(self):
        if self.timestamp.tzinfo is None:
            raise ValueError('Event timestamps require a timezone')
        return self


class IncidentInput(StrictModel):
    alert_id: Identifier
    service: Identifier
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]
    start: datetime
    end: datetime
    events: list[Event] = Field(min_length=1, max_length=200)

    @model_validator(mode='after')
    def bounded_window(self):
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError('Window timestamps require a timezone')
        if not 0 < (self.end - self.start).total_seconds() <= 3600:
            raise ValueError('Window must be positive and at most one hour')
        if len({event.id for event in self.events}) != len(self.events):
            raise ValueError('Event IDs must be unique')
        if any(event.service != self.service or not self.start <= event.timestamp <= self.end
               for event in self.events):
            raise ValueError('Every event must match the service and requested time window')
        return self


class Claim(StrictModel):
    statement: Text
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=20)


class Triage(StrictModel):
    severity: Literal['SEV1', 'SEV2', 'SEV3', 'unknown']
    scope: Claim
    gaps: list[Text] = Field(max_length=10)


class Hypothesis(StrictModel):
    cause: Text
    supporting_ids: list[Identifier] = Field(min_length=1, max_length=20)
    contradicting_ids: list[Identifier] = Field(max_length=20)
    confidence: Literal['low', 'medium', 'high']


class Investigation(StrictModel):
    hypotheses: list[Hypothesis] = Field(min_length=1, max_length=5)


class Review(StrictModel):
    selected_cause: Text
    evidence_ids: list[Identifier] = Field(min_length=1, max_length=20)
    alternative_explanations: list[Text] = Field(min_length=1, max_length=5)
    missing_evidence: list[Text] = Field(min_length=1, max_length=10)


class Report(StrictModel):
    summary: Claim
    probable_cause: Claim
    timeline: list[Claim] = Field(min_length=1, max_length=20)
    mitigation_proposal: Text
    verification_steps: list[Text] = Field(min_length=1, max_length=10)
    uncertainty: Text


class Feedback(StrictModel):
    decision: Literal['approve', 'reject', 'revise']
    comment: Text
    expected_revision: int = Field(ge=1)


STAGES = {'triage': Triage, 'investigation': Investigation, 'review': Review, 'report': Report}


def validate_references(output: BaseModel, incident: IncidentInput):
    known = {event.id for event in incident.events}

    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key.endswith('_ids') and isinstance(child, list) and any(item not in known for item in child):
                    raise ValueError('Output cites unknown event IDs')
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
    visit(output.model_dump())
