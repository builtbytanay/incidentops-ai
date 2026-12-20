import hashlib
import json
import os
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import JSON, Float, Integer, String, create_engine, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .schemas import Feedback, IncidentInput

LEASE_SECONDS = 180
MAX_CLAIMS = 5


def lease_seconds(mode):
    # Explicitly opt-in fault-test timing; live jobs always use the normal lease.
    return max(3, int(os.getenv('DEMO_LEASE_SECONDS', str(LEASE_SECONDS)))) if mode == 'demo' else LEASE_SECONDS


class Base(DeclarativeBase):
    pass


class Incident(Base):
    __tablename__ = 'incidents'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(80), unique=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(10))
    model: Mapped[str] = mapped_column(String(200), default='')
    status: Mapped[str] = mapped_column(String(30), default='queued', index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    checkpoints: Mapped[dict] = mapped_column(JSON, default=dict)
    feedback: Mapped[str] = mapped_column(String(2000), default='')
    lease: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lease_until: Mapped[float] = mapped_column(Float, default=0)
    claims: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Audit(Base):
    __tablename__ = 'audit'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[float] = mapped_column(Float, default=time.time)


class Attempt(Base):
    __tablename__ = 'attempts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(String(36), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default='running')
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)


class Conflict(ValueError):
    pass


class LostLease(RuntimeError):
    pass


