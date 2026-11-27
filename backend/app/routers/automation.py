
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.routers.auth import require_admin
from backend.app.models.user import UserAccount
from backend.app.services.automation import get_automation_alerts

router = APIRouter(
    prefix="/api/automation",
    tags=["Automation"]
)


@router.get("/alerts")
def get_alerts(
    db: Session = Depends(get_db),
    admin: UserAccount = Depends(require_admin),
):
    return get_automation_alerts(db)


@router.get("/health")
def automation_health(
    admin: UserAccount = Depends(require_admin),
):
    return {
        "status": "active",
        "module": "SMARTLOGIX Automation",
        "features": [
            "Delayed Shipment Alerts",
            "E-Way Bill Reminders",
            "Invoice Payment Reminders",
        ]
    }


