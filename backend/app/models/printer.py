from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Printer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "printers"
    __table_args__ = (
        UniqueConstraint("shop_id", "system_name", name="uq_printer_shop_system_name"),
    )

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    system_name: Mapped[str] = mapped_column(String(255), nullable=False)
    driver_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    port_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_online: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status_text: Mapped[str] = mapped_column(String(120), default="Ready", nullable=False)
    supports_color: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supports_duplex: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    supported_paper_sizes: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["A4"], nullable=False
    )
    default_paper_size: Mapped[str] = mapped_column(String(32), default="A4", nullable=False)
    max_copies: Mapped[int] = mapped_column(Integer, default=99, nullable=False)
    capabilities_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    shop = relationship("Shop", back_populates="printers")
