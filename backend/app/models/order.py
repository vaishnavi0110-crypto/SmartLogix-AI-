
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Boolean,
    Text,
    ForeignKey,
)
from datetime import datetime

from backend.app.database import Base


class ShippingOrder(Base):
    __tablename__ = "shipping_orders"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(String, unique=True, index=True)

    # Customer account ownership
    user_id = Column(
        Integer,
        ForeignKey("user_accounts.id"),
        nullable=True,
        index=True
    )

    customer_name = Column(String)
    customer_email = Column(String)

    origin = Column(String)
    destination = Column(String)

    container_type = Column(String)
    shipping_type = Column(String)
    freight_price = Column(Float, default=0.0)

    shipment_status = Column(
        String,
        default="Booking Confirmed"
    )

    booking_date = Column(
        DateTime,
        default=datetime.utcnow
    )

    expected_delivery = Column(String)

    # New Booking Entry fields
    client_code = Column(String, index=True)
    consignee_name = Column(String)
    origin_pincode = Column(String)
    destination_pincode = Column(String)
    zone = Column(String)
    number_of_boxes = Column(Integer)
    actual_weight = Column(Float)

    # Package details
    material_type = Column(String)
    package_content = Column(String)

    # Invoice and E-Way Bill Management
    invoice_value = Column(Float, default=0.0, nullable=False)

    eway_bill_required = Column(
        Boolean,
        default=False,
        nullable=False
    )

    eway_bill_status = Column(
        String,
        default="Not Required",
        nullable=False
    )

    eway_bill_number = Column(
        String,
        unique=True,
        nullable=True
    )

    eway_bill_generated_at = Column(
        DateTime,
        nullable=True
    )

    # IMPORT INFORMATION
    import_country = Column(String, nullable=True)
    import_port = Column(String, nullable=True)
    importer_name = Column(String, nullable=True)
    import_license_number = Column(String, nullable=True)

    customs_clearance_status = Column(
        String,
        default="Pending",
        nullable=True
    )


class ClientAccount(Base):
    __tablename__ = "shipping_clients"

    id = Column(Integer, primary_key=True, index=True)

    client_name = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    client_code = Column(
        String,
        unique=True,
        index=True,
        nullable=False
    )

    created_at = Column(DateTime, default=datetime.utcnow)


# IMPORT DOCUMENTS
class ImportDocument(Base):
    __tablename__ = "import_documents"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(
        String,
        ForeignKey("shipping_orders.order_id"),
        nullable=False,
        index=True
    )

    original_filename = Column(String, nullable=False)
    file_path = Column(String, nullable=False)

    uploaded_at = Column(
        DateTime,
        default=datetime.utcnow
    )


# PROOF OF DELIVERY
class ProofOfDelivery(Base):
    __tablename__ = "proof_of_deliveries"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(
        String,
        ForeignKey("shipping_orders.order_id"),
        unique=True,
        nullable=False,
        index=True
    )

    receiver_name = Column(String, nullable=False)
    delivery_date = Column(DateTime, nullable=False)

    receiver_phone = Column(String, nullable=True)
    delivery_notes = Column(Text, nullable=True)

    # Signature stored as text data
    signature_data = Column(Text, nullable=True)

    # Uploaded delivery photo file path
    photo_path = Column(String, nullable=True)

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )
