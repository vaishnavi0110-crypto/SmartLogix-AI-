
from sqlalchemy import Column, Integer, String, Float
from backend.app.database import Base


class ShippingRate(Base):
    __tablename__ = "shipping_rates"

    id = Column(Integer, primary_key=True, index=True)

    origin = Column(String, nullable=False)
    destination = Column(String, nullable=False)

    service_type = Column(
        String,
        nullable=False,
        default="Air",
        server_default="Air"
    )

    container_type = Column(String, nullable=False)
    shipping_type = Column(String, nullable=False)

    freight_price = Column(Float, nullable=False)
    transit_days = Column(Integer, nullable=False)

    currency = Column(String, default="INR")
    rate_status = Column(String, default="Active")
