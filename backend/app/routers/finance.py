
from datetime import date, datetime
from secrets import token_hex

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.database import get_db
from backend.app.models.finance import Invoice, Payment
from backend.app.models.order import ShippingOrder
from backend.app.routers.auth import get_current_user


router = APIRouter(
    prefix="/api/finance",
    tags=["Finance Management"]
)


def check_finance_access(current_user):
    if current_user.role not in {"admin", "accounts"}:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to access finance"
        )


class InvoiceCreate(BaseModel):
    order_id: str
    invoice_date: date
    due_date: date
    total_amount: float = Field(gt=0)
    notes: str | None = None


class PaymentCreate(BaseModel):
    invoice_id: int
    amount: float = Field(gt=0)
    payment_method: str = "Bank Transfer"
    notes: str | None = None


@router.post("/invoices")
def create_invoice(
    data: InvoiceCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    check_finance_access(current_user)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == data.order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    existing = db.query(Invoice).filter(
        Invoice.order_id == data.order_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Invoice already exists for this booking"
        )

    if data.due_date < data.invoice_date:
        raise HTTPException(
            status_code=400,
            detail="Due date cannot be before invoice date"
        )

    invoice = Invoice(
        invoice_number=(
            f"SLX-INV-{datetime.now():%Y%m%d}-"
            f"{token_hex(3).upper()}"
        ),
        order_id=data.order_id,
        invoice_date=data.invoice_date,
        due_date=data.due_date,
        total_amount=data.total_amount,
        notes=data.notes
    )

    db.add(invoice)
    db.commit()
    db.refresh(invoice)

    return {
        "message": "Invoice created successfully",
        "invoice_id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "order_id": invoice.order_id,
        "total_amount": invoice.total_amount
    }


@router.get("/invoices")
def get_invoices(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    check_finance_access(current_user)

    invoices = db.query(Invoice).order_by(
        Invoice.created_at.desc()
    ).all()

    results = []

    for invoice in invoices:
        paid_amount = db.query(
            func.coalesce(func.sum(Payment.amount), 0)
        ).filter(
            Payment.invoice_id == invoice.id,
            Payment.payment_status == "Completed"
        ).scalar()

        outstanding = max(
            invoice.total_amount - float(paid_amount or 0),
            0
        )

        if outstanding == 0:
            status = "Paid"
        elif paid_amount and float(paid_amount) > 0:
            status = "Partially Paid"
        elif invoice.due_date < date.today():
            status = "Overdue"
        else:
            status = "Pending"

        results.append({
            "id": invoice.id,
            "invoice_number": invoice.invoice_number,
            "order_id": invoice.order_id,
            "invoice_date": invoice.invoice_date,
            "due_date": invoice.due_date,
            "total_amount": invoice.total_amount,
            "paid_amount": float(paid_amount or 0),
            "outstanding_amount": outstanding,
            "payment_status": status
        })

    return results


@router.post("/payments")
def record_payment(
    data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    check_finance_access(current_user)

    invoice = db.query(Invoice).filter(
        Invoice.id == data.invoice_id
    ).first()

    if not invoice:
        raise HTTPException(
            status_code=404,
            detail="Invoice not found"
        )

    paid_amount = db.query(
        func.coalesce(func.sum(Payment.amount), 0)
    ).filter(
        Payment.invoice_id == invoice.id,
        Payment.payment_status == "Completed"
    ).scalar()

    outstanding = invoice.total_amount - float(paid_amount or 0)

    if data.amount > outstanding:
        raise HTTPException(
            status_code=400,
            detail=f"Payment exceeds outstanding amount: {outstanding}"
        )

    payment = Payment(
        invoice_id=invoice.id,
        payment_reference=(
            f"SLX-PAY-{datetime.now():%Y%m%d}-"
            f"{token_hex(3).upper()}"
        ),
        amount=data.amount,
        payment_method=data.payment_method,
        payment_status="Completed",
        notes=data.notes
    )

    db.add(payment)
    db.commit()
    db.refresh(payment)

    return {
        "message": "Payment recorded successfully",
        "payment_reference": payment.payment_reference,
        "invoice_id": payment.invoice_id,
        "amount": payment.amount
    }


@router.get("/summary")
def get_finance_summary(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    check_finance_access(current_user)

    invoices = db.query(Invoice).all()

    total_invoices = len(invoices)
    total_amount = 0.0
    total_paid = 0.0
    paid_count = 0
    partial_count = 0
    pending_count = 0
    overdue_count = 0

    for invoice in invoices:
        paid = db.query(
            func.coalesce(func.sum(Payment.amount), 0)
        ).filter(
            Payment.invoice_id == invoice.id,
            Payment.payment_status == "Completed"
        ).scalar()

        paid = float(paid or 0)
        outstanding = max(invoice.total_amount - paid, 0)

        total_amount += invoice.total_amount
        total_paid += paid

        if outstanding == 0:
            paid_count += 1
        elif paid > 0:
            partial_count += 1
        elif invoice.due_date < date.today():
            overdue_count += 1
        else:
            pending_count += 1

    return {
        "total_invoices": total_invoices,
        "invoice_amount": round(total_amount, 2),
        "total_paid": round(total_paid, 2),
        "total_outstanding": round(
            max(total_amount - total_paid, 0), 2
        ),
        "paid_invoices": paid_count,
        "partially_paid": partial_count,
        "pending_payments": pending_count,
        "overdue_invoices": overdue_count
    }

