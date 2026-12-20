import os
from collections import Counter as Counts
from functools import lru_cache

from prometheus_client import CollectorRegistry, Counter, Gauge, generate_latest
from sqlalchemy import select

from .db import Attempt, Incident


@lru_cache(maxsize=1)
def tracer():
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    provider = TracerProvider(resource=Resource.create({'service.name': 'incidentops-worker'}))
    if os.getenv('INCIDENTOPS_OTLP_ENDPOINT'):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=os.environ['INCIDENTOPS_OTLP_ENDPOINT'], timeout=5)))
    return provider.get_tracer('incidentops')


def estimate_cost(metrics, mode):
    if mode == 'demo':
        return 0.0
    if metrics.get('prompt_tokens') is None or metrics.get('completion_tokens') is None:
        return None
    prices = [os.getenv('INPUT_USD_PER_MILLION'), os.getenv('OUTPUT_USD_PER_MILLION')]
    if not all(prices):
        return None
    return (metrics.get('prompt_tokens', 0) * float(prices[0]) +
            metrics.get('completion_tokens', 0) * float(prices[1])) / 1_000_000


def metrics_text(store):
    registry = CollectorRegistry()
    jobs = Gauge('incidentops_incidents', 'Current incident count', ['status'], registry=registry)
    stages = Counter('incidentops_stage_attempts', 'Persisted stage attempts', ['stage', 'status'], registry=registry)
    durations = Gauge('incidentops_stage_duration_seconds_sum', 'Completed stage duration sum', registry=registry)
    tokens = Counter('incidentops_provider_tokens', 'Reported provider tokens in saved stages', registry=registry)
    cost = Gauge('incidentops_estimated_cost_usd', 'Configured-price estimate for saved stages', registry=registry)
    unpriced = Gauge('incidentops_unpriced_stages', 'Saved stages without configured price estimate', registry=registry)
    with store.session() as session:
        for status, count in Counts(session.scalars(select(Incident.status))).items():
            jobs.labels(status).set(count)
        attempts = list(session.scalars(select(Attempt)))
    for (stage, status), count in Counts((row.stage, row.status) for row in attempts).items():
        stages.labels(stage, status).inc(count)
    saved = [row.metrics for row in attempts if row.status == 'completed']
    durations.set(sum(item.get('elapsed_ms', 0) for item in saved) / 1000)
    tokens.inc(sum((item.get('prompt_tokens') or 0) + (item.get('completion_tokens') or 0) for item in saved))
    cost.set(sum(item.get('estimated_cost_usd') or 0 for item in saved))
    unpriced.set(sum(item.get('estimated_cost_usd') is None for item in saved))
    return generate_latest(registry)
