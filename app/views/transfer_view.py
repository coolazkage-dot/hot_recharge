"""
Transfer & Payment Request API Routes (Send Money & Receive Money)
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.models.transfer import (
    CreatePaymentRequestPayload,
    PayRequestPayload,
    SendMoneyPayload,
)
from app.services.auth_service import require_auth
from app.services.rate_limiter import get_client_ip, rate_limiter
from app.services.storage_service import storage_service
from app.viewmodels.transfer_viewmodel import TransferViewModel

router = APIRouter()


@router.get("/api/app/transfers/lookup")
def lookup_recipient(
    query: str = Query(..., min_length=2, max_length=64),
    request: Request = None,
    user: dict = Depends(require_auth),
):
    allowed, retry_after = rate_limiter.check_and_record(f"p2p_lookup:{user['id']}", 30, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many recipient lookups. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
    result = TransferViewModel.lookup_recipient(user, query)
    if not result["found"]:
        return JSONResponse(result, status_code=404)
    return result


@router.get("/api/app/transfers/quote")
def quote_transfer(
    amount: float = Query(..., gt=0),
    currency: str = Query(default="USD", pattern="^(USD|ZWG|usd|zwg)$"),
    user: dict = Depends(require_auth),
):
    try:
        return TransferViewModel.quote_transfer(user, amount, currency)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)


@router.post("/api/app/transfers/send")
def send_money(
    payload: SendMoneyPayload,
    request: Request,
    user: dict = Depends(require_auth),
):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"p2p_send:{user['id']}", 15, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Transfer rate limit reached. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    res = TransferViewModel.send_money(user, payload, ip_address=ip)
    if not res["success"]:
        return JSONResponse({"detail": res["detail"]}, status_code=res.get("status_code", 400))
    return {"success": True, "receipt": res["receipt"]}


@router.get("/api/app/requests")
def list_payment_requests(user: dict = Depends(require_auth)):
    return storage_service.list_user_payment_requests(user["id"])


@router.post("/api/app/requests")
def create_payment_request(
    payload: CreatePaymentRequestPayload,
    request: Request,
    user: dict = Depends(require_auth),
):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"req_create:{user['id']}", 20, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many requests created. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
    try:
        req = TransferViewModel.create_request(user, payload, ip_address=ip)
        return {"success": True, "request": req}
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400)


@router.get("/api/app/requests/{request_id}")
def get_payment_request(request_id: str, user: dict = Depends(require_auth)):
    details = TransferViewModel.get_request_details(user, request_id)
    if not details:
        return JSONResponse({"detail": "Payment request not found."}, status_code=404)
    return {"success": True, "request": details}


@router.post("/api/app/requests/{request_id}/pay")
def pay_payment_request(
    request_id: str,
    payload: PayRequestPayload,
    request: Request,
    user: dict = Depends(require_auth),
):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"p2p_send:{user['id']}", 15, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Transfer rate limit reached. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
    res = TransferViewModel.pay_request(user, request_id, payload, ip_address=ip)
    if not res["success"]:
        return JSONResponse({"detail": res["detail"]}, status_code=res.get("status_code", 400))
    return {"success": True, "receipt": res["receipt"]}


@router.post("/api/app/requests/{request_id}/cancel")
def cancel_payment_request(request_id: str, user: dict = Depends(require_auth)):
    ok, msg = storage_service.cancel_payment_request(request_id, user["id"])
    if not ok:
        return JSONResponse({"detail": msg}, status_code=400)
    return {"success": True, "message": msg}


@router.get("/api/app/notifications")
def get_notifications(user: dict = Depends(require_auth)):
    return storage_service.get_user_notifications(user["id"])


@router.post("/api/app/notifications/read")
def mark_notifications_read(
    notification_id: Optional[str] = Query(default=None),
    user: dict = Depends(require_auth),
):
    updated = storage_service.mark_notifications_read(user["id"], notification_id=notification_id)
    return {"success": True, "marked": updated}
