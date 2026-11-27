
from backend.app.database import Base, engine, SessionLocal
from backend.app.models.rate import ShippingRate

Base.metadata.create_all(bind=engine)

# All values below are illustrative simulated demo prices.
# They are NOT live carrier quotes.

origin_ports = [
    "Chennai",
    "Mumbai",
    "Mundra",
    "Nhava Sheva",
    "Kolkata",
    "Visakhapatnam",
    "Kochi",
    "Tuticorin",
    "Kandla",
    "Mangalore",
    "Goa",
    "Pipavav",
    "New Delhi",
    "Hyderabad",
    "Bangalore",
]

destination_ports = [
    "Singapore",
    "Dubai",
    "Rotterdam",
    "London",
    "New York",
    "Los Angeles",
    "Hamburg",
    "Shanghai",
    "Hong Kong",
    "Tokyo",
    "Busan",
    "Colombo",
    "Jebel Ali",
    "Antwerp",
    "Felixstowe",
    "Bangkok",
    "Kuala Lumpur",
    "Sydney",
    "Melbourne",
    "Toronto",
]

demo_rates = []

# Generate demo rates for every origin-destination combination.
for origin_index, origin in enumerate(origin_ports):
    for destination_index, destination in enumerate(destination_ports):

        # Illustrative base price for a 20ft FCL shipment.
        base_price = (
            65000
            + (origin_index * 2500)
            + (destination_index * 1800)
        )

        # Illustrative transit time.
        transit_days = 6 + (destination_index % 20)

        # 20ft FCL
        demo_rates.append({
            "origin": origin,
            "destination": destination,
            "container_type": "20ft",
            "shipping_type": "FCL",
            "freight_price": base_price,
            "transit_days": transit_days,
        })

        # 40ft FCL
        demo_rates.append({
            "origin": origin,
            "destination": destination,
            "container_type": "40ft",
            "shipping_type": "FCL",
            "freight_price": int(base_price * 1.45),
            "transit_days": transit_days,
        })

        # LCL
        demo_rates.append({
            "origin": origin,
            "destination": destination,
            "container_type": "LCL",
            "shipping_type": "LCL",
            "freight_price": int(base_price * 0.12),
            "transit_days": transit_days + 2,
        })


db = SessionLocal()

try:
    added = 0
    skipped = 0

    for item in demo_rates:

        existing = db.query(ShippingRate).filter(
            ShippingRate.origin == item["origin"],
            ShippingRate.destination == item["destination"],
            ShippingRate.container_type == item["container_type"],
            ShippingRate.shipping_type == item["shipping_type"],
        ).first()

        # Preserve existing rates without changing their values.
        if existing:
            skipped += 1
            continue

        rate = ShippingRate(
            **item,
            currency="INR",
            rate_status="Active"
        )

        db.add(rate)
        added += 1

    db.commit()

    total_rates = db.query(ShippingRate).count()

    print("---------------------------------------")
    print("SMARTLOGIX - DEMO RATE SEEDING")
    print("---------------------------------------")
    print(f"New rates added: {added}")
    print(f"Existing rates preserved: {skipped}")
    print(f"Total rates in database: {total_rates}")
    print("---------------------------------------")
    print("All prices are simulated demo values.")
    print("They are NOT live carrier quotes.")

except Exception as error:
    db.rollback()
    print(f"Rate seeding failed: {error}")
    raise

finally:
    db.close()


