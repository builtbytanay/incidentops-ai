import pytest

from incidentops.evidence import redact
from incidentops.telemetry import estimate_cost
from scripts.score_annotations import score


def test_unknown_usage_is_not_reported_as_free(monkeypatch):
    monkeypatch.setenv('INPUT_USD_PER_MILLION', '2')
    monkeypatch.setenv('OUTPUT_USD_PER_MILLION', '4')
    assert estimate_cost({'prompt_tokens': None, 'completion_tokens': None}, 'live') is None
    assert estimate_cost({'prompt_tokens': 1000, 'completion_tokens': 500}, 'live') == 0.004
    assert estimate_cost({}, 'demo') == 0


def test_annotation_scores_weight_claim_counts():
    result = score([{'root_cause_correct': '1', 'factual_claims': '9', 'unsupported_claims': '1', 'reviewer': 'a'},
                    {'root_cause_correct': '0', 'factual_claims': '1', 'unsupported_claims': '1', 'reviewer': 'b'}])
    assert result['root_cause_accuracy'] == 0.5
    assert result['semantic_unsupported_claim_rate'] == 0.2
    with pytest.raises(ValueError):
        score([])


def test_bearer_token_redacted():
    assert 'private-secret-token' not in redact('Authorization: Bearer private-secret-token')
