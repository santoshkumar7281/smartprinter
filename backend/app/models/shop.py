from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


DEFAULT_OPERATING_HOURS: Dict[str, Dict[str, Any]] = {
    "monday": {"open": "09:00", "close": "21:00", "closed": False},
    "tuesday": {"open": "09:00", "close": "21:00", "closed": False},
    "wednesday": {"open": "09:00", "close": "21:00", "closed": False},
    "thursday": {"open": "09:00", "close": "21:00", "closed": False},
    "friday": {"open": "09:00", "close": "21:00", "closed": False},
    "saturday": {"open": "09:00", "close": "21:00", "closed": False},
    "sunday": {"open": "10:00", "close": "18:00", "closed": False},
}


class SubscriptionPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subscription_plans"

    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    monthly_price_inr: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    max_printers: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    max_employees: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    max_monthly_requests: Mapped[int] = mapped_column(Integer, default=2000, nullable=False)
    features_json: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Shop(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "shops"

    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    owner_name: Mapped[str] = mapped_column(String(150), nullable=False)
    business_email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(32), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pincode: Mapped[str] = mapped_column(String(20), nullable=False)
    logo_storage_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_accepting_requests: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)
    onboarding_step: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    subscription_plan_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("subscription_plans.id", ondelete="SET NULL"), nullable=True
    )
    subscription_status: Mapped[str] = mapped_column(String(32), default="trial", nullable=False)
    desktop_last_seen_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    owner = relationship("User", back_populates="owned_shops", foreign_keys=[owner_id])
    subscription_plan = relationship("SubscriptionPlan")
    settings = relationship(
        "ShopSetting", back_populates="shop", uselist=False, cascade="all, delete-orphan"
    )
    employees = relationship("ShopEmployee", back_populates="shop", cascade="all, delete-orphan")
    printers = relationship("Printer", back_populates="shop", cascade="all, delete-orphan")
    pricing_rules = relationship("PricingRule", back_populates="shop", cascade="all, delete-orphan")
    requests = relationship("PrintRequest", back_populates="shop", cascade="all, delete-orphan")


class ShopEmployee(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "shop_employees"
    __table_args__ = (
        UniqueConstraint("shop_id", "user_id", name="uq_shop_employee_shop_user"),
        Index("ix_shop_employees_shop_role", "shop_id", "role"),
    )

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), default="operator", nullable=False)  # owner | manager | operator
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    invited_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    shop = relationship("Shop", back_populates="employees")
    user = relationship("User", back_populates="memberships", foreign_keys=[user_id])


class ShopSetting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "shop_settings"

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    bw_price_per_page: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("2.00"), nullable=False)
    color_price_per_page: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("10.00"), nullable=False)
    duplex_discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    a3_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("2.00"), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)

    accepted_file_types: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["pdf", "docx", "jpg", "jpeg", "png"], nullable=False
    )
    supported_paper_sizes: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["A4", "A3"], nullable=False
    )
    max_upload_size_mb: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    max_files_per_request: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    operating_hours: Mapped[Dict[str, Any]] = mapped_column(
        JSON, default=lambda: dict(DEFAULT_OPERATING_HOURS), nullable=False
    )
    printing_instructions: Mapped[str] = mapped_column(
        Text,
        default="Upload your documents, pick your printing preferences, and show your queue number at the counter.",
        nullable=False,
    )
    delete_after_print: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    notify_sound_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    shop = relationship("Shop", back_populates="settings")


class SupportRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "support_requests"

    shop_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="SET NULL"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", index=True, nullable=False)
    admin_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
