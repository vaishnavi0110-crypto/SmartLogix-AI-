import logging
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models.order import ShippingOrder, ImportDocument, ProofOfDelivery
from backend.app.models.rate import ShippingRate
from backend.app.models.finance import Invoice, Payment
from backend.app.models.user import UserAccount
from backend.app.security import decode_access_token
from backend.app.routers.rates import (
    SERVICE_RATES,
    MATERIAL_MULTIPLIERS,
    PAYMENT_MULTIPLIERS,
)

logger = logging.getLogger("smartlogix.support")

router = APIRouter(prefix="/api/support", tags=["AI Customer Support"])
bearer_scheme = HTTPBearer(auto_error=False)
IST = ZoneInfo("Asia/Kolkata")


# ---------------------------------------------------------------------
# COMMON HELPERS / AUTH
# ---------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = "default"
    stream: bool = False


def response(reply, source="SMARTLOGIX"):
    return {"reply": str(reply), "source": source}


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "").lower().strip())


def normalize_key(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def contains_any(text, phrases):
    text = normalize_text(text)
    return any(
        re.search(
            r"(?<!\w)" + re.escape(p.lower()) + r"(?!\w)",
            text,
        )
        for p in phrases
    )


def money(value):
    return f"₹{float(value or 0):,.2f}"


def safe_text(value, default="Not available"):
    value = str(value or "").strip()
    return value or default


def get_ist_now():
    return datetime.now(IST)


def as_date(value):
    if value is None:
        return None

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def as_utc_naive(value):
    if value is None:
        return None

    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime.combine(value, datetime.min.time())

    if not isinstance(value, datetime):
        try:
            value = datetime.fromisoformat(str(value))
        except (TypeError, ValueError):
            return None

    if value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    return value


def get_optional_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    if credentials is None:
        return None

    try:
        payload = decode_access_token(credentials.credentials)
        username = payload.get("sub")

        if not username:
            raise HTTPException(
                status_code=401,
                detail="Invalid login token",
            )

        user = (
            db.query(UserAccount)
            .filter(UserAccount.username == username)
            .first()
        )

        if not user or not user.is_active:
            raise HTTPException(
                status_code=401,
                detail="User account is inactive or unavailable",
            )

        if payload.get("pwd") != user.hashed_password:
            raise HTTPException(
                status_code=401,
                detail="Session expired. Please login again.",
            )

        return user

    except HTTPException:
        raise

    except Exception:
        logger.exception("Authentication failed")
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired login token",
        )


def extract_order_id(message):
    match = re.search(
        r"\bSLX-\d{8}-\d{4}\b",
        message or "",
        re.I,
    )
    return match.group(0).upper() if match else None


def extract_invoice_number(message):
    match = re.search(
        r"\bSLX-INV-\d{8}-[A-Z0-9]+\b",
        message or "",
        re.I,
    )
    return match.group(0).upper() if match else None


def get_order_by_id(db, order_id):
    return (
        db.query(ShippingOrder)
        .filter(ShippingOrder.order_id == order_id)
        .first()
    )



def customer_name_from_question(message):
    text = (message or "").strip().rstrip(" ?.!")

    patterns = [
        r"(?:customer\s+details|customer\s+information|customer\s+profile)\s+(?:for|of)\s+(.+)$",
        r"(?:details|information|profile)\s+(?:for|of)\s+(?:customer\s+)?(.+)$",
        r"(?:show|get|find)\s+(?:all\s+)?shipments?\s+(?:for|of|from)\s+(?:the\s+)?customer\s+(.+)$",
        r"(?:show|get|find)\s+(?:all\s+)?(?:shipments?|orders?|bookings?)\s+(?:for|of)\s+(.+)$",
        r"(?:revenue|freight revenue|outstanding amount)\s+(?:for|of)\s+(?:customer\s+)?(.+)$",
        r"(?:show|get|find|what is|calculate)?\s*(?:the\s+)?(?:total\s+)?(?:freight\s+)?revenue\s+from\s+(?:customer\s+)?(.+)$",
        r"how many\s+(?:bookings|shipments|orders)\s+(?:does|do)\s+(.+?)\s+have$",
        r"(?:show|list|get|find)\s+(?:all\s+)?(?:shipments?|orders?|bookings?)\s+(?:for|of|from)\s+(.+)$",
    ]

    invalid_names = {
        "a customer", "the customer", "customer",
        "a particular customer", "particular customer",
        "specific customer", "all customers", "details",
        "information", "profile",
    }

    for pattern in patterns:
        match = re.search(pattern, text, re.I)

        if match:
            name = match.group(1).strip(" \t?!.")
            name = re.sub(
                r"^(?:the\s+)?customer\s+",
                "",
                name,
                flags=re.I,
            )
            name = name.strip()

            if name and name.lower() not in invalid_names:
                return name

    return None

    
def route_cities_from_question(message):
    text = re.sub(r"[?.!,]", "", (message or "").strip())
    text = re.sub(r"\s+", " ", text).strip()

    patterns = [
        r"\bhow many\s+(?:shipments?|orders?|bookings?)\s+are there\s+between\s+(.+?)\s+and\s+(.+)$",
        r"\b(?:how many|show|find|get|list)?\s*(?:shipments?|orders?|bookings?)(?:\s+are\s+there)?\s+from\s+(.+?)\s+to\s+(.+)$",
        r"\bfrom\s+(.+?)\s+to\s+(.+?)\s+(?:shipments?|orders?|bookings?)$",
        r"\bbetween\s+(.+?)\s+and\s+(.+?)\s+(?:shipments?|orders?|bookings?)?$",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.I)

        if match:
            origin = match.group(1).strip(" ,")
            destination = match.group(2).strip(" ,")

            origin = re.sub(
                r"^(?:the\s+)?",
                "",
                origin,
                flags=re.I,
            )
            destination = re.sub(
                r"^(?:the\s+)?",
                "",
                destination,
                flags=re.I,
            )

            if origin and destination:
                return origin, destination

    return None, None


# ---------------------------------------------------------------------
# INTENT DETECTION
# ---------------------------------------------------------------------

INTENTS = {
        "total_orders": [
        "total orders", "total shipments", "all orders", "all shipments",
        "total bookings", "total shipment bookings",
        "show total shipment bookings",
        "how many bookings", "booking count",
        "number of orders", "number of shipments", "order count",
        "shipment count", "how many orders", "how many shipments",
        "show total orders", "show total shipments",
    ],

    "customer_details": [
        "customer details", "customer information", "customer profile",
        "details for customer",
    ],
    "customer_shipments": [
        "all shipments from customer", "all shipments for customer",
        "show shipments for", "show shipments of", "shipments for customer",
        "orders for customer", "bookings for customer",
    ],
    "customer_outstanding": [
        "customers with highest outstanding",
        "customer highest outstanding",
        "highest outstanding amount customer",
        "outstanding amount by customer",
        "customer wise outstanding",
        "customer-wise outstanding",
        "customers outstanding amount",
    ],
    "customer_revenue": [
        "customer-wise freight revenue",
        "customer wise freight revenue",
        "freight revenue by customer",
        "customer revenue",
        "revenue by customer",
        "customer-wise revenue",
    ],
    "top_customer": [
        "top customer by revenue",
        "highest revenue customer",
        "customer with highest revenue",
        "best customer by revenue",
        "which customer has the highest revenue",
        "which customer generates the most revenue",
    ],
    "top_customer_orders": [
        "top customers by shipment count",
        "top customers by order count",
        "top customer by orders",
        "most orders customer",
        "customer with most orders",
        "which customer has the most orders",
        "highest number of orders customer",
        "customer with highest shipment count",
    ],
    "multiple_bookings": [
        "customers with multiple bookings",
        "customers with multiple shipments",
        "customers having multiple bookings",
        "repeat customers",
        "repeat booking customers",
        "customers who booked more than once",
    ],
    "top_destinations": [
        "top five destinations", "top 5 destinations", "top destinations",
        "most popular destinations", "highest shipment destinations",
        "destinations with most shipments", "top shipping destinations",
    ],
    "top_route": [
        "routes with most shipments", "route with most shipments",
        "top route", "popular route", "most used route",
        "busiest route", "highest shipment route",
    ],
    "route_search": [
        "shipments from", "orders from", "shipments between",
        "orders between", "route shipments",
        "how many shipments are there from",
        "how many shipments from",
    ],
    "latest_booking": [
        "latest booking", "show latest booking",
        "last booking details", "most recent booking details",
    ],
    "recent_orders": [
        "recent orders", "latest orders", "latest shipments",
        "recent shipments", "show latest orders", "recent bookings",
        "last bookings", "latest five bookings", "latest 5 bookings",
    ],
    "booking_details": [
        "shipment details by booking id", "booking details",
        "details by booking id", "details of booking", "shipment details",
    ],
    "status_comparison": [
        "compare shipment statuses", "compare shipment status",
        "compare statuses", "status comparison",
        "compare all shipment statuses",
    ],
    "monthly_performance": [
        "monthly shipment performance", "monthly performance",
        "month wise shipment performance", "monthly shipment analysis",
        "shipment performance by month", "monthly booking performance",
    ],
    "retention": [
        "customer retention", "customer retention info",
        "retention information", "repeat customer percentage",
        "customer repeat rate", "customer loyalty",
    ],
    "invoice_collection": [
        "invoice collection performance", "collection performance",
        "payment collection performance", "invoice collection report",
        "collection efficiency",
    ],
    "pending_eway": [
        "pending eway bills", "pending e-way bills",
        "eway bills pending", "e-way bills pending",
        "pending eway bill details", "eway bill not generated",
        "e-way bill not generated",
    ],
     
        "eway_summary": [
        "generated eway bills", "generated e-way bills",
        "show generated eway bills", "list generated eway bills",
        "eway bill summary", "e-way bill summary",
        "how many eway bills", "how many e-way bills have been generated",
        "list generated e-way bill details",
        "show generated e-way bill details",
        "generated e-way bill details",
    ],
    "documentation": [
        "incomplete documentation", "incomplete documents",
        "missing documents", "missing documentation",
        "documentation pending", "document verification pending",
        "shipments without documents",
        "show incomplete shipment documentation",
        "incomplete shipment documentation",
    ],
    "operational_summary": [
        "operational performance summary", "operations performance",
        "operational summary", "logistics performance summary",
        "overall operational performance", "operations summary",
        "complete global shipping summary", "global shipping summary",
    ],
    "highest_freight": [
        "highest freight-value shipment", "highest freight value shipment",
        "highest freight shipment", "most expensive shipment",
        "shipment with highest freight", "maximum freight shipment",
    ],
    "shipping_type_frequency": [
        "most frequently used shipping type", "most frequent shipping type",
        "most used shipping type", "most popular shipping type",
        "frequently used shipping type",
    ],
    "revenue_by_shipping_type": [
        "revenue by shipping type", "revenue by shipment type",
        "shipping type revenue", "shipping-type-wise revenue",
        "freight revenue by shipping type",
    ],
    "average_freight_service": [
        "average freight by service type", "average freight per service",
        "average rate by service type", "service-wise average freight",
        "average shipping cost by service",
    ],
    "rate_comparison": [
        "compare active and inactive rates", "active and inactive rates",
        "active versus inactive rates", "active vs inactive rates",
        "rate status comparison", "compare rate status",
    ],
    "service_breakdown": [
    "total shipments by shipping type",
    "shipments by shipping type",
    "shipping type breakdown",
    "shipping type summary",
    "shipment count by shipping type",
],
"service_type_breakdown": [
    "shipments by service type",
    "service type breakdown",
    "service wise shipments",
    "service type summary",
    "service type count",
    "how many air shipments",
    "how many road shipments",
    "how many train shipments",
    "active shipping rate count by service type",
"shipping rate count by service type",
],

    "staff_count": [
        "total staff", "staff members", "how many staff",
        "number of staff", "total employees", "staff count",
        "employee count", "how many employees", "staff role distribution",
        "distribution of staff roles", "staff by role", "employees by role",
    ],
    "rate_summary": [
        "shipping rate summary", "rate summary",
        "summary of shipping rates", "shipping rates summary",
        "shipping rate overview", "rate overview",
    ],
    "active_rates": [
        "active shipping rates", "how many active rates",
        "number of active rates",
    ],
    "total_rates": [
        "total rates", "how many rates", "number of rates",
        "shipping rate count", "all available shipping rates",
        "show available shipping rates", "list shipping rates",
        "show all rates",
    ],
    "average_transit": [
        "average transit days", "average delivery days",
        "average transit", "average shipping days",
    ],
    "invoice_count": [
        "how many invoices", "total invoices",
        "invoice count", "number of invoices",
    ],
    "paid_invoices": [
        "how many invoices paid", "paid invoices",
        "total paid invoices", "number of paid invoices",
        "invoices completed",
    ],
    "partial_invoices": [
        "partially paid invoices", "partial payments",
        "partially paid", "how many partially paid invoices",
        "count partially paid invoices",
    ],
    "pending_invoices": [
        "pending invoices", "unpaid invoices",
        "how many unpaid invoices", "pending payments",
        "payment pending count",
    ],
    "overdue_invoices": [
        "overdue invoices", "overdue payments",
        "how many overdue invoices",
    ],
    "payment_summary": [
        "payment summary", "invoice payment summary",
        "payment status summary", "billing status summary",
        "invoice summary",
    ],
    "total_paid_amount": [
        "total paid amount", "total amount received",
        "money received", "payments received",
        "total payments received",
    ],
    "outstanding_amount": [
        "total outstanding", "total outstanding invoice amount",
        "outstanding invoice amount", "outstanding amount",
        "amount pending", "money pending", "unpaid amount",
        "outstanding payment details",
        "detailed outstanding payment information",
        "detailed outstanding payments",
        "outstanding payment information",
        "outstanding invoice details",
        "show outstanding payment details",
        "list outstanding payments",
    ],
    "total_invoice_amount": [
        "total invoice amount", "invoice value",
        "total billing amount", "total billed amount",
    ],
    "revenue": [
        "total revenue", "freight revenue", "total freight revenue",
        "total sales", "how much revenue", "revenue generated",
    ],
    "average_freight": [
        "average freight", "average order value",
        "average shipment value", "average shipment cost",
        "average freight price", "what is the average shipment value",
    ],
    "customers": [
        "how many customers", "total customers", "unique customers",
        "customer count", "number of customers", "total clients",
        "how many clients", "client count",
    ],
    "today_customers": [
        "customers today", "today customers",
        "how many customers today", "clients today",
    ],
    "list_customer_names": [
        "list customer names", "show customer names",
        "list all customers", "show all customers",
        "customer list", "which customers have booked",
        "show clients", "list clients", "client names",
        "list all unique customer names",
        "show all unique customer names", "unique customer names",
    ],
    "today": [
        "orders today", "today orders", "today shipments",
        "bookings today", "how many orders today",
        "booked today", "how many shipments were booked today",
    ],
    "yesterday": [
        "orders yesterday", "yesterday orders",
        "yesterday shipments", "bookings yesterday",
        "how many orders yesterday",
        "how many shipments were booked yesterday",
        "shipments booked yesterday",
    ],
    "this_month": [
        "orders this month", "this month orders",
        "how many orders this month", "bookings this month",
        "monthly orders", "current month bookings",
        "how many shipments were booked this month",
        "shipments booked this month",
    ],
    "last_7_days": [
        "last 7 days", "last seven days", "last week",
        "weekly orders", "orders last week",
        "shipments from the last seven days",
    ],
    "last_30_days": [
        "last 30 days", "last thirty days",
        "past 30 days", "orders last month",
        "shipments from the last 30 days",
    ],
    "delivered": [
        "delivered orders", "delivered shipments",
        "how many delivered", "how many orders are delivered",
        "how many shipments are delivered", "total delivered",
    ],
    "transit": [
        "in transit", "transit orders", "transit shipments",
        "orders on the way", "currently shipping",
        "how many shipments are currently in transit",
    ],
    "delayed": [
        "delayed shipments", "delayed orders", "late shipments",
        "overdue shipments", "delayed delivery shipments",
        "how many shipments are delayed",
        "how many delayed shipments",
    ],
    "cancelled": [
        "cancelled orders", "canceled orders",
        "cancelled shipments", "canceled shipments",
        "how many shipments are cancelled",
        "how many shipments are canceled",
    ],
    "pending": [
        "pending orders", "pending shipments",
        "processing orders", "awaiting dispatch",
        "booking confirmed count",
    ],
    "status_summary": [
        "status summary", "status breakdown",
        "shipment status summary", "order status summary",
        "all shipment statuses",
    ],
    "origin": [
        "origin wise", "origin breakdown",
        "orders by origin", "origin wise orders", "from which city",
    ],
    "destination": [
        "destination wise", "destination breakdown",
        "orders by destination", "destination wise orders",
    ],
}


