
from datetime import datetime, timedelta

from backend.app.database import Base, engine, SessionLocal
from backend.app.models.order import ShippingOrder

Base.metadata.create_all(bind=engine)

db = SessionLocal()

try:
    if db.query(ShippingOrder).count() == 0:

        customers = [
            "Global Traders", "Ocean Exports", "ABC Logistics",
            "Prime Retail", "Skyline Imports", "Future Tech",
            "Green World", "Metro Supplies", "Blue Ocean Ltd",
            "Star Enterprises"
        ]

        routes = [
            ("Chennai", "Singapore"),
            ("Mumbai", "Dubai"),
            ("Shanghai", "Los Angeles"),
            ("Rotterdam", "New York"),
            ("Chennai", "Colombo"),
            ("Singapore", "London"),
            ("Mumbai", "Hamburg"),
            ("Tokyo", "Sydney"),
            ("Dubai", "Mumbai"),
            ("Los Angeles", "Shanghai")
        ]

        statuses = [
            "Booking Confirmed", "Dispatched", "In Transit",
            "Delivered", "In Transit"
        ]

        for i in range(20):
            booking_datetime = datetime.utcnow() - timedelta(days=i * 2)
            origin, destination = routes[i % len(routes)]

            order = ShippingOrder(
                customer_name=customers[i % len(customers)],
                customer_email=f"customer{i+1}@example.com",
                origin=origin,
                destination=destination,
                container_type="40FT" if i % 2 == 0 else "20FT",
                shipping_type="FCL" if i % 3 == 0 else "LCL",
                freight_price=round(1200 + (i * 175.50), 2),
                shipment_status=statuses[i % len(statuses)],
                booking_date=booking_datetime,
                expected_delivery=(
                    datetime.utcnow() + timedelta(days=10 + i)
                ).strftime("%Y-%m-%d")
            )

            db.add(order)
            db.flush()

            order.order_id = (
                f"SLX-{booking_datetime.strftime('%Y%m%d')}-"
                f"{order.id:04d}"
            )

        db.commit()
        print("20 sample shipping orders created successfully!")

    else:
        print("Sample orders already exist.")

finally:
    db.close()
