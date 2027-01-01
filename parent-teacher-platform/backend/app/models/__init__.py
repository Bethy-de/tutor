from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON, BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric,
    String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import EncryptedText
from app.database.session import Base


class Role(str, enum.Enum):
    PARENT = "PARENT"
    TEACHER = "TEACHER"
    ADMIN = "ADMIN"


class RequestStatus(str, enum.Enum):
    PENDING_ADMIN_APPROVAL = "PENDING_ADMIN_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PUBLISHED = "PUBLISHED"


class ApplicationStatus(str, enum.Enum):
    PENDING_ADMIN_APPROVAL = "PENDING_ADMIN_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PAYMENT_PENDING = "PAYMENT_PENDING"
    PAYMENT_SUBMITTED = "PAYMENT_SUBMITTED"
    PAYMENT_VERIFIED = "PAYMENT_VERIFIED"


class JobStatus(str, enum.Enum):
    PENDING = "PENDING"
    PUBLISHED = "PUBLISHED"
    APPLICATION_IN_PROGRESS = "APPLICATION_IN_PROGRESS"
    PAYMENT_PENDING = "PAYMENT_PENDING"
    ASSIGNED = "ASSIGNED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class PaymentStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class NotificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


def enum_col(e, **kw):
    # Stored as VARCHAR with a CHECK constraint, so adding a value is an ordinary migration.
    from sqlalchemy import Enum

    return mapped_column(Enum(e, native_enum=False, length=40, create_constraint=True,
                              name=f"ck_{e.__name__.lower()}"), **kw)


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now())


