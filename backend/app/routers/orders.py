
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Optional
from urllib.request import urlopen
from urllib.error import URLError
from pathlib import Path
from io import StringIO
import json
import uuid
import csv
from typing import List

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Form,
)
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel, Field

from backend.app.database import get_db
from backend.app.models.order import (
    ShippingOrder,
    ClientAccount,
    ProofOfDelivery,
    ImportDocument,
)
from backend.app.models.user import UserAccount
from backend.app.routers.auth import get_current_user
from functools import lru_cache

@lru_cache(maxsize=1000)
def get_cached_pincode_data(pincode: str):
    url = f"https://api.postalpincode.in/pincode/{pincode}"

    with urlopen(url, timeout=3) as response:
        return json.loads(response.read().decode("utf-8"))

router = APIRouter(
    prefix="/api/orders",
    tags=["Shipping Orders"]
)

# IMPORT DOCUMENT UPLOAD SETTINGS

IMPORT_UPLOAD_DIR = (
    Path(__file__).resolve().parents[2]
    / "uploads"
    / "import_documents"
)

IMPORT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_IMPORT_FILE_SIZE = 5 * 1024 * 1024

ALLOWED_IMPORT_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


# ----------------------------------
# ROLE PERMISSIONS
# ----------------------------------

ADMIN_ROLES = {"admin"}
ACCOUNTS_READ_ROLES = {"admin", "accounts"}
CRM_READ_ROLES = {"admin", "crm", "operations"}
BOOKING_ROLES = {"admin", "customer", "operations", "crm"}
ORDER_READ_ROLES = {"admin", "accounts", "operations", "crm"}
MANAGEMENT_ROLES = {"admin", "operations", "crm"}
REPORT_ROLES = {"admin", "crm", "accounts"}


def check_role(user: UserAccount, allowed_roles: set):
    if user.role not in allowed_roles:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to access this resource"
        )


# ----------------------------------
# CONSTANTS
# ----------------------------------

EWAY_BILL_THRESHOLD = 50000

POD_UPLOAD_DIR = (
    Path(__file__).resolve().parents[2] / "uploads" / "pod"
)
POD_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_POD_PHOTO_SIZE = 5 * 1024 * 1024

ALLOWED_PHOTO_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


# ----------------------------------
# REQUEST MODELS
# ----------------------------------

class BookingRequest(BaseModel):
    client_name: Optional[str] = None
    client_code: Optional[str] = None
    consignee_name: Optional[str] = None
    booking_date: Optional[str] = None

    origin_pincode: Optional[str] = None
    destination_pincode: Optional[str] = None

    service_type: Optional[str] = None
    destination: Optional[str] = None
    zone: Optional[str] = None

    number_of_boxes: Optional[int] = Field(default=None, ge=1)
    actual_weight: Optional[float] = Field(default=None, gt=0)

    material_type: Optional[str] = None
    package_content: Optional[str] = None

    invoice_value: float = Field(default=0, ge=0)

        # Import Information
    import_country: Optional[str] = None
    import_port: Optional[str] = None
    importer_name: Optional[str] = None
    import_license_number: Optional[str] = None
    customs_clearance_status: Optional[str] = "Pending"

    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    origin: Optional[str] = None
    container_type: Optional[str] = None
    shipping_type: Optional[str] = None
    freight_price: Optional[float] = Field(default=0, ge=0)
    expected_delivery: Optional[str] = None


class ClientRequest(BaseModel):
    client_name: str = Field(min_length=2, max_length=150)


class CustomerUpdateRequest(BaseModel):
    customer_name: Optional[str] = Field(
        default=None, min_length=2, max_length=150
    )
    new_email: Optional[str] = Field(
        default=None, max_length=255
    )


# ----------------------------------
# CLIENT CODE GENERATION
# ----------------------------------

def get_or_create_client(db: Session, client_name: str):
    name = (client_name or "").strip()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Client name is required"
        )

    name = name[0].upper() + name[1:]

    client = db.query(ClientAccount).filter(
        func.lower(ClientAccount.client_name) == name.lower()
    ).first()

    if client:
        return client

    try:
        new_client = ClientAccount(
            client_name=name,
            client_code="PENDING"
        )

        db.add(new_client)
        db.flush()

        new_client.client_code = f"SMT{new_client.id:03d}"

        db.commit()
        db.refresh(new_client)

        return new_client

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create client"
        )