class Store:
    def __init__(self, url='sqlite:///data/incidents.sqlite3'):
        if url.startswith('sqlite:///'):
            Path(url.removeprefix('sqlite:///')).parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(url, pool_pre_ping=True,
                                    connect_args={'check_same_thread': False, 'timeout': 10}
                                    if url.startswith('sqlite') else {})
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(self.engine, expire_on_commit=False)

    def submit(self, incident: IncidentInput, mode='demo', model=''):
        payload = incident.model_dump(mode='json')
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        job_id = str(uuid4())
        try:
            with self.session.begin() as session:
                session.add(Incident(id=job_id, alert_id=incident.alert_id, payload=payload,
                                     fingerprint=fingerprint, mode=mode, model=model))
                session.add(Audit(incident_id=job_id, action='submitted', detail={'mode': mode}))
            return job_id, True
        except IntegrityError:
            with self.session() as session:
                existing = session.scalar(select(Incident).where(Incident.alert_id == incident.alert_id))
                if existing is None or existing.fingerprint != fingerprint:
                    raise Conflict('Alert ID already exists with different content') from None
                return existing.id, False

    def get(self, job_id):
        with self.session() as session:
            row = session.get(Incident, job_id)
            if row is None:
                return None
            result = {column.name: getattr(row, column.name) for column in Incident.__table__.columns
                      if column.name not in ('lease', 'fingerprint')}
            result['audit'] = [{'action': item.action, 'detail': item.detail, 'created_at': item.created_at}
                               for item in session.scalars(select(Audit).where(Audit.incident_id == job_id)
                                                           .order_by(Audit.id))]
            result['attempts'] = [{'stage': item.stage, 'revision': item.revision,
                                   'status': item.status, 'metrics': item.metrics}
                                  for item in session.scalars(select(Attempt).where(Attempt.incident_id == job_id)
                                                             .order_by(Attempt.id))]
            return result

    def list(self):
        with self.session() as session:
            return [{'id': row.id, 'title': row.payload['title'], 'service': row.payload['service'],
                     'status': row.status, 'revision': row.revision, 'mode': row.mode, 'created_at': row.created_at}
                    for row in session.scalars(select(Incident).order_by(Incident.created_at.desc()).limit(100))]

    def pending(self):
        now = time.time()
        with self.session.begin() as session:
            exhausted = list(session.scalars(select(Incident).where(
                Incident.status.in_(['queued', 'running']), Incident.lease_until < now,
                Incident.claims >= MAX_CLAIMS)))
            for row in exhausted:
                row.status = 'failed'
                session.add(Audit(incident_id=row.id, action='retry_budget_exhausted'))
            return list(session.scalars(select(Incident.id).where(
                Incident.status.in_(['queued', 'running']), Incident.lease_until < now,
                Incident.claims < MAX_CLAIMS).limit(100)))

    def claim(self, job_id):
        now, token = time.time(), str(uuid4())
        with self.session.begin() as session:
            row = session.get(Incident, job_id)
            if row is None:
                return None
            result = session.execute(update(Incident).where(
                Incident.id == job_id, Incident.claims < MAX_CLAIMS,
                or_(Incident.status == 'queued', (Incident.status == 'running') & (Incident.lease_until < now)),
            ).values(status='running', lease=token, lease_until=now + lease_seconds(row.mode), claims=Incident.claims + 1))
            if result.rowcount != 1:
                return None
            session.execute(update(Attempt).where(Attempt.incident_id == job_id, Attempt.status == 'running')
                            .values(status='abandoned'))
            session.add(Audit(incident_id=job_id, action='claimed'))
        return token

    def start_stage(self, job_id, token, stage):
        with self.session.begin() as session:
            row = session.get(Incident, job_id)
            if row.lease != token or row.lease_until < time.time():
                raise LostLease()
            attempt = Attempt(incident_id=job_id, revision=row.revision, stage=stage)
            session.add(attempt)
            session.flush()
            return attempt.id

    def checkpoint(self, job_id, token, stage, output, metrics, attempt_id):
        now = time.time()
        with self.session.begin() as session:
            row = session.get(Incident, job_id)
            checkpoints = {**row.checkpoints, stage: output}
            values = {'checkpoints': checkpoints, 'lease_until': now + lease_seconds(row.mode)}
            if stage == 'report':
                values.update(status='awaiting_review', lease=None, lease_until=0)
            result = session.execute(update(Incident).where(
                Incident.id == job_id, Incident.lease == token, Incident.lease_until >= now,
            ).values(**values))
            if result.rowcount != 1:
                raise LostLease()
            session.execute(update(Attempt).where(Attempt.id == attempt_id).values(status='completed', metrics=metrics))
            session.add(Audit(incident_id=job_id, action='checkpoint', detail={'stage': stage, 'revision': row.revision}))

    def fail(self, job_id, token):
        with self.session.begin() as session:
            result = session.execute(update(Incident).where(Incident.id == job_id, Incident.lease == token)
                                     .values(status='failed', lease=None, lease_until=0))
            if result.rowcount:
                session.execute(update(Attempt).where(Attempt.incident_id == job_id, Attempt.status == 'running')
                                .values(status='failed'))
                session.add(Audit(incident_id=job_id, action='generation_failed'))

    def retry(self, job_id):
        with self.session.begin() as session:
            result = session.execute(update(Incident).where(Incident.id == job_id, Incident.status == 'failed')
                                     .values(status='queued', claims=0, lease_until=0))
            if result.rowcount != 1:
                raise Conflict('Only failed incidents can be retried')
            session.add(Audit(incident_id=job_id, action='retry_requested'))

    def feedback(self, job_id, feedback: Feedback):
        with self.session.begin() as session:
            row = session.get(Incident, job_id)
            if row is None:
                raise KeyError(job_id)
            reviewed_revision = row.revision
            reviewed_report = row.checkpoints.get('report')
            status = {'approve': 'approved', 'reject': 'rejected', 'revise': 'queued'}[feedback.decision]
            values = {'status': status, 'feedback': feedback.comment}
            if feedback.decision == 'revise':
                values.update(revision=row.revision + 1, claims=0, lease_until=0,
                              checkpoints={key: value for key, value in row.checkpoints.items()
                                           if key in ('triage', 'investigation')})
            result = session.execute(update(Incident).where(
                Incident.id == job_id, Incident.status == 'awaiting_review',
                Incident.revision == feedback.expected_revision,
            ).values(**values))
            if result.rowcount != 1:
                raise Conflict('Incident state or revision changed; refresh before reviewing')
            session.add(Audit(incident_id=job_id, action='human_' + feedback.decision,
                              detail={'revision': reviewed_revision, 'comment': feedback.comment,
                                      'report': reviewed_report}))
