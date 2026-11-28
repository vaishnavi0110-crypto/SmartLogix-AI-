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
        "a customer's shipment", "customer's shipment",
        "customer shipment", "shipment of a customer",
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
    "total shipment revenue", "total sales",
    "how much revenue", "revenue generated",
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
        "list customers", "show customers",
        "list of customers", "show list of customers",
        "list all customers", "show all customers",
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
        ("top_route",
 r"routes?.*(most|highest|common).*(shipment|booking|order)|most frequently used route|route.*most shipments|most common shipping routes|most common route"),
                (
            "top_destinations",
            r"top\s*\d*\s*destinations?|most popular destinations?|highest shipment destinations?",
        ),
        (
            "dispatched",
            r"how many.*dispatched|currently dispatched|show.*dispatched shipments|list.*dispatched shipments",
        ),
        (
            "awaiting_delivery",
            r"awaiting delivery|shipments awaiting delivery",
        ),
        (
            "transit_list",
            r"show all shipments.*in transit|list.*in transit.*shipments|in transit.*with their ids",
        ),
        (
            "booking_confirmed_list",
            r"show all shipments.*booking confirmed|list.*booking confirmed shipments|shipments with booking confirmed status",
        ),
        (
            "latest_status_updates",
            r"latest shipment status updates|latest status updates|recent shipment status updates",
        ),
        (
    "overdue_actions",
    r"what actions.*overdue|what should.*overdue|recommend.*actions.*overdue|how.*handle.*overdue shipments|actions.*overdue shipments",
),


        ("delayed", r"how many.*delayed|delayed delivery shipments|delayed shipments|overdue shipments|which shipments have been delayed|shipments.*been delayed"),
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
        ("service_type_breakdown", r"active shipping rate count by service type|shipping rate count by service type|shipments?.*by service type|service type.*(breakdown|summary|count)|service wise shipments|how many (air|road|train) shipments|available shipping services|list available shipping services|what shipping services are available"),
        ("service_breakdown", r"total shipments.*shipping type|shipments.*by shipping type|shipping type.*shipment count"),
        ("highest_freight", r"highest freight|maximum freight|shipment.*highest.*freight"),
        ("outstanding_amount", r"(?:detailed|show|get|list|display).*outstanding.*(?:payment|payments|invoice|invoices|information|details)|outstanding.*(?:payment|payments|invoice|invoices).*(?:details|information)"),
        ("payment_summary", r"(invoice|payment|billing).*(status )?summary|summary.*(invoice|payment)"),
        ("overdue_invoices", r"invoices?.*overdue|overdue invoices?|which.*overdue invoices?"),
        ("customer_pending_invoices", r"customers?.*(pending|unpaid).*(invoice|payment)|which customers?.*pending"),
        ("highest_invoice_amount", r"(highest|largest|maximum).*invoice.*(amount|value)|invoice.*(highest|largest|maximum)"),
        ("lowest_invoice_amount", r"(lowest|smallest|minimum).*invoice.*(amount|value)|invoice.*(lowest|smallest|minimum)"),
        ("average_invoice_amount", r"average.*invoice.*amount|average invoice"),
        ("payment_transaction_count", r"(how many|number of|count|total).*payment transactions?|payment transactions?.*(recorded|count|total)"),
        ("pending_payment_count", r"(how many|number of|count).*payments?.*(pending|awaiting)|payments?.*still pending"),
        ("paid_invoice_list", r"(which|show|list).*invoices?.*paid|fully paid invoices?"),
        ("invoice_collection", r"invoice collection performance|invoice collection|collection performance"),
        ("partial_invoices", r"partially paid invoices|partial payment invoices"),
        ("total_paid_amount", r"total paid amount|total payment amount received"),
        ("total_invoice_amount", r"total invoice amount|total invoiced amount"),
        ("paid_invoices", r"how many invoices are paid|number of paid invoices|count of paid invoices"),
        ("unpaid_invoices", r"how many invoices are unpaid|number of unpaid invoices|count of unpaid invoices"),
        ("pending_invoices", r"how many invoices are pending|number of pending invoices|count of pending invoices"),
        ("invoice_count", r"how many invoices|total invoices"),
        ("retention", r"customer retention|retention information|repeat customer percentage|customer repeat rate|customer loyalty|repeat bookings|repeat booking rate|customers? with repeat bookings|customers? who booked more than once"),
        ("staff_count", r"staff role distribution|distribution of staff roles|staff by role|employees by role|how many staff"),
        ("pending_eway", r"pending e[ -]?way bills?|e[ -]?way bills?.*pending"),
        ("eway_summary", r"(generated|show|list|how many|total|summary).*e[ -]?way bills?|e[ -]?way bills?.*(generated|summary|details|count)"),
        ("rate_comparison", r"compare.*active.*inactive.*rates?|active and inactive rates?|active vs inactive rates?"),
        ("documentation", r"incomplete documentation|missing documents|documentation.*incomplete"),
        ("status_comparison", r"compare.*shipment statuses?|shipment status comparison"),
        ("monthly_performance", r"monthly shipment performance|monthly booking performance|monthly shipments?|month wise shipments?"),
        ("latest_booking", r"latest (?:shipment )?booking|last (?:shipment )?booking|most recent (?:shipment )?booking"),
        ("recent_orders", r"recent shipments|recent bookings|latest (five|5) bookings|last (five|5) bookings"),
        ("booking_details", r"shipment details.*booking|booking details|details.*booking id"),
        ("crm_performance", r"crm performance summary|crm summary|customer relationship performance"),
        ("crm_follow_up", r"how can a crm manager follow up with customers|crm manager.*follow.?up|customer follow.?up strategies|how to follow up with customers"),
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
        if status_of(o) == "delayed"
    ]

    overdue = [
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
        "overdue": overdue,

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

    
    if intent == "transit":
        return f"Shipments currently in transit: {len(data['transit'])}."

    if intent == "dispatched":
        matches = [
            o for o in orders
            if (o.shipment_status or "").strip().lower() == "dispatched"
        ]
        return (
            f"Dispatched Shipments: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:30], 1)
            )
        )

    if intent == "awaiting_delivery":
        matches = [
            o for o in orders
            if (o.shipment_status or "").strip().lower()
            in {"in transit", "dispatched"}
        ]
        return (
            f"Shipments Awaiting Delivery: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Expected: {safe_text(o.expected_delivery)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:30], 1)
            )
        )

    if intent == "transit_list":
        matches = data["transit"]
        return (
            f"Shipments Currently In Transit: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:30], 1)
            )
        )

    if intent == "booking_confirmed_list":
        matches = [
            o for o in orders
            if (o.shipment_status or "").strip().lower()
            == "booking confirmed"
        ]
        return (
            f"Booking Confirmed Shipments: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:30], 1)
            )
        )

    if intent == "latest_status_updates":
        matches = sorted(
            orders,
            key=lambda o: (
    str(
        getattr(o, "updated_at", None)
        or getattr(o, "created_at", None)
        or ""
    ),
    str(getattr(o, "order_id", "") or ""),
),
            reverse=True,
        )
        return (
            "Latest Shipment Status Updates:\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:10], 1)
            )
        )


    if intent == "transit_list":
        matches = data["transit"]
        return (
            f"Shipments Currently In Transit: {len(matches)}\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:30], 1)
            )
        )

    if intent == "latest_status_updates":
        matches = sorted(
            orders,
            key=lambda o: (
                getattr(o, "updated_at", None)
                or getattr(o, "created_at", None)
                or getattr(o, "id", 0)
            ),
            reverse=True,
        )
        return (
            "Latest Shipment Status Updates:\n"
            + "\n".join(
                f"{i}. {o.order_id} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(matches[:10], 1)
            )
        )

    if intent == "cancelled":
        return f"Cancelled shipments: {len(data['cancelled'])}."

    if intent == "pending":
        return (
            "Pending / booking-confirmed shipments: "
            f"{len(data['pending'])}."
        )
    if intent == "overdue_actions":
        return (
            "Recommended actions for overdue shipments:\n\n"
            "1. Check the latest shipment tracking update.\n"
            "2. Contact the carrier or transport team immediately.\n"
            "3. Confirm the reason for the delivery delay.\n"
            "4. Contact the customer and explain the delay.\n"
            "5. Provide a revised expected delivery date.\n"
            "6. Escalate critical or repeatedly delayed shipments.\n"
            "7. Record the reason and action taken in the system.\n"
            "8. Monitor the shipment until successful delivery.\n\n"
            "Important: An overdue shipment is not automatically "
            "a shipment with Delayed status. Check its actual status "
            "and expected delivery date separately."
        )

    if intent == "delayed":
        delayed = data["delayed"]
        overdue = data["overdue"]

        lines = [
            f"Actual Delayed Shipments: {len(delayed)}"
        ]

        if delayed:
            lines.extend(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(delayed[:30], 1)
            )
        else:
            lines.append("No shipments with Delayed status.")

        lines.append(
            f"\nOverdue Shipments (past expected date): {len(overdue)}"
        )

        if overdue:
            lines.extend(
                f"{i}. {o.order_id} | "
                f"Customer: {safe_text(o.customer_name)} | "
                f"Expected: {safe_text(o.expected_delivery)} | "
                f"Status: {safe_text(o.shipment_status)}"
                for i, o in enumerate(overdue[:30], 1)
            )
        else:
            lines.append("No overdue shipments found.")

        return "\n".join(lines)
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
                f"{i}. {data['customer_names'].get(key, key)} - {value} bookings"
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
            f"{i}. {data['customer_names'].get(key, key)} - {value} shipments"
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
            f"{i}. {data['customer_names'].get(key, key)} - {money(value)}"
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
                f"{i}. {labels.get(key, key)} - {money(value)}"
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
                    f"{i}. {key} - {value} shipments"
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
                    f"{i}. {key} - {value} shipments"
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
        "unpaid_invoices",
        "total_paid_amount",
        "outstanding_amount",
        "total_invoice_amount",
        "invoice_collection",
        "customer_pending_invoices",
        "highest_invoice_amount",
        "lowest_invoice_amount",
        "average_invoice_amount",
        "payment_transaction_count",
        "pending_payment_count",
        "paid_invoice_list",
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

        if intent == "customer_pending_invoices":
            details = []
            for invoice_item, info in zip(invoices, statuses):
                if info["outstanding"] <= 0:
                    continue
                linked_order = next(
                    (o for o in orders if o.order_id == invoice_item.order_id),
                    None,
                )
                customer = safe_text(
                    linked_order.customer_name if linked_order else None,
                    "Customer not linked",
                )
                details.append(
                    f"{customer} | {invoice_item.invoice_number} | "
                    f"{info['status']} | Outstanding: {money(info['outstanding'])}"
                )
            return (
                "Customers with pending invoice payments:\n"
                + ("\n".join(details) if details else "No outstanding customer invoices found.")
            )

        if intent == "highest_invoice_amount":
            if not invoices:
                return "No invoices are available."
            item = max(invoices, key=lambda x: float(x.total_amount or 0))
            return f"Highest invoice: {item.invoice_number} | Amount: {money(item.total_amount)}"

        if intent == "lowest_invoice_amount":
            if not invoices:
                return "No invoices are available."
            item = min(invoices, key=lambda x: float(x.total_amount or 0))
            return f"Lowest invoice: {item.invoice_number} | Amount: {money(item.total_amount)}"

        if intent == "average_invoice_amount":
            average = billed / len(invoices) if invoices else 0
            return f"Average invoice amount: {money(average)}."

        if intent == "payment_transaction_count":
            return f"Total payment transactions recorded: {len(data['payments'])}."

        if intent == "pending_payment_count":
            return f"Pending payment transactions: {len(data['payment_pending'])}."

        if intent == "paid_invoice_list":
            details = [
                f"{item.invoice_number} | {money(info['total_amount'])}"
                for item, info in zip(invoices, statuses)
                if info["status"] == "Paid"
            ]
            return (
                "Fully paid invoices:\n"
                + ("\n".join(details) if details else "No fully paid invoices found.")
            )

        if intent == "invoice_count":
            return f"Total invoices in database: {len(invoices)}."

        if intent == "paid_invoices":
            return f"Paid invoices: {paid}."

        if intent == "partial_invoices":
            return f"Partially paid invoices: {partial}."

        if intent == "unpaid_invoices":
            return f"Unpaid invoices: {pending + overdue}."

        if intent == "pending_invoices":
            return f"Pending invoices: {pending}."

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

    if intent == "crm_performance":
        total = data["total"]
        delivered_count = len(data["delivered"])

        delivery_rate = (
            delivered_count / total * 100
            if total
            else 0
        )

        return (
            "CRM PERFORMANCE SUMMARY\n"
            f"Total shipments: {total}\n"
            f"Delivered: {delivered_count}\n"
            f"In transit: {len(data['transit'])}\n"
            f"Pending / booking confirmed: {len(data['pending'])}\n"
            f"Delayed: {len(data['delayed'])}\n"
            f"Unique customers: {len(data['customers'])}\n"
            f"Delivery completion rate: {delivery_rate:.2f}%"
        )

    if intent == "crm_follow_up":
        return (
            "CRM CUSTOMER FOLLOW-UP GUIDELINES\n"
            "1. Booking confirmation: Contact customers after a booking is created and share the booking ID.\n"
            "2. Shipment updates: Send tracking updates when a shipment is dispatched or its status changes.\n"
            "3. Delay follow-up: For overdue shipments, inform the customer, explain the latest status, and share the revised ETA when available.\n"
            "4. Delivery confirmation: Confirm successful delivery and ask whether the shipment arrived in good condition.\n"
            "5. Customer feedback: Record feedback, complaints, and resolution actions in the customer history.\n"
            "6. Next-step reminder: Follow up on unresolved shipment queries until they are closed.\n"
            "Tip: Record the contact date, communication channel, customer response, and next follow-up date."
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
    "list_customer_names", "customer_details", "customer_shipments","top_customer_orders",
    "multiple_bookings", "top_route", "top_destinations",
    "origin", "destination", "recent_orders", "latest_booking",
    "top_customer_orders", "multiple_bookings", "top_route", "top_destinations","service_type_breakdown","crm_performance","crm_follow_up",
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
    "service_type_breakdown","customers","dispatched","overdue_actions",
    "awaiting_delivery","transit_list","latest_status_updates","booking_confirmed_list",
}
ACCOUNTS_ALLOWED_INTENTS = {
    "invoice_count",    
    "paid_invoices",
    "unpaid_invoices",
    "partial_invoices",
    "pending_invoices",
    "overdue_invoices",
    "payment_summary",
    "total_paid_amount",
    "outstanding_amount",
    "total_invoice_amount",
    "invoice_collection",
    "customer_pending_invoices",
    "highest_invoice_amount",
    "lowest_invoice_amount",
    "average_invoice_amount",
    "payment_transaction_count",
    "pending_payment_count",
    "paid_invoice_list",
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
        "finance", "financial",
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

        if role in ("crm", "customer"):
            return response(
                f"Shipment ID: {order.order_id}\n"
                f"Shipment Status: {order.shipment_status or 'Unknown'}",
                "Shipping Database",
            )

        if role in ("admin", "operations"):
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
            "origin": "à®‰à®™à¯à®•à®³à¯ shipping quote à®¤à¯Šà®Ÿà®™à¯à®•à¯à®µà¯‹à®®à¯! à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯ à®…à®©à¯à®ªà¯à®ªà¯à®®à¯ à®Šà®°à¯ à®…à®²à¯à®²à®¤à¯ 6 à®‡à®²à®•à¯à®• pincode à®Žà®©à¯à®©?",
            "destination": "à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯ à®šà¯†à®©à¯à®±à®Ÿà¯ˆà®¯ à®µà¯‡à®£à¯à®Ÿà®¿à®¯ à®Šà®°à¯ à®…à®²à¯à®²à®¤à¯ 6 à®‡à®²à®•à¯à®• pincode à®Žà®©à¯à®©?",
            "service_type": "à®Žà®¨à¯à®¤ service à®µà¯‡à®£à¯à®Ÿà¯à®®à¯? Air, Road à®…à®²à¯à®²à®¤à¯ Train?",
            "shipping_type": "à®Žà®¨à¯à®¤ shipping type à®µà¯‡à®£à¯à®Ÿà¯à®®à¯? FCL à®…à®²à¯à®²à®¤à¯ LCL?",
            "container_type": "à®Žà®¨à¯à®¤ container size à®µà¯‡à®£à¯à®Ÿà¯à®®à¯? 20ft à®…à®²à¯à®²à®¤à¯ 40ft?",
            "material_type": "à®Žà®©à¯à®© à®ªà¯Šà®°à¯à®³à¯ à®…à®©à¯à®ªà¯à®ªà¯à®•à®¿à®±à¯€à®°à¯à®•à®³à¯? General Goods, Electronics, Clothing, Food, Fragile Items, Machinery à®…à®²à¯à®²à®¤à¯ Furniture.",
            "number_of_boxes": "à®Žà®¤à¯à®¤à®©à¯ˆ boxes à®…à®²à¯à®²à®¤à¯ packages à®…à®©à¯à®ªà¯à®ªà¯à®•à®¿à®±à¯€à®°à¯à®•à®³à¯?",
            "weight_kg": "à®®à¯Šà®¤à¯à®¤ shipment weight à®Žà®¤à¯à®¤à®©à¯ˆ kg?",
            "payment_mode": "à®Žà®¨à¯à®¤ payment mode à®µà¯‡à®£à¯à®Ÿà¯à®®à¯? Cash, ToPay à®…à®²à¯à®²à®¤à¯ Credit?",
        },
        "hi": {
            "origin": "à¤†à¤ªà¤•à¤¾ shipping quote à¤¶à¥à¤°à¥‚ à¤•à¤°à¤¤à¥‡ à¤¹à¥ˆà¤‚! à¤¸à¤¾à¤®à¤¾à¤¨ à¤•à¤¹à¤¾à¤ à¤¸à¥‡ à¤­à¥‡à¤œà¤¨à¤¾ à¤¹à¥ˆ? à¤¶à¤¹à¤° à¤¯à¤¾ 6 à¤…à¤‚à¤•à¥‹à¤‚ à¤•à¤¾ pincode à¤¬à¤¤à¤¾à¤à¤‚à¥¤",
            "destination": "à¤¸à¤¾à¤®à¤¾à¤¨ à¤•à¤¿à¤¸ à¤¶à¤¹à¤° à¤¯à¤¾ à¤¸à¥à¤¥à¤¾à¤¨ à¤ªà¤° à¤­à¥‡à¤œà¤¨à¤¾ à¤¹à¥ˆ? à¤¶à¤¹à¤° à¤¯à¤¾ 6 à¤…à¤‚à¤•à¥‹à¤‚ à¤•à¤¾ pincode à¤¬à¤¤à¤¾à¤à¤‚à¥¤",
            "service_type": "à¤†à¤ªà¤•à¥‹ à¤•à¥Œà¤¨-à¤¸à¥€ à¤¸à¥‡à¤µà¤¾ à¤šà¤¾à¤¹à¤¿à¤: Air, Road à¤¯à¤¾ Train?",
            "shipping_type": "à¤†à¤ªà¤•à¥‹ à¤•à¥Œà¤¨-à¤¸à¤¾ shipping type à¤šà¤¾à¤¹à¤¿à¤: FCL à¤¯à¤¾ LCL?",
            "container_type": "à¤†à¤ªà¤•à¥‹ à¤•à¥Œà¤¨-à¤¸à¤¾ container size à¤šà¤¾à¤¹à¤¿à¤: 20ft à¤¯à¤¾ 40ft?",
            "material_type": "à¤†à¤ª à¤•à¥Œà¤¨-à¤¸à¤¾ à¤¸à¤¾à¤®à¤¾à¤¨ à¤­à¥‡à¤œ à¤°à¤¹à¥‡ à¤¹à¥ˆà¤‚? General Goods, Electronics, Clothing, Food, Fragile Items, Machinery à¤¯à¤¾ Furniture.",
            "number_of_boxes": "à¤†à¤ª à¤•à¤¿à¤¤à¤¨à¥‡ boxes à¤¯à¤¾ packages à¤­à¥‡à¤œ à¤°à¤¹à¥‡ à¤¹à¥ˆà¤‚?",
            "weight_kg": "à¤†à¤ªà¤•à¥‡ shipment à¤•à¤¾ à¤•à¥à¤² à¤µà¤œà¤¨ à¤•à¤¿à¤¤à¤¨à¥‡ kg à¤¹à¥ˆ?",
            "payment_mode": "à¤†à¤ª à¤•à¥Œà¤¨-à¤¸à¤¾ payment mode à¤ªà¤¸à¤‚à¤¦ à¤•à¤°à¥‡à¤‚à¤—à¥‡: Cash, ToPay à¤¯à¤¾ Credit?",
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
        "à¥¦à¥§à¥¨à¥©à¥ªà¥«à¥¬à¥­à¥®à¥¯à¯¦à¯§à¯¨à¯©à¯ªà¯«à¯¬à¯­à¯®à¯¯",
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

        if value == "à®šà¯†à®©à¯à®©à¯ˆ":
            return "chennai"

        if value == "à®®à¯à®®à¯à®ªà¯ˆ":
            return "mumbai"

        if value in {"à¤šà¥‡à¤¨à¥à¤¨à¤ˆ", "à¤®à¤¦à¥à¤°à¤¾à¤¸"}:
            return "chennai"

        if value in {"à¤®à¥à¤‚à¤¬à¤ˆ", "à¤¬à¥‰à¤®à¥à¤¬à¥‡"}:
            return "mumbai"

        return value

    if step == "service_type":
        if any(word in text for word in [
            "air", "aircargo", "flight", "à®µà®¿à®®à®¾à®©à®®à¯",
            "à®µà®¿à®®à®¾à®©", "à¤¹à¤µà¤¾à¤ˆ", "à¤µà¤¿à¤®à¤¾à¤¨",
        ]):
            return "Air"

        if any(word in text for word in [
            "road", "roadtransport", "lorry", "truck",
            "à®šà®¾à®²à¯ˆ", "à®šà®¾à®²à¯ˆ à®µà®´à®¿", "à¤¸à¤¡à¤¼à¤•", "à¤¸à¥œà¤•",
        ]):
            return "Road"

        if any(word in text for word in [
            "train", "rail", "à®°à®¯à®¿à®²à¯", "à®°à¯†à®¯à®¿à®²à¯",
            "à¤°à¥‡à¤²", "à¤Ÿà¥à¤°à¥‡à¤¨",
        ]):
            return "Train"

        return None

    if step == "shipping_type":
        if any(word in text for word in [
            "fcl", "full container", "full load",
            "à®®à¯à®´à¯ à®•à®©à¯à®Ÿà¯†à®¯à¯à®©à®°à¯", "à®®à¯à®´à¯ à®•à®£à¯à®Ÿà¯†à®¯à¯à®©à®°à¯",
            "à¤ªà¥‚à¤°à¤¾ à¤•à¤‚à¤Ÿà¥‡à¤¨à¤°", "à¤ªà¥‚à¤°à¥à¤£ à¤•à¤‚à¤Ÿà¥‡à¤¨à¤°",
        ]):
            return "FCL"

        if any(word in text for word in [
            "lcl", "less than container", "partial load",
            "à®ªà®•à¯à®¤à®¿ à®•à®©à¯à®Ÿà¯†à®¯à¯à®©à®°à¯", "à®ªà®•à¯à®¤à®¿ à®•à®£à¯à®Ÿà¯†à®¯à¯à®©à®°à¯",
            "à¤†à¤‚à¤¶à¤¿à¤• à¤•à¤‚à¤Ÿà¥‡à¤¨à¤°", "à¤•à¤® à¤¸à¤¾à¤®à¤¾à¤¨",
        ]):
            return "LCL"

        return None

    if step == "container_type":
        if "20" in key or any(word in text for word in [
            "à®‡à®°à¯à®ªà®¤à¯", "à¤¬à¥€à¤¸",
        ]):
            return "20ft"

        if "40" in key or any(word in text for word in [
            "à®¨à®¾à®±à¯à®ªà®¤à¯", "à¤šà¤¾à¤²à¥€à¤¸",
        ]):
            return "40ft"

        return None

    if step == "material_type":
        material_aliases = {
            "General Goods": [
                "general goods", "general", "à®ªà¯Šà®¤à¯à®ªà¯ à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯",
                "à®ªà¯Šà®¤à¯ à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯", "à¤¸à¤¾à¤®à¤¾à¤¨à¥à¤¯ à¤¸à¤¾à¤®à¤¾à¤¨",
            ],
            "Electronics": [
                "electronics", "electronic", "à®Žà®²à®•à¯à®Ÿà¯à®°à®¾à®©à®¿à®•à¯à®¸à¯",
                "à®®à®¿à®©à¯à®©à®£à¯ à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯", "à¤‡à¤²à¥‡à¤•à¥à¤Ÿà¥à¤°à¥‰à¤¨à¤¿à¤•à¥à¤¸",
            ],
            "Clothing & Textiles": [
                "clothing", "textiles", "textile", "dress",
                "à®†à®Ÿà¯ˆà®•à®³à¯", "à®¤à¯à®£à®¿à®•à®³à¯", "à¤•à¤ªà¤¡à¤¼à¥‡", "à¤µà¤¸à¥à¤¤à¥à¤°",
            ],
            "Food & Perishables": [
                "food", "perishable", "foods",
                "à®‰à®£à®µà¯", "à®‰à®£à®µà¯à®ªà¯ à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯", "à¤–à¤¾à¤¦à¥à¤¯", "à¤–à¤¾à¤¨à¤¾",
            ],
            "Fragile Items": [
                "fragile", "glass", "breakable",
                "à®‰à®Ÿà¯ˆà®¯à®•à¯à®•à¯‚à®Ÿà®¿à®¯ à®ªà¯Šà®°à¯à®Ÿà¯à®•à®³à¯", "à®•à®£à¯à®£à®¾à®Ÿà®¿",
                "à¤¨à¤¾à¤œà¥à¤• à¤¸à¤¾à¤®à¤¾à¤¨", "à¤•à¤¾à¤‚à¤š",
            ],
            "Machinery": [
                "machinery", "machine", "à®‡à®¯à®¨à¯à®¤à®¿à®°à®®à¯",
                "à®‡à®¯à®¨à¯à®¤à®¿à®°à®™à¯à®•à®³à¯", "à¤®à¤¶à¥€à¤¨à¤°à¥€", "à¤®à¤¶à¥€à¤¨",
            ],
            "Chemicals": [
                "chemical", "chemicals", "à®°à®šà®¾à®¯à®©à®®à¯",
                "à®‡à®°à®šà®¾à®¯à®©à®®à¯", "à¤°à¤¸à¤¾à¤¯à¤¨",
            ],
            "Pharmaceuticals": [
                "pharmaceutical", "medicine", "medicines",
                "à®®à®°à¯à®¨à¯à®¤à¯", "à®®à®°à¯à®¨à¯à®¤à¯à®•à®³à¯", "à¤¦à¤µà¤¾à¤‡à¤¯à¤¾à¤‚", "à¤¦à¤µà¤¾",
            ],
            "Furniture": [
                "furniture", "à®®à®°à®šà¯à®šà®¾à®®à®¾à®©à¯à®•à®³à¯",
                "à¤«à¤°à¥à¤¨à¥€à¤šà¤°",
            ],
            "Automotive Parts": [
                "automotive parts", "auto parts", "car parts",
                "à®µà®¾à®•à®© à®‰à®¤à®¿à®°à®¿à®ªà®¾à®•à®™à¯à®•à®³à¯", "à®µà®¾à®•à®© à®ªà®¾à®•à®™à¯à®•à®³à¯",
                "à¤µà¤¾à¤¹à¤¨ à¤•à¥‡ à¤ªà¥à¤°à¥à¤œà¥‡",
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
            "cash", "à®•à¯‡à®·à¯", "à®ªà®£à®®à¯", "à¤¨à¤•à¤¦",
        ]):
            return "Cash"

        if any(word in text for word in [
            "topay", "to pay", "receiver pays",
            "à®ªà¯†à®±à¯à®ªà®µà®°à¯ à®šà¯†à®²à¯à®¤à¯à®¤", "à®ªà¯†à®±à¯à®¨à®°à¯ à®šà¯†à®²à¯à®¤à¯à®¤",
            "à¤ªà¥à¤°à¤¾à¤ªà¥à¤¤à¤•à¤°à¥à¤¤à¤¾ à¤­à¥à¤—à¤¤à¤¾à¤¨",
        ]):
            return "ToPay"

        if any(word in text for word in [
            "credit", "à®•à®¿à®°à¯†à®Ÿà®¿à®Ÿà¯", "à®•à®Ÿà®©à¯",
            "à¤‰à¤§à¤¾à¤°", "à¤•à¥à¤°à¥‡à¤¡à¤¿à¤Ÿ",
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
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯à®•à®³à¯ˆ",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®®à¯",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯ˆ",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯ˆà®¤à¯ à®¤à®°à®µà¯à®®à¯",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®Žà®£à¯",
        "à®®à¯Šà®ªà¯ˆà®²à¯",
        "à®®à¯Šà®ªà¯ˆà®²à¯ à®Žà®£à¯",
        "à®®à®¿à®©à¯à®©à®žà¯à®šà®²à¯",
    ]

    if any(word in raw_text for word in tamil_contact_words):
        return (
            "SMARTLOGIX Customer Care à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "à®®à¯Šà®ªà¯ˆà®²à¯ 1: 8124011118\n"
            "à®®à¯Šà®ªà¯ˆà®²à¯ 2: 8685180378\n"
            "à®®à®¿à®©à¯à®©à®žà¯à®šà®²à¯: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM"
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
        "vanakkam", "à®µà®£à®•à¯à®•à®®à¯", "à¤¨à¤®à¤¸à¥à¤¤à¥‡", "à¤¨à¤®à¤¸à¥à¤•à¤¾à¤°",
    ]):
        return answer(
            "Hello! Welcome to SMARTLOGIX. I can help with company information, shipping services, shipment tracking, contact details and simulated shipping estimates. Type 'quote' to start a quote.",
            "à®µà®£à®•à¯à®•à®®à¯! SMARTLOGIX-à®•à¯à®•à¯ à®µà®°à®µà¯‡à®±à¯à®•à®¿à®±à¯‹à®®à¯. à®¨à®¿à®±à¯à®µà®© à®µà®¿à®µà®°à®™à¯à®•à®³à¯, shipping services, shipment tracking, contact details à®®à®±à¯à®±à¯à®®à¯ demo shipping estimate à®ªà®±à¯à®±à®¿ à®‰à®¤à®µ à®®à¯à®Ÿà®¿à®¯à¯à®®à¯. Quote à®¤à¯Šà®Ÿà®™à¯à®• 'quote' à®Žà®©à¯à®±à¯ à®šà¯Šà®²à¯à®²à¯à®™à¯à®•à®³à¯.",
            "Vanakkam! SMARTLOGIX-ku welcome. Company details, shipping services, shipment tracking, contact details, shipping quote ellathukkum help panren. Quote start panna 'quote' nu sollunga.",
            "à¤¨à¤®à¤¸à¥à¤¤à¥‡! SMARTLOGIX à¤®à¥‡à¤‚ à¤†à¤ªà¤•à¤¾ à¤¸à¥à¤µà¤¾à¤—à¤¤ à¤¹à¥ˆà¥¤ à¤®à¥ˆà¤‚ à¤•à¤‚à¤ªà¤¨à¥€ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€, shipping services, shipment tracking, contact details à¤”à¤° demo shipping estimate à¤®à¥‡à¤‚ à¤®à¤¦à¤¦ à¤•à¤° à¤¸à¤•à¤¤à¤¾ à¤¹à¥‚à¤à¥¤ Quote à¤¶à¥à¤°à¥‚ à¤•à¤°à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ 'quote' à¤²à¤¿à¤–à¥‡à¤‚à¥¤",
        )

    # Shipment tracking
    tracking_intent = contains_any(text, [
        "track shipment", "track my", "tracking id", "tracking number",
        "my tracking", "shipment status", "where is my shipment",
        "where's my shipment", "where is my parcel", "where is my package",
        "where is shipment", "shipment enga", "enga irukku", "track pannu",
        "track pannunga", "en shipment", "à®Žà®©à¯ shipment à®Žà®™à¯à®•à¯‡",
        "à®Žà®©à¯ à®ªà®¾à®°à¯à®šà®²à¯ à®Žà®™à¯à®•à¯‡", "à®ªà®¾à®°à¯à®šà®²à¯ à®Žà®™à¯à®•à¯‡", "à®Žà®™à¯à®•à¯‡ à®‡à®°à¯à®•à¯à®•à®¿à®±à®¤à¯",
        "shipment à®Žà®™à¯à®•à¯‡", "à®‡à®¨à¯à®¤ shipment à®Žà®™à¯à®•à¯‡", "à®Žà®©à®¤à¯ shipment",
        "à®®à®±à¯à®±à¯à®®à¯ shipment", "à¤®à¥‡à¤°à¤¾ shipment à¤•à¤¹à¤¾à¤", "à¤®à¥‡à¤°à¤¾ à¤ªà¤¾à¤°à¥à¤¸à¤² à¤•à¤¹à¤¾à¤",
        "à¤¶à¤¿à¤ªà¤®à¥‡à¤‚à¤Ÿ à¤•à¤¹à¤¾à¤", "à¤Ÿà¥à¤°à¥ˆà¤• à¤•à¤°à¥‡à¤‚", "à¤Ÿà¥à¤°à¥ˆà¤• à¤•à¤°à¤¨à¤¾", "à¤®à¥‡à¤°à¥€ shipment",
    ])

    if tracking_intent or text.strip() in {"tracking", "track"}:
        match = re.search(r"\bSLX-[A-Z0-9-]+\b", message, re.I)

        if not match:
            return answer(
                "Please provide your Booking ID or Tracking Number. Example: SLX-20261121-0035",
                "à®‰à®™à¯à®•à®³à¯ Booking ID à®…à®²à¯à®²à®¤à¯ Tracking Number à®•à¯Šà®Ÿà¯à®•à¯à®•à®µà¯à®®à¯. à®‰à®¤à®¾à®°à®£à®®à¯: SLX-20261121-0035",
                "Ungal Booking ID illa Tracking Number sollunga. Example: SLX-20261121-0035",
                "à¤•à¥ƒà¤ªà¤¯à¤¾ à¤…à¤ªà¤¨à¤¾ Booking ID à¤¯à¤¾ Tracking Number à¤¬à¤¤à¤¾à¤à¤‚à¥¤ à¤‰à¤¦à¤¾à¤¹à¤°à¤£: SLX-20261121-0035",
            )

        if db is None:
            return answer(
                "Shipment tracking is temporarily unavailable. Please try again later.",
                "Shipment tracking à®¤à®±à¯à®ªà¯‹à®¤à¯ à®•à®¿à®Ÿà¯ˆà®•à¯à®•à®µà®¿à®²à¯à®²à¯ˆ. à®¤à®¯à®µà¯à®šà¯†à®¯à¯à®¤à¯ à®ªà®¿à®±à®•à¯ à®®à¯à®¯à®±à¯à®šà®¿à®•à¯à®•à®µà¯à®®à¯.",
                "Shipment tracking ippo temporarily available illa. Konjam neram kazhichu try pannunga.",
                "Shipment tracking à¤…à¤­à¥€ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¥¤ à¤•à¥ƒà¤ªà¤¯à¤¾ à¤¬à¤¾à¤¦ à¤®à¥‡à¤‚ à¤ªà¥à¤°à¤¯à¤¾à¤¸ à¤•à¤°à¥‡à¤‚à¥¤",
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
                f"à®®à®©à¯à®©à®¿à®•à¯à®•à®µà¯à®®à¯, {tracking_id} à®Žà®©à¯à®± Tracking ID-à®•à¯à®•à¯ shipment à®•à®¿à®Ÿà¯ˆà®•à¯à®•à®µà®¿à®²à¯à®²à¯ˆ. Booking ID-à® à®šà®°à®¿à®ªà®¾à®°à¯à®•à¯à®•à®µà¯à®®à¯.",
                f"Sorry, {tracking_id} indha Tracking ID-ku shipment kidaikkala. Booking ID check pannitu try pannunga.",
                f"à¤•à¥à¤·à¤®à¤¾ à¤•à¤°à¥‡à¤‚, {tracking_id} Tracking ID à¤•à¥‡ à¤²à¤¿à¤ à¤•à¥‹à¤ˆ shipment à¤¨à¤¹à¥€à¤‚ à¤®à¤¿à¤²à¤¾à¥¤ à¤•à¥ƒà¤ªà¤¯à¤¾ Booking ID à¤œà¤¾à¤‚à¤šà¥‡à¤‚à¥¤",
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
            "à®‰à®™à¯à®•à®³à¯ shipment à®µà®¿à®µà®°à®™à¯à®•à®³à¯:\n\n"
            f"Tracking ID: {shipment.order_id}\nà®¤à¯Šà®Ÿà®™à¯à®•à¯à®®à¯ à®‡à®Ÿà®®à¯: {origin}\nà®šà¯‡à®°à¯à®®à¯ à®‡à®Ÿà®®à¯: {destination}\n"
            f"Shipment à®¨à®¿à®²à¯ˆ: {status}\nBooking à®¤à¯‡à®¤à®¿: {booking_date}\n"
            f"à®Žà®¤à®¿à®°à¯à®ªà®¾à®°à¯à®•à¯à®•à®ªà¯à®ªà®Ÿà¯à®®à¯ Delivery: {expected}\n\nSMARTLOGIX-à® à®¤à¯‡à®°à¯à®¨à¯à®¤à¯†à®Ÿà¯à®¤à¯à®¤à®¤à®±à¯à®•à¯ à®¨à®©à¯à®±à®¿.",
            "Ungal shipment details:\n\n"
            f"Tracking ID: {shipment.order_id}\nOrigin: {origin}\nDestination: {destination}\n"
            f"Status: {status}\nBooking Date: {booking_date}\n"
            f"Expected Delivery: {expected}\n\nSMARTLOGIX choose pannadhukku nandri.",
            "à¤†à¤ªà¤•à¥‡ shipment à¤•à¤¾ à¤µà¤¿à¤µà¤°à¤£:\n\n"
            f"Tracking ID: {shipment.order_id}\nOrigin: {origin}\nDestination: {destination}\n"
            f"Shipment Status: {status}\nBooking Date: {booking_date}\n"
            f"Expected Delivery: {expected}\n\nSMARTLOGIX à¤šà¥à¤¨à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ à¤§à¤¨à¥à¤¯à¤µà¤¾à¤¦à¥¤",
        )

    # Contact information
    if contains_any(text, [
        "contact", "contact details", "contact number", "phone number",
        "mobile number", "customer care number", "customer support number",
        "email address", "email id", "your email", "email", "phone",
        "mobile", "how can i contact", "reach you", "reach customer support",
        "contact customer care", "customer support", "customer care",
        "support contact", "need help", "need assistance", "how can i get help",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®®à¯", "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯", "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯ˆ",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®Žà®£à¯", "à®®à¯Šà®ªà¯ˆà®²à¯ à®Žà®£à¯", "à®®à®¿à®©à¯à®©à®žà¯à®šà®²à¯",
        "à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®•à¯Šà®³à¯à®³", "à®Žà®ªà¯à®ªà®Ÿà®¿ à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®•à¯Šà®³à¯à®µà®¤à¯",
        "contact details sollu", "contact number sollunga",
        "à¤¸à¤‚à¤ªà¤°à¥à¤• à¤µà¤¿à¤µà¤°à¤£", "à¤¸à¤‚à¤ªà¤°à¥à¤• à¤¨à¤‚à¤¬à¤°", "à¤«à¥‹à¤¨ à¤¨à¤‚à¤¬à¤°", "à¤ˆà¤®à¥‡à¤²", "à¤•à¥ˆà¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤•",
    ]):
        return answer(
            "SMARTLOGIX Customer Care contact details:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "Mobile 1: 8124011118\nMobile 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
            "SMARTLOGIX Customer Care à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®µà®¿à®µà®°à®™à¯à®•à®³à¯:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "à®®à¯Šà®ªà¯ˆà®²à¯ 1: 8124011118\nà®®à¯Šà®ªà¯ˆà®²à¯ 2: 8685180378\n"
            "à®®à®¿à®©à¯à®©à®žà¯à®šà®²à¯: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
            "SMARTLOGIX Customer Care contact details:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "Mobile 1: 8124011118\nMobile 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
            "SMARTLOGIX Customer Care à¤¸à¤‚à¤ªà¤°à¥à¤• à¤µà¤¿à¤µà¤°à¤£:\n"
            "Customer Care: SMARTLOGIX Customer Support Team\n"
            "à¤®à¥‹à¤¬à¤¾à¤‡à¤² 1: 8124011118\nà¤®à¥‹à¤¬à¤¾à¤‡à¤² 2: 8685180378\n"
            "à¤ˆà¤®à¥‡à¤²: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM",
        )

    # Company / About
    if contains_any(text, [
        "what is smartlogix", "about smartlogix", "about your company",
        "tell me about smartlogix", "company details", "company information",
        "who are you", "what is this platform", "tell me about the company",
        "smartlogix ai à®Žà®©à¯à®±à®¾à®²à¯", "smartlogix à®ªà®±à¯à®±à®¿", "à®¨à®¿à®±à¯à®µà®© à®µà®¿à®µà®°à®®à¯",
        "à®¨à®¿à®±à¯à®µà®©à®®à¯ à®ªà®±à¯à®±à®¿", "à®¨à®¿à®±à¯à®µà®©à®¤à¯à®¤à¯ˆà®ªà¯ à®ªà®±à¯à®±à®¿", "à®¸à¯à®®à®¾à®°à¯à®Ÿà¯à®²à®¾à®œà®¿à®•à¯à®¸à¯ à®ªà®±à¯à®±à®¿",
        "smartlogix kya hai", "smartlogix à¤•à¥‡ à¤¬à¤¾à¤°à¥‡ à¤®à¥‡à¤‚", "à¤•à¤‚à¤ªà¤¨à¥€ à¤•à¥€ à¤œà¤¾à¤¨à¤•à¤¾à¤°à¥€",
        "company pathi", "smartlogix pathi", "neenga yaru",
    ]):
        return answer(
            "SMARTLOGIX is a digital shipping and logistics management platform. It brings shipment booking, transportation services and delivery visibility together, helping customers manage shipping more simply and transparently.",
            "SMARTLOGIX à®Žà®©à¯à®ªà®¤à¯ digital shipping à®®à®±à¯à®±à¯à®®à¯ logistics management platform. Shipment booking, transportation services à®®à®±à¯à®±à¯à®®à¯ delivery tracking visibility à®†à®•à®¿à®¯à®µà®±à¯à®±à¯ˆ à®’à®°à¯‡ à®¤à®³à®¤à¯à®¤à®¿à®²à¯ à®µà®´à®™à¯à®•à®¿ logistics à®šà¯†à®¯à®²à¯à®®à¯à®±à¯ˆà®•à®³à¯ˆ à®Žà®³à®¿à®¤à®¾à®•à¯à®•à¯à®•à®¿à®±à®¤à¯.",
            "SMARTLOGIX oru digital shipping and logistics management platform. Shipment booking, transportation services, delivery tracking ellathayum ore platform-la manage panna help pannum.",
            "SMARTLOGIX à¤à¤• digital shipping à¤”à¤° logistics management platform à¤¹à¥ˆà¥¤ à¤¯à¤¹ shipment booking, transportation services à¤”à¤° delivery visibility à¤•à¥‹ à¤à¤• à¤¹à¥€ platform à¤ªà¤° à¤œà¥‹à¤¡à¤¼à¤•à¤° logistics à¤•à¥‹ à¤†à¤¸à¤¾à¤¨ à¤¬à¤¨à¤¾à¤¤à¤¾ à¤¹à¥ˆà¥¤",
        )

    # Shipping services
    service_intent = contains_any(text, [
        "shipping services", "what services", "services do you provide",
        "what services do you offer", "list services", "all services",
        "enna shipping services", "shipping services enna", "enna services provide",
        "à®Žà®©à¯à®© shipping services", "à®Žà®©à¯à®© à®šà¯‡à®µà¯ˆà®•à®³à¯", "à®Žà®©à¯à®©à¯†à®©à¯à®© à®šà¯‡à®µà¯ˆà®•à®³à¯",
        "à®šà¯‡à®µà¯ˆà®•à®³à¯ à®Žà®©à¯à®©", "à®šà¯‡à®µà¯ˆà®•à®³à®¿à®©à¯ à®ªà®Ÿà¯à®Ÿà®¿à®¯à®²à¯",
        "à¤•à¥Œà¤¨-à¤•à¥Œà¤¨ à¤¸à¥€ shipping services", "à¤•à¥Œà¤¨-à¤•à¥Œà¤¨ à¤¸à¥€ à¤¸à¥‡à¤µà¤¾à¤à¤‚",
        "à¤•à¥à¤¯à¤¾ à¤¸à¥‡à¤µà¤¾à¤à¤‚ à¤¦à¥‡à¤¤à¥‡ à¤¹à¥ˆà¤‚", "à¤¸à¤­à¥€ à¤¸à¥‡à¤µà¤¾à¤à¤‚",
    ])

    if service_intent:
        return answer(
            "SMARTLOGIX services:\n"
            "1. Surface Cargo â€“ domestic road transportation across India.\n"
            "2. Air Cargo â€“ air freight for urgent and time-sensitive deliveries.\n"
            "3. Ocean Freight â€“ international cargo movement through sea routes.\n"
            "4. Express Delivery â€“ quick and priority delivery.\n"
            "5. FTL / PTL / LTL â€“ full truckload and part-load transportation.\n"
            "6. Door-to-Door â€“ pickup and delivery from origin to destination.\n"
            "7. B2B / B2C Logistics â€“ logistics support for businesses and individuals.\n"
            "8. Reverse Logistics â€“ returns and reverse supply chain movement.",
            "SMARTLOGIX à®µà®´à®™à¯à®•à¯à®®à¯ 8 à®®à¯à®•à¯à®•à®¿à®¯ à®šà¯‡à®µà¯ˆà®•à®³à¯:\n"
            "1. Surface Cargo â€“ à®‡à®¨à¯à®¤à®¿à®¯à®¾à®µà¯à®•à¯à®•à¯à®³à¯ à®šà®¾à®²à¯ˆ à®µà®´à®¿ à®šà®°à®•à¯à®•à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯.\n"
            "2. Air Cargo â€“ à®…à®µà®šà®° à®®à®±à¯à®±à¯à®®à¯ à®µà®¿à®°à¯ˆà®µà®¾à®© à®µà®¿à®®à®¾à®© à®šà®°à®•à¯à®•à¯ à®šà¯‡à®µà¯ˆ.\n"
            "3. Ocean Freight â€“ à®•à®Ÿà®²à¯ à®µà®´à®¿à®¯à®¾à®• à®šà®°à¯à®µà®¤à¯‡à®š à®šà®°à®•à¯à®•à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯.\n"
            "4. Express Delivery â€“ à®µà®¿à®°à¯ˆà®µà®¾à®© à®®à®±à¯à®±à¯à®®à¯ à®®à¯à®©à¯à®©à¯à®°à®¿à®®à¯ˆ delivery.\n"
            "5. FTL / PTL / LTL â€“ à®®à¯à®´à¯ truckload à®®à®±à¯à®±à¯à®®à¯ à®ªà®•à¯à®¤à®¿ à®šà®°à®•à¯à®•à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯.\n"
            "6. Door-to-Door â€“ à®¤à¯Šà®Ÿà®•à¯à®• à®‡à®Ÿà®¤à¯à®¤à®¿à®²à®¿à®°à¯à®¨à¯à®¤à¯ destination à®µà®°à¯ˆ pickup à®®à®±à¯à®±à¯à®®à¯ delivery.\n"
            "7. B2B / B2C Logistics â€“ à®¨à®¿à®±à¯à®µà®©à®™à¯à®•à®³à¯ à®®à®±à¯à®±à¯à®®à¯ à®¤à®©à®¿à®¨à®ªà®°à¯à®•à®³à¯à®•à¯à®•à®¾à®© logistics.\n"
            "8. Reverse Logistics â€“ return shipment à®®à®±à¯à®±à¯à®®à¯ reverse supply chain à®šà¯‡à®µà¯ˆ.",
            "SMARTLOGIX provide panra 8 services:\n"
            "1. Surface Cargo â€“ India full-ah road transport.\n"
            "2. Air Cargo â€“ urgent delivery-ku air freight.\n"
            "3. Ocean Freight â€“ sea route moolama international cargo.\n"
            "4. Express Delivery â€“ fast and priority delivery.\n"
            "5. FTL / PTL / LTL â€“ full truckload and part-load transport.\n"
            "6. Door-to-Door â€“ origin-la pickup panni destination-ku delivery.\n"
            "7. B2B / B2C Logistics â€“ business and individual customer logistics.\n"
            "8. Reverse Logistics â€“ return shipment services.",
            "SMARTLOGIX à¤•à¥€ 8 à¤®à¥à¤–à¥à¤¯ à¤¸à¥‡à¤µà¤¾à¤à¤‚:\n"
            "1. Surface Cargo â€“ à¤­à¤¾à¤°à¤¤ à¤®à¥‡à¤‚ à¤¸à¤¡à¤¼à¤• à¤®à¤¾à¤°à¥à¤— à¤¸à¥‡ à¤®à¤¾à¤² à¤ªà¤°à¤¿à¤µà¤¹à¤¨à¥¤\n"
            "2. Air Cargo â€“ à¤œà¤°à¥‚à¤°à¥€ à¤”à¤° à¤¸à¤®à¤¯-à¤¸à¤‚à¤µà¥‡à¤¦à¤¨à¤¶à¥€à¤² à¤¡à¤¿à¤²à¥€à¤µà¤°à¥€ à¤•à¥‡ à¤²à¤¿à¤ à¤¹à¤µà¤¾à¤ˆ à¤®à¤¾à¤² à¤¸à¥‡à¤µà¤¾à¥¤\n"
            "3. Ocean Freight â€“ à¤¸à¤®à¥à¤¦à¥à¤°à¥€ à¤®à¤¾à¤°à¥à¤— à¤¸à¥‡ à¤…à¤‚à¤¤à¤°à¤°à¤¾à¤·à¥à¤Ÿà¥à¤°à¥€à¤¯ à¤®à¤¾à¤² à¤ªà¤°à¤¿à¤µà¤¹à¤¨à¥¤\n"
            "4. Express Delivery â€“ à¤¤à¥‡à¤œ à¤”à¤° à¤ªà¥à¤°à¤¾à¤¥à¤®à¤¿à¤•à¤¤à¤¾ à¤µà¤¾à¤²à¥€ à¤¡à¤¿à¤²à¥€à¤µà¤°à¥€à¥¤\n"
            "5. FTL / PTL / LTL â€“ à¤ªà¥‚à¤°à¥à¤£ à¤Ÿà¥à¤°à¤•à¤²à¥‹à¤¡ à¤”à¤° à¤†à¤‚à¤¶à¤¿à¤• à¤®à¤¾à¤² à¤ªà¤°à¤¿à¤µà¤¹à¤¨à¥¤\n"
            "6. Door-to-Door â€“ pickup à¤¸à¥‡ destination à¤¤à¤• deliveryà¥¤\n"
            "7. B2B / B2C Logistics â€“ à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯à¥‹à¤‚ à¤”à¤° à¤µà¥à¤¯à¤•à¥à¤¤à¤¿à¤¯à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ logisticsà¥¤\n"
            "8. Reverse Logistics â€“ return shipment à¤”à¤° reverse supply chain à¤¸à¥‡à¤µà¤¾à¥¤",
        )

    # Individual services
    if contains_any(text, ["surface cargo", "road cargo", "road transport", "à®¤à®°à¯ˆà®µà®´à®¿ à®šà®°à®•à¯à®•à¯", "à¤¸à¤¡à¤¼à¤• à¤ªà¤°à¤¿à¤µà¤¹à¤¨"]):
        return answer(
            "Surface Cargo provides dependable road transportation for domestic shipments across India.",
            "Surface Cargo à®Žà®©à¯à®ªà®¤à¯ à®‡à®¨à¯à®¤à®¿à®¯à®¾à®µà¯à®•à¯à®•à¯à®³à¯ à®‰à®³à¯à®¨à®¾à®Ÿà¯à®Ÿà¯ à®šà®°à®•à¯à®•à¯à®•à®³à¯à®•à¯à®•à®¾à®© à®¨à®®à¯à®ªà®•à®®à®¾à®© à®šà®¾à®²à¯ˆ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ à®šà¯‡à®µà¯ˆ.",
            "Surface Cargo India-kulla domestic shipment-ku road transport service.",
            "Surface Cargo à¤­à¤¾à¤°à¤¤ à¤®à¥‡à¤‚ à¤˜à¤°à¥‡à¤²à¥‚ shipments à¤•à¥‡ à¤²à¤¿à¤ à¤¸à¤¡à¤¼à¤• à¤ªà¤°à¤¿à¤µà¤¹à¤¨ à¤¸à¥‡à¤µà¤¾.",
        )

    if contains_any(text, ["air cargo", "air freight", "à®µà®¿à®®à®¾à®© à®šà®°à®•à¯à®•à¯", "à¤¹à¤µà¤¾à¤ˆ à¤®à¤¾à¤²"]):
        return answer(
            "Air Cargo provides air freight solutions for urgent and time-sensitive deliveries.",
            "Air Cargo à®Žà®©à¯à®ªà®¤à¯ à®…à®µà®šà®° à®®à®±à¯à®±à¯à®®à¯ à®¨à¯‡à®°à®®à¯ à®®à¯à®•à¯à®•à®¿à®¯à®®à®¾à®© delivery-à®•à®³à¯à®•à¯à®•à®¾à®© à®µà®¿à®®à®¾à®© à®šà®°à®•à¯à®•à¯ à®šà¯‡à®µà¯ˆ.",
            "Air Cargo urgent and time-sensitive delivery-ku airplane moolama shipping service.",
            "Air Cargo à¤œà¤°à¥‚à¤°à¥€ à¤”à¤° à¤¸à¤®à¤¯-à¤¸à¤‚à¤µà¥‡à¤¦à¤¨à¤¶à¥€à¤² deliveries à¤•à¥‡ à¤²à¤¿à¤ à¤¹à¤µà¤¾à¤ˆ à¤®à¤¾à¤² à¤¸à¥‡à¤µà¤¾ à¤¹à¥ˆ.",
        )

    if contains_any(text, ["ocean freight", "sea freight", "ship by sea", "à®•à®Ÿà®²à¯ à®šà®°à®•à¯à®•à¯", "à¤¸à¤®à¥à¤¦à¥à¤°à¥€ à¤®à¤¾à¤²"]):
        return answer(
            "Ocean Freight supports international cargo movement through sea routes and port connections.",
            "Ocean Freight à®•à®Ÿà®²à¯ à®µà®´à®¿à®•à®³à¯ à®®à®±à¯à®±à¯à®®à¯ à®¤à¯à®±à¯ˆà®®à¯à®• à®‡à®£à¯ˆà®ªà¯à®ªà¯à®•à®³à¯ à®®à¯‚à®²à®®à¯ à®šà®°à¯à®µà®¤à¯‡à®š à®šà®°à®•à¯à®•à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ˆ à®†à®¤à®°à®¿à®•à¯à®•à®¿à®±à®¤à¯.",
            "Ocean Freight sea route and port connections moolama international cargo move pannum.",
            "Ocean Freight à¤¸à¤®à¥à¤¦à¥à¤°à¥€ à¤®à¤¾à¤°à¥à¤—à¥‹à¤‚ à¤”à¤° port connections à¤•à¥‡ à¤œà¤°à¤¿à¤ à¤…à¤‚à¤¤à¤°à¤°à¤¾à¤·à¥à¤Ÿà¥à¤°à¥€à¤¯ à¤®à¤¾à¤² à¤ªà¤°à¤¿à¤µà¤¹à¤¨ à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆ.",
        )

    if contains_any(text, ["express delivery", "express shipping", "à®µà®¿à®°à¯ˆà®µà¯ à®Ÿà¯†à®²à®¿à®µà®°à®¿", "à¤à¤•à¥à¤¸à¤ªà¥à¤°à¥‡à¤¸ à¤¡à¤¿à¤²à¥€à¤µà¤°à¥€"]):
        return answer(
            "Express Delivery is intended for quick and priority delivery requirements.",
            "Express Delivery à®Žà®©à¯à®ªà®¤à¯ à®µà®¿à®°à¯ˆà®µà®¾à®© à®®à®±à¯à®±à¯à®®à¯ à®®à¯à®©à¯à®©à¯à®°à®¿à®®à¯ˆ delivery à®¤à¯‡à®µà¯ˆà®•à®³à¯à®•à¯à®•à®¾à®© à®šà¯‡à®µà¯ˆ.",
            "Express Delivery quick and priority delivery-ku use aagum.",
            "Express Delivery à¤¤à¥‡à¤œ à¤”à¤° à¤ªà¥à¤°à¤¾à¤¥à¤®à¤¿à¤•à¤¤à¤¾ à¤µà¤¾à¤²à¥€ delivery à¤œà¤°à¥‚à¤°à¤¤à¥‹à¤‚ à¤•à¥‡ à¤²à¤¿à¤ à¤¹à¥ˆ.",
        )

    if contains_any(text, ["door to door", "door-to-door", "à®µà¯€à®Ÿà¯à®Ÿà®¿à®²à®¿à®°à¯à®¨à¯à®¤à¯", "à¤¡à¥‹à¤° à¤Ÿà¥‚ à¤¡à¥‹à¤°"]):
        return answer(
            "Door-to-Door Logistics offers pickup and delivery from the shipment origin to its destination.",
            "Door-to-Door Logistics à®Žà®©à¯à®ªà®¤à¯ shipment à®¤à¯Šà®Ÿà®™à¯à®•à¯à®®à¯ à®‡à®Ÿà®¤à¯à®¤à®¿à®²à®¿à®°à¯à®¨à¯à®¤à¯ destination à®µà®°à¯ˆ pickup à®®à®±à¯à®±à¯à®®à¯ delivery à®šà¯‡à®µà¯ˆ.",
            "Door-to-Door-na shipment origin-la pickup panni destination varaikkum deliver pannuvanga.",
            "Door-to-Door Logistics à¤®à¥‡à¤‚ shipment à¤•à¥‡ origin à¤¸à¥‡ destination à¤¤à¤• pickup à¤”à¤° delivery à¤¶à¤¾à¤®à¤¿à¤² à¤¹à¥ˆ.",
        )

    if contains_any(text, ["b2b", "b2c", "business logistics", "à®µà®£à®¿à®• logistics", "à¤µà¥à¤¯à¤¾à¤ªà¤¾à¤° logistics"]):
        return answer(
            "B2B / B2C Logistics supports business-to-business and business-to-consumer shipping requirements.",
            "B2B / B2C Logistics à®Žà®©à¯à®ªà®¤à¯ à®¨à®¿à®±à¯à®µà®©à®™à¯à®•à®³à¯à®•à¯à®•à¯ à®‡à®Ÿà¯ˆà®¯à®¿à®²à®¾à®© à®®à®±à¯à®±à¯à®®à¯ à®¨à®¿à®±à¯à®µà®©à®¤à¯à®¤à®¿à®²à®¿à®°à¯à®¨à¯à®¤à¯ à®µà®¾à®Ÿà®¿à®•à¯à®•à¯ˆà®¯à®¾à®³à®°à¯à®•à¯à®•à®¾à®© shipping à®¤à¯‡à®µà¯ˆà®•à®³à¯ˆ à®†à®¤à®°à®¿à®•à¯à®•à®¿à®±à®¤à¯.",
            "B2B / B2C Logistics business-to-business and business-to-customer shipping-ku support pannum.",
            "B2B / B2C Logistics à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯à¥‹à¤‚ à¤•à¥‡ à¤¬à¥€à¤š à¤”à¤° à¤µà¥à¤¯à¤µà¤¸à¤¾à¤¯ à¤¸à¥‡ à¤—à¥à¤°à¤¾à¤¹à¤• à¤¤à¤• shipping à¤œà¤°à¥‚à¤°à¤¤à¥‹à¤‚ à¤•à¥‹ support à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆ.",
        )

    if contains_any(text, ["reverse logistics", "return shipment", "product return", "à®¤à®¿à®°à¯à®®à¯à®ª à®…à®©à¯à®ªà¯à®ª", "à®°à®¿à®µà®°à¯à®¸à¯ à®²à®¾à®œà®¿à®¸à¯à®Ÿà®¿à®•à¯à®¸à¯", "à¤°à¤¿à¤µà¤°à¥à¤¸ à¤²à¥‰à¤œà¤¿à¤¸à¥à¤Ÿà¤¿à¤•à¥à¤¸"]):
        return answer(
            "Reverse Logistics supports return shipments and reverse supply chain movement.",
            "Reverse Logistics à®Žà®©à¯à®ªà®¤à¯ return shipment à®®à®±à¯à®±à¯à®®à¯ reverse supply chain à®šà¯†à®¯à®²à¯à®®à¯à®±à¯ˆà®•à®³à¯à®•à¯à®•à®¾à®© à®šà¯‡à®µà¯ˆ.",
            "Reverse Logistics return shipment and goods thirumba anuppura process-ku support pannum.",
            "Reverse Logistics return shipments à¤”à¤° reverse supply chain movement à¤•à¥‹ support à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆ.",
        )

    # International shipping
    if contains_any(text, [
        "international shipping", "ship internationally", "international freight",
        "international delivery", "foreign country shipping",
        "à®µà¯†à®³à®¿à®¨à®¾à®Ÿà¯à®Ÿà¯ shipping", "à®µà¯†à®³à®¿à®¨à®¾à®Ÿà¯à®Ÿà¯à®•à¯à®•à¯ à®…à®©à¯à®ªà¯à®ª", "à®šà®°à¯à®µà®¤à¯‡à®š shipping",
        "international shipping irukka", "à¤µà¤¿à¤¦à¥‡à¤¶ à¤®à¥‡à¤‚ à¤¸à¤¾à¤®à¤¾à¤¨ à¤­à¥‡à¤œà¤¨à¤¾", "à¤…à¤‚à¤¤à¤°à¤°à¤¾à¤·à¥à¤Ÿà¥à¤°à¥€à¤¯ à¤¶à¤¿à¤ªà¤¿à¤‚à¤—",
    ]):
        return answer(
            "SMARTLOGIX website describes international cargo movement through Ocean Freight. Air Cargo is also listed for urgent air-freight requirements. Please contact Customer Care to confirm a specific country, route and service availability.",
            "SMARTLOGIX website-à®²à¯ Ocean Freight à®®à¯‚à®²à®®à¯ à®šà®°à¯à®µà®¤à¯‡à®š à®šà®°à®•à¯à®•à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿà¯à®³à¯à®³à®¤à¯. à®…à®µà®šà®° à®µà®¿à®®à®¾à®© à®šà®°à®•à¯à®•à¯à®•à®³à¯à®•à¯à®•à¯ Air Cargo à®šà¯‡à®µà¯ˆà®¯à¯à®®à¯ à®‰à®³à¯à®³à®¤à¯. à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà¯à®Ÿ à®¨à®¾à®Ÿà¯ à®®à®±à¯à®±à¯à®®à¯ route-à®•à¯à®•à®¾à®© à®šà¯‡à®µà¯ˆ à®•à®¿à®Ÿà¯ˆà®ªà¯à®ªà®¤à¯ˆ Customer Care à®®à¯‚à®²à®®à¯ à®‰à®±à¯à®¤à®¿à®ªà¯à®ªà®Ÿà¯à®¤à¯à®¤à®µà¯à®®à¯.",
            "SMARTLOGIX website-la Ocean Freight moolama international cargo movement support panranga; urgent shipment-ku Air Cargo-um irukku. Specific country and route available-ah nu Customer Care-kitta confirm pannunga.",
            "SMARTLOGIX website à¤ªà¤° Ocean Freight à¤•à¥‡ à¤œà¤°à¤¿à¤ à¤…à¤‚à¤¤à¤°à¤°à¤¾à¤·à¥à¤Ÿà¥à¤°à¥€à¤¯ à¤®à¤¾à¤² à¤ªà¤°à¤¿à¤µà¤¹à¤¨ à¤¦à¤¿à¤¯à¤¾ à¤—à¤¯à¤¾ à¤¹à¥ˆà¥¤ à¤œà¤°à¥‚à¤°à¥€ air freight à¤•à¥‡ à¤²à¤¿à¤ Air Cargo à¤­à¥€ listed à¤¹à¥ˆà¥¤ à¤•à¤¿à¤¸à¥€ à¤–à¤¾à¤¸ à¤¦à¥‡à¤¶ à¤”à¤° route à¤•à¥€ à¤‰à¤ªà¤²à¤¬à¥à¤§à¤¤à¤¾ Customer Care à¤¸à¥‡ confirm à¤•à¤°à¥‡à¤‚à¥¤",
        )

    # Global network
    if contains_any(text, [
        "global network", "network", "transport modes", "multi modal",
        "air ocean land", "global routes", "à®‰à®²à®•à®³à®¾à®µà®¿à®¯ à®µà®²à¯ˆà®¯à®®à¯ˆà®ªà¯à®ªà¯",
        "à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ à®µà®´à®¿à®•à®³à¯", "à¤µà¥ˆà¤¶à¥à¤µà¤¿à¤• à¤¨à¥‡à¤Ÿà¤µà¤°à¥à¤•", "à¤ªà¤°à¤¿à¤µà¤¹à¤¨ à¤•à¥‡ à¤¤à¤°à¥€à¤•à¥‡",
    ]):
        return answer(
            "SMARTLOGIX describes multi-modal logistics connectivity through three transport modes: Air Routes, Ocean Routes and Land Routes.",
            "SMARTLOGIX à®®à¯‚à®©à¯à®±à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ à®®à¯à®±à¯ˆà®•à®³à¯ à®®à¯‚à®²à®®à¯ multi-modal logistics connectivity à®µà®´à®™à¯à®•à¯à®•à®¿à®±à®¤à¯: Air Routes, Ocean Routes à®®à®±à¯à®±à¯à®®à¯ Land Routes.",
            "SMARTLOGIX-la 3 transport modes irukku: Air Routes, Ocean Routes, Land Routes. Idhu multi-modal logistics connectivity.",
            "SMARTLOGIX à¤¤à¥€à¤¨ transport modes à¤•à¥‡ à¤œà¤°à¤¿à¤ multi-modal logistics connectivity à¤¬à¤¤à¤¾à¤¤à¤¾ à¤¹à¥ˆ: Air Routes, Ocean Routes à¤”à¤° Land Routes.",
        )

    # Public tracking portal
    if contains_any(text, [
        "no login", "without login", "public tracking", "login required",
        "do i need to login", "track without signing", "tracking portal",
        "à®ªà¯à®•à¯à®ªà®¤à®¿à®•à¯ˆ à®‡à®²à¯à®²à®¾à®®à®²à¯", "login à®¤à¯‡à®µà¯ˆà®¯à®¾", "à®‰à®³à¯à®¨à¯à®´à¯ˆà®¯à®¾à®®à®²à¯",
        "à¤²à¥‰à¤—à¤¿à¤¨ à¤•à¥‡ à¤¬à¤¿à¤¨à¤¾", "à¤¬à¤¿à¤¨à¤¾ login", "à¤•à¥à¤¯à¤¾ login à¤•à¤°à¤¨à¤¾ à¤¹à¥‹à¤—à¤¾",
    ]):
        return answer(
            "You can check shipment progress in the public tracking portal using the Booking ID received after booking confirmation. Public tracking does not require login. The staff workspace is separate and requires authorized staff login.",
            "Booking confirmation-à®•à¯à®•à¯ à®ªà®¿à®±à®•à¯ à®•à®¿à®Ÿà¯ˆà®•à¯à®•à¯à®®à¯ Booking ID-à® à®ªà®¯à®©à¯à®ªà®Ÿà¯à®¤à¯à®¤à®¿ public tracking portal-à®²à¯ shipment status à®ªà®¾à®°à¯à®•à¯à®•à®²à®¾à®®à¯. Public tracking-à®•à¯à®•à¯ login à®¤à¯‡à®µà¯ˆà®¯à®¿à®²à¯à®²à¯ˆ. Staff workspace-à® à®ªà®¯à®©à¯à®ªà®Ÿà¯à®¤à¯à®¤ authorized staff login à®¤à¯‡à®µà¯ˆ.",
            "Booking confirmation-kku apram kidaikkura Booking ID use panni public tracking portal-la shipment status check pannalam. Public tracking-ku login thevai illa. Staff workspace-ku authorized staff login venum.",
            "Booking confirmation à¤•à¥‡ à¤¬à¤¾à¤¦ à¤®à¤¿à¤²à¥‡ Booking ID à¤¸à¥‡ public tracking portal à¤ªà¤° shipment status à¤¦à¥‡à¤– à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤ Public tracking à¤•à¥‡ à¤²à¤¿à¤ login à¤œà¤°à¥‚à¤°à¥€ à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¥¤ Staff workspace à¤•à¥‡ à¤²à¤¿à¤ authorized staff login à¤†à¤µà¤¶à¥à¤¯à¤• à¤¹à¥ˆà¥¤",
        )

    # Staff login
    if contains_any(text, [
        "staff login", "staff workspace", "employee login", "where to login",
        "login for staff", "authorized staff", "à®ªà®£à®¿à®¯à®¾à®³à®°à¯ login",
        "à¤•à¤°à¥à¤®à¤šà¤¾à¤°à¥€ login", "à¤¸à¥à¤Ÿà¤¾à¤« à¤²à¥‰à¤—à¤¿à¤¨",
    ]):
        return answer(
            "The website provides a Login option for the secure staff workspace. It is intended for authorized staff members. Customers can track shipments publicly using their Booking ID.",
            "Website-à®²à¯ secure staff workspace-à®•à¯à®•à®¾à®© Login à®µà®šà®¤à®¿ à®‰à®³à¯à®³à®¤à¯. à®‡à®¤à¯ authorized staff à®‰à®±à¯à®ªà¯à®ªà®¿à®©à®°à¯à®•à®³à¯à®•à¯à®•à®¾à®©à®¤à¯. Customers Booking ID à®®à¯‚à®²à®®à¯ public tracking à®šà¯†à®¯à¯à®¯à®²à®¾à®®à¯.",
            "Website-la secure staff workspace-ku Login option irukku. Idhu authorized staff-ku mattum. Customers Booking ID use panni public-ah tracking pannalam.",
            "Website à¤ªà¤° secure staff workspace à¤•à¥‡ à¤²à¤¿à¤ Login option à¤¹à¥ˆà¥¤ à¤¯à¤¹ authorized staff à¤•à¥‡ à¤²à¤¿à¤ à¤¹à¥ˆà¥¤ Customers à¤…à¤ªà¤¨à¥‡ Booking ID à¤¸à¥‡ public tracking à¤•à¤° à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",
        )

    # Quote and demo pricing
    if contains_any(text, [
        "quote", "freight price", "shipping price", "shipping rate",
        "booking price", "quote venum", "rate sollu", "shipping rate evlo",
        "à®µà®¿à®²à¯ˆ à®Žà®©à¯à®©", "shipping rate à®µà¯‡à®£à¯à®Ÿà¯à®®à¯", "à®•à®Ÿà¯à®Ÿà®£à®®à¯ à®Žà®µà¯à®µà®³à®µà¯",
        "à¤¶à¤¿à¤ªà¤¿à¤‚à¤— à¤°à¥‡à¤Ÿ", "à¤•à¤¿à¤°à¤¾à¤¯à¤¾ à¤•à¤¿à¤¤à¤¨à¤¾ à¤¹à¥ˆ", "à¤•à¥‹à¤Ÿà¥‡à¤¶à¤¨ à¤šà¤¾à¤¹à¤¿à¤",
    ]):
        return answer(
            "I can collect shipment details and calculate a simulated estimate using SMARTLOGIX demo pricing. It is not a live carrier quote or a saved database freight rate. Type 'quote' or 'Book a shipment' to begin.",
            "SMARTLOGIX demo pricing à®®à¯‚à®²à®®à¯ shipment à®µà®¿à®µà®°à®™à¯à®•à®³à¯ˆà®ªà¯ à®ªà¯†à®±à¯à®±à¯ demo estimate à®•à®£à®•à¯à®•à®¿à®Ÿ à®®à¯à®Ÿà®¿à®¯à¯à®®à¯. à®‡à®¤à¯ live carrier quote à®…à®²à¯à®²; database-à®²à¯ à®šà¯‡à®®à®¿à®•à¯à®•à®ªà¯à®ªà®Ÿà¯à®Ÿ freight rate-à®®à¯à®®à¯ à®…à®²à¯à®². à®¤à¯Šà®Ÿà®™à¯à®• 'quote' à®Žà®©à¯à®±à¯ à®šà¯Šà®²à¯à®²à¯à®™à¯à®•à®³à¯.",
            "SMARTLOGIX demo pricing use panni shipment details collect panni simulated estimate calculate pannalam. Idhu live carrier quote-um illa, database saved rate-um illa. Start panna 'quote' nu type pannunga.",
            "SMARTLOGIX demo pricing à¤¸à¥‡ shipment details à¤²à¥‡à¤•à¤° simulated estimate calculate à¤•à¤¿à¤¯à¤¾ à¤œà¤¾ à¤¸à¤•à¤¤à¤¾ à¤¹à¥ˆà¥¤ à¤¯à¤¹ live carrier quote à¤¯à¤¾ database à¤®à¥‡à¤‚ saved freight rate à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¥¤ à¤¶à¥à¤°à¥‚ à¤•à¤°à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ 'quote' à¤²à¤¿à¤–à¥‡à¤‚à¥¤",
        )

    # FTL / PTL / LTL
    if contains_any(text, [
        "ftl", "ptl", "ltl", "difference between", "ftl meaning", "ltl meaning",
        "ftl na enna", "ltl na enna", "ftl à®Žà®©à¯à®±à®¾à®²à¯", "ltl à®Žà®©à¯à®±à®¾à®²à¯",
        "ftl à¤•à¥à¤¯à¤¾ à¤¹à¥ˆ", "ltl à¤•à¥à¤¯à¤¾ à¤¹à¥ˆ", "ptl à®Žà®©à¯à®±à®¾à®²à¯",
    ]):
        return answer(
            "FTL (Full Truck Load) uses the full truck for one shipment. PTL (Part Truck Load) uses part of a truck. LTL (Less than Truck Load) combines smaller shipments in one truck.",
            "FTL (Full Truck Load) à®Žà®©à¯à®ªà®¤à¯ à®’à®°à¯ shipment-à®•à¯à®•à¯ à®®à¯à®´à¯ truck à®ªà®¯à®©à¯à®ªà®Ÿà¯à®¤à¯à®¤à¯à®µà®¤à¯. PTL (Part Truck Load) à®Žà®©à¯à®ªà®¤à¯ truck-à®‡à®©à¯ à®’à®°à¯ à®ªà®•à¯à®¤à®¿à®¯à¯ˆ à®ªà®¯à®©à¯à®ªà®Ÿà¯à®¤à¯à®¤à¯à®µà®¤à¯. LTL (Less than Truck Load) à®Žà®©à¯à®ªà®¤à¯ à®ªà®² à®šà®¿à®±à®¿à®¯ shipments-à® à®’à®°à¯‡ truck-à®²à¯ à®‡à®£à¯ˆà®ªà¯à®ªà®¤à¯.",
            "FTL-na oru shipment-ku full truck use pannuvanga. PTL-na truck-la oru portion use pannuvanga. LTL-na pala small shipments-ah ore truck-la combine pannuvanga.",
            "FTL (Full Truck Load) à¤®à¥‡à¤‚ à¤à¤• shipment à¤•à¥‡ à¤²à¤¿à¤ à¤ªà¥‚à¤°à¤¾ truck à¤‡à¤¸à¥à¤¤à¥‡à¤®à¤¾à¤² à¤¹à¥‹à¤¤à¤¾ à¤¹à¥ˆà¥¤ PTL (Part Truck Load) à¤®à¥‡à¤‚ truck à¤•à¤¾ à¤à¤• à¤¹à¤¿à¤¸à¥à¤¸à¤¾ à¤‰à¤ªà¤¯à¥‹à¤— à¤¹à¥‹à¤¤à¤¾ à¤¹à¥ˆà¥¤ LTL à¤®à¥‡à¤‚ à¤•à¤ˆ à¤›à¥‹à¤Ÿà¥‡ shipments à¤à¤• truck à¤®à¥‡à¤‚ combine à¤•à¤¿à¤ à¤œà¤¾à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤",
        )

    # E-Way Bill simulation
    if contains_any(text, [
        "eway bill", "e-way bill", "eway bill na enna",
        "e-way bill à®Žà®©à¯à®±à®¾à®²à¯", "à®ˆ à®µà¯‡ à®ªà®¿à®²à¯", "à¤ˆ-à¤µà¥‡ à¤¬à¤¿à¤²", "à¤ˆà¤µà¥‡ à¤¬à¤¿à¤²",
    ]):
        return answer(
            "The SMARTLOGIX platform includes E-Way Bill assistance as a simulation. It does not submit an official E-Way Bill to the GST portal.",
            "SMARTLOGIX platform-à®²à¯ E-Way Bill assistance simulation à®µà®Ÿà®¿à®µà®¿à®²à¯ à®‰à®³à¯à®³à®¤à¯. à®‡à®¤à¯ à®…à®¤à®¿à®•à®¾à®°à®ªà¯à®ªà¯‚à®°à¯à®µ GST portal-à®²à¯ E-Way Bill à®šà®®à®°à¯à®ªà¯à®ªà®¿à®•à¯à®•à®¾à®¤à¯.",
            "SMARTLOGIX-la E-Way Bill assistance simulation mattum. Official GST portal-ku E-Way Bill submit pannaadhu.",
            "SMARTLOGIX platform à¤®à¥‡à¤‚ E-Way Bill à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¥‡à¤µà¤² simulation à¤¹à¥ˆà¥¤ à¤¯à¤¹ GST portal à¤ªà¤° à¤†à¤§à¤¿à¤•à¤¾à¤°à¤¿à¤• E-Way Bill submit à¤¨à¤¹à¥€à¤‚ à¤•à¤°à¤¤à¤¾à¥¤",
        )

    # Delivery time
    if contains_any(text, [
        "delivery time", "how many days", "when will it arrive", "delivery guarantee",
        "on time delivery", "à®Žà®¤à¯à®¤à®©à¯ˆ à®¨à®¾à®³à¯", "à®Žà®ªà¯à®ªà¯‹à®¤à¯ à®µà®°à¯à®®à¯", "à®Ÿà¯†à®²à®¿à®µà®°à®¿ à®Žà®ªà¯à®ªà¯‹à®¤à¯",
        "à¤•à¤¿à¤¤à¤¨à¥‡ à¤¦à¤¿à¤¨", "à¤•à¤¬ à¤ªà¤¹à¥à¤‚à¤šà¥‡à¤—à¤¾", "delivery à¤•à¤¬",
    ]):
        return answer(
            "Delivery time depends on the route and selected service. For an existing shipment, share your Booking ID to check its expected delivery date. SMARTLOGIX does not state a universal delivery-time guarantee on this website.",
            "Delivery à®¨à¯‡à®°à®®à¯ route à®®à®±à¯à®±à¯à®®à¯ à®¤à¯‡à®°à¯à®¨à¯à®¤à¯†à®Ÿà¯à®¤à¯à®¤ service-à®à®ªà¯ à®ªà¯Šà®±à¯à®¤à¯à®¤à®¤à¯. à®à®±à¯à®•à®©à®µà¯‡ booking à®šà¯†à®¯à¯à®¤ shipment-à®•à¯à®•à¯ expected delivery date à®ªà®¾à®°à¯à®•à¯à®• Booking ID à®•à¯Šà®Ÿà¯à®•à¯à®•à®µà¯à®®à¯. Website-à®²à¯ à®Žà®²à¯à®²à®¾ shipments-à®•à¯à®•à¯à®®à¯ à®’à®°à¯‡ delivery guarantee à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà®µà®¿à®²à¯à®²à¯ˆ.",
            "Delivery time route and service-ah depend aagum. Already book pannina shipment-ku expected delivery check panna Booking ID share pannunga. Ella route-kum common delivery guarantee website-la mention pannala.",
            "Delivery time route à¤”à¤° selected service à¤ªà¤° à¤¨à¤¿à¤°à¥à¤­à¤° à¤•à¤°à¤¤à¤¾ à¤¹à¥ˆà¥¤ à¤ªà¤¹à¤²à¥‡ à¤¸à¥‡ booked shipment à¤•à¥€ expected delivery date à¤¦à¥‡à¤–à¤¨à¥‡ à¤•à¥‡ à¤²à¤¿à¤ Booking ID à¤¦à¥‡à¤‚à¥¤ Website à¤ªà¤° à¤¸à¤­à¥€ routes à¤•à¥‡ à¤²à¤¿à¤ à¤à¤• à¤¸à¤®à¤¾à¤¨ delivery guarantee à¤¨à¤¹à¥€à¤‚ à¤¦à¥€ à¤—à¤ˆ à¤¹à¥ˆà¥¤",
        )

    # Pan India
    if contains_any(text, [
        "pan india", "across india", "within india", "all over india",
        "india service", "à®‡à®¨à¯à®¤à®¿à®¯à®¾ à®®à¯à®´à¯à®µà®¤à¯à®®à¯", "à®‡à®¨à¯à®¤à®¿à®¯à®¾ à®®à¯à®´à¯à®•à¯à®•",
        "à¤ªà¥‚à¤°à¥‡ à¤­à¤¾à¤°à¤¤", "à¤­à¤¾à¤°à¤¤ à¤®à¥‡à¤‚ à¤¸à¥‡à¤µà¤¾",
    ]):
        return answer(
            "The website identifies Pan India as its service focus and describes domestic Surface Cargo road transportation across India. Availability for a specific pickup and destination should be confirmed with Customer Care.",
            "Website-à®²à¯ Pan India service focus à®Žà®©à¯à®±à¯ à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿà¯à®³à¯à®³à®¤à¯. à®‡à®¨à¯à®¤à®¿à®¯à®¾ à®®à¯à®´à¯à®µà®¤à¯à®®à¯ à®‰à®³à¯à®¨à®¾à®Ÿà¯à®Ÿà¯ Surface Cargo road transportation à®šà¯‡à®µà¯ˆà®¯à¯à®®à¯ à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿà¯à®³à¯à®³à®¤à¯. à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà¯à®Ÿ pickup à®®à®±à¯à®±à¯à®®à¯ destination à®•à®¿à®Ÿà¯ˆà®ªà¯à®ªà®¤à¯ˆ Customer Care à®®à¯‚à®²à®®à¯ à®‰à®±à¯à®¤à®¿à®ªà¯à®ªà®Ÿà¯à®¤à¯à®¤à®µà¯à®®à¯.",
            "Website-la Pan India service focus mention pannirukanga. India full-ah domestic Surface Cargo road transport service irukku. Specific pickup and destination available-ah nu Customer Care-kitta confirm pannunga.",
            "Website à¤ªà¤° Pan India service focus à¤¦à¤¿à¤¯à¤¾ à¤—à¤¯à¤¾ à¤¹à¥ˆ à¤”à¤° à¤ªà¥‚à¤°à¥‡ à¤­à¤¾à¤°à¤¤ à¤®à¥‡à¤‚ domestic Surface Cargo road transportation à¤¬à¤¤à¤¾à¤¯à¤¾ à¤—à¤¯à¤¾ à¤¹à¥ˆà¥¤ à¤•à¤¿à¤¸à¥€ à¤–à¤¾à¤¸ pickup à¤”à¤° destination à¤•à¥€ à¤‰à¤ªà¤²à¤¬à¥à¤§à¤¤à¤¾ Customer Care à¤¸à¥‡ confirm à¤•à¤°à¥‡à¤‚à¥¤",
        )

    # 24/7 tracking
    if contains_any(text, [
        "24/7", "24 hours tracking", "tracking available all day",
        "tracking anytime", "always available tracking",
        "24 à®®à®£à®¿ à®¨à¯‡à®°à®®à¯", "à®Žà®ªà¯à®ªà¯‹à®¤à¯à®®à¯ tracking", "24 à¤˜à¤‚à¤Ÿà¥‡", "à¤šà¥Œà¤¬à¥€à¤¸ à¤˜à¤‚à¤Ÿà¥‡",
    ]):
        return answer(
            "The website lists 24/7 digital tracking access. This refers to online shipment tracking access; it does not confirm 24/7 live phone or staffed Customer Care support.",
            "Website-à®²à¯ 24/7 digital tracking access à®Žà®©à¯à®±à¯ à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿà¯à®³à¯à®³à®¤à¯. à®‡à®¤à¯ online shipment tracking à®µà®šà®¤à®¿à®¯à¯ˆà®•à¯ à®•à¯à®±à®¿à®•à¯à®•à®¿à®±à®¤à¯; 24/7 phone à®…à®²à¯à®²à®¤à¯ live Customer Care support à®Žà®©à¯à®±à¯ à®‰à®±à¯à®¤à®¿ à®šà¯†à®¯à¯à®¯à®µà®¿à®²à¯à®²à¯ˆ.",
            "Website-la 24/7 digital tracking access irukku nu mention pannirukanga. Idhu online shipment tracking-ku; 24/7 phone/live Customer Care support nu confirm pannala.",
            "Website à¤ªà¤° 24/7 digital tracking access à¤¦à¤¿à¤¯à¤¾ à¤—à¤¯à¤¾ à¤¹à¥ˆà¥¤ à¤‡à¤¸à¤•à¤¾ à¤…à¤°à¥à¤¥ online shipment tracking à¤¹à¥ˆ; à¤‡à¤¸à¤¸à¥‡ 24/7 live phone à¤¯à¤¾ staffed Customer Care support à¤•à¥€ à¤ªà¥à¤·à¥à¤Ÿà¤¿ à¤¨à¤¹à¥€à¤‚ à¤¹à¥‹à¤¤à¥€à¥¤",
        )

    # Office address
    if contains_any(text, [
        "office address", "company address", "your address", "office location",
        "where is your office", "address of smartlogix", "à®…à®²à¯à®µà®²à®• à®®à¯à®•à®µà®°à®¿",
        "à®¨à®¿à®±à¯à®µà®© à®®à¯à®•à®µà®°à®¿", "à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤•à¤¾ à¤ªà¤¤à¤¾", "à¤•à¤‚à¤ªà¤¨à¥€ à¤•à¤¾ à¤ªà¤¤à¤¾",
    ]):
        return answer(
            "The website content provided does not list a physical office address. Please contact Customer Care using the published phone numbers or email.",
            "à®¨à¯€à®™à¯à®•à®³à¯ à®ªà®•à®¿à®°à¯à®¨à¯à®¤ website à®¤à®•à®µà®²à®¿à®²à¯ physical office address à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà®µà®¿à®²à¯à®²à¯ˆ. à®•à¯Šà®Ÿà¯à®•à¯à®•à®ªà¯à®ªà®Ÿà¯à®Ÿ Customer Care phone numbers à®…à®²à¯à®²à®¤à¯ email à®®à¯‚à®²à®®à¯ à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®•à¯Šà®³à¯à®³à®µà¯à®®à¯.",
            "Neenga share panna website details-la physical office address mention pannala. Published Customer Care phone numbers illa email-la contact pannunga.",
            "à¤†à¤ªà¤•à¥‡ à¤¸à¤¾à¤à¤¾ à¤•à¤¿à¤ à¤—à¤ website content à¤®à¥‡à¤‚ physical office address à¤¨à¤¹à¥€à¤‚ à¤¦à¤¿à¤¯à¤¾ à¤—à¤¯à¤¾ à¤¹à¥ˆà¥¤ à¤¦à¤¿à¤ à¤—à¤ Customer Care phone numbers à¤¯à¤¾ email à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤",
        )

    # Customer care working hours
    if contains_any(text, [
        "working hours", "opening hours", "office hours", "24 hours support",
        "customer care timing", "support timing", "à®Žà®¤à¯à®¤à®©à¯ˆ à®®à®£à®¿", "à®µà¯‡à®²à¯ˆ à®¨à¯‡à®°à®®à¯",
        "à¤•à¤¾à¤°à¥à¤¯à¤¾à¤²à¤¯ à¤¸à¤®à¤¯", "à¤•à¤¾à¤® à¤•à¥‡ à¤˜à¤‚à¤Ÿà¥‡",
    ]):
        return answer(
            "The website provides digital shipment tracking access, but it does not publish Customer Care operating hours. Please use the listed phone numbers or email for enquiries.",
            "Website-à®²à¯ digital shipment tracking à®µà®šà®¤à®¿ à®‰à®³à¯à®³à®¤à¯. à®†à®©à®¾à®²à¯ Customer Care à®šà¯†à®¯à®²à¯à®ªà®Ÿà¯à®®à¯ à®¨à¯‡à®°à®®à¯ à®•à¯à®±à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà®µà®¿à®²à¯à®²à¯ˆ. à®µà®¿à®šà®¾à®°à®£à¯ˆà®•à®³à¯à®•à¯à®•à¯ à®•à¯Šà®Ÿà¯à®•à¯à®•à®ªà¯à®ªà®Ÿà¯à®Ÿ phone numbers à®…à®²à¯à®²à®¤à¯ email-à® à®ªà®¯à®©à¯à®ªà®Ÿà¯à®¤à¯à®¤à®µà¯à®®à¯.",
            "Website-la digital shipment tracking available. Aana Customer Care working hours mention pannala. Enquiry-ku listed phone numbers illa email use pannunga.",
            "Website à¤ªà¤° digital shipment tracking à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¹à¥ˆ, à¤²à¥‡à¤•à¤¿à¤¨ Customer Care à¤•à¥‡ operating hours à¤¨à¤¹à¥€à¤‚ à¤¦à¤¿à¤ à¤—à¤ à¤¹à¥ˆà¤‚à¥¤ à¤ªà¥‚à¤›à¤¤à¤¾à¤› à¤•à¥‡ à¤²à¤¿à¤ à¤¦à¤¿à¤ à¤—à¤ phone numbers à¤¯à¤¾ email à¤•à¤¾ à¤‰à¤ªà¤¯à¥‹à¤— à¤•à¤°à¥‡à¤‚à¥¤",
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
                "à®¨à®¾à®©à¯ SMARTLOGIX public customer assistant. Company details, "
                "services, contact details, shipment tracking à®®à®±à¯à®±à¯à®®à¯ demo quote "
                "à®ªà®±à¯à®±à®¿ à®‰à®¤à®µ à®®à¯à®Ÿà®¿à®¯à¯à®®à¯. Private database, financial à®®à®±à¯à®±à¯à®®à¯ internal "
                "staff à®¤à®•à®µà®²à¯à®•à®³à¯ˆ à®‡à®™à¯à®•à¯‡ à®µà®´à®™à¯à®• à®®à¯à®Ÿà®¿à®¯à®¾à®¤à¯."
            ),
            "hi": (
                "à¤®à¥ˆà¤‚ SMARTLOGIX public customer assistant à¤¹à¥‚à¤à¥¤ à¤®à¥ˆà¤‚ company details, "
                "services, contact details, shipment tracking à¤”à¤° demo quote à¤®à¥‡à¤‚ à¤®à¤¦à¤¦ "
                "à¤•à¤° à¤¸à¤•à¤¤à¤¾ à¤¹à¥‚à¤à¥¤ Private database, financial à¤”à¤° internal staff records "
                "à¤¯à¤¹à¤¾à¤ à¤‰à¤ªà¤²à¤¬à¥à¤§ à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¤‚à¥¤"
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
            "à®µà®¿à®²à¯ˆ à®•à®£à®•à¯à®•à®¿à®Ÿà¯",
            "à®·à®¿à®ªà¯à®ªà®¿à®™à¯ à®µà®¿à®²à¯ˆ",
            "à®•à®Ÿà¯à®Ÿà®£ à®µà®¿à®µà®°à®®à¯",
            "à®šà®°à®•à¯à®•à¯ à®•à®Ÿà¯à®Ÿà®£à®®à¯",
            "à®®à¯‡à®±à¯à®•à¯‹à®³à¯ à®µà¯‡à®£à¯à®Ÿà¯à®®à¯",
            "à®·à®¿à®ªà¯à®ªà®¿à®™à¯ à®•à®Ÿà¯à®Ÿà®£à®®à¯",

            # Tanglish
            "quote venum",
            "shipping rate sollunga",
            "shipping price sollunga",
            "rate sollunga",

            # Hindi
            "à¤¶à¤¿à¤ªà¤¿à¤‚à¤— à¤•à¥€à¤®à¤¤",
            "à¤¶à¤¿à¤ªà¤¿à¤‚à¤— à¤°à¥‡à¤Ÿ",
            "à¤•à¤¿à¤°à¤¾à¤¯à¤¾ à¤¬à¤¤à¤¾à¤à¤‚",
            "à¤•à¥‹à¤Ÿà¥‡à¤¶à¤¨ à¤šà¤¾à¤¹à¤¿à¤",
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
                "SMARTLOGIX-à®•à¯à®•à¯ à®µà®°à®µà¯‡à®±à¯à®•à®¿à®±à¯‹à®®à¯! Company à®µà®¿à®µà®°à®™à¯à®•à®³à¯, 8 shipping "
                "services, contact details, global network à®®à®±à¯à®±à¯à®®à¯ public shipment "
                "tracking à®ªà®±à¯à®±à®¿ à®•à¯‡à®Ÿà¯à®•à®²à®¾à®®à¯. Demo shipping estimate-à®®à¯ à®•à®£à®•à¯à®•à®¿à®Ÿà®²à®¾à®®à¯. "
                "à®‰à®™à¯à®•à®³à¯ à®•à¯‡à®³à¯à®µà®¿à®¯à¯ˆ à®•à¯‡à®³à¯à®™à¯à®•à®³à¯ à®…à®²à¯à®²à®¤à¯ 'quote' à®Žà®©à¯à®±à¯ à®šà¯Šà®²à¯à®²à¯à®™à¯à®•à®³à¯."
            ),
            "hi": (
                "SMARTLOGIX à¤®à¥‡à¤‚ à¤†à¤ªà¤•à¤¾ à¤¸à¥à¤µà¤¾à¤—à¤¤ à¤¹à¥ˆ! à¤†à¤ª company details, 8 shipping "
                "services, contact details, global network à¤”à¤° public shipment tracking "
                "à¤•à¥‡ à¤¬à¤¾à¤°à¥‡ à¤®à¥‡à¤‚ à¤ªà¥‚à¤› à¤¸à¤•à¤¤à¥‡ à¤¹à¥ˆà¤‚à¥¤ à¤®à¥ˆà¤‚ simulated shipping estimate à¤­à¥€ calculate "
                "à¤•à¤° à¤¸à¤•à¤¤à¤¾ à¤¹à¥‚à¤à¥¤ à¤…à¤ªà¤¨à¤¾ à¤¸à¤µà¤¾à¤² à¤ªà¥‚à¤›à¥‡à¤‚ à¤¯à¤¾ 'quote' à¤²à¤¿à¤–à¥‡à¤‚à¥¤"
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
            "à®‰à®™à¯à®•à®³à¯ à®•à®ªà¯à®ªà®²à¯ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ à®•à®Ÿà¯à®Ÿà®£ à®®à®¤à®¿à®ªà¯à®ªà¯€à®Ÿà¯ à®¤à®¯à®¾à®°à¯!\n\n"
            "à®®à®¤à®¿à®ªà¯à®ªà¯€à®Ÿà¯à®Ÿà¯ à®µà®•à¯ˆ: Demo Estimate\n"
            f"à®¤à¯Šà®Ÿà®™à¯à®•à¯à®®à¯ à®‡à®Ÿà®®à¯: {state.get('origin')}\n"
            f"à®šà¯‡à®°à¯à®®à¯ à®‡à®Ÿà®®à¯: {state.get('destination')}\n"
            f"à®šà¯‡à®µà¯ˆ: {state.get('service_type')}\n"
            f"à®•à®ªà¯à®ªà®²à¯ à®µà®•à¯ˆ: {state.get('shipping_type')}\n"
            f"à®•à®£à¯à®Ÿà¯†à®¯à¯à®©à®°à¯: {state.get('container_type')}\n"
            f"à®ªà¯Šà®°à¯à®³à¯ à®µà®•à¯ˆ: {state.get('material_type')}\n"
            f"à®ªà¯†à®Ÿà¯à®Ÿà®¿à®•à®³à®¿à®©à¯ à®Žà®£à¯à®£à®¿à®•à¯à®•à¯ˆ: {state.get('number_of_boxes')}\n"
            f"à®®à¯Šà®¤à¯à®¤ à®Žà®Ÿà¯ˆ: {state.get('weight_kg')} kg\n"
            f"à®•à®Ÿà¯à®Ÿà®£ à®®à¯à®±à¯ˆ: {state.get('payment_mode')}\n\n"
            f"à®®à®¤à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿ à®•à®ªà¯à®ªà®²à¯ à®•à®Ÿà¯à®Ÿà®£à®®à¯: {price_text}\n"
            f"à®®à®¤à®¿à®ªà¯à®ªà®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿ à®ªà¯‹à®•à¯à®•à¯à®µà®°à®¤à¯à®¤à¯ à®¨à®¾à®Ÿà¯à®•à®³à¯: {quote.transit_days}\n\n"
            "à®‡à®¨à¯à®¤à®•à¯ à®•à®Ÿà¯à®Ÿà®£à®®à¯ Demo Pricing Formula à®…à®Ÿà®¿à®ªà¯à®ªà®Ÿà¯ˆà®¯à®¿à®²à¯ "
            "à®•à®£à®•à¯à®•à®¿à®Ÿà®ªà¯à®ªà®Ÿà¯à®Ÿà¯à®³à¯à®³à®¤à¯. à®‡à®¤à¯ à®¨à¯‡à®°à®Ÿà®¿ Carrier Quote à®…à®²à¯à®²; "
            "Database-à®²à¯ à®šà¯‡à®®à®¿à®•à¯à®•à®ªà¯à®ªà®Ÿà¯à®Ÿ Freight Rate-à®®à¯ à®…à®²à¯à®².\n\n"
            "----------------------------------------\n"
            "SMARTLOGIX - CUSTOMER CARE\n"
            "à®•à¯‚à®Ÿà¯à®¤à®²à¯ à®‰à®¤à®µà®¿à®•à¯à®•à¯ à®Žà®™à¯à®•à®³à¯ Customer Care à®•à¯à®´à¯à®µà¯ˆà®¤à¯ à®¤à¯Šà®Ÿà®°à¯à®ªà¯ à®•à¯Šà®³à¯à®³à¯à®™à¯à®•à®³à¯.\n\n"
            "Customer Care Name: SMARTLOGIX Customer Support Team\n"
            "Mobile Number 1: 8124011118\n"
            "Mobile Number 2: 8685180378\n"
            "Email: SMARTLOGIXAICUSTOMERSUPPORT@GMAIL.COM"
        )

    # Hindi quote result.
    elif language == "hi":
        final_reply = (
            "à¤†à¤ªà¤•à¤¾ simulated shipping estimate à¤¤à¥ˆà¤¯à¤¾à¤° à¤¹à¥ˆ!\n\n"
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
            "à¤¯à¤¹ à¤•à¥€à¤®à¤¤ SMARTLOGIX à¤•à¥‡ demo pricing formula à¤¸à¥‡ à¤—à¤£à¤¨à¤¾ à¤•à¥€ à¤—à¤ˆ à¤¹à¥ˆà¥¤ "
            "à¤¯à¤¹ live carrier quote à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆ à¤”à¤° database à¤®à¥‡à¤‚ saved freight rate à¤­à¥€ à¤¨à¤¹à¥€à¤‚ à¤¹à¥ˆà¥¤\n\n"
            "----------------------------------------\n"
            "SMARTLOGIX - CUSTOMER CARE\n"
            "à¤…à¤§à¤¿à¤• à¤¸à¤¹à¤¾à¤¯à¤¤à¤¾ à¤•à¥‡ à¤²à¤¿à¤ à¤¹à¤®à¤¾à¤°à¥€ Customer Care à¤Ÿà¥€à¤® à¤¸à¥‡ à¤¸à¤‚à¤ªà¤°à¥à¤• à¤•à¤°à¥‡à¤‚à¥¤\n\n"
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