# ----------------------------------
# GET CLIENT LIST
# ----------------------------------

@router.get("/clients/")
def get_clients(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    if current_user.role == "customer":
        if not current_user.client_id:
            return []

        client = db.query(ClientAccount).filter(
            ClientAccount.id == current_user.client_id
        ).first()

        return [client] if client else []

    check_role(current_user, {"admin", "accounts", "crm", "operations"})

    return db.query(ClientAccount).order_by(
        ClientAccount.id
    ).all()


# ----------------------------------
# CREATE CLIENT
# ----------------------------------

@router.post("/clients/")
def create_client(
    request: ClientRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, ADMIN_ROLES)

    client = get_or_create_client(db, request.client_name)

    return {
        "message": "Client ready",
        "client_name": client.client_name,
        "client_code": client.client_code
    }


# ----------------------------------
# CRM CUSTOMER DIRECTORY
# ----------------------------------

@router.get("/crm/customers/")
def get_crm_customers(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, CRM_READ_ROLES)

    orders = (
        db.query(ShippingOrder)
        .order_by(ShippingOrder.booking_date.desc())
        .all()
    )

    clients = {}

    for order in orders:
        name = (order.customer_name or "").strip()
        email = (order.customer_email or "").strip()
        code = (order.client_code or "").strip()

        if code:
            key = f"code:{code.lower()}"
        elif email:
            key = f"email:{email.lower()}"
        elif name:
            key = f"name:{name.lower()}"
        else:
            key = f"shipment:{order.id}"

        if key not in clients:
            clients[key] = {
                "client_name": name or "Unknown Client",
                "client_code": code or None,
                "client_email": email or None,
                "total_bookings": 0,
                "total_freight_revenue": 0,
                "last_booking_date": order.booking_date,
            }

        clients[key]["total_bookings"] += 1
        clients[key]["total_freight_revenue"] += float(
            order.freight_price or 0
        )

    return list(clients.values())

# ----------------------------------
# CRM UPDATE CUSTOMER DETAILS
# ----------------------------------

@router.put("/crm/customers/{customer_email}")
def update_crm_customer(
    customer_email: str,
    request: CustomerUpdateRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, CRM_READ_ROLES)

    if not request.customer_name and not request.new_email:
        raise HTTPException(
            status_code=400,
            detail="Provide customer_name or new_email to update"
        )

    orders = db.query(ShippingOrder).filter(
        func.lower(ShippingOrder.customer_email)
        == customer_email.lower()
    ).all()

    if not orders:
        raise HTTPException(
            status_code=404,
            detail="Customer not found"
        )

    updated_name = (
        request.customer_name.strip()
        if request.customer_name else None
    )

    updated_email = (
        request.new_email.strip().lower()
        if request.new_email else None
    )

    if updated_name is not None and len(updated_name) < 2:
        raise HTTPException(
            status_code=400,
            detail="Customer name must contain at least 2 characters"
        )

    if updated_email:
        existing = db.query(ShippingOrder).filter(
            func.lower(ShippingOrder.customer_email) == updated_email,
            func.lower(ShippingOrder.customer_email) != customer_email.lower()
        ).first()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="This email is already associated with another customer"
            )

    try:
        for order in orders:
            if updated_name:
                order.customer_name = updated_name
            if updated_email:
                order.customer_email = updated_email

        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update customer details"
        )

    return {
        "message": "Customer details updated successfully",
        "updated_bookings": len(orders),
        "customer_name": updated_name or orders[0].customer_name,
        "customer_email": updated_email or orders[0].customer_email
    }


# ----------------------------------
# CRM CUSTOMER BOOKING HISTORY
# ----------------------------------

@router.get("/crm/customers/{customer_email}/bookings")
def get_crm_customer_bookings(
    customer_email: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, CRM_READ_ROLES)

    orders = db.query(ShippingOrder).filter(
        func.lower(ShippingOrder.customer_email) == customer_email.lower()
    ).order_by(
        ShippingOrder.id.desc()
    ).all()

    return [
        {
            "order_id": order.order_id,
            "customer_name": order.customer_name,
            "customer_email": order.customer_email,
            "origin": order.origin,
            "destination": order.destination,
            "shipping_type": order.shipping_type,
            "shipment_status": order.shipment_status,
            "booking_date": order.booking_date,
        }
        for order in orders
    ]