def classify_intents(message):
    text = normalize_text(message)

    if (
        re.search(r"\bwhich customer\b", text)
        and re.search(r"\b(highest|most|maximum)\b", text)
        and re.search(r"\b(revenue|freight|sales)\b", text)
    ):
        return ["top_customer"]

    patterns = [
        (
            "customer_revenue",
            r"which customer.*(highest|most|maximum).*(revenue|freight)|customer.*(highest|most).*(revenue|sales)|customer[ -]?wise.*revenue|revenue.*by customer|freight revenue.*customer|(?:show|get|find|what is|calculate).*?(?:total )?(?:freight )?revenue from",
        ),
        (
            "customer_outstanding",
            r"customers?.*(highest|most).*(outstanding|due)|outstanding.*(customer|client).*details|outstanding.*by customer",
        ),
        (
            "top_customer_orders",
            r"customer.*(highest|maximum|most).*(shipment|booking|order)|which customer.*(most|maximum|highest).*(shipment|booking|order)|top customers?.*(shipment|booking|order)",
        ),
        (
            "customer_details",
            r"(customer|client).*(details|profile|information)|(details|profile|information).*(customer|client)",
        ),
                     (
            "route_search",
            r"(shipments?|orders?|bookings?).*(from .+ to .+|between .+ and .+)|from .+ to .+.*(shipments?|orders?|bookings?)",
        ),
        (
            "customer_shipments",
            r"(all )?(shipments|orders|bookings).*(for|of)\s+(the\s+)?(customer\s+)?[a-z0-9]|how many (bookings|shipments|orders).*(for|does|from)|(?:bookings|shipments|orders)\s+does\s+.+\s+have",
        ),
        (
            "top_route",
            r"routes?.*(most|highest).*(shipment|booking|order)|most frequently used route|route.*most shipments",
        ),
        (
            "top_destinations",
            r"top\s*\d*\s*destinations?|most popular destinations?|highest shipment destinations?",
        ),
        ("delayed", r"how many.*delayed|delayed delivery shipments|delayed shipments|overdue shipments"),
        ("cancelled", r"how many.*cancelled|cancelled shipments|canceled shipments"),
        ("delivered", r"how many.*delivered|delivered shipments"),
        ("transit", r"how many.*in transit|shipments.*in transit"),
        ("pending", r"how many.*pending shipments|pending shipments"),
        ("yesterday", r"shipments?.*(booked|created).*yesterday|how many shipments.*yesterday|yesterday.*bookings?"),
        ("this_month", r"shipments?.*(booked|created).*this month|how many shipments.*this month|this month.*bookings?"),
        ("last_7_days", r"last seven days|last 7 days|past seven days|past 7 days"),
        ("last_30_days", r"last thirty days|last 30 days|past thirty days|past 30 days"),
        ("today", r"how many shipments.*today|shipments?.*(booked|created).*today|today's bookings"),
        ("shipping_type_frequency", r"most frequently used shipping type|most used shipping type|popular shipping type|which shipping type.*(frequently|often|most)"),
        ("revenue_by_shipping_type", r"revenue.*shipping type|shipping type.*revenue"),
        ("average_freight_service", r"average freight.*service type|average.*freight.*by service"),
        ("service_type_breakdown", r"active shipping rate count by service type|shipping rate count by service type|shipments?.*by service type|service type.*(breakdown|summary|count)|service wise shipments|how many (air|road|train) shipments"),
        ("service_breakdown", r"total shipments.*shipping type|shipments.*by shipping type|shipping type.*shipment count"),
        ("highest_freight", r"highest freight|maximum freight|shipment.*highest.*freight"),
        ("outstanding_amount", r"(?:detailed|show|get|list|display).*outstanding.*(?:payment|payments|invoice|invoices|information|details)|outstanding.*(?:payment|payments|invoice|invoices).*(?:details|information)"),
        ("invoice_collection", r"invoice collection performance|invoice collection|collection performance"),
        ("partial_invoices", r"partially paid invoices|partial payment invoices"),
        ("total_paid_amount", r"total paid amount|total payment amount received"),
        ("total_invoice_amount", r"total invoice amount|total invoiced amount"),
        ("invoice_count", r"how many invoices|total invoices"),
        ("retention", r"customer retention|retention information|repeat customer percentage|customer repeat rate|customer loyalty"),
        ("staff_count", r"staff role distribution|distribution of staff roles|staff by role|employees by role|how many staff"),
        ("pending_eway", r"pending e[ -]?way bills?|e[ -]?way bills?.*pending"),
("eway_summary", r"(generated|show|list|how many|total|summary).*e[ -]?way bills?|e[ -]?way bills?.*(generated|summary|details|count)"),
("rate_comparison", r"compare.*active.*inactive.*rates?|active and inactive rates?|active vs inactive rates?"),
("documentation", r"incomplete documentation|missing documents|documentation.*incomplete"),
("status_comparison", r"compare.*shipment statuses?|shipment status comparison"),
        ("monthly_performance", r"monthly shipment performance|monthly booking performance|monthly shipments?|month wise shipments?"),
        ("latest_booking", r"latest booking|last booking|most recent booking"),
        ("recent_orders", r"recent shipments|recent bookings|latest (five|5) bookings|last (five|5) bookings"),
        ("booking_details", r"shipment details.*booking|booking details|details.*booking id"),
        ("operational_summary", r"operational performance summary|operational summary|complete global shipping summary|global shipping summary"),
    ]

    for intent, pattern in patterns:
        if re.search(pattern, text):
            if intent == "route_search" and any(
                word in text for word in ("customer", "client")
            ):
                continue
            return [intent]

    priority = [
        "customer_outstanding",
        "customer_revenue",
        "customer_details",
        "customer_shipments",
        "top_customer_orders",
        "multiple_bookings",
        "top_customer",
        "top_destinations",
        "top_route",
        "route_search",
        "latest_booking",
        "recent_orders",
        "booking_details",
        "status_comparison",
        "monthly_performance",
        "retention",
        "invoice_collection",
        "pending_eway",
        "eway_summary",
        "documentation",
        "operational_summary",
        "highest_freight",
        "shipping_type_frequency",
        "revenue_by_shipping_type",
        "average_freight_service",
        "rate_comparison",
        "service_breakdown",
        "staff_count",
        "rate_summary",
        "active_rates",
        "total_rates",
        "average_transit",
        "invoice_count",
        "partial_invoices",
        "overdue_invoices",
        "pending_invoices",
        "paid_invoices",
        "payment_summary",
        "total_paid_amount",
        "outstanding_amount",
        "total_invoice_amount",
        "today_customers",
        "list_customer_names",
        "today",
        "yesterday",
        "this_month",
        "last_7_days",
        "last_30_days",
        "delayed",
        "delivered",
        "transit",
        "cancelled",
        "pending",
        "average_freight",
        "customers",
        "revenue",
        "origin",
        "destination",
        "status_summary",
        "total_orders",
    ]

    for intent in priority:
        if contains_any(text, INTENTS.get(intent, [])):
            return [intent]

    if (
        re.search(r"\b(how many|total number of|count of)\b", text)
        and re.search(r"\b(shipments?|orders?|bookings?)\b", text)
    ):
        return ["total_orders"]

    return []


# ---------------------------------------------------------------------
# INVOICE HELPERS
# ---------------------------------------------------------------------

def get_invoice_status(db, invoice):
    paid = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(
            Payment.invoice_id == invoice.id,
            func.lower(func.trim(Payment.payment_status)).in_(
                ["completed", "success", "successful"]
            ),
        )
        .scalar()
    )

    paid = float(paid or 0)
    total = float(invoice.total_amount or 0)
    outstanding = max(total - paid, 0)
    due = as_date(invoice.due_date)

    if outstanding <= 0:
        status = "Paid"
    elif paid > 0:
        status = "Partially Paid"
    elif due and due < get_ist_now().date():
        status = "Overdue"
    else:
        status = "Pending"

    return {
        "status": status,
        "paid_amount": paid,
        "outstanding": outstanding,
        "total_amount": total,
    }


def get_invoice_status_answer(db, message):
    invoice_number = extract_invoice_number(message)
    order_id = extract_order_id(message)
    invoice = None

    if invoice_number:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.invoice_number == invoice_number)
            .first()
        )
    elif order_id:
        invoice = (
            db.query(Invoice)
            .filter(Invoice.order_id == order_id)
            .first()
        )

    if not invoice:
        return (
            "No invoice record was found. Please provide a valid "
            "invoice number or booking ID."
        )

    info = get_invoice_status(db, invoice)

    return (
        f"Invoice Number: {invoice.invoice_number}\n"
        f"Booking ID: {invoice.order_id}\n"
        f"Total Amount: {money(info['total_amount'])}\n"
        f"Paid Amount: {money(info['paid_amount'])}\n"
        f"Outstanding: {money(info['outstanding'])}\n"
        f"Payment Status: {info['status']}"
    )


def is_payment_status_question(text):
    return contains_any(
        text,
        [
            "payment status", "paid or not", "paid or unpaid",
            "payment completed", "payment done", "payment pending",
            "invoice status", "is invoice paid", "is booking paid",
            "booking payment", "has payment been made",
            "payment for booking", "payment for invoice",
        ],
    )


# ---------------------------------------------------------------------
# DATABASE SNAPSHOT
# ---------------------------------------------------------------------

