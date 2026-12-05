"""NOVA STORE Application API (independent FastAPI service on port 8000)."""

import asyncio
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_BACKEND_DIR = str(Path(__file__).resolve().parent.parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import get_nova_settings
from app.control_center import (
    check_control_center_faults,
    router as control_center_router,
    shutdown_cleanup,
)
from app.database import Base, get_db, get_engine, get_session_factory
from app.models import Order, OrderItem, Product, SandboxState, TelemetryCounters, WorkerHeartbeat
from app.seed import seed_nova_store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    factory = get_session_factory()
    with factory() as db:
        seed_nova_store(db)
    yield
    shutdown_cleanup()


app = FastAPI(title="NOVA STORE Application API", version="1.0.0", lifespan=lifespan)
app.include_router(control_center_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CartItemInput(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(..., ge=1, le=20)


class CreateOrderRequest(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=120)
    customer_email: str = Field(..., min_length=5, max_length=180)
    shipping_city: str = Field(..., min_length=2, max_length=100)
    items: list[CartItemInput] = Field(..., min_length=1, max_length=20)


def _get_sandbox_state(db: Session) -> SandboxState:
    state = db.get(SandboxState, 1)
    if state is None:
        state = SandboxState(id=1)
        db.add(state)
        db.commit()
        db.refresh(state)
    # Auto-expire bounded scenarios
    if state.active_scenario and state.scenario_expires_at:
        now = datetime.now(timezone.utc)
        if now >= state.scenario_expires_at:
            state.active_scenario = None
            state.scenario_started_at = None
            state.scenario_expires_at = None
            state.storefront_unavailable = False
            state.api_unavailable = False
            state.db_unavailable = False
            state.worker_unavailable = False
            state.latency_ms = 0
            state.synthetic_cpu_percent = None
            state.synthetic_memory_percent = None
            state.false_recovery_mode = False
            state.partial_recovery_mode = False
            db.commit()
    return state


def _record_request(db: Session, *, failed: bool = False, error_msg: Optional[str] = None) -> None:
    counters = db.get(TelemetryCounters, 1)
    if counters is None:
        counters = TelemetryCounters(id=1, total_requests=0, failed_requests=0)
        db.add(counters)
    counters.total_requests += 1
    if failed:
        counters.failed_requests += 1
        counters.last_error_message = error_msg
    counters.updated_at = datetime.now(timezone.utc)
    db.commit()


async def _enforce_api_runtime_state(db: Session) -> SandboxState:
    state = _get_sandbox_state(db)
    if state.db_unavailable:
        _record_request(db, failed=True, error_msg="NOVA STORE database connectivity unavailable (sandbox scenario)")
        raise HTTPException(
            status_code=503,
            detail={
                "code": "DATABASE_UNAVAILABLE",
                "message": "NOVA STORE database connection pool is currently unavailable.",
                "is_demo_data": True,
            },
        )
    if state.api_unavailable:
        _record_request(db, failed=True, error_msg="NOVA STORE Application API unavailable (sandbox scenario)")
        raise HTTPException(
            status_code=503,
            detail={
                "code": "API_UNAVAILABLE",
                "message": "NOVA STORE Application API is temporarily unavailable.",
                "is_demo_data": True,
            },
        )
    if state.latency_ms > 0:
        await asyncio.sleep(min(state.latency_ms, 2500) / 1000.0)
    return state


@app.get("/health")
async def health(db: Session = Depends(get_db)):
    state = _get_sandbox_state(db)
    if state.db_unavailable:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "service": "nova-api", "reason": "database_unavailable"},
        )
    if state.api_unavailable:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "service": "nova-api", "reason": "api_unavailable"},
        )
    if state.latency_ms > 0:
        await asyncio.sleep(min(state.latency_ms, 2500) / 1000.0)
        return {"status": "degraded", "service": "nova-api", "latency_ms": state.latency_ms}
    return {"status": "healthy", "service": "nova-api"}


@app.get("/api/store-status")
def store_status(db: Session = Depends(get_db)):
    state = _get_sandbox_state(db)
    return {
        "store_name": "NOVA STORE",
        "is_demo_data": True,
        "storefront_unavailable": state.storefront_unavailable,
        "api_unavailable": state.api_unavailable,
        "db_unavailable": state.db_unavailable,
        "worker_unavailable": state.worker_unavailable,
        "degraded": state.latency_ms > 0,
    }


@app.get("/api/products")
async def list_products(
    category: Optional[str] = None,
    q: Optional[str] = None,
    featured: Optional[bool] = None,
    db: Session = Depends(get_db),
):
    await _enforce_api_runtime_state(db)
    check_control_center_faults(db, endpoint="products")
    stmt = select(Product).order_by(Product.is_featured.desc(), Product.name.asc())
    if category and category.lower() != "all":
        stmt = stmt.where(Product.category == category)
    if featured is not None:
        stmt = stmt.where(Product.is_featured.is_(featured))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Product.name.ilike(pattern) | Product.description.ilike(pattern) | Product.tagline.ilike(pattern))
    items = db.scalars(stmt).all()
    _record_request(db, failed=False)
    return {
        "is_demo_data": True,
        "items": [
            {
                "id": str(p.id),
                "sku": p.sku,
                "slug": p.slug,
                "name": p.name,
                "category": p.category,
                "price_cents": p.price_cents,
                "stock_quantity": p.stock_quantity,
                "tagline": p.tagline,
                "description": p.description,
                "accent_color": p.accent_color,
                "is_featured": p.is_featured,
                "is_demo_data": p.is_demo_data,
            }
            for p in items
        ],
        "total": len(items),
    }