class User(Timestamped, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[Role] = enum_col(Role, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(100))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    link_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    link_token_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    parent_profile: Mapped[ParentProfile | None] = relationship(back_populates="user")
    teacher_profile: Mapped[TeacherProfile | None] = relationship(back_populates="user")


class ParentProfile(Timestamped, Base):
    __tablename__ = "parent_profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    user: Mapped[User] = relationship(back_populates="parent_profile")


class TeacherProfile(Timestamped, Base):
    __tablename__ = "teacher_profiles"
    __table_args__ = (CheckConstraint("age BETWEEN 18 AND 80", name="ck_teacher_age"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    gender: Mapped[str | None] = mapped_column(String(20))
    age: Mapped[int] = mapped_column(Integer)
    qualification: Mapped[str] = mapped_column(String(120))
    institution: Mapped[str] = mapped_column(String(160))
    field_of_study: Mapped[str] = mapped_column(String(160))
    experience: Mapped[str] = mapped_column(Text)
    subjects: Mapped[str] = mapped_column(String(400))
    residential_area: Mapped[str] = mapped_column(String(160))
    photo_file: Mapped[str | None] = mapped_column(String(100))
    cv_file: Mapped[str | None] = mapped_column(String(100))
    user: Mapped[User] = relationship(back_populates="teacher_profile")


class SubCity(Timestamped, Base):
    __tablename__ = "sub_cities"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    neighborhoods: Mapped[list[Neighborhood]] = relationship(back_populates="sub_city",
                                                             order_by="Neighborhood.name")


class Neighborhood(Timestamped, Base):
    __tablename__ = "neighborhoods"
    __table_args__ = (UniqueConstraint("sub_city_id", "name", name="uq_neighborhood_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    sub_city_id: Mapped[int] = mapped_column(ForeignKey("sub_cities.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    sub_city: Mapped[SubCity] = relationship(back_populates="neighborhoods")


class Job(Timestamped, Base):
    """The publishable tutoring opportunity and its fixed commercial terms."""

    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str | None] = mapped_column(String(20), unique=True)
    status: Mapped[JobStatus] = enum_col(JobStatus, default=JobStatus.PENDING, index=True)
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2), index=True)
    hours_per_day: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    days_per_week: Mapped[int] = mapped_column(Integer)
    weeks: Mapped[int] = mapped_column(Integer)
    commission_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    monthly_payment: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    teacher_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    assigned_application_id: Mapped[int | None] = mapped_column(
        ForeignKey("teacher_applications.id", use_alter=True, name="fk_job_assigned_app"), unique=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    request: Mapped[ParentRequest] = relationship(back_populates="job", uselist=False)
    applications: Mapped[list[TeacherApplication]] = relationship(
        back_populates="job", foreign_keys="TeacherApplication.job_id")


class ParentRequest(Timestamped, Base):
    __tablename__ = "parent_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("parent_profiles.id"), index=True)
    neighborhood_id: Mapped[int] = mapped_column(ForeignKey("neighborhoods.id"), index=True)
    status: Mapped[RequestStatus] = enum_col(RequestStatus, default=RequestStatus.PENDING_ADMIN_APPROVAL,
                                             index=True)
    contact_name: Mapped[str] = mapped_column(String(120))
    contact_phone: Mapped[str] = mapped_column(EncryptedText(255))
    children: Mapped[int] = mapped_column(Integer)
    latitude_enc: Mapped[str] = mapped_column(EncryptedText(255))
    longitude_enc: Mapped[str] = mapped_column(EncryptedText(255))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    idempotency_key: Mapped[str | None] = mapped_column(String(64))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    job: Mapped[Job] = relationship(back_populates="request")
    parent: Mapped[ParentProfile] = relationship()
    neighborhood: Mapped[Neighborhood] = relationship()

    __table_args__ = (UniqueConstraint("parent_id", "idempotency_key", name="uq_request_idem"),)


HOLDING = ("APPROVED", "PAYMENT_PENDING", "PAYMENT_SUBMITTED", "PAYMENT_VERIFIED")


class BankAccount(Timestamped, Base):
    __tablename__ = "bank_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    bank_name: Mapped[str] = mapped_column(String(100))
    holder_name: Mapped[str] = mapped_column(String(120))
    account_number: Mapped[str] = mapped_column(EncryptedText(255))
    instructions: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    __table_args__ = (Index("uq_one_active_bank", "is_active", unique=True,
                            postgresql_where=text("is_active")),)


class TeacherApplication(Timestamped, Base):
    __tablename__ = "teacher_applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teacher_profiles.id"), index=True)
    status: Mapped[ApplicationStatus] = enum_col(
        ApplicationStatus, default=ApplicationStatus.PENDING_ADMIN_APPROVAL, index=True)
    cover_note: Mapped[str | None] = mapped_column(Text)
    info_request: Mapped[str | None] = mapped_column(Text)
    info_response: Mapped[str | None] = mapped_column(Text)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    bank_account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bank_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    job: Mapped[Job] = relationship(back_populates="applications", foreign_keys=[job_id])
    teacher: Mapped[TeacherProfile] = relationship()
    bank_account: Mapped[BankAccount | None] = relationship()
    payments: Mapped[list[PaymentRecord]] = relationship(back_populates="application",
                                                         order_by="PaymentRecord.id")

    __table_args__ = (
        UniqueConstraint("job_id", "teacher_id", name="uq_application_once"),
        # At most one teacher can hold a job at any moment.
        Index("uq_one_holder_per_job", "job_id", unique=True,
              postgresql_where=text("status IN ('%s')" % "','".join(HOLDING))),
    )


class PaymentRecord(Timestamped, Base):
    __tablename__ = "payment_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("teacher_applications.id"), index=True)
    status: Mapped[PaymentStatus] = enum_col(PaymentStatus, default=PaymentStatus.SUBMITTED, index=True)
    hourly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    hours_per_day: Mapped[Decimal] = mapped_column(Numeric(3, 1))
    days_per_week: Mapped[int] = mapped_column(Integer)
    weeks: Mapped[int] = mapped_column(Integer)
    commission_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    monthly_payment: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    expected_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    screenshot_file: Mapped[str] = mapped_column(String(100))
    screenshot_sha256: Mapped[str] = mapped_column(String(64), index=True)
    transaction_ref: Mapped[str | None] = mapped_column(String(80))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(60))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    application: Mapped[TeacherApplication] = relationship(back_populates="payments")

    __table_args__ = (
        Index("uq_one_open_payment", "application_id", unique=True,
              postgresql_where=text("status IN ('SUBMITTED','VERIFIED')")),
        Index("uq_verified_txn_ref", "transaction_ref", unique=True,
              postgresql_where=text("status = 'VERIFIED'")),
    )


class TelegramNotification(Timestamped, Base):
    """Outbox: written in the same transaction as the state change, delivered by the worker."""

    __tablename__ = "telegram_notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    ref_id: Mapped[int] = mapped_column(Integer)
    status: Mapped[NotificationStatus] = enum_col(NotificationStatus, default=NotificationStatus.PENDING,
                                                  index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                      index=True)
    last_error: Mapped[str | None] = mapped_column(String(300))


class TelegramMessage(Timestamped, Base):
    """Messages we may need to edit later, e.g. the public channel post."""

    __tablename__ = "telegram_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(30))
    chat_id: Mapped[str] = mapped_column(String(60))
    message_id: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (UniqueConstraint("job_id", "purpose", name="uq_job_message"),)


class BotSession(Timestamped, Base):
    __tablename__ = "bot_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    telegram_id: Mapped[int] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(60))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("chat_id", "telegram_id", name="uq_bot_session"),)


class ProcessedUpdate(Base):
    __tablename__ = "processed_updates"
    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(60), index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 index=True)


class AdminSetting(Timestamped, Base):
    __tablename__ = "admin_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
