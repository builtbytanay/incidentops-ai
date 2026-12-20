import json
import socket
from pathlib import Path

import pytest
from pydantic import ValidationError

from incidentops.agents import run_stage
from incidentops.evidence import EvidenceTool, redact
from incidentops.schemas import STAGES, IncidentInput, validate_references


@pytest.fixture
def incident():
    return IncidentInput.model_validate_json(Path('fixtures/bad-deployment.json').read_text())


def test_schema_service_window_and_unique_ids(incident):
    data = incident.model_dump(mode='json')
    data['events'][0]['service'] = 'other'
    with pytest.raises(ValidationError):
        IncidentInput.model_validate(data)
    data = incident.model_dump(mode='json')
    data['events'].append(data['events'][0])
    with pytest.raises(ValidationError):
        IncidentInput.model_validate(data)


def test_bounded_tool_and_redaction(incident):
    tool = EvidenceTool(incident=incident)
    assert len(tool._run('all', 2)) == 2
    assert tool._run('deployment', 20)[0]['id'] == 'd1'
    with pytest.raises(ValidationError):
        tool._run('all', 21)
    assert 'secret' not in redact('api_key=secret person@example.com')


def test_real_crewai_stages_without_network(incident, monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError('Unexpected network call')
    monkeypatch.setattr(socket.socket, 'connect', deny)
    prior = {}
    for stage, schema in STAGES.items():
        output, metrics = run_stage(stage, incident, prior)
        validate_references(schema.model_validate(output), incident)
        assert metrics['elapsed_ms'] >= 0
        prior[stage] = output
    assert prior['report']['probable_cause']['statement'] == 'deployment config timeout regression'
    prior['report']['probable_cause']['evidence_ids'] = ['invented']
    with pytest.raises(ValueError):
        validate_references(STAGES['report'].model_validate(prior['report']), incident)


def test_all_golden_fixtures_validate():
    for case in json.loads(Path('fixtures/golden.json').read_text()):
        IncidentInput.model_validate_json((Path('fixtures') / case['fixture']).read_text())