def get_database_data(db):
    orders = db.query(ShippingOrder).all()
    rates = db.query(ShippingRate).all()
    invoices = db.query(Invoice).all()
    payments = db.query(Payment).all()

    staff = (
        db.query(UserAccount)
        .filter(func.lower(UserAccount.role) != "customer")
        .all()
    )

    try:
        import_documents = db.query(ImportDocument).all()
    except Exception:
        logger.exception("Could not read import_documents")
        import_documents = []

    try:
        pod_records = db.query(ProofOfDelivery).all()
    except Exception:
        logger.exception("Could not read proof_of_deliveries")
        pod_records = []

    now = get_ist_now()
    today = now.date()

    today_start = now.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    tomorrow_start = today_start + timedelta(days=1)

    today_utc = today_start.astimezone(timezone.utc).replace(tzinfo=None)
    tomorrow_utc = tomorrow_start.astimezone(timezone.utc).replace(tzinfo=None)
    yesterday_utc = today_utc - timedelta(days=1)

    month_start_utc = (
        today_start.replace(day=1)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    def in_range(order, start, end=None):
        value = as_utc_naive(order.booking_date)
        return bool(
            value
            and value >= start
            and (end is None or value < end)
        )

    today_orders = [
        o for o in orders
        if in_range(o, today_utc, min(tomorrow_utc, now_utc + timedelta(seconds=1)))
    ]

    yesterday_orders = [
        o for o in orders
        if in_range(o, yesterday_utc, today_utc)
    ]

    month_orders = [
        o for o in orders
        if in_range(o, month_start_utc, now_utc + timedelta(seconds=1))
    ]

    last7 = [
        o for o in orders
        if in_range(
            o,
            now_utc - timedelta(days=7),
            now_utc + timedelta(seconds=1),
        )
    ]

    last30 = [
        o for o in orders
        if in_range(
            o,
            now_utc - timedelta(days=30),
            now_utc + timedelta(seconds=1),
        )
    ]

    def status_of(order):
        return (order.shipment_status or "").strip().lower()

    delivered = [
        o for o in orders
        if "deliver" in status_of(o)
    ]

    transit = [
        o for o in orders
        if any(
            word in status_of(o)
            for word in ("transit", "shipped")
        )
    ]

    cancelled = [
        o for o in orders
        if "cancel" in status_of(o)
    ]

    pending = [
        o for o in orders
        if any(
            word in status_of(o)
            for word in ("pending", "processing", "confirmed", "awaiting")
        )
    ]

    delayed = [
        o for o in orders
        if (
            status_of(o) in {"in transit", "dispatched"}
            and as_date(o.expected_delivery)
            and as_date(o.expected_delivery) < today
        )
    ]
    customer_orders = {}
    customer_names = {}
    customer_revenue = {}

    routes = {}
    origins = {}
    destinations = {}
    shipping_types = {}

    for o in orders:
        name = (o.customer_name or "Unknown").strip()
        key = normalize_key(name)

        customer_orders[key] = customer_orders.get(key, 0) + 1
        customer_names[key] = name
        customer_revenue[key] = (
            customer_revenue.get(key, 0)
            + float(o.freight_price or 0)
        )

        origin = (o.origin or "Unknown").strip()
        destination = (o.destination or "Unknown").strip()

        if normalize_key(origin) == "600001":
            origin = "Chennai"

        if normalize_key(destination) in {
            "mumbai",
            "mumbaimaharashtra",
        }:
            destination = "Mumbai"

        route = f"{origin} → {destination}"
        routes[route] = routes.get(route, 0) + 1

        origins[origin] = origins.get(origin, 0) + 1
        destinations[destination] = destinations.get(destination, 0) + 1

        stype = (o.shipping_type or "Not specified").strip()
        shipping_types[stype] = shipping_types.get(stype, 0) + 1

    active_rates = [
        r for r in rates
        if (r.rate_status or "").strip().lower() == "active"
    ]

    inactive_rates = [
        r for r in rates
        if (r.rate_status or "").strip().lower() != "active"
    ]

    average_transit = (
        sum(float(r.transit_days or 0) for r in active_rates)
        / len(active_rates)
        if active_rates
        else 0
    )

    # Exclude future-dated bookings from latest booking results.
    recent = sorted(
        [
            o for o in orders
            if (
                as_utc_naive(o.booking_date)
                and as_utc_naive(o.booking_date) <= now_utc
            )
        ],
        key=lambda o: as_utc_naive(o.booking_date),
        reverse=True,
    )[:5]

    invoice_statuses = [
        get_invoice_status(db, inv)
        for inv in invoices
    ]

    # Calculate outstanding amount for each customer's linked invoices.
    customer_outstanding = defaultdict(float)
    orders_by_id = {
        o.order_id: o
        for o in orders
        if o.order_id
    }

    for invoice, info in zip(invoices, invoice_statuses):
        linked_order = orders_by_id.get(invoice.order_id)

        if linked_order:
            key = (
                (linked_order.customer_email or "").strip().lower()
                or (linked_order.customer_name or "Unknown").strip().lower()
            )

            customer_outstanding[key] += float(
                info.get("outstanding", 0) or 0
            )

    payment_pending = [
        p for p in payments
        if (p.payment_status or "").strip().lower()
        not in {"completed", "success", "successful"}
    ]

    eway_generated = [
        o for o in orders
        if (
            (o.eway_bill_number or "").strip()
            or (o.eway_bill_status or "").strip().lower()
            in {"generated", "completed", "success"}
        )
    ]

    eway_required = [
        o for o in orders
        if bool(o.eway_bill_required)
    ]

    eway_pending = [
        o for o in eway_required
        if (
            not (o.eway_bill_number or "").strip()
            and (o.eway_bill_status or "").strip().lower()
            not in {"generated", "completed", "success"}
        )
    ]

    role_counts = {}

    for member in staff:
        role = (member.role or "Unknown").strip().title()
        role_counts[role] = role_counts.get(role, 0) + 1

    pod_ids = {
        (p.order_id or "").strip()
        for p in pod_records
    }

    incomplete_documents = []

    for o in orders:
        missing = []

        if not (o.material_type or "").strip():
            missing.append("Material type")

        if not (o.package_content or "").strip():
            missing.append("Package content")

        if float(o.invoice_value or 0) <= 0:
            missing.append("Invoice value")

        if "deliver" in status_of(o) and o.order_id not in pod_ids:
            missing.append("Proof of delivery")

        if missing:
            incomplete_documents.append((o, missing))

    # Monthly performance excludes future-dated bookings.
    monthly_counts = defaultdict(int)

    for o in orders:
        booking_dt = as_utc_naive(o.booking_date)

        if not booking_dt or booking_dt > now_utc:
            continue

        booking_date = as_date(o.booking_date)

        if booking_date:
            monthly_counts[booking_date.strftime("%Y-%m")] += 1

    # Average freight is calculated from active rate records only.
    service_rate_prices = defaultdict(list)

    for rate in active_rates:
        if rate.freight_price is not None:
            service_rate_prices[
                (rate.service_type or "Unknown").strip()
            ].append(float(rate.freight_price))

    return {
    "orders": orders,
    "rates": rates,
    "active_rates": active_rates,
        "total": len(orders),

        "today": today_orders,
        "yesterday": yesterday_orders,
        "month": month_orders,
        "last7": last7,
        "last30": last30,

        "delivered": delivered,
        "transit": transit,
        "cancelled": cancelled,
        "pending": pending,
        "delayed": delayed,

        "customers": set(customer_orders),
        "customer_orders": customer_orders,
        "customer_names": customer_names,
        "customer_revenue": customer_revenue,
        "customer_outstanding": customer_outstanding,

        "routes": routes,
        "origins": origins,
        "destinations": destinations,
        "shipping_types": shipping_types,

        "revenue": sum(
            float(o.freight_price or 0)
            for o in orders
        ),

        "average": (
            sum(float(o.freight_price or 0) for o in orders) / len(orders)
            if orders
            else 0
        ),

        "active_rates": active_rates,
        "inactive_rates": inactive_rates,
        "average_transit": average_transit,
        "recent": recent,

        "invoices": invoices,
        "invoice_statuses": invoice_statuses,
        "payments": payments,
        "payment_pending": payment_pending,

        "staff": staff,
        "role_counts": role_counts,

        "eway_generated": eway_generated,
        "eway_required": eway_required,
        "eway_pending": eway_pending,

        "monthly_counts": monthly_counts,
        "service_rate_prices": service_rate_prices,
        "pod_order_ids": pod_ids,
        "incomplete_documents": incomplete_documents,
    }

# ---------------------------------------------------------------------
# ANSWER GENERATION
# ---------------------------------------------------------------------

def get_database_answer(intent, data, message="", db=None):
    orders = data["orders"]
    text = normalize_text(message)

    if intent == "pending_eway":
        pending = data["eway_pending"]

        if not pending:
            return (
                "Pending E-Way Bills: 0. "
                "All required E-Way Bills are generated."
            )

        return (
            f"Pending E-Way Bills: {len(pending)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Status: {safe_text(o.eway_bill_status)}"
                for i, o in enumerate(pending[:30], 1)
            )
        )

    if intent == "eway_summary":
        generated = data["eway_generated"]
        required = data["eway_required"]

        if "show generated" in text or "list generated" in text:
            if not generated:
                return "No generated E-Way Bills found."

            return "Generated E-Way Bills:\n" + "\n".join(
                f"{i}. Order: {o.order_id} | "
                f"E-Way Bill: {o.eway_bill_number or 'Not available'} | "
                f"Status: {o.eway_bill_status or 'Generated'}"
                for i, o in enumerate(generated, 1)
            )

        return (
            f"Generated E-Way Bills: {len(generated)}\n"
            f"E-Way Bills required: {len(required)}\n"
            f"Pending E-Way Bills: {len(data['eway_pending'])}"
        )

    if intent == "total_orders":
        return f"Total shipment bookings: {data['total']}."

    if intent == "today":
        return f"Today's bookings: {len(data['today'])}."

    if intent == "yesterday":
        return f"Yesterday's bookings: {len(data['yesterday'])}."

    if intent == "this_month":
        return f"This month's bookings: {len(data['month'])}."

    if intent == "last_7_days":
        return f"Orders in the last 7 days: {len(data['last7'])}."

    if intent == "last_30_days":
        return f"Orders in the last 30 days: {len(data['last30'])}."

    if intent == "delivered":
        return f"Delivered shipments: {len(data['delivered'])}."

    if intent == "transit":
        return f"Shipments currently in transit: {len(data['transit'])}."

    if intent == "cancelled":
        return f"Cancelled shipments: {len(data['cancelled'])}."

    if intent == "pending":
        return (
            "Pending / booking-confirmed shipments: "
            f"{len(data['pending'])}."
        )

    if intent == "delayed":
        delayed = data["delayed"]

        if not delayed:
            return "No delayed shipments found. Overdue shipments: 0."

        return (
            f"Delayed Delivery Shipments: {len(delayed)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Expected: {safe_text(o.expected_delivery)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(delayed[:30], 1)
            )
        )

    if intent in {"status_summary", "status_comparison"}:
        counts = defaultdict(int)

        for o in orders:
            counts[safe_text(o.shipment_status)] += 1

        title = (
            "Shipment Status Comparison:"
            if intent == "status_comparison"
            else "Shipment Status Summary:"
        )

        return title + "\n" + "\n".join(
            f"{k}: {v}"
            for k, v in sorted(counts.items())
        )

    if intent == "customers":
        return f"Unique customers: {len(data['customers'])}."

    if intent == "today_customers":
        keys = {
            (o.customer_email or o.customer_name or "").strip().lower()
            for o in data["today"]
            if o.customer_email or o.customer_name
        }

        return f"Today's unique customers: {len(keys)}."

    if intent == "list_customer_names":
        names = sorted(
            {
                (o.customer_name or "").strip()
                for o in orders
                if (o.customer_name or "").strip()
            }
        )

        return (
            "Customers in shipment records:\n"
            + (
                "\n".join(
                    f"{i}. {name}"
                    for i, name in enumerate(names, 1)
                )
                if names
                else "No customer names are available."
            )
        )

    if intent in {"top_customer_orders", "multiple_bookings"}:
        counts = data["customer_orders"]

        if intent == "multiple_bookings":
            ranked = sorted(
                (
                    (key, value)
                    for key, value in counts.items()
                    if value > 1
                ),
                key=lambda item: item[1],
                reverse=True,
            )

            if not ranked:
                return "No customers with multiple bookings were found."

            return "Customers with Multiple Bookings:\n" + "\n".join(
                f"{i}. {data['customer_names'].get(key, key)} — {value} bookings"
                for i, (key, value) in enumerate(ranked, 1)
            )

        match = re.search(r"\btop\s+(\d{1,`2`})\b", text)
        limit = min(int(match.group(1)), 20) if match else 5

        ranked = sorted(
            counts.items(),
            key=lambda item: item[1],
            reverse=True,
        )[:limit]

        return "Top Customers by Shipment Count:\n" + "\n".join(
            f"{i}. {data['customer_names'].get(key, key)} — {value} shipments"
            for i, (key, value) in enumerate(ranked, 1)
        )

    if intent == "customer_details":
        requested = customer_name_from_question(message)

        if not requested:
            return (
                "Please include the customer name. "
                "Example: Show customer details for Blue Star Logistics."
            )

        matches = [
            o for o in orders
            if (
                requested.lower() in (o.customer_name or "").lower()
                or requested.lower() in (o.customer_email or "").lower()
            )
        ]

        if not matches:
            return (
                f"No shipment customer record found matching '{requested}'."
            )

        first = matches[0]

        total_freight = sum(
            float(o.freight_price or 0)
            for o in matches
        )

        statuses = defaultdict(int)

        for o in matches:
            statuses[safe_text(o.shipment_status)] += 1

        return (
            f"Customer Details:\n"
            f"Name: {safe_text(first.customer_name)}\n"
            f"Email: {safe_text(first.customer_email)}\n"
            f"Total shipments: {len(matches)}\n"
            f"Total freight value: {money(total_freight)}\n"
            "Shipment statuses: "
            + ", ".join(
                f"{key}: {value}"
                for key, value in statuses.items()
            )
        )

    
    if intent == "customer_shipments":
        requested = customer_name_from_question(message)

        if not requested or requested.lower() in {
            "a particular",
            "particular",
            "specific",
            "a particular customer",
            "particular customer",
            "specific customer",
        }:
            return (
                "Please provide the customer name. "
                "Example: Show all shipments for Blue Star Logistics."
            )

        matches = [
            o for o in orders
            if requested.lower() in (o.customer_name or "").lower()
        ]

        if not matches:
            return f"No shipments found for customer '{requested}'."

        # Return only booking count when user asks "how many"
        if re.search(
            r"\bhow many\b|\bnumber of\b|\bcount of\b",
            message.lower()
        ):
            return (
                f"Total bookings for {requested}: {len(matches)}"
            )

        return (
            f"Shipments for {requested}: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"{safe_text(o.origin)} → {safe_text(o.destination)} | "
                f"{safe_text(o.shipment_status)} | "
                f"Freight: {money(o.freight_price)}"
                for i, o in enumerate(matches[:30], 1)
            )
        )

    
    if intent in {"customer_revenue", "top_customer"}:
        values = data["customer_revenue"]

        if not values:
            return "No customer revenue data is available."

        if intent == "top_customer":
            key = max(values, key=values.get)
            return (
                f"Top customer by freight revenue: "
                f"{data['customer_names'].get(key, key)} | "
                f"Revenue: {money(values[key])}."
            )

        requested = customer_name_from_question(message)

        if requested:
            requested_key = normalize_key(requested)

            # First check exact customer name
            matching_keys = [
                key for key in values
                if normalize_key(
                    data["customer_names"].get(key, key)
                ) == requested_key
            ]

            # If no exact match, check partial name
            if not matching_keys:
                matching_keys = [
                    key for key in values
                    if requested_key in normalize_key(
                        data["customer_names"].get(key, key)
                    )
                ]

            if not matching_keys:
                return f"No freight revenue found for customer '{requested}'."

            return "\n".join(
                f"Customer: {data['customer_names'].get(key, key)} | "
                f"Freight Revenue: {money(values[key])}"
                for key in matching_keys
            )

        ranked = sorted(
            values.items(),
            key=lambda item: item[1],
            reverse=True,
        )

        return "Customer-wise Freight Revenue:\n" + "\n".join(
            f"{i}. {data['customer_names'].get(key, key)} — {money(value)}"
            for i, (key, value) in enumerate(ranked, 1)
        )

    if intent == "customer_outstanding":
        values = data["customer_outstanding"]

        if not values:
            return "No customer outstanding invoice records are available."

        ranked = sorted(
            values.items(),
            key=lambda item: item[1],
            reverse=True,
        )

        labels = {}

        for o in orders:
            key = (
                (o.customer_email or "").strip().lower()
                or (o.customer_name or "Unknown").strip().lower()
            )
            labels[key] = o.customer_name or key

        return (
            "Customers by Outstanding Amount:\n"
            + "\n".join(
                f"{i}. {labels.get(key, key)} — {money(value)}"
                for i, (key, value) in enumerate(ranked, 1)
            )
            + f"\n\nTotal outstanding: {money(sum(values.values()))}"
        )


    if intent == "route_search":
        origin, destination = route_cities_from_question(message)

        
        if not origin or not destination:
            return (
                "Please provide both locations. "
                "Example: Show shipments from Chennai to Mumbai."
            )

        def city_key(value):
            value = normalize_key(value)

            city_aliases = {
                "600001": "chennai",
                "chennai": "chennai",
                "chenna itamilnadu": "chennai",
                "400001": "mumbai",
                "mumbai": "mumbai",
                "mumbaimaharashtra": "mumbai",
            }

            return city_aliases.get(value, value)

        normalized_origin = city_key(origin)
        normalized_destination = city_key(destination)

        matches = [
            o for o in orders
            if (
                city_key(o.origin) == normalized_origin
                and city_key(o.destination) == normalized_destination
            )
        ]

        if not matches:
            return f"No shipments found from {origin} to {destination}."

        return (
            f"Shipments from {origin} to {destination}: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"{safe_text(o.customer_name)} | "
                f"Origin: {safe_text(o.origin)} | "
                f"Destination: {safe_text(o.destination)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:20], 1)
            )
        )

    if intent == "top_route":
        ranked = sorted(
            data["routes"].items(),
            key=lambda item: item[1],
            reverse=True,
        )[:5]

        return (
            "Routes with Most Shipments:\n"
            + (
                "\n".join(
                    f"{i}. {key} — {value} shipments"
                    for i, (key, value) in enumerate(ranked, 1)
                )
                if ranked
                else "No route data is available."
            )
        )

    if intent == "top_destinations":
        ranked = sorted(
            data["destinations"].items(),
            key=lambda item: item[1],
            reverse=True,
        )[:5]

        return (
            "Top 5 Shipping Destinations:\n"
            + (
                "\n".join(
                    f"{i}. {key} — {value} shipments"
                    for i, (key, value) in enumerate(ranked, 1)
                )
                if ranked
                else "No destination records are available."
            )
        )

    if intent == "origin":
        values = sorted(
            data["origins"].items(),
            key=lambda item: item[1],
            reverse=True,
        )

        return (
            "Origin-wise shipments:\n"
            + (
                "\n".join(
                    f"{key}: {value}"
                    for key, value in values
                )
                or "No data."
            )
        )

    if intent == "destination":
        values = sorted(
            data["destinations"].items(),
            key=lambda item: item[1],
            reverse=True,
        )

        return (
            "Destination-wise shipments:\n"
            + (
                "\n".join(
                    f"{key}: {value}"
                    for key, value in values
                )
                or "No data."
            )
        )

    if intent in {"recent_orders", "latest_booking"}:
        recent = (
            data["recent"][:1]
            if intent == "latest_booking"
            else data["recent"]
        )

        if not recent:
            return "No shipment bookings are available."

        title = (
            "Latest Booking:"
            if intent == "latest_booking"
            else "Latest 5 Shipment Bookings:"
        )

        return title + "\n" + "\n".join(
            f"{i}. {o.order_id} | "
            f"Customer: {safe_text(o.customer_name)} | "
            f"Route: {safe_text(o.origin)} → {safe_text(o.destination)} | "
            f"Booking Date: {safe_text(o.booking_date)} | "
            f"Status: {safe_text(o.shipment_status)}"
            for i, o in enumerate(recent, 1)
        )

    if intent == "booking_details":
        order_id = extract_order_id(message)

        if not order_id:
            return (
                "Please provide a valid Booking ID. "
                "Example: SLX-20261122-0037."
            )

        order = next(
            (x for x in orders if x.order_id == order_id),
            None,
        )

        if not order:
            return f"No shipment found for Booking ID {order_id}."

        return (
            f"Shipment Details:\n"
            f"Booking ID: {order.order_id}\n"
            f"Customer: {safe_text(order.customer_name)}\n"
            f"Email: {safe_text(order.customer_email)}\n"
            f"Origin: {safe_text(order.origin)}\n"
            f"Destination: {safe_text(order.destination)}\n"
            f"Shipping Type: {safe_text(order.shipping_type)}\n"
            f"Container: {safe_text(order.container_type)}\n"
            f"Freight: {money(order.freight_price)}\n"
            f"Booking Date: {safe_text(order.booking_date)}\n"
            f"Expected Delivery: {safe_text(order.expected_delivery)}\n"
            f"Shipment Status: {safe_text(order.shipment_status)}\n"
            f"E-Way Bill Status: {safe_text(order.eway_bill_status)}"
        )

    if intent == "revenue":
        return (
            "Total recorded freight revenue: "
            f"{money(data['revenue'])}."
        )

    if intent == "average_freight":
        return (
            "Average freight value per shipment: "
            f"{money(data['average'])}."
        )

    if intent == "highest_freight":
        if not orders:
            return "No shipment records are available."

        order = max(
            orders,
            key=lambda x: float(x.freight_price or 0),
        )

        return (
            "Highest Freight-Value Shipment:\n"
            f"Booking ID: {order.order_id}\n"
            f"Customer: {safe_text(order.customer_name)}\n"
            f"Route: {safe_text(order.origin)} → {safe_text(order.destination)}\n"
            f"Freight Value: {money(order.freight_price)}\n"
            f"Status: {safe_text(order.shipment_status)}"
        )

    if intent == "revenue_by_shipping_type":
        values = defaultdict(float)
        counts = defaultdict(int)

        for o in orders:
            key = safe_text(o.shipping_type, "Unknown")
            values[key] += float(o.freight_price or 0)
            counts[key] += 1

        return (
            "Revenue by Shipping Type:\n"
            + (
                "\n".join(
                    f"{key}: {money(value)} ({counts[key]} shipments)"
                    for key, value in sorted(
                        values.items(),
                        key=lambda item: item[1],
                        reverse=True,
                    )
                )
                if values
                else "No shipping type revenue data is available."
            )
        )

    if intent == "shipping_type_frequency":
        values = data["shipping_types"]

        if not values:
            return "No shipping type data is available."

        key = max(values, key=values.get)

        return (
            f"Most frequently used shipping type: "
            f"{key} ({values[key]} shipments)."
        )

    if intent == "monthly_performance":
        values = data["monthly_counts"]

        return (
            "Monthly Shipment Performance:\n"
            + (
                "\n".join(
                    f"{key}: {value} shipments"
                    for key, value in sorted(values.items())
                )
                if values
                else "No monthly shipment records are available."
            )
        )

    if intent == "retention":
        counts = data["customer_orders"]
        total = len(counts)
        repeat = sum(value > 1 for value in counts.values())
        rate = repeat / total * 100 if total else 0

        return (
            "Customer Retention Summary:\n"
            f"Total unique customers: {total}\n"
            f"Repeat customers: {repeat}\n"
            f"Single-booking customers: {total - repeat}\n"
            f"Repeat customer rate: {rate:.2f}%"
        )

    if intent == "rate_summary":
        rates = data["rates"]

        service_counts = defaultdict(int)
        shipping_counts = defaultdict(int)
        prices = []

        for rate in rates:
            service_counts[
                safe_text(rate.service_type, "Unknown")
            ] += 1

            shipping_counts[
                safe_text(rate.shipping_type, "Unknown")
            ] += 1

            if rate.freight_price is not None:
                prices.append(float(rate.freight_price))

        avg_price = (
            sum(prices) / len(prices)
            if prices
            else 0
        )

        avg_days = (
            sum(float(rate.transit_days or 0) for rate in rates)
            / len(rates)
            if rates
            else 0
        )

        return (
            f"SHIPPING RATE SUMMARY\n"
            f"Total Rate Records: {len(rates)}\n"
            f"Active Rates: {len(data['active_rates'])}\n"
            f"Inactive Rates: {len(data['inactive_rates'])}\n"
            f"Average Freight Price (all rate records): {money(avg_price)}\n"
            f"Average Transit Days (all rate records): {avg_days:.1f}\n\n"
            "Service Type Breakdown:\n"
            + (
                "\n".join(
                    f"{key}: {value}"
                    for key, value in sorted(service_counts.items())
                )
                or "No data"
            )
            + "\n\nShipping Type Breakdown:\n"
            + (
                "\n".join(
                    f"{key}: {value}"
                    for key, value in sorted(shipping_counts.items())
                )
                or "No data"
            )
        )

    if intent == "active_rates":
        return f"Active shipping rates: {len(data['active_rates'])}."

    if intent == "rate_comparison":
        return (
            "Shipping Rate Status Comparison:\n"
            f"Active rates: {len(data['active_rates'])}\n"
            f"Inactive rates: {len(data['inactive_rates'])}\n"
            f"Total rates: {len(data['rates'])}"
        )

    if intent == "total_rates":
        rates = sorted(
            data["rates"],
            key=lambda r: (
                (r.origin or ""),
                (r.destination or ""),
                (r.service_type or ""),
            ),
        )

        lines = [
            f"{i}. {r.origin} → {r.destination} | "
            f"Service: {r.service_type} | "
            f"Shipping: {r.shipping_type} | "
            f"Container: {r.container_type} | "
            f"Freight: {money(r.freight_price)} {r.currency or 'INR'} | "
            f"Transit: {r.transit_days} days | "
            f"Status: {r.rate_status or 'Unknown'}"
            for i, r in enumerate(rates[:20], 1)
        ]

        return (
            f"Shipping rate records ({len(rates)}):\n"
            + (
                "\n".join(lines)
                if lines
                else "No shipping rate records are available."
            )
            + (
                f"\nShowing first 20 of {len(rates)} rate records."
                if len(rates) > 20
                else ""
            )
        )

    if intent == "average_transit":
        return (
            "Average estimated transit days based on active shipping rates: "
            f"{data['average_transit']:.1f} days."
        )

    if intent == "service_type_breakdown":
        values = defaultdict(int)

        for rate in data["active_rates"]:
            service = safe_text(rate.service_type, "Unknown")
            values[service] += 1

        if not values:
            return "No active service type records are available."

        return (
            "Active Shipping Rate Count by Service Type:\n"
            + "\n".join(
                f"{key}: {count}"
                for key, count in sorted(values.items())
            )
            + "\n\nNote: Counts are based on active shipping rate records."
        )

    if intent == "average_freight_service":
        values = data["service_rate_prices"]

        lines = [
            f"{key}: {money(sum(prices) / len(prices))} "
            f"({len(prices)} rate records)"
            for key, prices in sorted(values.items())
            if prices
        ]

        return (
            "Average Freight by Service Type:\n"
            + (
                "\n".join(lines)
                if lines
                else "No service-wise rate price records are available."
            )
            + "\n\nNote: Calculated from active shipping rate records."
        )

    if intent == "service_breakdown":
        values = data["shipping_types"]

        return (
            "Shipment Count by Shipping Type:\n"
            + (
                "\n".join(
                    f"{key}: {value}"
                    for key, value in sorted(
                        values.items(),
                        key=lambda item: item[1],
                        reverse=True,
                    )
                )
                if values
                else "No shipment type data is available."
            )
            + "\n\nNote: Shipment records store shipping_type. "
            "Service type is stored separately in shipping rate records."
        )

    invoice_intents = {
        "invoice_count",
        "paid_invoices",
        "partial_invoices",
        "pending_invoices",
        "overdue_invoices",
        "payment_summary",
        "total_paid_amount",
        "outstanding_amount",
        "total_invoice_amount",
        "invoice_collection",
    }

    if intent in invoice_intents:
        invoices = data["invoices"]
        statuses = data["invoice_statuses"]

        paid = sum(
            info["status"] == "Paid"
            for info in statuses
        )

        partial = sum(
            info["status"] == "Partially Paid"
            for info in statuses
        )

        pending = sum(
            info["status"] == "Pending"
            for info in statuses
        )

        overdue = sum(
            info["status"] == "Overdue"
            for info in statuses
        )

        billed = sum(
            info["total_amount"]
            for info in statuses
        )

        received = sum(
            info["paid_amount"]
            for info in statuses
        )

        outstanding = sum(
            info["outstanding"]
            for info in statuses
        )

        if intent == "invoice_count":
            return f"Total invoices in database: {len(invoices)}."

        if intent == "paid_invoices":
            return f"Paid invoices: {paid}."

        if intent == "partial_invoices":
            return f"Partially paid invoices: {partial}."

        if intent == "pending_invoices":
            return (
                f"Unpaid/pending invoices: {pending + overdue}\n"
                f"Partially paid invoices: {partial}\n"
                f"Pending payment transactions: {len(data['payment_pending'])}\n"
                f"Total outstanding invoice amount: {money(outstanding)}"
            )

        if intent == "overdue_invoices":
            return f"Overdue invoices: {overdue}."

        if intent == "total_paid_amount":
            return (
                "Total payment amount received against invoices: "
                f"{money(received)}."
            )

        if intent == "outstanding_amount":
            details = []

            for invoice_item, info in zip(invoices, statuses):
                if info["outstanding"] <= 0:
                    continue

                linked_order = next(
                    (
                        o for o in orders
                        if o.order_id == invoice_item.order_id
                    ),
                    None,
                )

                customer = safe_text(
                    linked_order.customer_name if linked_order else None,
                    "Customer not linked",
                )

                invoice_no = safe_text(
                    getattr(invoice_item, "invoice_number", None),
                    safe_text(invoice_item.order_id, "Invoice"),
                )

                details.append(
                    f"{customer} | Invoice: {invoice_no} | "
                    f"Status: {info['status']} | "
                    f"Outstanding: {money(info['outstanding'])}"
                )

            detail_text = "\n".join(
                f"{i}. {line}"
                for i, line in enumerate(details, 1)
            )

            return (
                "Outstanding Payment Details:\n"
                f"Total outstanding invoice amount: {money(outstanding)}"
                + (
                    f"\n\n{detail_text}"
                    if detail_text
                    else "\nNo individual outstanding invoice records were found."
                )
            )

        if intent == "total_invoice_amount":
            return f"Total invoice amount: {money(billed)}."

        if intent == "invoice_collection":
            rate = received / billed * 100 if billed else 0

            return (
                "Invoice Collection Performance:\n"
                f"Total invoices: {len(invoices)}\n"
                f"Total invoiced: {money(billed)}\n"
                f"Amount collected: {money(received)}\n"
                f"Outstanding amount: {money(outstanding)}\n"
                f"Collection rate: {rate:.2f}%\n"
                f"Paid invoices: {paid}\n"
                f"Partially paid invoices: {partial}\n"
                f"Pending invoices: {pending}\n"
                f"Overdue invoices: {overdue}"
            )

        return (
            "Invoice Summary:\n"
            f"Total invoices: {len(invoices)}\n"
            f"Paid: {paid}\n"
            f"Partially paid: {partial}\n"
            f"Pending: {pending}\n"
            f"Overdue: {overdue}\n"
            f"Total invoiced: {money(billed)}\n"
            f"Amount received: {money(received)}\n"
            f"Outstanding: {money(outstanding)}"
        )

    if intent == "staff_count":
        active = sum(
            bool(user.is_active)
            for user in data["staff"]
        )

        roles = ", ".join(
            f"{key}: {value}"
            for key, value in sorted(data["role_counts"].items())
        )

        return (
            "Staff Role Distribution:\n"
            f"Total staff accounts (excluding customers): {len(data['staff'])}\n"
            f"Active: {active}\n"
            f"Inactive: {len(data['staff']) - active}\n"
            f"Role breakdown: {roles or 'No staff roles found.'}"
        )

    if intent == "documentation":
        incomplete = data["incomplete_documents"]

        if not incomplete:
            return "No incomplete shipment documentation records were found."

        shown = min(len(incomplete), 30)

        return (
            f"Incomplete Documentation Records: {len(incomplete)}\n"
            f"Showing first {shown} of {len(incomplete)} records.\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"{safe_text(o.customer_name)} | "
                f"Missing: {', '.join(missing)}"
                for i, (o, missing) in enumerate(incomplete[:30], 1)
            )
            + "\n\nCheck criteria: material type, package content, "
            "invoice value and proof of delivery for delivered shipments."
        )

    if intent == "operational_summary":
        total = data["total"]
        delivered_count = len(data["delivered"])
        transit_count = len(data["transit"])

        delivery_rate = (
            delivered_count / total * 100
            if total
            else 0
        )

        return (
            "GLOBAL SHIPPING OPERATIONAL SUMMARY\n"
            f"Total shipments: {total}\n"
            f"Delivered: {delivered_count}\n"
            f"In transit: {transit_count}\n"
            f"Pending / booking confirmed: {len(data['pending'])}\n"
            f"Delayed: {len(data['delayed'])}\n"
            f"Delivery completion rate: {delivery_rate:.2f}%\n"
            f"Total freight revenue: {money(data['revenue'])}\n"
            f"Unique customers: {len(data['customers'])}\n"
            f"Active shipping rates: {len(data['active_rates'])}\n"
            f"Generated E-Way Bills: {len(data['eway_generated'])}\n"
            f"Incomplete documentation records: {len(data['incomplete_documents'])}"
        )

    return "The requested information is not available in the database."


# ---------------------------------------------------------------------
# ROLE PERMISSIONS
# ---------------------------------------------------------------------

CRM_ALLOWED_INTENTS = {
    "total_orders", "today", "yesterday", "this_month",
    "last_7_days", "last_30_days", "delivered", "transit",
    "delayed", "cancelled", "pending", "status_summary",
    "status_comparison", "customers", "today_customers",
    "list_customer_names", "top_customer_orders",
    "multiple_bookings", "top_route", "top_destinations",
    "origin", "destination", "recent_orders", "latest_booking",
    "customer_details", "customer_shipments", "customer_revenue",
    "retention", "invoice_count", "paid_invoices",
    "partial_invoices", "pending_invoices", "overdue_invoices",
    "payment_summary", "booking_details",
}

OPERATIONS_ALLOWED_INTENTS = {
    "total_orders", "today", "yesterday", "this_month",
    "last_7_days", "last_30_days", "delivered", "transit",
    "delayed", "cancelled", "pending", "status_summary",
    "status_comparison", "top_route", "top_destinations",
    "origin", "destination", "recent_orders", "latest_booking",
    "booking_details", "active_rates", "rate_summary",
    "total_rates", "average_transit", "service_breakdown",
    "pending_eway", "eway_summary", "documentation",
    "operational_summary", "shipping_type_frequency",
}
ACCOUNTS_ALLOWED_INTENTS = {
    "invoice_count",
    "paid_invoices",
    "partial_invoices",
    "pending_invoices",
    "overdue_invoices",
    "payment_summary",
    "total_paid_amount",
    "outstanding_amount",
    "total_invoice_amount",
}

# ---------------------------------------------------------------------
# AUTHENTICATED AI CHAT ENDPOINT
# ---------------------------------------------------------------------

