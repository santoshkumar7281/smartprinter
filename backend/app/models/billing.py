from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PricingRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pricing_rules"
    __table_args__ = (Index("ix_pricing_rules_shop_active", "shop_id", "is_active"),)

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    paper_size: Mapped[str] = mapped_column(String(32), default="A4", nullable=False)
    color_mode: Mapped[str] = mapped_column(String(16), default="bw", nullable=False)  # bw | color
    sides: Mapped[str] = mapped_column(String(16), default="single", nullable=False)  # single | double
    min_pages: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_pages: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    price_per_page: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    shop = relationship("Shop", back_populates="pricing_rules")


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (Index("ix_payments_shop_status_created", "shop_id", "status", "created_at"),)

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    request_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("print_requests.id", ondelete="CASCADE"), index=True, nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    method: Mapped[str] = mapped_column(
        String(32), default="cash", nullable=False
    )  # cash | upi_manual | card_manual | unpaid | external_gateway
    status: Mapped[str] = mapped_column(
        String(32), default="pending", index=True, nullable=False
    )  # pending | paid | refunded | waived
    reference_code: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    recorded_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    request = relationship("PrintRequest", back_populates="payments")
