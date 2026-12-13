import logging
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.models.printer import Printer
from app.models.shop import Shop, ShopEmployee, ShopSetting, SubscriptionPlan
from app.models.user import User

logger = logging.getLogger(__name__)


DEFAULT_PLANS = [
    {
        "code": "starter",
        "name": "Starter Shop",
        "description": "Ideal for single-counter xerox and photocopy shops.",
        "monthly_price_inr": Decimal("499.00"),
        "max_printers": 2,
        "max_employees": 2,
        "max_monthly_requests": 2500,
        "features_json": [
            "Unique Shop QR Code & Printable Poster",
            "Windows Desktop App (10/11)",
            "Up to 2 Windows Printers",
            "Real-time WebSocket Queue",
            "Automatic Document Retention Purge",
        ],
    },
    {
        "code": "growth",
        "name": "Growth Centre",
        "description": "Built for high-footfall printing shops and cyber cafes.",
        "monthly_price_inr": Decimal("1299.00"),
        "max_printers": 6,
        "max_employees": 8,
        "max_monthly_requests": 15000,
        "features_json": [
            "Everything in Starter",
            "Up to 6 USB & Network Printers",
            "Role-Based Staff Accounts (Owner/Manager/Operator)",
            "Custom Volume Pricing Rules",
            "CSV & PDF Billing Exports",
        ],
    },
    {
        "code": "institution",
        "name": "Campus & Enterprise",
        "description": "Designed for colleges, universities, and multi-desk office print centres.",
        "monthly_price_inr": Decimal("2999.00"),
        "max_printers": 25,
        "max_employees": 30,
        "max_monthly_requests": 100000,
        "features_json": [
            "Everything in Growth",
            "Up to 25 Printers & Multi-Counter Queue Locking",
            "Dedicated Audit Logs & Custom Retention Policies",
            "ClamAV Malware Scanning Integration",
            "Priority Support & SLA",
        ],
    },
]


def seed_platform_defaults(db: Session, *, create_dev_demo_shop: bool = False) -> None:
    """Idempotently seed subscription plans, platform admin, and optional dev sample shop."""
    settings = get_settings()

    starter_plan = None
    for plan_data in DEFAULT_PLANS:
        existing = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == plan_data["code"]).first()
        if existing is None:
            plan = SubscriptionPlan(**plan_data)
            db.add(plan)
            db.flush()
            existing = plan
        if plan_data["code"] == "starter":
            starter_plan = existing

    # Ensure Platform Admin exists
    admin = db.query(User).filter(User.email == settings.platform_admin_email.lower()).first()
    if admin is None:
        admin = User(
            email=settings.platform_admin_email.lower(),
            full_name=settings.platform_admin_name,
            password_hash=hash_password(settings.platform_admin_password),
            is_active=True,
            is_email_verified=True,
            is_platform_admin=True,
        )
        db.add(admin)
        db.flush()
        logger.info("Seeded Platform Administrator: %s", admin.email)

    if create_dev_demo_shop:
        demo_email = "owner@apexprint.in"
        owner = db.query(User).filter(User.email == demo_email).first()
        if owner is None:
            owner = User(
                email=demo_email,
                full_name="Rajesh Sharma",
                phone="+919876543210",
                password_hash=hash_password("DemoShop123!"),
                is_active=True,
                is_email_verified=True,
                is_platform_admin=False,
            )
            db.add(owner)
            db.flush()

            shop = Shop(
                slug="apex-xerox-pune",
                name="Apex Xerox & Digital Print Centre",
                owner_id=owner.id,
                owner_name="Rajesh Sharma",
                business_email=demo_email,
                mobile_number="+919876543210",
                address="Shop 12, FC Road, Near Fergusson College Gate",
                city="Pune",
                state="Maharashtra",
                pincode="411004",
                is_active=True,
                is_accepting_requests=True,
                status="active",
                onboarding_step=6,
                onboarding_completed=True,
                subscription_plan_id=starter_plan.id if starter_plan else None,
                subscription_status="active",
            )
            db.add(shop)
            db.flush()

            db.add(ShopEmployee(shop_id=shop.id, user_id=owner.id, role="owner", is_active=True))
            db.add(
                ShopSetting(
                    shop_id=shop.id,
                    bw_price_per_page=Decimal("2.00"),
                    color_price_per_page=Decimal("10.00"),
                    duplex_discount_percent=Decimal("10.00"),
                    a3_multiplier=Decimal("2.00"),
                    currency="INR",
                    accepted_file_types=["pdf", "docx", "jpg", "jpeg", "png"],
                    supported_paper_sizes=["A4", "A3", "Letter"],
                    max_upload_size_mb=25,
                    retention_hours=24,
                    delete_after_print=False,
                )
            )
            db.add(
                Printer(
                    shop_id=shop.id,
                    name="Microsoft Print to PDF",
                    system_name="Microsoft Print to PDF",
                    driver_name="Microsoft Print To PDF",
                    port_name="PORTPROMPT:",
                    is_default=True,
                    is_online=True,
                    status_text="Ready",
                    supports_color=True,
                    supports_duplex=False,
                    supported_paper_sizes=["A4", "A3", "Letter", "Legal"],
                    default_paper_size="A4",
                )
            )
            logger.info("Seeded development demo shop: %s (/s/%s)", shop.name, shop.slug)

    db.commit()
