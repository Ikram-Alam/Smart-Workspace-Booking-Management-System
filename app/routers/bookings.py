from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User
from app.services.booking_service import preview


router = APIRouter(prefix="/api/bookings", tags=["bookings"])


class BookingPreviewRequest(BaseModel):
    workspace_id: int = Field(gt=0)
    start: datetime
    end: datetime
    addon_keys: list[str] = Field(default_factory=list)


@router.post("/preview")
def booking_price_preview(
    payload: BookingPreviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        return preview(
            db,
            user,
            payload.workspace_id,
            payload.start,
            payload.end,
            payload.addon_keys,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
