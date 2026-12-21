import re
from typing import Literal, Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field

from . import runtime  # noqa: F401
from .schemas import IncidentInput


def redact(text):
    text = re.sub(r'(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*', 'Bearer [REDACTED]', text)
    text = re.sub(r'(?i)(authorization|api[_-]?key|password|token)\s*[:=]\s*\S+', r'\1=[REDACTED]', text)
    return re.sub(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}', '[EMAIL]', text)


class EvidenceQuery(BaseModel):
    kind: Literal['log', 'metric', 'deployment', 'runbook', 'all'] = 'all'
    limit: int = Field(default=10, ge=1, le=20)


class EvidenceTool(BaseTool):
    name: str = 'scoped_incident_evidence'
    description: str = 'Read uploaded incident evidence within the fixed service/time window. No network or writes.'
    args_schema: Type[BaseModel] = EvidenceQuery
    incident: IncidentInput

    def _run(self, kind='all', limit=10):
        query = EvidenceQuery(kind=kind, limit=limit)
        rows = [event.model_dump(mode='json') for event in sorted(self.incident.events, key=lambda e: e.timestamp)
                if query.kind == 'all' or event.kind == query.kind][:query.limit]
        for row in rows:
            row['message'] = redact(row['message'])
        return rows


def sanitized(incident):
    data = incident.model_dump(mode='json')
    data['title'] = redact(data['title'])
    for row in data['events']:
        row['message'] = redact(row['message'])
    return IncidentInput.model_validate(data)