@app.get("/api/products/{slug}")
async def get_product(slug: str, db: Session = Depends(get_db)):
    await _enforce_api_runtime_state(db)
    p = db.scalar(select(Product).where(Product.slug == slug))
    if p is None:
        raise HTTPException(status_code=404, detail="Product not found")
    _record_request(db, failed=False)
    return {
        "id": str(p.id),
        "sku": p.sku,
        "slug": p.slug,
        "name": p.name,
        "category": p.category,
        "price_cents": p.price_cents,
        "stock_quantity": p.stock_quantity,
        "tagline": p.tagline,
        "description": p.description,
        "accent_color": p.accent_color,
        "is_featured": p.is_featured,
        "is_demo_data": p.is_demo_data,
    }


@app.post("/api/orders", status_code=201)
async def create_order(payload: CreateOrderRequest, db: Session = Depends(get_db)):
    await _enforce_api_runtime_state(db)
    check_control_center_faults(db, endpoint="orders")
    subtotal = 0
    order_items: list[OrderItem] = []

    for entry in payload.items:
        product = db.get(Product, entry.product_id)
        if product is None:
            raise HTTPException(status_code=404, detail=f"Product {entry.product_id} not found")
        if product.stock_quantity < entry.quantity:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock for {product.name} ({product.stock_quantity} remaining)",
            )
        product.stock_quantity -= entry.quantity
        subtotal += product.price_cents * entry.quantity
        order_items.append(
            OrderItem(
                product_id=product.id,
                product_name=product.name,
                unit_price_cents=product.price_cents,
                quantity=entry.quantity,
            )
        )

    order_ref = f"NV-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    order = Order(
        order_reference=order_ref,
        customer_name=payload.customer_name.strip(),
        customer_email=payload.customer_email.strip(),
        shipping_city=payload.shipping_city.strip(),
        status="pending_processing",
        subtotal_cents=subtotal,
        total_cents=subtotal,
        is_demo_data=True,
        items=order_items,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    _record_request(db, failed=False)

    return {
        "id": str(order.id),
        "order_reference": order.order_reference,
        "status": order.status,
        "total_cents": order.total_cents,
        "is_demo_data": True,
        "created_at": order.created_at.isoformat(),
    }


@app.get("/api/orders")
async def list_orders(limit: int = Query(default=25, ge=1, le=100), db: Session = Depends(get_db)):
    await _enforce_api_runtime_state(db)
    orders = db.scalars(select(Order).order_by(Order.created_at.desc()).limit(limit)).all()
    _record_request(db, failed=False)
    return {
        "is_demo_data": True,
        "items": [
            {
                "id": str(o.id),
                "order_reference": o.order_reference,
                "customer_name": o.customer_name,
                "shipping_city": o.shipping_city,
                "status": o.status,
                "total_cents": o.total_cents,
                "is_demo_data": o.is_demo_data,
                "created_at": o.created_at.isoformat(),
                "processing_started_at": o.processing_started_at.isoformat() if o.processing_started_at else None,
                "processed_at": o.processed_at.isoformat() if o.processed_at else None,
                "items": [
                    {
                        "product_name": it.product_name,
                        "quantity": it.quantity,
                        "unit_price_cents": it.unit_price_cents,
                    }
                    for it in o.items
                ],
            }
            for o in orders
        ],
    }


@app.get("/api/business-metrics")
def get_business_metrics(db: Session = Depends(get_db)):
    counters = db.get(TelemetryCounters, 1)
    pending_orders = int(db.scalar(select(func.count(Order.id)).where(Order.status == "pending_processing")) or 0)
    processed_orders = int(db.scalar(select(func.count(Order.id)).where(Order.status == "processed")) or 0)
    hb = db.get(WorkerHeartbeat, 1)
    return {
        "is_demo_data": True,
        "note": "Synthetic demonstration telemetry; test order amounts do not represent real commercial revenue.",
        "total_requests": counters.total_requests if counters else 0,
        "failed_requests": counters.failed_requests if counters else 0,
        "pending_orders": pending_orders,
        "processed_orders": processed_orders,
        "worker_status": hb.status if hb else "unknown",
        "worker_last_heartbeat_at": hb.last_heartbeat_at.isoformat() if hb else None,
    }


if __name__ == "__main__":
    import uvicorn

    s = get_nova_settings()
    uvicorn.run(app, host="127.0.0.1", port=s.nova_backend_port, reload=False)