@router.post("/chat")
def customer_support(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_optional_user),
):
    message = (request.message or "").strip()

    if not message:
        return response("Please enter your question.")

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="Please login to use the SMARTLOGIX Assistant.",
        )

    role = (current_user.role or "").strip().lower()
    text = normalize_text(message)

    if role == "crm" and is_payment_status_question(text):
        try:
            return response(
                get_invoice_status_answer(db, message),
                "SMARTLOGIX Invoice Status Database",
            )
        except Exception:
            logger.exception("CRM invoice status lookup failed")
            return response(
                "Unable to retrieve invoice status. Please try again.",
                "SMARTLOGIX Database Error",
            )

    finance_words = [
        "invoice", "invoices", "payment", "payments",
        "paid", "unpaid", "outstanding", "billing",
        "overdue", "finance", "financial",
    ]

    if role in {"operations", "customer"} and contains_any(
        text,
        finance_words,
    ):
        return response(
            "You are not authorized to access financial information. "
            "Please contact your Accounts Team.",
            "SMARTLOGIX Access Control",
        )

    order_id = extract_order_id(message)

    if order_id:
        order = get_order_by_id(db, order_id)

        if not order:
            return response(
                f"Shipment {order_id} was not found in the database.",
                "Shipping Database",
            )

        if role == "customer":
            user_email = (current_user.email or "").strip().lower()

            if (
                not user_email
                or user_email != (order.customer_email or "").strip().lower()
            ):
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to view this shipment.",
                )

        if role in {"crm", "operations", "customer"}:
            return response(
                f"Shipment ID: {order.order_id}\n"
                f"Shipment Status: {order.shipment_status or 'Unknown'}",
                "Shipping Database",
            )

        if role == "admin":
            return response(
                f"Shipment Details:\n"
                f"Order ID: {order.order_id}\n"
                f"Customer: {order.customer_name}\n"
                f"Customer Email: {order.customer_email}\n"
                f"Origin: {order.origin}\n"
                f"Destination: {order.destination}\n"
                f"Container: {order.container_type}\n"
                f"Shipping Type: {order.shipping_type}\n"
                f"Freight Price: {money(order.freight_price)}\n"
                f"Status: {order.shipment_status}\n"
                f"Expected Delivery: {order.expected_delivery}\n"
                f"E-Way Bill Required: "
                f"{'Yes' if order.eway_bill_required else 'No'}\n"
                f"E-Way Bill Status: "
                f"{order.eway_bill_status or 'Not available'}\n"
                f"E-Way Bill Number: "
                f"{order.eway_bill_number or 'Not generated'}",
                "Shipping Database",
            )

        return response(
            "You are not authorized to access shipment information.",
            "SMARTLOGIX Access Control",
        )

    if role == "customer":
        return response(
            "You can check only your own shipment status. "
            "Please enter your shipment ID, for example SLX-20261122-0037.",
            "SMARTLOGIX Access Control",
        )

    intents = classify_intents(message)

    if not intents:
        return response(
            "I can answer authorized questions using the SMARTLOGIX "
            "database. Ask about shipments, bookings, customers, routes, "
            "shipping rates, staff, E-Way Bills, revenue, invoices, "
            "payments and operations.",
            "SMARTLOGIX Database Security",
        )

    if role == "crm" and not all(
        intent in CRM_ALLOWED_INTENTS
        for intent in intents
    ):
        return response(
            "You are not authorized to access this information. "
            "CRM access is limited to booking, shipment, customer, "
            "report and read-only invoice status information.",
            "SMARTLOGIX Access Control",
        )

    if role == "operations" and not all(
        intent in OPERATIONS_ALLOWED_INTENTS
        for intent in intents
    ):
        return response(
            "You are not authorized to access this information. "
            "Operations access is limited to shipment and logistics records.",
            "SMARTLOGIX Access Control",
        )
    if role == "accounts" and not all(
        intent in ACCOUNTS_ALLOWED_INTENTS
        for intent in intents
    ):
        return response(
            "Accounts access is limited to invoice and payment information.",
            "SMARTLOGIX Access Control",
        )

    if role not in {"admin", "crm", "operations", "accounts"}:
        return response(
            "Your account does not have permission to use this AI feature.",
            "SMARTLOGIX Access Control",
        )

    try:
        data = get_database_data(db)

        answers = [
            get_database_answer(intent, data, message, db)
            for intent in intents
        ]

        final_answer = (
            answers[0]
            if len(answers) == 1
            else "\n\n".join(
                f"{i}. {answer}"
                for i, answer in enumerate(answers, 1)
            )
        )

        logger.info(
            "Support analytics completed role=%s intents=%s",
            role,
            ",".join(intents),
        )

        return response(
            final_answer,
            "SMARTLOGIX Database Analytics",
        )

    except Exception:
        logger.exception(
            "AI database analytics failed for role=%s",
            role,
        )

        return response(
            "Unable to retrieve information from the database. Please try again.",
            "SMARTLOGIX Database Error",
        )

# ---------------------------------------------------------------------
# PUBLIC CUSTOMER CHATBOT AND QUOTE FLOW
# ---------------------------------------------------------------------

class CustomerChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_state: dict = Field(default_factory=dict)


CUSTOMER_QUOTE_STEPS = [
    "origin",
    "destination",
    "service_type",
    "shipping_type",
    "container_type",
    "material_type",
    "number_of_boxes",
    "weight_kg",
    "payment_mode",
]

CUSTOMER_FLOW_VERSION = 3



def detect_customer_language(message):
    """Detect English, Tamil, Tanglish and Hindi."""
    text = str(message or "").lower()

    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"

    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    tanglish_words = [
        "vanakkam",
        "enakku", "venum", "irundhu", "evlo",
        "epdi", "enna", "sollunga", "pannunga",
        "shipping ku", "rate sollu", "quote venum",
        "aagum", "irukku", "irukka", "illa", "pannu",
        "chennai la", "engirundhu",
]

    if any(word in text for word in tanglish_words):
        return "ta"

    return "en"


def customer_prompt(step, language="en"):
    prompts = {
        "en": {
            "origin": "Let's get your shipping quote! What is your origin city, port or 6-digit pincode?",
            "destination": "What is your destination city, port or 6-digit pincode?",
            "service_type": "Which service do you need: Air, Road or Train?",
            "shipping_type": "Which shipping type do you need: FCL (Full Container Load) or LCL (Less than Container Load)?",
            "container_type": "Which container size do you need: 20ft or 40ft?",
            "material_type": "What material are you shipping? Example: General Goods, Electronics, Clothing, Food, Fragile Items, Machinery or Furniture.",
            "number_of_boxes": "How many boxes or packages are you shipping?",
            "weight_kg": "What is the total shipment weight in kilograms (kg)?",
            "payment_mode": "Which payment mode do you prefer: Cash, ToPay or Credit?",
        },       
        "tanglish": {
            "origin": "Shipping quote start pannalam! Shipment enga irundhu anuppanum? City, port illa 6-digit pincode sollunga.",
            "destination": "Shipment enga reach aaganum? Destination city, port illa 6-digit pincode sollunga.",
            "service_type": "Endha service venum: Air, Road illa Train?",
            "shipping_type": "Endha shipping type venum: FCL (Full Container Load) illa LCL (Less than Container Load)?",
            "container_type": "Endha container size venum: 20ft illa 40ft?",
            "material_type": "Enna material ship panreenga? General Goods, Electronics, Clothing, Food, Fragile Items, Machinery illa Furniture.",
            "number_of_boxes": "Ethana boxes illa packages anuppureenga?",
            "weight_kg": "Total shipment weight evlo kg?",
            "payment_mode": "Endha payment mode prefer panreenga: Cash, ToPay illa Credit?",
        },
    
        "ta": {
            "origin": "உங்கள் shipping quote தொடங்குவோம்! பொருட்கள் அனுப்பும் ஊர் அல்லது 6 இலக்க pincode என்ன?",
            "destination": "பொருட்கள் சென்றடைய வேண்டிய ஊர் அல்லது 6 இலக்க pincode என்ன?",
            "service_type": "எந்த service வேண்டும்? Air, Road அல்லது Train?",
            "shipping_type": "எந்த shipping type வேண்டும்? FCL அல்லது LCL?",
            "container_type": "எந்த container size வேண்டும்? 20ft அல்லது 40ft?",
            "material_type": "என்ன பொருள் அனுப்புகிறீர்கள்? General Goods, Electronics, Clothing, Food, Fragile Items, Machinery அல்லது Furniture.",
            "number_of_boxes": "எத்தனை boxes அல்லது packages அனுப்புகிறீர்கள்?",
            "weight_kg": "மொத்த shipment weight எத்தனை kg?",
            "payment_mode": "எந்த payment mode வேண்டும்? Cash, ToPay அல்லது Credit?",
        },
        "hi": {
            "origin": "आपका shipping quote शुरू करते हैं! सामान कहाँ से भेजना है? शहर या 6 अंकों का pincode बताएं।",
            "destination": "सामान किस शहर या स्थान पर भेजना है? शहर या 6 अंकों का pincode बताएं।",
            "service_type": "आपको कौन-सी सेवा चाहिए: Air, Road या Train?",
            "shipping_type": "आपको कौन-सा shipping type चाहिए: FCL या LCL?",
            "container_type": "आपको कौन-सा container size चाहिए: 20ft या 40ft?",
            "material_type": "आप कौन-सा सामान भेज रहे हैं? General Goods, Electronics, Clothing, Food, Fragile Items, Machinery या Furniture.",
            "number_of_boxes": "आप कितने boxes या packages भेज रहे हैं?",
            "weight_kg": "आपके shipment का कुल वजन कितने kg है?",
            "payment_mode": "आप कौन-सा payment mode पसंद करेंगे: Cash, ToPay या Credit?",
        },
    }

    return prompts.get(language, prompts["en"]).get(
        step,
        prompts["en"].get(step, "Please provide your shipping details.")
    )


def clean_customer_state(raw_state):
    allowed = set(CUSTOMER_QUOTE_STEPS) | {
    "completed",
    "quote",
    "current_step",
    "flow_version",
    "language",
}
    if not isinstance(raw_state, dict):
        return {}

    return {
        key: value
        for key, value in raw_state.items()
        if key in allowed
    }


LOCATION_ALIASES = {
    "chennai": "chennai",
    "600001": "chennai",
    "mumbai": "mumbai",
    "400001": "mumbai",
}


def normalize_location(value):
    key = normalize_key(value)

    if not key:
        return ""

    if "chennai" in key or key == "600001":
        return "chennai"

    if "mumbai" in key or key == "400001":
        return "mumbai"

    return key


def parse_customer_answer(step, message):
    value = (message or "").strip()
    text = normalize_text(value)
    key = normalize_key(value)

    # Convert Hindi and Tamil numeric digits into English digits.
    digit_map = str.maketrans(
        "०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯",
        "01234567890123456789",
    )
    value = value.translate(digit_map)
    text = normalize_text(value)
    key = normalize_key(value)

    if step in {"origin", "destination"}:
        if len(value) < 2 or (value.isdigit() and len(value) != 6):
            return None

        location_key = normalize_key(value)

        if any(word in location_key for word in ["chennai", "madras"]):
            return "chennai"

        if any(word in location_key for word in ["mumbai", "bombay"]):
            return "mumbai"

        if value == "சென்னை":
            return "chennai"

        if value == "மும்பை":
            return "mumbai"

        if value in {"चेन्नई", "मद्रास"}:
            return "chennai"

        if value in {"मुंबई", "बॉम्बे"}:
            return "mumbai"

        return value

    if step == "service_type":
        if any(word in text for word in [
            "air", "aircargo", "flight", "விமானம்",
            "விமான", "हवाई", "विमान",
        ]):
            return "Air"

        if any(word in text for word in [
            "road", "roadtransport", "lorry", "truck",
            "சாலை", "சாலை வழி", "सड़क", "सड़क",
        ]):
            return "Road"

        if any(word in text for word in [
            "train", "rail", "ரயில்", "ரெயில்",
            "रेल", "ट्रेन",
        ]):
            return "Train"

        return None

    if step == "shipping_type":
        if any(word in text for word in [
            "fcl", "full container", "full load",
            "முழு கன்டெய்னர்", "முழு கண்டெய்னர்",
            "पूरा कंटेनर", "पूर्ण कंटेनर",
        ]):
            return "FCL"

        if any(word in text for word in [
            "lcl", "less than container", "partial load",
            "பகுதி கன்டெய்னர்", "பகுதி கண்டெய்னர்",
            "आंशिक कंटेनर", "कम सामान",
        ]):
            return "LCL"

        return None

    if step == "container_type":
        if "20" in key or any(word in text for word in [
            "இருபது", "बीस",
        ]):
            return "20ft"

        if "40" in key or any(word in text for word in [
            "நாற்பது", "चालीस",
        ]):
            return "40ft"

        return None

    if step == "material_type":
        material_aliases = {
            "General Goods": [
                "general goods", "general", "பொதுப் பொருட்கள்",
                "பொது பொருட்கள்", "सामान्य सामान",
            ],
            "Electronics": [
                "electronics", "electronic", "எலக்ட்ரானிக்ஸ்",
                "மின்னணு பொருட்கள்", "इलेक्ट्रॉनिक्स",
            ],
            "Clothing & Textiles": [
                "clothing", "textiles", "textile", "dress",
                "ஆடைகள்", "துணிகள்", "कपड़े", "वस्त्र",
            ],
            "Food & Perishables": [
                "food", "perishable", "foods",
                "உணவு", "உணவுப் பொருட்கள்", "खाद्य", "खाना",
            ],
            "Fragile Items": [
                "fragile", "glass", "breakable",
                "உடையக்கூடிய பொருட்கள்", "கண்ணாடி",
                "नाजुक सामान", "कांच",
            ],
            "Machinery": [
                "machinery", "machine", "இயந்திரம்",
                "இயந்திரங்கள்", "मशीनरी", "मशीन",
            ],
            "Chemicals": [
                "chemical", "chemicals", "ரசாயனம்",
                "இரசாயனம்", "रसायन",
            ],
            "Pharmaceuticals": [
                "pharmaceutical", "medicine", "medicines",
                "மருந்து", "மருந்துகள்", "दवाइयां", "दवा",
            ],
            "Furniture": [
                "furniture", "மரச்சாமான்கள்",
                "फर्नीचर",
            ],
            "Automotive Parts": [
                "automotive parts", "auto parts", "car parts",
                "வாகன உதிரிபாகங்கள்", "வாகன பாகங்கள்",
                "वाहन के पुर्जे",
            ],
        }

        for material, aliases in material_aliases.items():
            if any(alias in text for alias in aliases):
                return material

        # Preserve exact supported English category names.
        for material in MATERIAL_MULTIPLIERS:
            if normalize_key(material) == key:
                return material

        return None

    if step == "number_of_boxes":
        match = re.fullmatch(r"\s*\+?\d+\s*", value)

        if not match:
            return None

        number = int(value.strip())
        return number if number > 0 else None

    if step == "weight_kg":
        match = re.fullmatch(
            r"\s*\+?\d+(?:\.\d+)?\s*",
            value,
        )

        if not match:
            return None

        weight = float(value.strip())
        return weight if weight > 0 else None

    if step == "payment_mode":
        if any(word in text for word in [
            "cash", "கேஷ்", "பணம்", "नकद",
        ]):
            return "Cash"

        if any(word in text for word in [
            "topay", "to pay", "receiver pays",
            "பெறுபவர் செலுத்த", "பெறுநர் செலுத்த",
            "प्राप्तकर्ता भुगतान",
        ]):
            return "ToPay"

        if any(word in text for word in [
            "credit", "கிரெடிட்", "கடன்",
            "उधार", "क्रेडिट",
        ]):
            return "Credit"

        return None

    return None

def get_customer_rate_quote(db, state):
    service_input = normalize_key(state.get("service_type"))
    material_input = normalize_key(state.get("material_type"))
    payment_input = normalize_key(state.get("payment_mode"))

    service_name = next(
        (
            name for name in SERVICE_RATES
            if normalize_key(name) == service_input
        ),
        None,
    )

    material_name = next(
        (
            name for name in MATERIAL_MULTIPLIERS
            if (
                material_input
                and (
                    material_input == normalize_key(name)
                    or material_input in normalize_key(name)
                    or normalize_key(name) in material_input
                )
            )
        ),
        None,
    )

    payment_name = next(
        (
            name for name in PAYMENT_MULTIPLIERS
            if normalize_key(name) == payment_input
        ),
        None,
    )

    if not service_name or not material_name or not payment_name:
        logger.warning(
            "Customer quote inputs did not match pricing options: "
            "service=%r material=%r payment=%r",
            state.get("service_type"),
            state.get("material_type"),
            state.get("payment_mode"),
        )
        return []

    try:
        weight = float(state.get("weight_kg") or 0)
        boxes = int(state.get("number_of_boxes") or 0)

    except (TypeError, ValueError):
        return []

    if weight <= 0 or boxes <= 0:
        return []

    service = SERVICE_RATES[service_name]

    subtotal = (
        service["base"]
        + weight
        * service["per_kg"]
        * MATERIAL_MULTIPLIERS[material_name]
        + boxes * 75
    )

    price = round(
        max(
            500,
            subtotal * PAYMENT_MULTIPLIERS[payment_name],
        ),
        2,
    )

    return [
        SimpleNamespace(
            freight_price=price,
            currency="INR",
            transit_days=service["days"],
            quote_type="Simulated Demo Estimate",
        )
    ]