def get_zone_from_pincode(pincode: str):
    zone_map = {
        "1": "North",
        "2": "North",
        "3": "West",
        "4": "West",
        "5": "South",
        "6": "South",
        "7": "East",
        "8": "East",
        "9": "East"
    }

    return zone_map.get(pincode[0], "Unknown")

@router.get("/pincode/{pincode}")
def lookup_pincode(pincode: str):
    if len(pincode) != 6 or not pincode.isdigit():
        raise HTTPException(
            status_code=400,
            detail="Enter a valid 6-digit Indian pincode"
        )

    try:
        result = get_cached_pincode_data(pincode)

        if not result or result[0].get("Status") != "Success":
            raise HTTPException(
                status_code=404,
                detail="Pincode not found"
            )

        offices = result[0].get("PostOffice") or []

        if not offices:
            raise HTTPException(
                status_code=404,
                detail="No post office found for this pincode"
            )

        first_office = offices[0]
        district = first_office.get("District", "")
        state = first_office.get("State", "")

        destination = ", ".join(
            value for value in [district, state] if value
        )

        # Return all post offices in frontend-compatible format
        post_offices = [
            {
                "Name": office.get("Name", ""),
                "District": office.get("District", ""),
                "State": office.get("State", ""),
                "Division": office.get("Division", ""),
                "Region": office.get("Region", ""),
                "BranchType": office.get("BranchType", ""),
                "DeliveryStatus": office.get("DeliveryStatus", ""),
                "Block": office.get("Block", ""),
                "Country": office.get("Country", "India")
            }
            for office in offices
        ]

        return {
            "pincode": pincode,
            "destination": destination,
            "district": district,
            "state": state,
            "zone": get_zone_from_pincode(pincode),
            "post_office": first_office.get("Name", ""),
            "city": first_office.get("Block", ""),
            "country": "India",
            "post_offices": post_offices
        }

    except HTTPException:
        raise
    except (URLError, TimeoutError, ValueError):
        raise HTTPException(
            status_code=503,
            detail="Pincode lookup service is temporarily unavailable"
        )

# ----------------------------------
# CREATE NEW BOOKING
# ----------------------------------

