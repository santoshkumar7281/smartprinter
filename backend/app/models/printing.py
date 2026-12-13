from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    BigInteger,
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

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class RequestStatus:
    UPLOADED = "UPLOADED"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    APPROVED = "APPROVED"
    PRINTING = "PRINTING"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"

    ALL = {
        UPLOADED,
        WAITING_APPROVAL,
        APPROVED,
        PRINTING,
        COMPLETED,
        REJECTED,
        CANCELLED,
        FAILED,
    }
    ACTIVE = {UPLOADED, WAITING_APPROVAL, APPROVED, PRINTING}
    TERMINAL = {COMPLETED, REJECTED, CANCELLED}


class SpoolerStatus:
    SUBMITTED = "SUBMITTED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    STATUS_UNKNOWN = "STATUS_UNKNOWN"
    CANCELLED = "CANCELLED"

    ALL = {SUBMITTED, PROCESSING, COMPLETED, FAILED, STATUS_UNKNOWN, CANCELLED}


class Customer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customers"

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    session_fingerprint: Mapped[Optional[str]] = mapped_column(String(128), index=True, nullable=True)

    requests = relationship("PrintRequest", back_populates="customer")


class PrintRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "print_requests"
    __table_args__ = (
        UniqueConstraint("shop_id", "queue_number", name="uq_print_request_shop_queue_number"),
        Index("ix_print_requests_shop_status_created", "shop_id", "status", "created_at"),
    )

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), index=True, nullable=True
    )
    printer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("printers.id", ondelete="SET NULL"), nullable=True
    )

    queue_number: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    tracking_token: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=RequestStatus.WAITING_APPROVAL, index=True, nullable=False
    )

    customer_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    total_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bw_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    color_pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_copies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    final_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)

    locked_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    retention_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    documents_purged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    shop = relationship("Shop", back_populates="requests")
    customer = relationship("Customer", back_populates="requests")
    printer = relationship("Printer")
    documents = relationship(
        "PrintDocument", back_populates="request", cascade="all, delete-orphan", order_by="PrintDocument.created_at"
    )
    jobs = relationship(
        "PrintJob", back_populates="request", cascade="all, delete-orphan", order_by="PrintJob.created_at"
    )
    queue_entry = relationship(
        "QueueEntry", back_populates="request", uselist=False, cascade="all, delete-orphan"
    )
    payments = relationship("Payment", back_populates="request", cascade="all, delete-orphan")


class PrintDocument(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "print_documents"
    __table_args__ = (Index("ix_print_documents_shop_request", "shop_id", "request_id"),)

    request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("print_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    copies: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    color_mode: Mapped[str] = mapped_column(String(16), default="bw", nullable=False)  # bw | color
    sides: Mapped[str] = mapped_column(String(16), default="single", nullable=False)  # single | double
    paper_size: Mapped[str] = mapped_column(String(32), default="A4", nullable=False)
    page_range: Mapped[str] = mapped_column(String(120), default="all", nullable=False)
    selected_page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    orientation: Mapped[str] = mapped_column(String(16), default="portrait", nullable=False)  # portrait | landscape

    unit_price_per_page: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)

    malware_scan_status: Mapped[str] = mapped_column(String(32), default="skipped", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    request = relationship("PrintRequest", back_populates="documents")


class PrintJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "print_jobs"
    __table_args__ = (Index("ix_print_jobs_shop_request", "shop_id", "request_id"),)

    request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("print_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("print_documents.id", ondelete="CASCADE"), nullable=True
    )
    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    printer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("printers.id", ondelete="SET NULL"), nullable=True
    )
    printer_system_name: Mapped[str] = mapped_column(String(255), nullable=False)
    windows_spooler_job_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    spooler_status: Mapped[str] = mapped_column(
        String(32), default=SpoolerStatus.SUBMITTED, index=True, nullable=False
    )
    raw_spooler_state: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    capability_warnings: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    submitted_by_user_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    request = relationship("PrintRequest", back_populates="jobs")


class QueueEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "queue_entries"
    __table_args__ = (
        UniqueConstraint("shop_id", "queue_year", "sequence_number", name="uq_queue_shop_year_seq"),
        Index("ix_queue_entries_shop_state_seq", "shop_id", "state", "sequence_number"),
    )

    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True, nullable=False
    )
    request_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("print_requests.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    queue_year: Mapped[int] = mapped_column(Integer, nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    queue_number: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    state: Mapped[str] = mapped_column(String(32), default="QUEUED", index=True, nullable=False)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    request = relationship("PrintRequest", back_populates="queue_entry")