def _is_tanglish_message(message):
    """Return True for common Tamil written in Latin characters."""
    text = str(message or "").lower()
    markers = [
        "vanakkam", "enakku", "venum", "irundhu", "evlo",
        "epdi", "enna", "sollunga", "pannunga", "panringa",
        "shipping ku", "rate sollu", "quote venum", "aagum",
        "irukku", "irukka", "illa", "pannu", "enga",
        "chennai la", "engirundhu", "kudunga", "kaatung",
        "contact details sollu", "details sollunga",
    ]
    return not re.search(r"[\u0B80-\u0BFF\u0900-\u097F]", text) and any(
        marker in text for marker in markers
    )


def customer_faq_reply(message, db=None):
    """Answer public website questions using only confirmed SMARTLOGIX details."""

    text = normalize_text(message)
    raw_text = str(message or "").lower()

    # Direct Tamil contact detection
    tamil_contact_words = [
        "தொடர்பு",
        "தொடர்புகளை",
        "தொடர்பு விவரம்",
        "தொடர்பு விவரங்கள்",
        "தொடர்பு விவரங்களை",
        "தொடர்பு விவரங்களைத் தரவும்",
        "தொடர்பு எண்",
        "மொபைல்",
        "மொபைல் எண்",
        "மின்னஞ்சல்",
    ]

    if any(word in raw_text for word in tamil_contact_words):
        return (
            "SMARTLOGIX Customer Care தொடர்பு விவரங்கள்:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "மொபைல் 1: 8124011118\n"
            "மொபைல் 2: 8685180378\n"
            "மின்னஞ்சல்: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM"
        )

    language = detect_customer_language(message)
    tanglish = _is_tanglish_message(message)

    def answer(en, ta, tl=None, hi=None):
        if tanglish:
            return tl or en
        if language == "ta":
            return ta
        if language == "hi":
            return hi or en
        return en

    # Greetings
    if contains_any(text, [
        "hello", "hi", "hey", "good morning", "good afternoon",
        "vanakkam", "வணக்கம்", "नमस्ते", "नमस्कार",
    ]):
        return answer(
            "Hello! Welcome to SMARTLOGIX. I can help with company information, shipping services, shipment tracking, contact details and simulated shipping estimates. Type 'quote' to start a quote.",
            "வணக்கம்! SMARTLOGIX-க்கு வரவேற்கிறோம். நிறுவன விவரங்கள், shipping services, shipment tracking, contact details மற்றும் demo shipping estimate பற்றி உதவ முடியும். Quote தொடங்க 'quote' என்று சொல்லுங்கள்.",
            "Vanakkam! SMARTLOGIX-ku welcome. Company details, shipping services, shipment tracking, contact details, shipping quote ellathukkum help panren. Quote start panna 'quote' nu sollunga.",
            "नमस्ते! SMARTLOGIX में आपका स्वागत है। मैं कंपनी की जानकारी, shipping services, shipment tracking, contact details और demo shipping estimate में मदद कर सकता हूँ। Quote शुरू करने के लिए 'quote' लिखें।",
        )

    # Shipment tracking
    tracking_intent = contains_any(text, [
        "track shipment", "track my", "tracking id", "tracking number",
        "my tracking", "shipment status", "where is my shipment",
        "where's my shipment", "where is my parcel", "where is my package",
        "where is shipment", "shipment enga", "enga irukku", "track pannu",
        "track pannunga", "en shipment", "என் shipment எங்கே",
        "என் பார்சல் எங்கே", "பார்சல் எங்கே", "எங்கே இருக்கிறது",
        "shipment எங்கே", "இந்த shipment எங்கே", "எனது shipment",
        "மற்றும் shipment", "मेरा shipment कहाँ", "मेरा पार्सल कहाँ",
        "शिपमेंट कहाँ", "ट्रैक करें", "ट्रैक करना", "मेरी shipment",
    ])

    if tracking_intent or text.strip() in {"tracking", "track"}:
        match = re.search(r"\bSLX-[A-Z0-9-]+\b", message, re.I)

        if not match:
            return answer(
                "Please provide your Booking ID or Tracking Number. Example: SLX-20261121-0035",
                "உங்கள் Booking ID அல்லது Tracking Number கொடுக்கவும். உதாரணம்: SLX-20261121-0035",
                "Ungal Booking ID illa Tracking Number sollunga. Example: SLX-20261121-0035",
                "कृपया अपना Booking ID या Tracking Number बताएं। उदाहरण: SLX-20261121-0035",
            )

        if db is None:
            return answer(
                "Shipment tracking is temporarily unavailable. Please try again later.",
                "Shipment tracking தற்போது கிடைக்கவில்லை. தயவுசெய்து பிறகு முயற்சிக்கவும்.",
                "Shipment tracking ippo temporarily available illa. Konjam neram kazhichu try pannunga.",
                "Shipment tracking अभी उपलब्ध नहीं है। कृपया बाद में प्रयास करें।",
            )

        tracking_id = match.group()

        shipment = (
            db.query(ShippingOrder)
            .filter(func.lower(ShippingOrder.order_id) == tracking_id.lower())
            .first()
        )

        if not shipment:
            return answer(
                f"Sorry, no shipment was found for Tracking ID: {tracking_id}. Please check your Booking ID and try again.",
                f"மன்னிக்கவும், {tracking_id} என்ற Tracking ID-க்கு shipment கிடைக்கவில்லை. Booking ID-ஐ சரிபார்க்கவும்.",
                f"Sorry, {tracking_id} indha Tracking ID-ku shipment kidaikkala. Booking ID check pannitu try pannunga.",
                f"क्षमा करें, {tracking_id} Tracking ID के लिए कोई shipment नहीं मिला। कृपया Booking ID जांचें।",
            )

        booking_date = (
            shipment.booking_date.strftime("%d-%m-%Y")
            if shipment.booking_date else "Not available"
        )

        origin = shipment.origin or "Not available"
        destination = shipment.destination or "Not available"
        status = shipment.shipment_status or "Not available"
        expected = shipment.expected_delivery or "Not available"

        return answer(
            "Your shipment details are available!\n\n"
            f"Tracking ID: {shipment.order_id}\nOrigin: {origin}\nDestination: {destination}\n"
            f"Shipment Status: {status}\nBooking Date: {booking_date}\n"
            f"Expected Delivery: {expected}\n\nThank you for choosing SMARTLOGIX.",
            "உங்கள் shipment விவரங்கள்:\n\n"
            f"Tracking ID: {shipment.order_id}\nதொடங்கும் இடம்: {origin}\nசேரும் இடம்: {destination}\n"
            f"Shipment நிலை: {status}\nBooking தேதி: {booking_date}\n"
            f"எதிர்பார்க்கப்படும் Delivery: {expected}\n\nSMARTLOGIX-ஐ தேர்ந்தெடுத்ததற்கு நன்றி.",
            "Ungal shipment details:\n\n"
            f"Tracking ID: {shipment.order_id}\nOrigin: {origin}\nDestination: {destination}\n"
            f"Status: {status}\nBooking Date: {booking_date}\n"
            f"Expected Delivery: {expected}\n\nSMARTLOGIX choose pannadhukku nandri.",
            "आपके shipment का विवरण:\n\n"
            f"Tracking ID: {shipment.order_id}\nOrigin: {origin}\nDestination: {destination}\n"
            f"Shipment Status: {status}\nBooking Date: {booking_date}\n"
            f"Expected Delivery: {expected}\n\nSMARTLOGIX चुनने के लिए धन्यवाद।",
        )

    # Contact information
    if contains_any(text, [
        "contact", "contact details", "contact number", "phone number",
        "mobile number", "customer care number", "customer support number",
        "email address", "email id", "your email", "email", "phone",
        "mobile", "how can i contact", "reach you", "reach customer support",
        "contact customer care", "customer support", "customer care",
        "support contact", "need help", "need assistance", "how can i get help",
        "தொடர்பு விவரம்", "தொடர்பு விவரங்கள்", "தொடர்பு விவரங்களை",
        "தொடர்பு எண்", "மொபைல் எண்", "மின்னஞ்சல்",
        "தொடர்பு கொள்ள", "எப்படி தொடர்பு கொள்வது",
        "contact details sollu", "contact number sollunga",
        "संपर्क विवरण", "संपर्क नंबर", "फोन नंबर", "ईमेल", "कैसे संपर्क",
    ]):
        return answer(
            "SMARTLOGIX Customer Care contact details:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "Mobile 1: 8124011118\nMobile 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
            "SMARTLOGIX Customer Care தொடர்பு விவரங்கள்:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "மொபைல் 1: 8124011118\nமொபைல் 2: 8685180378\n"
            "மின்னஞ்சல்: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
            "SMARTLOGIX Customer Care contact details:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "Mobile 1: 8124011118\nMobile 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
            "SMARTLOGIX Customer Care संपर्क विवरण:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "मोबाइल 1: 8124011118\nमोबाइल 2: 8685180378\n"
            "ईमेल: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
        )

    # Company / About
    if contains_any(text, [
        "what is smartlogix", "about smartlogix", "about your company",
        "tell me about smartlogix", "company details", "company information",
        "who are you", "what is this platform", "tell me about the company",
        "smartlogix ai என்றால்", "smartlogix பற்றி", "நிறுவன விவரம்",
        "நிறுவனம் பற்றி", "நிறுவனத்தைப் பற்றி", "ஸ்மார்ட்லாஜிக்ஸ் பற்றி",
        "smartlogix kya hai", "smartlogix के बारे में", "कंपनी की जानकारी",
        "company pathi", "smartlogix pathi", "neenga yaru",
    ]):
        return answer(
            "SMARTLOGIX is a digital shipping and logistics management platform. It brings shipment booking, transportation services and delivery visibility together, helping customers manage shipping more simply and transparently.",
            "SMARTLOGIX என்பது digital shipping மற்றும் logistics management platform. Shipment booking, transportation services மற்றும் delivery tracking visibility ஆகியவற்றை ஒரே தளத்தில் வழங்கி logistics செயல்முறைகளை எளிதாக்குகிறது.",
            "SMARTLOGIX oru digital shipping and logistics management platform. Shipment booking, transportation services, delivery tracking ellathayum ore platform-la manage panna help pannum.",
            "SMARTLOGIX एक digital shipping और logistics management platform है। यह shipment booking, transportation services और delivery visibility को एक ही platform पर जोड़कर logistics को आसान बनाता है।",
        )

    # Shipping services
    service_intent = contains_any(text, [
        "shipping services", "what services", "services do you provide",
        "what services do you offer", "list services", "all services",
        "enna shipping services", "shipping services enna", "enna services provide",
        "என்ன shipping services", "என்ன சேவைகள்", "என்னென்ன சேவைகள்",
        "சேவைகள் என்ன", "சேவைகளின் பட்டியல்",
        "कौन-कौन सी shipping services", "कौन-कौन सी सेवाएं",
        "क्या सेवाएं देते हैं", "सभी सेवाएं",
    ])

    if service_intent:
        return answer(
            "SMARTLOGIX services:\n"
            "1. Surface Cargo – domestic road transportation across India.\n"
            "2. Air Cargo – air freight for urgent and time-sensitive deliveries.\n"
            "3. Ocean Freight – international cargo movement through sea routes.\n"
            "4. Express Delivery – quick and priority delivery.\n"
            "5. FTL / PTL / LTL – full truckload and part-load transportation.\n"
            "6. Door-to-Door – pickup and delivery from origin to destination.\n"
            "7. B2B / B2C Logistics – logistics support for businesses and individuals.\n"
            "8. Reverse Logistics – returns and reverse supply chain movement.",
            "SMARTLOGIX வழங்கும் 8 முக்கிய சேவைகள்:\n"
            "1. Surface Cargo – இந்தியாவுக்குள் சாலை வழி சரக்கு போக்குவரத்து.\n"
            "2. Air Cargo – அவசர மற்றும் விரைவான விமான சரக்கு சேவை.\n"
            "3. Ocean Freight – கடல் வழியாக சர்வதேச சரக்கு போக்குவரத்து.\n"
            "4. Express Delivery – விரைவான மற்றும் முன்னுரிமை delivery.\n"
            "5. FTL / PTL / LTL – முழு truckload மற்றும் பகுதி சரக்கு போக்குவரத்து.\n"
            "6. Door-to-Door – தொடக்க இடத்திலிருந்து destination வரை pickup மற்றும் delivery.\n"
            "7. B2B / B2C Logistics – நிறுவனங்கள் மற்றும் தனிநபர்களுக்கான logistics.\n"
            "8. Reverse Logistics – return shipment மற்றும் reverse supply chain சேவை.",
            "SMARTLOGIX provide panra 8 services:\n"
            "1. Surface Cargo – India full-ah road transport.\n"
            "2. Air Cargo – urgent delivery-ku air freight.\n"
            "3. Ocean Freight – sea route moolama international cargo.\n"
            "4. Express Delivery – fast and priority delivery.\n"
            "5. FTL / PTL / LTL – full truckload and part-load transport.\n"
            "6. Door-to-Door – origin-la pickup panni destination-ku delivery.\n"
            "7. B2B / B2C Logistics – business and individual customer logistics.\n"
            "8. Reverse Logistics – return shipment services.",
            "SMARTLOGIX की 8 मुख्य सेवाएं:\n"
            "1. Surface Cargo – भारत में सड़क मार्ग से माल परिवहन।\n"
            "2. Air Cargo – जरूरी और समय-संवेदनशील डिलीवरी के लिए हवाई माल सेवा।\n"
            "3. Ocean Freight – समुद्री मार्ग से अंतरराष्ट्रीय माल परिवहन।\n"
            "4. Express Delivery – तेज और प्राथमिकता वाली डिलीवरी।\n"
            "5. FTL / PTL / LTL – पूर्ण ट्रकलोड और आंशिक माल परिवहन।\n"
            "6. Door-to-Door – pickup से destination तक delivery।\n"
            "7. B2B / B2C Logistics – व्यवसायों और व्यक्तियों के लिए logistics।\n"
            "8. Reverse Logistics – return shipment और reverse supply chain सेवा।",
        )

    # Individual services
    if contains_any(text, ["surface cargo", "road cargo", "road transport", "தரைவழி சரக்கு", "सड़क परिवहन"]):
        return answer(
            "Surface Cargo provides dependable road transportation for domestic shipments across India.",
            "Surface Cargo என்பது இந்தியாவுக்குள் உள்நாட்டு சரக்குகளுக்கான நம்பகமான சாலை போக்குவரத்து சேவை.",
            "Surface Cargo India-kulla domestic shipment-ku road transport service.",
            "Surface Cargo भारत में घरेलू shipments के लिए सड़क परिवहन सेवा.",
        )

    if contains_any(text, ["air cargo", "air freight", "விமான சரக்கு", "हवाई माल"]):
        return answer(
            "Air Cargo provides air freight solutions for urgent and time-sensitive deliveries.",
            "Air Cargo என்பது அவசர மற்றும் நேரம் முக்கியமான delivery-களுக்கான விமான சரக்கு சேவை.",
            "Air Cargo urgent and time-sensitive delivery-ku airplane moolama shipping service.",
            "Air Cargo जरूरी और समय-संवेदनशील deliveries के लिए हवाई माल सेवा है.",
        )

    if contains_any(text, ["ocean freight", "sea freight", "ship by sea", "கடல் சரக்கு", "समुद्री माल"]):
        return answer(
            "Ocean Freight supports international cargo movement through sea routes and port connections.",
            "Ocean Freight கடல் வழிகள் மற்றும் துறைமுக இணைப்புகள் மூலம் சர்வதேச சரக்கு போக்குவரத்தை ஆதரிக்கிறது.",
            "Ocean Freight sea route and port connections moolama international cargo move pannum.",
            "Ocean Freight समुद्री मार्गों और port connections के जरिए अंतरराष्ट्रीय माल परिवहन करता है.",
        )

    if contains_any(text, ["express delivery", "express shipping", "விரைவு டெலிவரி", "एक्सप्रेस डिलीवरी"]):
        return answer(
            "Express Delivery is intended for quick and priority delivery requirements.",
            "Express Delivery என்பது விரைவான மற்றும் முன்னுரிமை delivery தேவைகளுக்கான சேவை.",
            "Express Delivery quick and priority delivery-ku use aagum.",
            "Express Delivery तेज और प्राथमिकता वाली delivery जरूरतों के लिए है.",
        )

    if contains_any(text, ["door to door", "door-to-door", "வீட்டிலிருந்து", "डोर टू डोर"]):
        return answer(
            "Door-to-Door Logistics offers pickup and delivery from the shipment origin to its destination.",
            "Door-to-Door Logistics என்பது shipment தொடங்கும் இடத்திலிருந்து destination வரை pickup மற்றும் delivery சேவை.",
            "Door-to-Door-na shipment origin-la pickup panni destination varaikkum deliver pannuvanga.",
            "Door-to-Door Logistics में shipment के origin से destination तक pickup और delivery शामिल है.",
        )

    if contains_any(text, ["b2b", "b2c", "business logistics", "வணிக logistics", "व्यापार logistics"]):
        return answer(
            "B2B / B2C Logistics supports business-to-business and business-to-consumer shipping requirements.",
            "B2B / B2C Logistics என்பது நிறுவனங்களுக்கு இடையிலான மற்றும் நிறுவனத்திலிருந்து வாடிக்கையாளருக்கான shipping தேவைகளை ஆதரிக்கிறது.",
            "B2B / B2C Logistics business-to-business and business-to-customer shipping-ku support pannum.",
            "B2B / B2C Logistics व्यवसायों के बीच और व्यवसाय से ग्राहक तक shipping जरूरतों को support करता है.",
        )

    if contains_any(text, ["reverse logistics", "return shipment", "product return", "திரும்ப அனுப்ப", "ரிவர்ஸ் லாஜிஸ்டிக்ஸ்", "रिवर्स लॉजिस्टिक्स"]):
        return answer(
            "Reverse Logistics supports return shipments and reverse supply chain movement.",
            "Reverse Logistics என்பது return shipment மற்றும் reverse supply chain செயல்முறைகளுக்கான சேவை.",
            "Reverse Logistics return shipment and goods thirumba anuppura process-ku support pannum.",
            "Reverse Logistics return shipments और reverse supply chain movement को support करता है.",
        )

    # International shipping
    if contains_any(text, [
        "international shipping", "ship internationally", "international freight",
        "international delivery", "foreign country shipping",
        "வெளிநாட்டு shipping", "வெளிநாட்டுக்கு அனுப்ப", "சர்வதேச shipping",
        "international shipping irukka", "विदेश में सामान भेजना", "अंतरराष्ट्रीय शिपिंग",
    ]):
        return answer(
            "SMARTLOGIX website describes international cargo movement through Ocean Freight. Air Cargo is also listed for urgent air-freight requirements. Please contact Customer Care to confirm a specific country, route and service availability.",
            "SMARTLOGIX website-ல் Ocean Freight மூலம் சர்வதேச சரக்கு போக்குவரத்து குறிப்பிடப்பட்டுள்ளது. அவசர விமான சரக்குகளுக்கு Air Cargo சேவையும் உள்ளது. குறிப்பிட்ட நாடு மற்றும் route-க்கான சேவை கிடைப்பதை Customer Care மூலம் உறுதிப்படுத்தவும்.",
            "SMARTLOGIX website-la Ocean Freight moolama international cargo movement support panranga; urgent shipment-ku Air Cargo-um irukku. Specific country and route available-ah nu Customer Care-kitta confirm pannunga.",
            "SMARTLOGIX website पर Ocean Freight के जरिए अंतरराष्ट्रीय माल परिवहन दिया गया है। जरूरी air freight के लिए Air Cargo भी listed है। किसी खास देश और route की उपलब्धता Customer Care से confirm करें।",
        )

    # Global network
    if contains_any(text, [
        "global network", "network", "transport modes", "multi modal",
        "air ocean land", "global routes", "உலகளாவிய வலையமைப்பு",
        "போக்குவரத்து வழிகள்", "वैश्विक नेटवर्क", "परिवहन के तरीके",
    ]):
        return answer(
            "SMARTLOGIX describes multi-modal logistics connectivity through three transport modes: Air Routes, Ocean Routes and Land Routes.",
            "SMARTLOGIX மூன்று போக்குவரத்து முறைகள் மூலம் multi-modal logistics connectivity வழங்குகிறது: Air Routes, Ocean Routes மற்றும் Land Routes.",
            "SMARTLOGIX-la 3 transport modes irukku: Air Routes, Ocean Routes, Land Routes. Idhu multi-modal logistics connectivity.",
            "SMARTLOGIX तीन transport modes के जरिए multi-modal logistics connectivity बताता है: Air Routes, Ocean Routes और Land Routes.",
        )

    # Public tracking portal
    if contains_any(text, [
        "no login", "without login", "public tracking", "login required",
        "do i need to login", "track without signing", "tracking portal",
        "புகுபதிகை இல்லாமல்", "login தேவையா", "உள்நுழையாமல்",
        "लॉगिन के बिना", "बिना login", "क्या login करना होगा",
    ]):
        return answer(
            "You can check shipment progress in the public tracking portal using the Booking ID received after booking confirmation. Public tracking does not require login. The staff workspace is separate and requires authorized staff login.",
            "Booking confirmation-க்கு பிறகு கிடைக்கும் Booking ID-ஐ பயன்படுத்தி public tracking portal-ல் shipment status பார்க்கலாம். Public tracking-க்கு login தேவையில்லை. Staff workspace-ஐ பயன்படுத்த authorized staff login தேவை.",
            "Booking confirmation-kku apram kidaikkura Booking ID use panni public tracking portal-la shipment status check pannalam. Public tracking-ku login thevai illa. Staff workspace-ku authorized staff login venum.",
            "Booking confirmation के बाद मिले Booking ID से public tracking portal पर shipment status देख सकते हैं। Public tracking के लिए login जरूरी नहीं है। Staff workspace के लिए authorized staff login आवश्यक है।",
        )

    # Staff login
    if contains_any(text, [
        "staff login", "staff workspace", "employee login", "where to login",
        "login for staff", "authorized staff", "பணியாளர் login",
        "कर्मचारी login", "स्टाफ लॉगिन",
    ]):
        return answer(
            "The website provides a Login option for the secure staff workspace. It is intended for authorized staff members. Customers can track shipments publicly using their Booking ID.",
            "Website-ல் secure staff workspace-க்கான Login வசதி உள்ளது. இது authorized staff உறுப்பினர்களுக்கானது. Customers Booking ID மூலம் public tracking செய்யலாம்.",
            "Website-la secure staff workspace-ku Login option irukku. Idhu authorized staff-ku mattum. Customers Booking ID use panni public-ah tracking pannalam.",
            "Website पर secure staff workspace के लिए Login option है। यह authorized staff के लिए है। Customers अपने Booking ID से public tracking कर सकते हैं।",
        )

    # Quote and demo pricing
    if contains_any(text, [
        "quote", "freight price", "shipping price", "shipping rate",
        "booking price", "quote venum", "rate sollu", "shipping rate evlo",
        "விலை என்ன", "shipping rate வேண்டும்", "கட்டணம் எவ்வளவு",
        "शिपिंग रेट", "किराया कितना है", "कोटेशन चाहिए",
    ]):
        return answer(
            "I can collect shipment details and calculate a simulated estimate using SMARTLOGIX demo pricing. It is not a live carrier quote or a saved database freight rate. Type 'quote' or 'Book a shipment' to begin.",
            "SMARTLOGIX demo pricing மூலம் shipment விவரங்களைப் பெற்று demo estimate கணக்கிட முடியும். இது live carrier quote அல்ல; database-ல் சேமிக்கப்பட்ட freight rate-மும் அல்ல. தொடங்க 'quote' என்று சொல்லுங்கள்.",
            "SMARTLOGIX demo pricing use panni shipment details collect panni simulated estimate calculate pannalam. Idhu live carrier quote-um illa, database saved rate-um illa. Start panna 'quote' nu type pannunga.",
            "SMARTLOGIX demo pricing से shipment details लेकर simulated estimate calculate किया जा सकता है। यह live carrier quote या database में saved freight rate नहीं है। शुरू करने के लिए 'quote' लिखें।",
        )

    # FTL / PTL / LTL
    if contains_any(text, [
        "ftl", "ptl", "ltl", "difference between", "ftl meaning", "ltl meaning",
        "ftl na enna", "ltl na enna", "ftl என்றால்", "ltl என்றால்",
        "ftl क्या है", "ltl क्या है", "ptl என்றால்",
    ]):
        return answer(
            "FTL (Full Truck Load) uses the full truck for one shipment. PTL (Part Truck Load) uses part of a truck. LTL (Less than Truck Load) combines smaller shipments in one truck.",
            "FTL (Full Truck Load) என்பது ஒரு shipment-க்கு முழு truck பயன்படுத்துவது. PTL (Part Truck Load) என்பது truck-இன் ஒரு பகுதியை பயன்படுத்துவது. LTL (Less than Truck Load) என்பது பல சிறிய shipments-ஐ ஒரே truck-ல் இணைப்பது.",
            "FTL-na oru shipment-ku full truck use pannuvanga. PTL-na truck-la oru portion use pannuvanga. LTL-na pala small shipments-ah ore truck-la combine pannuvanga.",
            "FTL (Full Truck Load) में एक shipment के लिए पूरा truck इस्तेमाल होता है। PTL (Part Truck Load) में truck का एक हिस्सा उपयोग होता है। LTL में कई छोटे shipments एक truck में combine किए जाते हैं।",
        )

    # E-Way Bill simulation
    if contains_any(text, [
        "eway bill", "e-way bill", "eway bill na enna",
        "e-way bill என்றால்", "ஈ வே பில்", "ई-वे बिल", "ईवे बिल",
    ]):
        return answer(
            "The SMARTLOGIX platform includes E-Way Bill assistance as a simulation. It does not submit an official E-Way Bill to the GST portal.",
            "SMARTLOGIX platform-ல் E-Way Bill assistance simulation வடிவில் உள்ளது. இது அதிகாரப்பூர்வ GST portal-ல் E-Way Bill சமர்ப்பிக்காது.",
            "SMARTLOGIX-la E-Way Bill assistance simulation mattum. Official GST portal-ku E-Way Bill submit pannaadhu.",
            "SMARTLOGIX platform में E-Way Bill सहायता केवल simulation है। यह GST portal पर आधिकारिक E-Way Bill submit नहीं करता।",
        )

    # Delivery time
    if contains_any(text, [
        "delivery time", "how many days", "when will it arrive", "delivery guarantee",
        "on time delivery", "எத்தனை நாள்", "எப்போது வரும்", "டெலிவரி எப்போது",
        "कितने दिन", "कब पहुंचेगा", "delivery कब",
    ]):
        return answer(
            "Delivery time depends on the route and selected service. For an existing shipment, share your Booking ID to check its expected delivery date. SMARTLOGIX does not state a universal delivery-time guarantee on this website.",
            "Delivery நேரம் route மற்றும் தேர்ந்தெடுத்த service-ஐப் பொறுத்தது. ஏற்கனவே booking செய்த shipment-க்கு expected delivery date பார்க்க Booking ID கொடுக்கவும். Website-ல் எல்லா shipments-க்கும் ஒரே delivery guarantee குறிப்பிடப்படவில்லை.",
            "Delivery time route and service-ah depend aagum. Already book pannina shipment-ku expected delivery check panna Booking ID share pannunga. Ella route-kum common delivery guarantee website-la mention pannala.",
            "Delivery time route और selected service पर निर्भर करता है। पहले से booked shipment की expected delivery date देखने के लिए Booking ID दें। Website पर सभी routes के लिए एक समान delivery guarantee नहीं दी गई है।",
        )

    # Pan India
    if contains_any(text, [
        "pan india", "across india", "within india", "all over india",
        "india service", "இந்தியா முழுவதும்", "இந்தியா முழுக்க",
        "पूरे भारत", "भारत में सेवा",
    ]):
        return answer(
            "The website identifies Pan India as its service focus and describes domestic Surface Cargo road transportation across India. Availability for a specific pickup and destination should be confirmed with Customer Care.",
            "Website-ல் Pan India service focus என்று குறிப்பிடப்பட்டுள்ளது. இந்தியா முழுவதும் உள்நாட்டு Surface Cargo road transportation சேவையும் குறிப்பிடப்பட்டுள்ளது. குறிப்பிட்ட pickup மற்றும் destination கிடைப்பதை Customer Care மூலம் உறுதிப்படுத்தவும்.",
            "Website-la Pan India service focus mention pannirukanga. India full-ah domestic Surface Cargo road transport service irukku. Specific pickup and destination available-ah nu Customer Care-kitta confirm pannunga.",
            "Website पर Pan India service focus दिया गया है और पूरे भारत में domestic Surface Cargo road transportation बताया गया है। किसी खास pickup और destination की उपलब्धता Customer Care से confirm करें।",
        )

    # 24/7 tracking
    if contains_any(text, [
        "24/7", "24 hours tracking", "tracking available all day",
        "tracking anytime", "always available tracking",
        "24 மணி நேரம்", "எப்போதும் tracking", "24 घंटे", "चौबीस घंटे",
    ]):
        return answer(
            "The website lists 24/7 digital tracking access. This refers to online shipment tracking access; it does not confirm 24/7 live phone or staffed Customer Care support.",
            "Website-ல் 24/7 digital tracking access என்று குறிப்பிடப்பட்டுள்ளது. இது online shipment tracking வசதியைக் குறிக்கிறது; 24/7 phone அல்லது live Customer Care support என்று உறுதி செய்யவில்லை.",
            "Website-la 24/7 digital tracking access irukku nu mention pannirukanga. Idhu online shipment tracking-ku; 24/7 phone/live Customer Care support nu confirm pannala.",
            "Website पर 24/7 digital tracking access दिया गया है। इसका अर्थ online shipment tracking है; इससे 24/7 live phone या staffed Customer Care support की पुष्टि नहीं होती।",
        )

    # Office address
    if contains_any(text, [
        "office address", "company address", "your address", "office location",
        "where is your office", "address of smartlogix", "அலுவலக முகவரி",
        "நிறுவன முகவரி", "कार्यालय का पता", "कंपनी का पता",
    ]):
        return answer(
            "The website content provided does not list a physical office address. Please contact Customer Care using the published phone numbers or email.",
            "நீங்கள் பகிர்ந்த website தகவலில் physical office address குறிப்பிடப்படவில்லை. கொடுக்கப்பட்ட Customer Care phone numbers அல்லது email மூலம் தொடர்பு கொள்ளவும்.",
            "Neenga share panna website details-la physical office address mention pannala. Published Customer Care phone numbers illa email-la contact pannunga.",
            "आपके साझा किए गए website content में physical office address नहीं दिया गया है। दिए गए Customer Care phone numbers या email से संपर्क करें।",
        )

    # Customer care working hours
    if contains_any(text, [
        "working hours", "opening hours", "office hours", "24 hours support",
        "customer care timing", "support timing", "எத்தனை மணி", "வேலை நேரம்",
        "कार्यालय समय", "काम के घंटे",
    ]):
        return answer(
            "The website provides digital shipment tracking access, but it does not publish Customer Care operating hours. Please use the listed phone numbers or email for enquiries.",
            "Website-ல் digital shipment tracking வசதி உள்ளது. ஆனால் Customer Care செயல்படும் நேரம் குறிப்பிடப்படவில்லை. விசாரணைகளுக்கு கொடுக்கப்பட்ட phone numbers அல்லது email-ஐ பயன்படுத்தவும்.",
            "Website-la digital shipment tracking available. Aana Customer Care working hours mention pannala. Enquiry-ku listed phone numbers illa email use pannunga.",
            "Website पर digital shipment tracking उपलब्ध है, लेकिन Customer Care के operating hours नहीं दिए गए हैं। पूछताछ के लिए दिए गए phone numbers या email का उपयोग करें।",
        )

    return None