@router.post("/")
def create_booking(
    booking: BookingRequest,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, BOOKING_ROLES)

    is_customer = current_user.role == "customer"
    customer_client = None

    if is_customer:
        if not current_user.client_id:
            raise HTTPException(
                status_code=400,
                detail="Your account is not linked to a company"
            )

        customer_client = db.query(ClientAccount).filter(
            ClientAccount.id == current_user.client_id
        ).first()

        if not customer_client:
            raise HTTPException(
                status_code=400,
                detail="Your linked company account was not found"
            )

    is_new_entry = bool(
        booking.client_name
        or booking.origin_pincode
        or booking.destination_pincode
    )

    if is_new_entry:
        required_fields = {
            "consignee_name": booking.consignee_name,
            "booking_date": booking.booking_date,
            "origin_pincode": booking.origin_pincode,
            "destination_pincode": booking.destination_pincode,
            "service_type": booking.service_type,
            "destination": booking.destination,
            "zone": booking.zone,
            "number_of_boxes": booking.number_of_boxes,
            "actual_weight": booking.actual_weight,
            "material_type": booking.material_type,
        }

        if not is_customer:
            required_fields["client_name"] = booking.client_name

        missing = [
            key for key, value in required_fields.items()
            if value is None or value == ""
        ]

        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing fields: {', '.join(missing)}"
            )

        for pin in [
            booking.origin_pincode,
            booking.destination_pincode
        ]:
            if len(pin) != 6 or not pin.isdigit():
                raise HTTPException(
                    status_code=400,
                    detail="Pincodes must contain exactly 6 digits"
                )

        try:
            booking_datetime = datetime.strptime(
                booking.booking_date,
                "%Y-%m-%d"
            )
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Invalid booking date"
            )

        # IMPORTANT: Only today's date in India is accepted.
        today_ist = datetime.now(
            ZoneInfo("Asia/Kolkata")
        ).date()

        if booking_datetime.date() != today_ist:
            raise HTTPException(
                status_code=400,
                detail="Booking date must be today only."
            )

        if is_customer:
            client = customer_client
        else:
            client = get_or_create_client(
                db,
                booking.client_name
            )

            if (
                booking.client_code
                and booking.client_code != client.client_code
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Client code does not match client name"
                )

        if is_customer:
            customer_name = current_user.full_name
            customer_email = current_user.email
            freight_price = 0.0
        else:
            customer_name = client.client_name
            customer_email = None
            freight_price = booking.freight_price or 0.0

        origin = booking.origin_pincode
        destination = booking.destination
        container_type = "Package"
        shipping_type = booking.service_type
        expected_delivery = (
            booking.expected_delivery or "To be confirmed"
        )

    else:
        if not all([
            booking.customer_name,
            booking.origin,
            booking.destination,
            booking.container_type,
            booking.shipping_type
        ]):
            raise HTTPException(
                status_code=400,
                detail="Required booking details are missing"
            )

        booking_datetime = datetime.utcnow()

        if is_customer:
            customer_name = current_user.full_name
            customer_email = current_user.email
            freight_price = 0.0
            client = customer_client
        else:
            customer_name = booking.customer_name
            customer_email = booking.customer_email
            freight_price = booking.freight_price or 0.0
            client = None

        origin = booking.origin
        destination = booking.destination
        container_type = booking.container_type
        shipping_type = booking.shipping_type
        expected_delivery = (
            booking.expected_delivery or "To be confirmed"
        )
        # AUTOMATIC EXPECTED DELIVERY DATE
    transit_days = {
        "air": 3,
        "road": 7,
        "train": 5,
    }

    service_days = transit_days.get(
        (shipping_type or "").strip().lower()
    )

    if service_days is not None:
        expected_delivery = (
            booking_datetime + timedelta(days=service_days)
        ).strftime("%d-%m-%Y")
    else:
        expected_delivery = (
            booking.expected_delivery or "To be confirmed"
        )

    invoice_value = booking.invoice_value
    eway_required = invoice_value > EWAY_BILL_THRESHOLD

    new_order = ShippingOrder(
        order_id=None,
        user_id=current_user.id if is_customer else None,
        customer_name=customer_name,
        customer_email=customer_email,
        origin=origin,
        destination=destination,
        container_type=container_type,
        shipping_type=shipping_type,
        freight_price=freight_price,
        shipment_status="Booking Confirmed",
        booking_date=booking_datetime,
        expected_delivery=expected_delivery,
        invoice_value=invoice_value,
        eway_bill_required=eway_required,
        eway_bill_status=(
            "Pending" if eway_required else "Not Required"
        )
    )

    if client:
        new_order.client_code = client.client_code

    if is_new_entry:
        new_order.consignee_name = booking.consignee_name
        new_order.origin_pincode = booking.origin_pincode
        new_order.destination_pincode = booking.destination_pincode
        new_order.zone = booking.zone
        new_order.number_of_boxes = booking.number_of_boxes
        new_order.actual_weight = booking.actual_weight
        new_order.material_type = booking.material_type
        new_order.package_content = booking.package_content

     # Save Import Information
        new_order.import_country = booking.import_country
        new_order.import_port = booking.import_port
        new_order.importer_name = booking.importer_name
        new_order.import_license_number = booking.import_license_number
        new_order.customs_clearance_status = (
            booking.customs_clearance_status or "Pending"
        )

    try:
        db.add(new_order)
        db.flush()

        new_order.order_id = (
            f"SLX-{booking_datetime.strftime('%Y%m%d')}-"
            f"{new_order.id:04d}"
        )

        db.commit()
        db.refresh(new_order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save booking. Please try again."
        )

    return {
        "message": "Booking created successfully",
        "booking_id": new_order.order_id,
        "invoice_value": new_order.invoice_value,
        "eway_bill_required": new_order.eway_bill_required,
        "eway_bill_status": new_order.eway_bill_status,
        "order": new_order
    }


# ----------------------------------
# IMPORT DOCUMENT UPLOAD
# ----------------------------------

@router.post("/{order_id}/import-documents")
def upload_import_documents(
    order_id: str,
    files: List[UploadFile] = File(...),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, BOOKING_ROLES)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    if current_user.role == "customer":
        if order.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You cannot upload documents for this booking"
            )

    if not files:
        raise HTTPException(
            status_code=400,
            detail="Please select at least one document"
        )

    if len(files) > 10:
        raise HTTPException(
            status_code=400,
            detail="Maximum 10 documents can be uploaded at once"
        )

    saved_files = []
    created_records = []

    try:
        for uploaded_file in files:
            if not uploaded_file.filename:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid file name"
                )

            extension = ALLOWED_IMPORT_TYPES.get(
                uploaded_file.content_type
            )

            if not extension:
                raise HTTPException(
                    status_code=400,
                    detail="Only PDF, JPG and PNG files are allowed"
                )

            content = uploaded_file.file.read(
                MAX_IMPORT_FILE_SIZE + 1
            )

            if not content:
                raise HTTPException(
                    status_code=400,
                    detail="Empty files cannot be uploaded"
                )

            if len(content) > MAX_IMPORT_FILE_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail="Each document must be 5 MB or smaller"
                )

            original_filename = Path(
                uploaded_file.filename
            ).name

            if not original_filename:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid document filename"
                )

            stored_filename = (
                f"{uuid.uuid4().hex}{extension}"
            )

            saved_path = IMPORT_UPLOAD_DIR / stored_filename
            saved_path.write_bytes(content)
            saved_files.append(saved_path)

            document = ImportDocument(
                order_id=order_id,
                original_filename=original_filename,
                file_path=stored_filename,
            )

            db.add(document)
            created_records.append(document)

        db.commit()

        for document in created_records:
            db.refresh(document)

    except HTTPException:
        db.rollback()

        for path in saved_files:
            if path.exists():
                path.unlink()

        raise

    except Exception:
        db.rollback()

        for path in saved_files:
            if path.exists():
                path.unlink()

        raise HTTPException(
            status_code=500,
            detail="Unable to upload import documents"
        )

    return {
        "message": "Import documents uploaded successfully",
        "order_id": order_id,
        "uploaded_count": len(created_records),
        "documents": [
            {
                "id": document.id,
                "filename": document.original_filename,
                "uploaded_at": document.uploaded_at,
            }
            for document in created_records
        ]
    }


# ----------------------------------
# GET IMPORT DOCUMENTS
# ----------------------------------

@router.get("/{order_id}/import-documents")
def get_import_documents(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, BOOKING_ROLES)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    if current_user.role == "customer":
        if order.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You cannot view documents for this booking"
            )

    documents = db.query(ImportDocument).filter(
        ImportDocument.order_id == order_id
    ).order_by(
        ImportDocument.id.desc()
    ).all()

    return [
        {
            "id": document.id,
            "order_id": document.order_id,
            "filename": document.original_filename,
            "uploaded_at": document.uploaded_at,
        }
        for document in documents
    ]


# ----------------------------------
# E-WAY BILL RECORDS
# ----------------------------------

@router.get("/eway-bills/")
def get_eway_bills(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, ACCOUNTS_READ_ROLES)

    return db.query(ShippingOrder).filter(
        ShippingOrder.eway_bill_required.is_(True)
    ).order_by(
        ShippingOrder.id.desc()
    ).all()


# ----------------------------------
# GENERATE E-WAY BILL
# ----------------------------------

@router.post("/{order_id}/eway-bill/generate")
def generate_eway_bill(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, ADMIN_ROLES)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if not order.eway_bill_required:
        raise HTTPException(
            status_code=400,
            detail="E-Way Bill is not required for this invoice value"
        )

    if order.eway_bill_number:
        return {
            "message": "E-Way Bill already generated",
            "demo": True,
            "eway_bill_number": order.eway_bill_number,
            "order": order
        }

    try:
        demo_number = (
            f"DEMO-EWB-{datetime.now().strftime('%Y%m%d')}-"
            f"{uuid.uuid4().hex[:8].upper()}"
        )

        order.eway_bill_number = demo_number
        order.eway_bill_status = "Generated"
        order.eway_bill_generated_at = datetime.utcnow()

        db.commit()
        db.refresh(order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to generate demo E-Way Bill"
        )

    return {
        "message": "Demo E-Way Bill generated successfully",
        "demo": True,
        "notice": (
            "Simulated project demo only. "
            "Not an official GST E-Way Bill."
        ),
        "eway_bill_number": order.eway_bill_number,
        "order": order
    }


