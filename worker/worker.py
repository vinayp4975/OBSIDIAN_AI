"""NOVA STORE background order-processing worker with periodic heartbeat."""

import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

_DEMO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_DEMO_ROOT / "backend"))

from app.config import get_nova_settings  # noqa: E402
from app.database import get_session_factory  # noqa: E402
from app.models import Order, SandboxState, WorkerHeartbeat  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [nova-worker] %(levelname)s: %(message)s")
logger = logging.getLogger("nova.worker")


def process_worker_cycle(db: Session, *, send_obsidian_heartbeat: bool = True) -> dict[str, object]:
    """Claim and process pending orders unless sandbox worker_unavailable or db_unavailable is active."""
    state = db.get(SandboxState, 1)
    if state and (state.worker_unavailable or state.db_unavailable):
        return {
            "worker_active": False,
            "reason": "db_unavailable" if state.db_unavailable else "worker_unavailable",
            "processed_in_cycle": 0,
        }

    now = datetime.now(timezone.utc)
    # Claim up to 5 pending orders safely using SKIP LOCKED
    pending_orders = list(
        db.scalars(
            select(Order)
            .where(Order.status == "pending_processing")
            .order_by(Order.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(5)
        ).all()
    )

    processed_now = 0
    for order in pending_orders:
        order.status = "processing"
        order.processing_started_at = now
        db.flush()
        order.status = "processed"
        order.processed_at = datetime.now(timezone.utc)
        order.worker_error = None
        processed_now += 1

    remaining_pending = int(
        db.scalar(select(func.count(Order.id)).where(Order.status == "pending_processing")) or 0
    )
    hb = db.get(WorkerHeartbeat, 1)
    if hb is None:
        hb = WorkerHeartbeat(id=1, worker_id="nova-worker-1")
        db.add(hb)
    hb.status = "healthy"
    hb.last_heartbeat_at = datetime.now(timezone.utc)
    hb.processed_count += processed_now
    hb.pending_count = remaining_pending
    hb.last_error = None
    db.commit()

    if send_obsidian_heartbeat:
        _post_heartbeat_to_obsidian(pending_count=remaining_pending, processed_total=hb.processed_count)

    return {
        "worker_active": True,
        "processed_in_cycle": processed_now,
        "pending_orders": remaining_pending,
        "processed_total": hb.processed_count,
    }


def _post_heartbeat_to_obsidian(*, pending_count: int, processed_total: int) -> Optional[int]:
    settings = get_nova_settings()
    if not settings.obsidian_ingest_key:
        return None
    url = f"{settings.obsidian_api_base_url.rstrip('/')}/ingest/heartbeat"
    payload = {
        "service_key": "nova-worker",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "status": "healthy",
        "details": {
            "worker_id": "nova-worker-1",
            "pending_orders": pending_count,
            "processed_total": processed_total,
        },
    }
    try:
        with httpx.Client(timeout=3.0, trust_env=False) as client:
            resp = client.post(
                url,
                json=payload,
                headers={"X-Obsidian-Integration-Key": settings.obsidian_ingest_key},
            )
            return resp.status_code
    except Exception as exc:
        logger.debug("OBSIDIAN heartbeat skipped/unreachable: %s", exc)
        return None


def main() -> None:
    factory = get_session_factory()
    logger.info("NOVA STORE order-processing worker started.")
    while True:
        try:
            with factory() as db:
                res = process_worker_cycle(db, send_obsidian_heartbeat=True)
                if res.get("processed_in_cycle"):
                    logger.info("Processed %s order(s).", res["processed_in_cycle"])
        except Exception as exc:
            logger.warning("Worker cycle error: %s", exc)
        time.sleep(3.0)


if __name__ == "__main__":
    main()
