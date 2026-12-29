import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from threading import Event, Lock
from time import monotonic
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.jobs.models import Employer, Job, Listing, Source
from app.jobs.storage import store_listing
from app.profile.models import Profile
from app.search.models import ACTIVE, SearchRun, Settings, SourceResult
from app.sources.boards import CONNECTORS, normalize
from app.sources.public import BoardError
from app.sources.service import read_board

ZONE = ZoneInfo("America/Costa_Rica")
METRICS = ("discovered", "new", "updated", "unchanged", "filtered", "failed")
logger = logging.getLogger(__name__)


def daily_trigger(at: time, now: datetime) -> CronTrigger:
    return CronTrigger(
        hour=at.hour, minute=at.minute, second=0, timezone=ZONE,
        start_date=now + timedelta(microseconds=1),
    )


def finish(run: SearchRun, status: str, error: str | None = None) -> None:
    now = datetime.now(UTC)
    run.status = status
    run.error_code = error
    run.phase = "finished"
    run.finished_at = now
    for result in run.source_results:
        if result.status in ("pending", "running"):
            result.status = status if status in ("cancelled", "interrupted") else "skipped"
            result.finished_at = now
            result.error_code = error


def recover() -> None:
    with Session(engine) as db, db.begin():
        for run in db.scalars(select(SearchRun).where(SearchRun.status.in_(ACTIVE))):
            finish(run, "interrupted", "process_restarted")


def queue_run(trigger: str) -> tuple[UUID, dict]:
    with Session(engine) as db, db.begin():
        if db.scalar(select(SearchRun.id).where(SearchRun.status.in_(ACTIVE))):
            raise HTTPException(409, "A search is already active.")
        settings = db.get_one(Settings, 1)
        boards = [
            {"id": source.id, "token": source.config_key, "employer": name,
             "connector_type": source.connector_type, "lever_location": source.lever_location}
            for source, name in db.execute(
                select(Source, Employer.display_name).join(Employer).where(
                    Source.enabled, Source.connector_type.in_(CONNECTORS),
                    Source.access_status == "verified", Source.access_reviewed_at.is_not(None),
                ).order_by(Source.id)
            )
        ]
        if not boards:
            raise HTTPException(409, "Check and enable a board before searching.")
        snapshot = {"boards": boards, "timeout_seconds": settings.run_timeout_seconds}
        run = SearchRun(
            id=uuid4(), trigger=trigger, profile_revision_id=db.get_one(Profile, 1).current_revision_id,
            config_snapshot=snapshot, status="queued", phase="queued",
            source_results=[
                SourceResult(source_id=board["id"], status="pending", counts=dict.fromkeys(METRICS, 0))
                for board in boards
            ],
        )
        db.add(run)
        return run.id, snapshot


def process_board(run_id: UUID, board: dict, stop: Event, deadline: float) -> None:
    source_id = board["id"]
    key = (run_id, source_id)
    with Session(engine) as db, db.begin():
        run = db.get_one(SearchRun, run_id, with_for_update=True)
        if run.status == "cancelling" or stop.is_set():
            return
        run.status = "running"
        run.phase = "fetching"
        result = db.get_one(SourceResult, key)
        result.status = "running"
        result.started_at = datetime.now(UTC)
    if stop.is_set() or monotonic() >= deadline:
        return
    rows = read_board(source_id)
    if stop.is_set() or monotonic() >= deadline:
        return
    with Session(engine) as db, db.begin():
        db.get_one(SearchRun, run_id).phase = "importing"
        result = db.get_one(SourceResult, key)
        result.counts = {**result.counts, "discovered": len(rows)}
    seen = set()
    for start in range(0, len(rows), 25):
        with Session(engine) as db, db.begin():
            source = db.get_one(Source, source_id)
            if not source.enabled:
                raise BoardError("disabled")
            result = db.get_one(SourceResult, key)
            counts = result.counts.copy()
            for raw in rows[start:start + 25]:
                if stop.is_set() or monotonic() >= deadline:
                    break
                try:
                    match = normalize(board["connector_type"], board["token"], raw, board["employer"])
                except (ValueError, OverflowError, AssertionError):
                    counts["failed"] += 1
                    continue
                if not match or match[0] in seen:
                    counts["filtered"] += 1
                    continue
                native_id, post = match
                seen.add(native_id)
                _, action = store_listing(db, post, source=source, native_id=native_id)
                counts[action] += 1
            result.counts = counts
        if stop.is_set() or monotonic() >= deadline:
            return
    with Session(engine) as db, db.begin():
        if not db.get_one(Source, source_id, with_for_update=True).enabled:
            raise BoardError("disabled")
        result = db.get_one(SourceResult, key)
        result.finished_at = datetime.now(UTC)
        result.status = "partial" if result.counts["failed"] else "succeeded"
        if result.status == "partial":
            result.error_code = "invalid_posting"
        elif board["connector_type"] in ("lever", "ashby") and not stop.is_set() and monotonic() < deadline:
            # A changed location or an unlisted job is not proof of closure.
            published = {row["id"] for row in rows}
            listings = select(Listing.job_id).where(Listing.source_id == source_id)
            for condition, status in [
                (Listing.external_key.in_(seen), "open"),
                (Listing.external_key.in_(published - seen), "unknown"),
                (Listing.external_key.not_in(published), "unknown" if board["lever_location"] else "closed"),
            ]:
                db.execute(update(Job).where(Job.id.in_(listings.where(condition))).values(
                    availability=status, availability_checked_at=result.finished_at,
                ))


