
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import Literal

from backend.app.database import get_db
from backend.app.models.rate import ShippingRate
from backend.app.routers.auth import require_admin

router = APIRouter(
    prefix="/api/rates",
    tags=["Shipping Rate Search"]
)


# ==========================================
# REQUEST MODELS
# ==========================================

class RateQuoteRequest(BaseModel):
    origin_pincode: str
    destination_pincode: str
    material_type: str
    service_type: Literal["Air", "Road", "Train"]
    weight_kg: float = Field(gt=0)
    no_of_boxes: int = Field(gt=0)
    payment_mode: Literal["Cash", "ToPay", "Credit"]


class CreateShippingRateRequest(BaseModel):
    origin: str
    destination: str
    service_type: Literal["Air", "Road", "Train"]
    shipping_type: Literal["FCL", "LCL"]
    container_type: str
    freight_price: float = Field(gt=0)
    transit_days: int = Field(gt=0)


# ==========================================
# SIMULATED QUOTE CONFIGURATION
# ==========================================

MATERIAL_MULTIPLIERS = {
    "General Goods": 1.00,
    "Electronics": 1.25,
    "Clothing & Textiles": 0.90,
    "Food & Perishables": 1.35,
    "Fragile Items": 1.30,
    "Machinery": 1.40,
    "Chemicals": 1.50,
    "Pharmaceuticals": 1.45,
    "Furniture": 1.15,
    "Automotive Parts": 1.30,
}

SERVICE_RATES = {
    "Air": {"per_kg": 180, "base": 450, "days": 3},
    "Road": {"per_kg": 35, "base": 250, "days": 7},
    "Train": {"per_kg": 25, "base": 300, "days": 5},
}

PAYMENT_MULTIPLIERS = {
    "Cash": 1.00,
    "ToPay": 1.02,
    "Credit": 1.03,
}


# ==========================================
# SIMULATED DEMO QUOTE
# ==========================================

@router.post("/quote")
def calculate_rate_quote(payload: RateQuoteRequest):

    if (
        len(payload.origin_pincode) != 6
        or not payload.origin_pincode.isdigit()
    ):
        raise HTTPException(
            status_code=400,
            detail="Origin pincode must contain 6 digits"
        )

    if (
        len(payload.destination_pincode) != 6
        or not payload.destination_pincode.isdigit()
    ):
        raise HTTPException(
            status_code=400,
            detail="Destination pincode must contain 6 digits"
        )

    if payload.origin_pincode == payload.destination_pincode:
        raise HTTPException(
            status_code=400,
            detail="Origin and destination pincodes cannot be the same"
        )

    if payload.material_type not in MATERIAL_MULTIPLIERS:
        raise HTTPException(
            status_code=400,
            detail="Invalid material type"
        )

    service = SERVICE_RATES[payload.service_type]

    material_multiplier = MATERIAL_MULTIPLIERS[
        payload.material_type
    ]

    payment_multiplier = PAYMENT_MULTIPLIERS[
        payload.payment_mode
    ]

    weight_cost = (
        payload.weight_kg
        * service["per_kg"]
        * material_multiplier
    )

    box_cost = payload.no_of_boxes * 75

    subtotal = service["base"] + weight_cost + box_cost

    freight_price = round(
        max(500, subtotal * payment_multiplier),
        2
    )

    return {
        "total_rates": 1,
        "results": [
            {
                "id": "SMARTLOGIX-DEMO-QUOTE",
                "origin": payload.origin_pincode,
                "destination": payload.destination_pincode,
                "freight_price": freight_price,
                "currency": "INR",
                "container_type": payload.material_type,
                "shipping_type": payload.service_type,
                "transit_days": service["days"],
                "weight_kg": payload.weight_kg,
                "no_of_boxes": payload.no_of_boxes,
                "payment_mode": payload.payment_mode,
                "rate_status": "Active",
                "quote_type": "Simulated Estimate",
            }
        ],
    }


# ==========================================
# DATABASE RATE SEARCH
# ==========================================

@router.get("/search")
def search_rates(
    origin: str,
    destination: str,
    container_type: str,
    shipping_type: str,
    db: Session = Depends(get_db)
):
    rates = db.query(ShippingRate).filter(
        ShippingRate.origin.ilike(origin),
        ShippingRate.destination.ilike(destination),
        ShippingRate.container_type == container_type,
        ShippingRate.shipping_type == shipping_type,
        ShippingRate.rate_status == "Active"
    ).order_by(
        ShippingRate.freight_price.asc()
    ).all()

    return {
        "total_rates": len(rates),
        "results": rates
    }


# ==========================================
# GET ALL ACTIVE RATES
# ==========================================

@router.get("/")
def get_all_rates(db: Session = Depends(get_db)):

    return db.query(ShippingRate).filter(
        ShippingRate.rate_status == "Active"
    ).all()


# ==========================================
# ADMIN ONLY - CREATE SHIPPING RATE
# ==========================================

@router.post("/admin/create")
def create_shipping_rate(
    payload: CreateShippingRateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(require_admin)
):

    existing = db.query(ShippingRate).filter(
        ShippingRate.origin.ilike(payload.origin.strip()),
        ShippingRate.destination.ilike(payload.destination.strip()),
        ShippingRate.service_type == payload.service_type,
        ShippingRate.shipping_type == payload.shipping_type,
        ShippingRate.container_type == payload.container_type
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="This shipping rate already exists"
        )

    new_rate = ShippingRate(
        origin=payload.origin.strip(),
        destination=payload.destination.strip(),
        service_type=payload.service_type,
        shipping_type=payload.shipping_type,
        container_type=payload.container_type,
        freight_price=payload.freight_price,
        transit_days=payload.transit_days,
        currency="INR",
        rate_status="Active"
    )

    db.add(new_rate)
    db.commit()
    db.refresh(new_rate)

    return {
        "message": "Demo shipping rate created successfully",
        "rate": new_rate
    }
