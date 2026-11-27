
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Date,
    ForeignKey,
    Text,
)
from datetime import datetime

from backend.app.database import Base


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)

    invoice_number = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    order_id = Column(
        String,
        ForeignKey("shipping_orders.order_id"),
        unique=True,
        nullable=False,
        index=True
    )

    invoice_date = Column(
        Date,
        nullable=False
    )

    due_date = Column(
        Date,
        nullable=False
    )

    total_amount = Column(
        Float,
        nullable=False,
        default=0.0
    )

    currency = Column(
        String,
        default="INR"
    )

    notes = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)

    invoice_id = Column(
        Integer,
        ForeignKey("invoices.id"),
        nullable=False,
        index=True
    )

    payment_reference = Column(
        String,
        unique=True,
        nullable=False,
        index=True
    )

    amount = Column(
        Float,
        nullable=False
    )

    payment_date = Column(
        DateTime,
        default=datetime.utcnow
    )

    payment_method = Column(
        String,
        default="Bank Transfer"
    )

    payment_status = Column(
        String,
        default="Completed"
    )

    notes = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )
