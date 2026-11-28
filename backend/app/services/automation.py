
from datetime import date, datetime
from sqlalchemy.orm import Session

from backend.app.models.order import ShippingOrder
from backend.app.models.finance import Invoice, Payment


def get_automation_alerts(db: Session):
    """Generate shipping, E-Way Bill and invoice alerts."""

    alerts = []
    today = date.today()

    # 1. Delayed shipment alerts
    orders = db.query(ShippingOrder).all()

    for order in orders:
        status = (order.shipment_status or "").strip().lower()

        if status not in {"in transit", "dispatched"}:
            continue

        if not order.expected_delivery:
            continue

        try:
            expected = date.fromisoformat(
                str(order.expected_delivery)[:10]
            )
        except (ValueError, TypeError):
            continue

        if expected < today:
            alerts.append({
                "type": "Delayed Shipment",
                "priority": "High",
                "order_id": order.order_id,
                "customer": order.customer_name,
                "message": (
                    f"Shipment {order.order_id} is overdue. "
                    f"Expected delivery: {expected}"
                )
            })

    # 2. E-Way Bill reminders
    for order in orders:
        status = (order.eway_bill_status or "").strip().lower()

        if (
            order.eway_bill_required
            and status not in {"generated", "completed"}
        ):
            alerts.append({
                "type": "E-Way Bill Reminder",
                "priority": "High",
                "order_id": order.order_id,
                "customer": order.customer_name,
                "message": (
                    f"E-Way Bill is pending for shipment "
                    f"{order.order_id}"
                )
            })

    # 3. Invoice payment reminders
    invoices = db.query(Invoice).all()
    orders_by_id = {
    order.order_id: order
    for order in orders
}

    for invoice in invoices:
        payments = db.query(Payment).filter(
            Payment.invoice_id == invoice.id
        ).all()

        paid_amount = sum(
            float(payment.amount or 0)
            for payment in payments
            if (payment.payment_status or "").strip().lower()
            == "completed"
        )

        outstanding = max(
            0,
            float(invoice.total_amount or 0) - paid_amount
        )

        if outstanding <= 0:
            continue

        related_order = orders_by_id.get(invoice.order_id)
        customer_name = (
            related_order.customer_name
            if related_order else "Unknown Customer"
        )

        due_date = invoice.due_date
        overdue = due_date < today if due_date else False

        alerts.append({
            "type": "Invoice Payment Reminder",
            "priority": "High" if overdue else "Medium",
            "invoice_number": invoice.invoice_number,
            "order_id": invoice.order_id,
           "customer": customer_name,
            "message": (
                f"Invoice {invoice.invoice_number} has outstanding "
                f"amount ₹{outstanding:.2f}. "
                f"Due date: {due_date}"
            )
        })

    return {
        "generated_at": datetime.now().isoformat(),
        "total_alerts": len(alerts),
        "alerts": alerts
    }