# ----------------------------------
# POD: SAVE PROOF OF DELIVERY
# ----------------------------------

@router.post("/pod/{order_id}")
def save_proof_of_delivery(
    order_id: str,
    receiver_name: str = Form(...),
    delivery_date: str = Form(...),
    receiver_phone: Optional[str] = Form(None),
    delivery_notes: Optional[str] = Form(None),
    signature_data: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, MANAGEMENT_ROLES)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found"
        )

    if not receiver_name.strip():
        raise HTTPException(
            status_code=400,
            detail="Receiver name is required"
        )

    try:
        parsed_delivery_date = datetime.strptime(
            delivery_date,
            "%Y-%m-%d"
        )
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Delivery date must use YYYY-MM-DD format"
        )

    photo_path = None

    if photo and photo.filename:
        if photo.content_type not in ALLOWED_PHOTO_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Only JPG, PNG and WEBP photos are allowed"
            )

        photo_content = photo.file.read()

        if len(photo_content) > MAX_POD_PHOTO_SIZE:
            raise HTTPException(
                status_code=400,
                detail="POD photo must be 5 MB or smaller"
            )

        extension = ALLOWED_PHOTO_TYPES[photo.content_type]
        filename = f"{uuid.uuid4().hex}{extension}"
        saved_path = POD_UPLOAD_DIR / filename

        try:
            saved_path.write_bytes(photo_content)
            photo_path = filename
        except OSError:
            raise HTTPException(
                status_code=500,
                detail="Unable to save POD photo"
            )

    try:
        pod = db.query(ProofOfDelivery).filter(
            ProofOfDelivery.order_id == order_id
        ).first()

        if not pod:
            pod = ProofOfDelivery(order_id=order_id)
            db.add(pod)

        pod.receiver_name = receiver_name.strip()
        pod.delivery_date = parsed_delivery_date
        pod.receiver_phone = receiver_phone
        pod.delivery_notes = delivery_notes
        pod.signature_data = signature_data

        if photo_path:
            pod.photo_path = photo_path

        order.shipment_status = "Delivered"

        db.commit()
        db.refresh(pod)
        db.refresh(order)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save Proof of Delivery"
        )

    return {
        "message": "Proof of Delivery saved successfully",
        "order_id": order_id,
        "shipment_status": order.shipment_status,
        "pod": {
            "id": pod.id,
            "receiver_name": pod.receiver_name,
            "delivery_date": pod.delivery_date,
            "receiver_phone": pod.receiver_phone,
            "delivery_notes": pod.delivery_notes,
            "signature_data": pod.signature_data,
            "photo_url": (
                f"/api/orders/pod/files/{pod.photo_path}"
                if pod.photo_path else None
            )
        }
    }


# ----------------------------------
# POD: GET ALL DELIVERY RECORDS
# ----------------------------------

@router.get("/pod/")
def get_all_pod(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, MANAGEMENT_ROLES)

    records = db.query(ProofOfDelivery).order_by(
        ProofOfDelivery.id.desc()
    ).all()

    return [
        {
            "id": pod.id,
            "order_id": pod.order_id,
            "receiver_name": pod.receiver_name,
            "delivery_date": pod.delivery_date,
            "receiver_phone": pod.receiver_phone,
            "delivery_notes": pod.delivery_notes,
            "signature_data": pod.signature_data,
            "photo_url": (
                f"/api/orders/pod/files/{pod.photo_path}"
                if pod.photo_path else None
            ),
            "created_at": pod.created_at
        }
        for pod in records
    ]


# ----------------------------------
# POD: GET ONE DELIVERY RECORD
# ----------------------------------

