import os

from celery import Celery

from .db import Store

app = Celery('incidentops', broker=os.getenv('REDIS_URL', 'redis://localhost:6379/0'))
app.conf.update(
    task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1,
    task_soft_time_limit=540, task_time_limit=570,
    broker_transport_options={'visibility_timeout': 600},
    beat_schedule={'dispatch-persisted-work': {'task': 'incidentops.dispatch', 'schedule': 15.0}},
    task_ignore_result=True, broker_connection_retry_on_startup=True,
)


def store():
    return Store(os.getenv('DATABASE_URL', 'sqlite:///data/incidents.sqlite3'))


@app.task(name='incidentops.dispatch')
def dispatch():
    database = store()
    try:
        for job_id in database.pending():
            process.delay(job_id)
    finally:
        database.engine.dispose()


@app.task(name='incidentops.process')
def process(job_id):
    from .flow import investigate
    database = store()
    try:
        investigate(database, job_id)
    finally:
        database.engine.dispose()
