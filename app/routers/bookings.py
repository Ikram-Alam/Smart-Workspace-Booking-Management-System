from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User
from app.services.booking_service import (
    BookingConflictError,
    cancel_booking,
    create_booking,
    preview,
)


router = APIRouter(prefix="/api/bookings", tags=["bookings"])


class BookingPreviewRequest(BaseModel):
    workspace_id: int = Field(gt=0)
    start: datetime
    end: datetime
    addon_keys: list[str] = Field(default_factory=list)


class BookingCreateRequest(BookingPreviewRequest):
    provider: Literal["a", "b"] = "a"
    simulate: Literal["success", "failed", "pending"] = "success"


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


@router.post("", status_code=201)
def create_booking_endpoint(
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        booking, payment = create_booking(
            db,
            user,
            payload.workspace_id,
            payload.start,
            payload.end,
            payload.addon_keys,
            payload.provider,
            payload.simulate,
        )
    except BookingConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return {
        "id": booking.id,
        "code": booking.code,
        "status": booking.status,
        "subtotal": booking.subtotal,
        "discount": booking.discount,
        "total": booking.total,
        "payment": {
            "provider": payment.provider,
            "status": payment.status,
            "reference": payment.reference,
        } if payment else None,
    }


@router.post("/{booking_id}/cancel")
def cancel_booking_endpoint(
    booking_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        booking, refund_amount = cancel_booking(db, user, booking_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {
        "id": booking.id,
        "code": booking.code,
        "status": booking.status,
        "refund_amount": refund_amount,
    }