@router.get("/pod/{order_id}")
def get_pod(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, MANAGEMENT_ROLES)

    pod = db.query(ProofOfDelivery).filter(
        ProofOfDelivery.order_id == order_id
    ).first()

    if not pod:
        raise HTTPException(
            status_code=404,
            detail="Proof of Delivery not found"
        )

    return {
        "id": pod.id,
        "order_id": pod.order_id,
        "receiver_name": pod.receiver_name,
        "delivery_date": pod.delivery_date,
        "receiver_phone": pod.receiver_phone,
        "delivery_notes": pod.delivery_notes,
        "signature_data": pod.signature_data,
        "photo_url": (
            f"/api/orders/pod/files/{pod.photo_path}"
            if pod.photo_path else None
        ),
        "created_at": pod.created_at
    }


# ----------------------------------
# POD: VIEW UPLOADED PHOTO
# ----------------------------------

@router.get("/pod/files/{filename}")
def get_pod_photo(
    filename: str,
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, MANAGEMENT_ROLES)

    safe_filename = Path(filename).name

    if safe_filename != filename:
        raise HTTPException(
            status_code=400,
            detail="Invalid file name"
        )

    file_path = POD_UPLOAD_DIR / safe_filename

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="POD photo not found"
        )

    return FileResponse(file_path)


# ----------------------------------
# ACCOUNTS DASHBOARD SUMMARY
# ----------------------------------

@router.get("/accounts/summary")
def get_accounts_summary(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, ACCOUNTS_READ_ROLES)

    total_bookings = db.query(ShippingOrder).count()

    total_freight = db.query(
        func.coalesce(func.sum(ShippingOrder.freight_price), 0)
    ).scalar()

    total_invoice_value = db.query(
        func.coalesce(func.sum(ShippingOrder.invoice_value), 0)
    ).scalar()

    total_eway_required = db.query(ShippingOrder).filter(
        ShippingOrder.eway_bill_required.is_(True)
    ).count()

    total_eway_generated = db.query(ShippingOrder).filter(
        ShippingOrder.eway_bill_status == "Generated"
    ).count()

    total_eway_pending = db.query(ShippingOrder).filter(
        ShippingOrder.eway_bill_required.is_(True),
        ShippingOrder.eway_bill_status == "Pending"
    ).count()

    return {
        "total_bookings": total_bookings,
        "total_freight_charges": round(float(total_freight or 0), 2),
        "total_invoice_value": round(float(total_invoice_value or 0), 2),
        "total_eway_bill_count": total_eway_required,
        "generated_eway_bills": total_eway_generated,
        "pending_eway_bills": total_eway_pending,
    }


# ----------------------------------
# REPORTS: SUMMARY
# ----------------------------------

@router.get("/reports/summary")
def get_reports_summary(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, REPORT_ROLES)

    orders = db.query(ShippingOrder).all()

    total_orders = len(orders)
    total_revenue = sum(
        order.freight_price or 0 for order in orders
    )

    delivered = sum(
        1 for order in orders
        if order.shipment_status == "Delivered"
    )

    in_transit = sum(
        1 for order in orders
        if order.shipment_status == "In Transit"
    )

    delayed = sum(
        1 for order in orders
        if order.shipment_status == "Delayed"
    )

    eway_required = sum(
        1 for order in orders
        if order.eway_bill_required
    )

    eway_generated = sum(
        1 for order in orders
        if order.eway_bill_status == "Generated"
    )

    pod_count = db.query(ProofOfDelivery).count()

    return {
        "total_shipments": total_orders,
        "total_revenue": round(total_revenue, 2),
        "delivered_shipments": delivered,
        "in_transit_shipments": in_transit,
        "delayed_shipments": delayed,
        "other_shipments": (
            total_orders - delivered - in_transit - delayed
        ),
        "delivery_rate": round(
            (delivered / total_orders * 100)
            if total_orders else 0,
            2
        ),
        "eway_bills_required": eway_required,
        "eway_bills_generated": eway_generated,
        "pod_records": pod_count
    }


# ----------------------------------
# REPORTS: CSV EXPORT
# ----------------------------------

