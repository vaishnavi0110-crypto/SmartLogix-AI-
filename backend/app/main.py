
from sqlalchemy import inspect, text
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.database import Base, engine

# Models
from backend.app.models.order import (
    ShippingOrder,
    ClientAccount,
    ProofOfDelivery,
    ImportDocument,
)
from backend.app.models.rate import ShippingRate
from backend.app.models.user import UserAccount
from backend.app.models.finance import Invoice, Payment

# Routers
from backend.app.routers.orders import router as orders_router
from backend.app.routers.finance import router as finance_router
from backend.app.routers.rates import router as rates_router
from backend.app.routers.auth import router as auth_router
from backend.app.routers.support import router as support_router


# ----------------------------------
# CREATE DATABASE TABLES
# ----------------------------------

Base.metadata.create_all(bind=engine)


# ----------------------------------
# SAFE SQLITE DATABASE MIGRATION
# ----------------------------------

def migrate_shipping_orders():

    with engine.begin() as connection:

        inspector = inspect(connection)

        if "shipping_orders" not in inspector.get_table_names():
            return

        existing_columns = {
            column["name"]
            for column in inspector.get_columns("shipping_orders")
        }

        new_columns = {
            "client_code": "VARCHAR",
            "consignee_name": "VARCHAR",
            "origin_pincode": "VARCHAR",
            "destination_pincode": "VARCHAR",
            "zone": "VARCHAR",
            "number_of_boxes": "INTEGER",
            "actual_weight": "FLOAT",
            "material_type": "VARCHAR",
            "package_content": "VARCHAR",
            "user_id": "INTEGER",
            "invoice_value": "FLOAT NOT NULL DEFAULT 0",
            "eway_bill_required": "BOOLEAN NOT NULL DEFAULT 0",
            "eway_bill_status": "VARCHAR NOT NULL DEFAULT 'Not Required'",
            "eway_bill_number": "VARCHAR",
            "eway_bill_generated_at": "DATETIME",

            # IMPORT INFORMATION
            "import_country": "VARCHAR",
            "import_port": "VARCHAR",
            "importer_name": "VARCHAR",
            "import_license_number": "VARCHAR",
            "customs_clearance_status": (
                "VARCHAR DEFAULT 'Pending'"
            ),
        }

        for column_name, column_type in new_columns.items():

            if column_name not in existing_columns:

                connection.execute(
                    text(
                        f"ALTER TABLE shipping_orders "
                        f"ADD COLUMN {column_name} {column_type}"
                    )
                )

                print(
                    f"Database migration added column: {column_name}"
                )

        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "ix_shipping_orders_user_id "
                "ON shipping_orders (user_id)"
            )
        )

    print("Shipping orders database migration completed.")


# RUN MIGRATION
migrate_shipping_orders()


# ----------------------------------
# FASTAPI APPLICATION
# ----------------------------------

app = FastAPI(
    title="SMARTLOGIX",
    description="Advanced Global Shipping and Logistics Platform",
    version="1.0.0"
)


# ----------------------------------
# CORS CONFIGURATION
# ----------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------------------
# REGISTER API ROUTERS
# ----------------------------------

app.include_router(auth_router)
app.include_router(orders_router)
app.include_router(finance_router)
app.include_router(rates_router)
app.include_router(support_router)

# ----------------------------------
# HOME
# ----------------------------------

@app.get("/")
def home():

    return {
        "message": "Welcome to SMARTLOGIX",
        "status": "Running",
        "platform": "Advanced AI Logistics"
    }


# ----------------------------------
# HEALTH CHECK
# ----------------------------------

@app.get("/api/health")
def health():

    return {
        "status": "healthy",
        "backend": "FastAPI",
        "application": "SMARTLOGIX"
    }

from backend.app.routers.automation import router as automation_router


app.include_router(automation_router)



