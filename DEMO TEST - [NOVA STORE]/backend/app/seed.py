"""Idempotent synthetic catalogue and sandbox state seeding for NOVA STORE."""

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Product, SandboxState, TelemetryCounters, WorkerHeartbeat

DEMO_PRODUCTS = [
    {
        "sku": "NV-EL-001",
        "slug": "nova-studio-anc-headphones",
        "name": "Nova Studio ANC Headphones",
        "category": "Electronics",
        "price_cents": 24900,
        "stock_quantity": 34,
        "tagline": "Precision acoustic isolation in brushed anodized aluminum.",
        "description": "Demonstration product: Wireless active noise-cancelling studio headphones engineered with 40mm planar drivers and 36-hour battery life.",
        "accent_color": "#18181b",
        "is_featured": True,
    },
    {
        "sku": "NV-EL-002",
        "slug": "nova-air-mechanical-keyboard",
        "name": "Nova Air Low-Profile Keyboard",
        "category": "Electronics",
        "price_cents": 16900,
        "stock_quantity": 28,
        "tagline": "CNC aluminum chassis with tactile silent switches.",
        "description": "Demonstration product: Ultra-slim wireless mechanical keyboard supporting multi-host Bluetooth and USB-C low-latency mode.",
        "accent_color": "#27272a",
        "is_featured": True,
    },
    {
        "sku": "NV-EL-003",
        "slug": "nova-4k-webcam-pro",
        "name": "Nova 4K Desk Camera",
        "category": "Electronics",
        "price_cents": 18900,
        "stock_quantity": 19,
        "tagline": "Dual-pixel optics calibrated for natural studio light.",
        "description": "Demonstration product: Compact 4K USB-C desk camera with magnetic privacy shutter and studio-grade dual microphones.",
        "accent_color": "#3f3f46",
        "is_featured": False,
    },
    {
        "sku": "NV-EL-004",
        "slug": "nova-gan-100w-hub",
        "name": "Nova GaN 100W Power Hub",
        "category": "Electronics",
        "price_cents": 8900,
        "stock_quantity": 42,
        "tagline": "Four-port gallium nitride desktop power delivery.",
        "description": "Demonstration product: Cool-running 100W GaN desktop charger with braided power cable and dynamic load balancing.",
        "accent_color": "#18181b",
        "is_featured": False,
    },
    {
        "sku": "NV-DK-001",
        "slug": "nova-monolith-laptop-stand",
        "name": "Nova Monolith Laptop Stand",
        "category": "Desk accessories",
        "price_cents": 7900,
        "stock_quantity": 40,
        "tagline": "Bead-blasted aluminum elevation with hidden cable channel.",
        "description": "Demonstration product: Ergonomic 16-degree workstation riser machined from recycled solid aluminum.",
        "accent_color": "#52525b",
        "is_featured": True,
    },
    {
        "sku": "NV-DK-002",
        "slug": "nova-merino-desk-mat",
        "name": "Nova Merino Felt Desk Mat",
        "category": "Desk accessories",
        "price_cents": 4900,
        "stock_quantity": 55,
        "tagline": "Warm acoustic wool felt with natural cork backing.",
        "description": "Demonstration product: Minimalist workspace mat that dampens keyboard resonance and frames your desk setup.",
        "accent_color": "#71717a",
        "is_featured": False,
    },
    {
        "sku": "NV-DK-003",
        "slug": "nova-halo-task-light",
        "name": "Nova Halo Monitor Light Bar",
        "category": "Desk accessories",
        "price_cents": 11900,
        "stock_quantity": 22,
        "tagline": "Zero-glare asymmetric illumination for late-night focus.",
        "description": "Demonstration product: Stepless color-temperature monitor light bar with wireless rotary puck controller.",
        "accent_color": "#27272a",
        "is_featured": True,
    },
    {
        "sku": "NV-DK-004",
        "slug": "nova-mag-cable-organizer",
        "name": "Nova Magnetic Cable Block",
        "category": "Desk accessories",
        "price_cents": 3200,
        "stock_quantity": 75,
        "tagline": "Weighted stainless steel anchor for three daily cords.",
        "description": "Demonstration product: Keeps USB-C and MagSafe leads anchored neatly at the edge of your desk.",
        "accent_color": "#3f3f46",
        "is_featured": False,
    },
    {
        "sku": "NV-LF-001",
        "slug": "nova-transit-tech-sleeve",
        "name": "Nova Transit 14\" Sleeve",
        "category": "Lifestyle accessories",
        "price_cents": 6800,
        "stock_quantity": 31,
        "tagline": "Water-repellent ballistic weave with microfiber lining.",
        "description": "Demonstration product: Slim protective laptop sleeve featuring magnetic closure and dedicated charger pocket.",
        "accent_color": "#18181b",
        "is_featured": False,
    },
    {
        "sku": "NV-LF-002",
        "slug": "nova-titanium-travel-tumbler",
        "name": "Nova Titanium Insulated Tumbler",
        "category": "Lifestyle accessories",
        "price_cents": 4400,
        "stock_quantity": 48,
        "tagline": "Double-wall vacuum insulation with zero metallic aftertaste.",
        "description": "Demonstration product: 14oz matte-finish commuter tumbler engineered for leak-free daily carry.",
        "accent_color": "#52525b",
        "is_featured": False,
    },
    {
        "sku": "NV-LF-003",
        "slug": "nova-modular-tech-pouch",
        "name": "Nova Modular Tech Pouch",
        "category": "Lifestyle accessories",
        "price_cents": 5400,
        "stock_quantity": 36,
        "tagline": "Accordion compartments for adapters, SSDs, and cables.",
        "description": "Demonstration product: Clamshell travel organizer that stands upright on airplane trays and cafe tables.",
        "accent_color": "#27272a",
        "is_featured": False,
    },
    {
        "sku": "NV-LF-004",
        "slug": "nova-everyday-sling-pack",
        "name": "Nova Everyday 6L Sling",
        "category": "Lifestyle accessories",
        "price_cents": 9500,
        "stock_quantity": 24,
        "tagline": "Weatherproof daily carry with quick-release buckle.",
        "description": "Demonstration product: Compact crossbody sling tailored for an 11-inch tablet, camera, and essentials.",
        "accent_color": "#3f3f46",
        "is_featured": False,
    },
    {
        "sku": "NV-HM-001",
        "slug": "nova-ambient-air-purifier",
        "name": "Nova Ambient HEPA Purifier",
        "category": "Home products",
        "price_cents": 19900,
        "stock_quantity": 18,
        "tagline": "Whisper-quiet 21dB filtration for studio apartments.",
        "description": "Demonstration product: True HEPA-13 tabletop air purifier with matte ceramic-inspired housing.",
        "accent_color": "#71717a",
        "is_featured": False,
    },
    {
        "sku": "NV-HM-002",
        "slug": "nova-precision-pour-kettle",
        "name": "Nova Precision Pour Kettle",
        "category": "Home products",
        "price_cents": 13500,
        "stock_quantity": 21,
        "tagline": "Degree-accurate PID temperature control in matte black.",
        "description": "Demonstration product: Gooseneck electric kettle with OLED base dial and 60-minute hold timer.",
        "accent_color": "#18181b",
        "is_featured": False,
    },
    {
        "sku": "NV-HM-003",
        "slug": "nova-eink-desk-clock",
        "name": "Nova E-Ink Studio Clock",
        "category": "Home products",
        "price_cents": 6500,
        "stock_quantity": 33,
        "tagline": "Paper-like high-contrast display with ambient sensor.",
        "description": "Demonstration product: Distraction-free desk clock and temperature monitor powered for six months per charge.",
        "accent_color": "#52525b",
        "is_featured": False,
    },
    {
        "sku": "NV-HM-004",
        "slug": "nova-architect-valet-tray",
        "name": "Nova Walnut & Steel Valet Tray",
        "category": "Home products",
        "price_cents": 5900,
        "stock_quantity": 29,
        "tagline": "Oiled American walnut paired with powder-coated steel.",
        "description": "Demonstration product: Entryway and nightstand catchall tray for keys, watch, and earbuds.",
        "accent_color": "#3f3f46",
        "is_featured": False,
    },
]


def seed_nova_store(db: Session) -> dict[str, int]:
    inserted = 0
    for item in DEMO_PRODUCTS:
        existing = db.scalar(select(Product).where(Product.sku == item["sku"]))
        if existing is None:
            db.add(Product(**item, is_demo_data=True))
            inserted += 1

    if db.get(SandboxState, 1) is None:
        db.add(SandboxState(id=1))
    if db.get(TelemetryCounters, 1) is None:
        db.add(TelemetryCounters(id=1))
    if db.get(WorkerHeartbeat, 1) is None:
        db.add(
            WorkerHeartbeat(
                id=1,
                worker_id="nova-worker-1",
                status="healthy",
                last_heartbeat_at=datetime.now(timezone.utc),
            )
        )
    db.commit()
    return {"products_inserted": inserted, "total_catalogue": len(DEMO_PRODUCTS)}