@router.post("/customer-chat")
def customer_chat(
    request: CustomerChatRequest,
    db: Session = Depends(get_db),
):
    message = (request.message or "").strip()

    if not message:
        return {
            "reply": "Please enter your message.",
            "conversation_state": {},
            "completed": False,
        }

    state = clean_customer_state(request.conversation_state)
    text = normalize_text(message)

    language = (
        state.get("language")
        or detect_customer_language(message)
    )

    if not state and language == "ta":
        tanglish_words = [
            "venum", "enakku", "irukku", "irukka",
            "pannunga", "panringa", "evlo", "epdi",
            "sollunga", "shipping ku",
        ]

        if any(word in text for word in tanglish_words):
            language = "tanglish"

    if state:
        state["language"] = language

    # Block internal database and staff-only questions.
    private_terms = [
        "total orders", "how many orders", "orders in database",
        "database", "total revenue", "revenue", "total customers",
        "customer list", "customer details", "invoice", "invoices",
        "payments", "paid amount", "outstanding amount",
        "employee list", "staff list", "admin password", "staff password",
        "profit", "internal records",
    ]

    if contains_any(text, private_terms):
        privacy_replies = {
            "en": (
                "I'm the SMARTLOGIX public customer assistant. I can help with "
                "company information, services, contact details, shipment tracking "
                "and simulated shipping estimates. Private database, financial and "
                "internal staff records are not available here."
            ),
            "ta": (
                "நான் SMARTLOGIX public customer assistant. Company details, "
                "services, contact details, shipment tracking மற்றும் demo quote "
                "பற்றி உதவ முடியும். Private database, financial மற்றும் internal "
                "staff தகவல்களை இங்கே வழங்க முடியாது."
            ),
            "hi": (
                "मैं SMARTLOGIX public customer assistant हूँ। मैं company details, "
                "services, contact details, shipment tracking और demo quote में मदद "
                "कर सकता हूँ। Private database, financial और internal staff records "
                "यहाँ उपलब्ध नहीं हैं।"
            ),
        }

        privacy_reply = (
            "Naan SMARTLOGIX public customer assistant. Company details, services, "
            "contact details, shipment tracking, demo quote pathi help panren. "
            "Private database, financial and internal staff details share panna mudiyadhu."
            if language == "ta" and _is_tanglish_message(message)
            else privacy_replies.get(language, privacy_replies["en"])
        )

        return {
            "reply": privacy_reply,
            "conversation_state": state,
            "completed": False,
        }

    # Detect quote requests.
    quote_start = contains_any(
        text,
        [
            "quote",
            "freight price",
            "shipping price",
            "shipping rate",
            "booking price",
            "book a shipment",
            "book shipment",
            "create a booking",
            "shipping estimate",
            "get a quote",

            # Tamil
            "விலை கணக்கிடு",
            "ஷிப்பிங் விலை",
            "கட்டண விவரம்",
            "சரக்கு கட்டணம்",
            "மேற்கோள் வேண்டும்",
            "ஷிப்பிங் கட்டணம்",

            # Tanglish
            "quote venum",
            "shipping rate sollunga",
            "shipping price sollunga",
            "rate sollunga",

            # Hindi
            "शिपिंग कीमत",
            "शिपिंग रेट",
            "किराया बताएं",
            "कोटेशन चाहिए",
        ],
    )

    # Start a new quote or answer a public FAQ.
    if not state:
        if quote_start:
            state = {
                "current_step": "origin",
                "flow_version": CUSTOMER_FLOW_VERSION,
                "language": language,
            }

            return {
                "reply": customer_prompt("origin", language),
                "conversation_state": state,
                "completed": False,
            }

        faq = customer_faq_reply(message, db)

        if faq:
            return {
                "reply": faq,
                "conversation_state": {},
                "completed": False,
            }

        fallback_replies = {
            "en": (
                "Welcome to SMARTLOGIX! I can answer questions about the "
                "company, all 8 shipping services, contact details, global "
                "network and public shipment tracking. I can also calculate "
                "a simulated shipping estimate. Please ask a question or type 'quote'."
            ),
            "ta": (
                "SMARTLOGIX-க்கு வரவேற்கிறோம்! Company விவரங்கள், 8 shipping "
                "services, contact details, global network மற்றும் public shipment "
                "tracking பற்றி கேட்கலாம். Demo shipping estimate-ம் கணக்கிடலாம். "
                "உங்கள் கேள்வியை கேளுங்கள் அல்லது 'quote' என்று சொல்லுங்கள்."
            ),
            "hi": (
                "SMARTLOGIX में आपका स्वागत है! आप company details, 8 shipping "
                "services, contact details, global network और public shipment tracking "
                "के बारे में पूछ सकते हैं। मैं simulated shipping estimate भी calculate "
                "कर सकता हूँ। अपना सवाल पूछें या 'quote' लिखें।"
            ),
        }

        fallback = (
            "SMARTLOGIX-ku welcome! Company details, 8 shipping services, "
            "contact details, global network, shipment tracking pathi kelunga. "
            "Demo shipping estimate-um calculate pannalam. Question kelunga illa 'quote' type pannunga."
            if language == "tanglish" or (
                language == "ta" and _is_tanglish_message(message)
            )
            else fallback_replies.get(language, fallback_replies["en"])
        )

        return {
            "reply": fallback,
            "conversation_state": {},
            "completed": False,
        }

    # Allow FAQs during an active quote.
    if not quote_start:
        faq = customer_faq_reply(message, db)

        if faq:
            return {
                "reply": faq,
                "conversation_state": state,
                "completed": False,
            }

    # Check quote flow version.
    if state.get("flow_version") != CUSTOMER_FLOW_VERSION:
        state = {
            "current_step": "origin",
            "flow_version": CUSTOMER_FLOW_VERSION,
            "language": language,
        }

        return {
            "reply": (
                "Let's start your updated shipping quote. "
                + customer_prompt("origin", language)
            ),
            "conversation_state": state,
            "completed": False,
        }

    # Start another quote if the previous one is completed.
    if state.get("completed"):
        state = {
            "current_step": "origin",
            "flow_version": CUSTOMER_FLOW_VERSION,
            "language": language,
        }

        return {
            "reply": (
                "Let's create another shipping quote. "
                + customer_prompt("origin", language)
            ),
            "conversation_state": state,
            "completed": False,
        }

    step = state.get("current_step", "origin")

    if step not in CUSTOMER_QUOTE_STEPS:
        step = "origin"

    parsed = parse_customer_answer(step, message)

    if parsed is None:
        return {
            "reply": (
                "Sorry, I couldn't understand that answer. "
                + customer_prompt(step, language)
            ),
            "conversation_state": state,
            "completed": False,
        }

    # Validate number of boxes.
    if step == "number_of_boxes":
        try:
            parsed = int(parsed)

            if parsed <= 0:
                raise ValueError

        except (ValueError, TypeError):
            return {
                "reply": "Please enter a valid positive number of boxes.",
                "conversation_state": state,
                "completed": False,
            }

    # Validate shipment weight.
    if step == "weight_kg":
        try:
            parsed = float(parsed)

            if parsed <= 0:
                raise ValueError

        except (ValueError, TypeError):
            return {
                "reply": "Please enter a valid positive shipment weight in kg.",
                "conversation_state": state,
                "completed": False,
            }

    state[step] = parsed

    # Determine the next quote question.
    if step == "shipping_type" and parsed == "LCL":
        state["container_type"] = "LCL"
        next_step = "material_type"

    else:
        index = CUSTOMER_QUOTE_STEPS.index(step) + 1

        next_step = (
            CUSTOMER_QUOTE_STEPS[index]
            if index < len(CUSTOMER_QUOTE_STEPS)
            else None
        )

    if next_step:
        state["current_step"] = next_step

        return {
            "reply": customer_prompt(next_step, language),
            "conversation_state": state,
            "completed": False,
        }

    # Verify all required quote fields.
    required_fields = [
        "origin",
        "destination",
        "service_type",
        "shipping_type",
        "container_type",
        "material_type",
        "number_of_boxes",
        "weight_kg",
        "payment_mode",
    ]

    missing_fields = [
        field
        for field in required_fields
        if not state.get(field)
    ]

    if missing_fields:
        first_missing = missing_fields[0]
        state["current_step"] = first_missing

        return {
            "reply": (
                "Some shipping details are missing. "
                + customer_prompt(first_missing, language)
            ),
            "conversation_state": state,
            "completed": False,
        }

    # Calculate the simulated customer quote.
    quotes = get_customer_rate_quote(db, state)

    state["completed"] = True
    state["current_step"] = "completed"

    if not quotes:
        return {
            "reply": (
                "Sorry, I couldn't calculate the demo estimate because "
                "one or more shipping details did not match the supported "
                "pricing options.\n\n"
                "Please check the service, material and payment mode, "
                "then start a new quote."
            ),
            "conversation_state": state,
            "completed": True,
        }

    quote = quotes[0]
    amount = float(quote.freight_price or 0)
    currency = (quote.currency or "INR").upper()

    price_text = (
        f"₹{amount:,.2f}"
        if currency == "INR"
        else f"{currency} {amount:,.2f}"
    )

    language = state.get("language", "en")

    # Tanglish quote result.
    if language == "tanglish":
        final_reply = (
            "Unga simulated shipping estimate ready aagiduchu!\n\n"
            "Quote Type: Demo Estimate\n"
            f"Origin: {state.get('origin')}\n"
            f"Destination: {state.get('destination')}\n"
            f"Service: {state.get('service_type')}\n"
            f"Shipping Type: {state.get('shipping_type')}\n"
            f"Container: {state.get('container_type')}\n"
            f"Material: {state.get('material_type')}\n"
            f"Number of Boxes: {state.get('number_of_boxes')}\n"
            f"Total Weight: {state.get('weight_kg')} kg\n"
            f"Payment Mode: {state.get('payment_mode')}\n\n"
            f"Estimated Freight Price: {price_text}\n"
            f"Estimated Transit: {quote.transit_days} days\n\n"
            "Indha price namma demo pricing formula base panni "
            "calculate pannirukkom. Idhu live carrier quote illa; "
            "database-la store aana freight rate-um illa.\n\n"
            "----------------------------------------\n"
            "SMARTLOGIX - CUSTOMER CARE\n"
            "Innum details illa shipping assistance venumna "
            "customer care team-ah contact pannunga.\n\n"
            "Customer Care Name: SMARTLOGIX Customer Support Team\n"
            "Mobile Number 1: 8124011118\n"
            "Mobile Number 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM\n\n"
            "Unga shipment-ku enga team help panna ready-ah irukkom!"
        )

    # Tamil quote result.
    elif language == "ta":
        final_reply = (
            "உங்கள் கப்பல் போக்குவரத்து கட்டண மதிப்பீடு தயார்!\n\n"
            "மதிப்பீட்டு வகை: Demo Estimate\n"
            f"தொடங்கும் இடம்: {state.get('origin')}\n"
            f"சேரும் இடம்: {state.get('destination')}\n"
            f"சேவை: {state.get('service_type')}\n"
            f"கப்பல் வகை: {state.get('shipping_type')}\n"
            f"கண்டெய்னர்: {state.get('container_type')}\n"
            f"பொருள் வகை: {state.get('material_type')}\n"
            f"பெட்டிகளின் எண்ணிக்கை: {state.get('number_of_boxes')}\n"
            f"மொத்த எடை: {state.get('weight_kg')} kg\n"
            f"கட்டண முறை: {state.get('payment_mode')}\n\n"
            f"மதிப்பிடப்பட்ட கப்பல் கட்டணம்: {price_text}\n"
            f"மதிப்பிடப்பட்ட போக்குவரத்து நாட்கள்: {quote.transit_days}\n\n"
            "இந்தக் கட்டணம் Demo Pricing Formula அடிப்படையில் "
            "கணக்கிடப்பட்டுள்ளது. இது நேரடி Carrier Quote அல்ல; "
            "Database-ல் சேமிக்கப்பட்ட Freight Rate-ம் அல்ல.\n\n"
            "----------------------------------------\n"
            "SMARTLOGIX - CUSTOMER CARE\n"
            "கூடுதல் உதவிக்கு எங்கள் Customer Care குழுவைத் தொடர்பு கொள்ளுங்கள்.\n\n"
            "Customer Care Name: SMARTLOGIX Customer Support Team\n"
            "Mobile Number 1: 8124011118\n"
            "Mobile Number 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM"
        )

    # Hindi quote result.
    elif language == "hi":
        final_reply = (
            "आपका simulated shipping estimate तैयार है!\n\n"
            "Quote Type: Demo Estimate\n"
            f"Origin: {state.get('origin')}\n"
            f"Destination: {state.get('destination')}\n"
            f"Service: {state.get('service_type')}\n"
            f"Shipping Type: {state.get('shipping_type')}\n"
            f"Container: {state.get('container_type')}\n"
            f"Material: {state.get('material_type')}\n"
            f"Number of Boxes: {state.get('number_of_boxes')}\n"
            f"Total Weight: {state.get('weight_kg')} kg\n"
            f"Payment Mode: {state.get('payment_mode')}\n\n"
            f"Estimated Freight Price: {price_text}\n"
            f"Estimated Transit: {quote.transit_days} days\n\n"
            "यह कीमत SMARTLOGIX के demo pricing formula से गणना की गई है। "
            "यह live carrier quote नहीं है और database में saved freight rate भी नहीं है।\n\n"
            "----------------------------------------\n"
            "SMARTLOGIX - CUSTOMER CARE\n"
            "अधिक सहायता के लिए हमारी Customer Care टीम से संपर्क करें।\n\n"
            "Customer Care Name: SMARTLOGIX Customer Support Team\n"
            "Mobile Number 1: 8124011118\n"
            "Mobile Number 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM"
        )

    # English quote result.
    else:
        final_reply = (
            "Your simulated shipping estimate is ready!\n\n"
            "Quote Type: Simulated Demo Estimate\n"
            f"Origin: {state.get('origin')}\n"
            f"Destination: {state.get('destination')}\n"
            f"Service: {state.get('service_type')}\n"
            f"Shipping Type: {state.get('shipping_type')}\n"
            f"Container: {state.get('container_type')}\n"
            f"Material: {state.get('material_type')}\n"
            f"Number of Boxes: {state.get('number_of_boxes')}\n"
            f"Total Weight: {state.get('weight_kg')} kg\n"
            f"Payment Mode: {state.get('payment_mode')}\n\n"
            f"Estimated Freight Price: {price_text}\n"
            f"Estimated Transit: {quote.transit_days} days\n\n"
            "Pricing is calculated using the same demo pricing formula "
            "as Admin Rate Search. Service type, material type, weight, "
            "box count and payment mode are used in the calculation. "
            "This is not a live carrier quote and is not a "
            "database-stored freight rate.\n\n"
            "----------------------------------------\n"
            "SMARTLOGIX - CUSTOMER CARE\n"
            "For further details or shipping assistance, please contact "
            "our customer care team.\n\n"
            "Customer Care Name: SMARTLOGIX Customer Support Team\n"
            "Mobile Number 1: 8124011118\n"
            "Mobile Number 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM\n\n"
            "Our team will be happy to assist you with your shipment."
        )

    return {
        "reply": final_reply,
        "conversation_state": state,
        "completed": True,
    }