@router.get("/reports/export.csv")
def export_reports_csv(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, REPORT_ROLES)

    orders = db.query(ShippingOrder).order_by(
        ShippingOrder.id.desc()
    ).all()

    output = StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Shipment ID",
        "Customer",
        "Origin",
        "Destination",
        "Shipping Type",
        "Freight Revenue",
        "Shipment Status",
        "Booking Date",
        "Expected Delivery",
        "Invoice Value",
        "E-Way Bill Status",
        "E-Way Bill Number"
    ])

    for order in orders:
        writer.writerow([
            order.order_id,
            order.customer_name,
            order.origin,
            order.destination,
            order.shipping_type,
            order.freight_price,
            order.shipment_status,
            order.booking_date,
            order.expected_delivery,
            order.invoice_value,
            order.eway_bill_status,
            order.eway_bill_number
        ])

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=smartlogix_shipment_report.csv"
        }
    )


# ----------------------------------
# GET ALL SHIPMENTS
# ----------------------------------

@router.get("/")
def get_orders(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    if current_user.role == "customer":
        query = db.query(ShippingOrder).filter(
            ShippingOrder.user_id == current_user.id
        )
    else:
        check_role(current_user, ORDER_READ_ROLES)
        query = db.query(ShippingOrder)

    return query.order_by(
        ShippingOrder.id.desc()
    ).all()


# ----------------------------------
# DASHBOARD SUMMARY
# ----------------------------------

@router.get("/summary")
def get_summary(
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    if current_user.role == "customer":
        orders = db.query(ShippingOrder).filter(
            ShippingOrder.user_id == current_user.id
        ).all()

        return {
            "total_orders": len(orders),
            "delivered_orders": sum(
                1 for order in orders
                if order.shipment_status == "Delivered"
            ),
            "in_transit_orders": sum(
                1 for order in orders
                if order.shipment_status == "In Transit"
            )
        }

    check_role(current_user, ORDER_READ_ROLES)

    orders = db.query(ShippingOrder).all()

    return {
        "total_orders": len(orders),
        "total_revenue": round(
            sum(order.freight_price or 0 for order in orders), 2
        ),
        "delivered_orders": sum(
            1 for order in orders
            if order.shipment_status == "Delivered"
        ),
        "in_transit_orders": sum(
            1 for order in orders
            if order.shipment_status == "In Transit"
        )
    }


# ----------------------------------
# PUBLIC SHIPMENT TRACKING
# FULL SHIPMENT DETAILS
# NO LOGIN REQUIRED
# ----------------------------------


@router.get("/public-track/{order_id}")
def public_track_shipment(
    order_id: str,
    db: Session = Depends(get_db)
):
    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id.strip()
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Booking ID not found"
        )

    # Return only the information needed for public tracking.
    return {
        "booking_id": order.order_id,
        "shipment_status": order.shipment_status,
        "origin": order.origin,
        "destination": order.destination,
        "container_type": order.container_type,
        "shipping_type": order.shipping_type,
        "booking_date": order.booking_date,
        "expected_delivery": order.expected_delivery,
    }


# ----------------------------------
# GET SHIPMENT BY ORDER ID
# ----------------------------------

@router.get("/{order_id}")
def get_order(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    query = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    )

    if current_user.role == "customer":
        query = query.filter(
            ShippingOrder.user_id == current_user.id
        )
    else:
        check_role(current_user, ORDER_READ_ROLES)

    order = query.first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    return order


# ----------------------------------
# UPDATE SHIPMENT STATUS
# ----------------------------------

@router.put("/{order_id}/status")
def update_status(
    order_id: str,
    status: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, MANAGEMENT_ROLES)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    allowed_statuses = [
        "Booking Confirmed",
        "Dispatched",
        "In Transit",
        "Delivered",
        "Delayed"
    ]

    if status not in allowed_statuses:
        raise HTTPException(
            status_code=400,
            detail="Invalid shipment status"
        )

    order.shipment_status = status
    db.commit()
    db.refresh(order)

    return {
        "message": "Shipment status updated successfully",
        "order": order
    }


# ----------------------------------
# DELETE SHIPMENT
# ----------------------------------

@router.delete("/{order_id}")
def delete_order(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: UserAccount = Depends(get_current_user),
):
    check_role(current_user, ADMIN_ROLES)

    order = db.query(ShippingOrder).filter(
        ShippingOrder.order_id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    db.delete(order)
    db.commit()

    return {
        "message": f"{order_id} deleted successfully"
    }
