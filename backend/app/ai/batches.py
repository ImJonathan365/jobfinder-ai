"""One volatile, opt-in batch. Only individual assessment records survive restart."""

from threading import Event
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.ai.codex import CodexProvider
from app.ai.models import Evaluation
from app.ai.service import Evaluator, cached_id, inputs
from app.core.database import engine
from app.core.validation import Input
from app.jobs.models import Job

router = APIRouter(prefix="/api/v1/evaluation-batches", tags=["assessments"])


class Selection(Input):
    job_id: int = Field(gt=0)
    input_hash: str = Field(pattern="^[0-9a-f]{64}$")


class Start(Input):
    items: list[Selection] = Field(min_length=1, max_length=5)
    max_calls: int = Field(ge=0, le=5)
    consent: bool

    @model_validator(mode="after")
    def check_selection(self):
        if not self.consent:
            raise ValueError("Confirm the selected input before starting.")
        if len({item.job_id for item in self.items}) != len(self.items) or self.max_calls > len(self.items):
            raise ValueError("Check the selection and call limit.")
        return self


class Item(BaseModel):
    job_id: int
    status: Literal["pending", "running", "reused", "succeeded", "failed", "cancelled", "skipped"] = "pending"
    evaluation_id: UUID | None = None
    reason: str | None = None


class Batch(BaseModel):
    id: UUID
    status: Literal["running", "cancelling", "cancelled", "completed", "failed"] = "running"
    items: list[Item]
    max_calls: int
    attempted: int = 0


class Batches:
    def __init__(self, worker: Evaluator):
        self.worker = worker
        self.latest: Batch | None = None

    def start(self, body: Start) -> Batch:
        with self.worker.lock:
            self.worker.check_available()
            batch = Batch(id=uuid4(), max_calls=body.max_calls,
                          items=[Item(job_id=x.job_id) for x in body.items])
            self.latest = batch
            # Reserve the same worker as single assessments and CVs between calls.
            stop = self.worker.stops[batch.id] = Event()
            self.worker.pool.submit(self.run, batch, body.items, stop)
            return batch.model_copy(deep=True)

    def prepare(self, batch: Batch, item: Item, digest: str, stop: Event):
        with Session(engine) as db, db.begin():
            job = db.get(Job, item.job_id, with_for_update=True)
            if not job or job.availability == "closed":
                item.status, item.reason = "skipped", "closed_or_missing"
                return None
            try:
                data, current, version, revision = inputs(db, item.job_id, lock=True)
            except HTTPException:
                item.status, item.reason = "skipped", "review_required"
                return None
            if digest != current:
                item.status, item.reason = "skipped", "review_required"
                return None
            cached = cached_id(db, item.job_id, digest)
            if cached:
                item.status, item.evaluation_id = "reused", cached
                return None
            if batch.attempted >= batch.max_calls:
                item.status, item.reason = "skipped", "call_limit"
                return None
            if not CodexProvider().health().enabled:
                item.status, item.reason = "failed", "bridge_disconnected"
                return None
            identifier = uuid4()
            db.add(Evaluation(id=identifier, job_id=item.job_id, job_content_revision=version,
                              profile_revision_id=revision, status="queued", input_hash=digest))
        self.worker.stops[identifier] = stop
        item.status, item.evaluation_id = "running", identifier
        batch.attempted += 1
        return data

    def run(self, batch: Batch, selected: list[Selection], stop: Event):
        try:
            for item, reviewed in zip(batch.items, selected):
                with self.worker.lock:
                    if stop.is_set():
                        break
                    data = self.prepare(batch, item, reviewed.input_hash, stop)
                    if item.status == "failed":
                        break
                if data is None:
                    continue
                self.worker.run_one(item.evaluation_id, data, stop)
                with self.worker.lock, Session(engine) as db:
                    row = db.get_one(Evaluation, item.evaluation_id)
                    item.status, item.reason = row.status, row.error_code
                    if item.status != "succeeded":
                        break
        except Exception:
            # Do not log model input or database parameters. Never retry a request.
            with self.worker.lock:
                item.status, item.reason = "failed", "operation_failed"
        finally:
            with self.worker.lock:
                self.worker.stops.pop(batch.id, None)
                failed = any(x.status == "failed" for x in batch.items)
                batch.status = "failed" if failed else "cancelled" if stop.is_set() else "completed"
                for item in batch.items:
                    if item.status == "pending":
                        item.status, item.reason = "skipped", "batch_stopped"


@router.post("", status_code=202)
def start(body: Start, request: Request) -> Batch:
    return request.app.state.batches.start(body)


@router.get("/latest")
def latest(request: Request) -> Batch | None:
    manager: Batches = request.app.state.batches
    with manager.worker.lock:
        return manager.latest.model_copy(deep=True) if manager.latest else None


@router.post("/{identifier}/cancel")
def cancel(identifier: UUID, request: Request) -> Batch:
    manager: Batches = request.app.state.batches
    with manager.worker.lock:
        batch = manager.latest
        if not batch or batch.id != identifier:
            raise HTTPException(404, "Batch not found.")
        if batch.status == "running":
            batch.status = "cancelling"
            manager.worker.stops[identifier].set()
        return batch.model_copy(deep=True)
