"""
HOT Vault Security & Biometric App Lock API Routes
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.models.vault import (
    AppLockSettingsPayload,
    VaultChallengePayload,
    VaultEnrollBiometricKeyPayload,
)
from app.services.auth_service import require_auth
from app.services.rate_limiter import get_client_ip, rate_limiter
from app.services.storage_service import storage_service
from app.services.vault_service import vault_service

router = APIRouter()


@router.get("/api/app/vault/status")
def get_vault_status(user: dict = Depends(require_auth)):
    return vault_service.get_vault_status(user["id"])


@router.post("/api/app/vault/challenge")
def create_vault_challenge(
    payload: VaultChallengePayload,
    request: Request,
    user: dict = Depends(require_auth),
):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"vault_chal:{user['id']}", 30, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many authorization requests. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    action = payload.action_type.strip().upper()
    if action == "PAY_REQUEST":
        if not payload.request_id:
            return JSONResponse({"detail": "request_id is required for PAY_REQUEST challenge."}, status_code=400)
        req = storage_service.get_payment_request(payload.request_id)
        if not req:
            return JSONResponse({"detail": "Payment request not found."}, status_code=404)
        if req["requester_user_id"] == user["id"]:
            return JSONResponse({"detail": "You cannot pay your own payment request."}, status_code=400)
        if req["status"] != "PENDING":
            return JSONResponse({"detail": f"Payment request is {req['status'].lower()}."}, status_code=400)
        recip_acct = req["requester_account_id"]
        amt = req["amount"]
        curr = req["currency"].upper()
        desc = req.get("description") or f"Payment Request {req['request_id']}"
        req_id = req["request_id"]
    else:
        if not payload.recipient_query or payload.amount is None:
            return JSONResponse({"detail": "recipient_query and amount are required."}, status_code=400)
        recipient = storage_service.lookup_recipient(payload.recipient_query)
        if not recipient:
            return JSONResponse({"detail": "Recipient account not found."}, status_code=404)
        if recipient["id"] == user["id"]:
            return JSONResponse({"detail": "Self-transfers are not permitted."}, status_code=400)
        recip_acct = recipient.get("hot_account_id") or f"HOT-{100000 + recipient['id']:06d}"
        amt = payload.amount
        curr = payload.currency.strip().upper()
        desc = payload.description or ""
        req_id = None

    try:
        challenge = vault_service.issue_challenge(
            user_id=user["id"],
            action_type=action,
            recipient_account_id=recip_acct,
            amount=amt,
            currency=curr,
            description=desc,
            request_id=req_id,
            ip_address=ip,
        )
        return {"success": True, **challenge}
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=423)


@router.post("/api/app/vault/biometric/enroll")
def enroll_biometric_key(
    payload: VaultEnrollBiometricKeyPayload,
    request: Request,
    user: dict = Depends(require_auth),
):
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check_and_record(f"vault_enroll:{user['id']}", 10, 60)
    if not allowed:
        return JSONResponse(
            {"detail": f"Too many enrollment attempts. Wait {retry_after}s."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )
    ok, key_info, err = vault_service.enroll_biometric_key(
        user_id=user["id"],
        device_id=payload.device_id,
        device_label=payload.device_label or "Mobile Device",
        key_type=payload.key_type,
        public_key_pem=payload.public_key_pem,
        pin=payload.pin,
        ip_address=ip,
    )
    if not ok:
        return JSONResponse({"detail": err or "Biometric key enrollment failed."}, status_code=403)
    return {"success": True, "key": key_info}


@router.get("/api/app/vault/biometric/keys")
def list_biometric_keys(user: dict = Depends(require_auth)):
    return {"keys": vault_service.list_biometric_keys(user["id"])}


@router.delete("/api/app/vault/biometric/keys/{key_id}")
def revoke_biometric_key(key_id: str, request: Request, user: dict = Depends(require_auth)):
    ok = vault_service.revoke_biometric_key(user["id"], key_id, ip_address=get_client_ip(request))
    if not ok:
        return JSONResponse({"detail": "Biometric key not found."}, status_code=404)
    return {"success": True}


@router.post("/api/app/vault/app-lock/settings")
def update_app_lock_settings(
    payload: AppLockSettingsPayload,
    request: Request,
    user: dict = Depends(require_auth),
):
    res = vault_service.update_app_lock_settings(
        user_id=user["id"],
        enabled=payload.app_lock_enabled,
        timeout_seconds=payload.app_lock_timeout_seconds,
        ip_address=get_client_ip(request),
    )
    return {"success": True, **res}