def execute(run_id: UUID, snapshot: dict, stop: Event) -> None:
    deadline = monotonic() + snapshot["timeout_seconds"]
    for board in snapshot["boards"]:
        if stop.is_set() or monotonic() >= deadline:
            break
        try:
            process_board(run_id, board, stop, deadline)
        except (BoardError, SQLAlchemyError) as exc:
            with Session(engine) as db, db.begin():
                result = db.get_one(SourceResult, (run_id, board["id"]))
                result.status = "failed"
                result.counts = {**result.counts, "failed": result.counts["failed"] + 1}
                result.error_code = exc.code if isinstance(exc, BoardError) else "storage_error"
                result.finished_at = datetime.now(UTC)
    with Session(engine) as db, db.begin():
        run = db.get_one(SearchRun, run_id, with_for_update=True)
        states = {result.status for result in run.source_results}
        if run.cancel_requested_at:
            finish(run, "cancelled")
        elif stop.is_set():
            finish(run, "interrupted", "shutdown")
        elif monotonic() >= deadline:
            finish(run, "partial", "time_budget_reached")
        elif states == {"failed"}:
            finish(run, "failed", "all_boards_failed")
        elif states == {"succeeded"}:
            finish(run, "succeeded")
        else:
            finish(run, "partial", "incomplete_results")


class SearchManager:
    """One scheduler and one cooperative search worker for the single app process."""

    def __init__(self) -> None:
        self.scheduler = BackgroundScheduler(timezone=ZONE)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="discovery")
        self.lock = Lock()
        self.stop = Event()
        self.closing = False

    def start(self) -> None:
        recover()
        self.scheduler.start()
        with Session(engine) as db:
            self.configure(db.get_one(Settings, 1))

    def configure(self, settings: Settings) -> None:
        self.scheduler.remove_all_jobs()
        if settings.schedule_enabled:
            self.scheduler.add_job(
                self.scheduled, daily_trigger(settings.daily_time, datetime.now(ZONE)),
                id="daily", coalesce=True, max_instances=1, misfire_grace_time=30,
            )

    def scheduled(self) -> None:
        try:
            self.submit("scheduled")
        except HTTPException:
            logger.info("Scheduled search skipped. Active search or no available boards.")
        except SQLAlchemyError:
            logger.error("Scheduled search skipped. Database unavailable.")

    def submit(self, trigger: str = "manual") -> UUID:
        with self.lock:
            if self.closing:
                raise HTTPException(503, "Search service is stopping.")
            try:
                run_id, snapshot = queue_run(trigger)
            except IntegrityError:
                raise HTTPException(409, "A search is already active.") from None
            self.stop = Event()
            self.pool.submit(self.work, run_id, snapshot, self.stop)
            return run_id

    def work(self, run_id: UUID, snapshot: dict, stop: Event) -> None:
        try:
            execute(run_id, snapshot, stop)
        except Exception:
            # Never log exception text from untrusted board content.
            logger.error("Search worker failed. Run ID %s", run_id)
            with Session(engine) as db, db.begin():
                run = db.get_one(SearchRun, run_id, with_for_update=True)
                finish(run, "failed", "worker_error")

    def cancel(self, run_id: UUID) -> None:
        with self.lock, Session(engine) as db, db.begin():
            run = db.get(SearchRun, run_id, with_for_update=True)
            if not run:
                raise HTTPException(404, "Search not found.")
            if run.status in ACTIVE:
                run.cancel_requested_at = run.cancel_requested_at or datetime.now(UTC)
                run.status = "cancelling"
                self.stop.set()

    def close(self) -> None:
        with self.lock:
            self.closing = True
            self.stop.set()
        self.scheduler.shutdown()
        self.pool.shutdown(wait=True)
