"""
Transfer ViewModel (MVVM)
Coordinates Send Money (P2P), Receive Money (Payment Requests), Quotes, PIN Verification, and Audit Trail.
"""

from decimal import Decimal
from typing import Any, Dict, Optional

from app.models.transfer import (
    CreatePaymentRequestPayload,
    PayRequestPayload,
    SendMoneyPayload,
)
from app.services.blockchain_service import blockchain_service
from app.services.storage_service import (
    DAILY_P2P_LIMITS,
    storage_service,
    to_money_decimal,
)
from app.services.vault_service import vault_service


def _mask_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    s = phone.strip()
    if len(s) >= 7:
        return f"{s[:3]}***{s[-4:]}"
    return "***"


class TransferViewModel:
    @staticmethod
    def lookup_recipient(current_user: dict, query: str) -> Dict[str, Any]:
        recipient = storage_service.lookup_recipient(query)
        if not recipient:
            return {"found": False, "detail": "No active HOT Recharge user matches that phone number, account ID, or username."}

        is_self = recipient["id"] == current_user["id"]
        return {
            "found": True,
            "is_self": is_self,
            "recipient": {
                "hot_account_id": recipient.get("hot_account_id") or f"HOT-{100000 + recipient['id']:06d}",
                "full_name": recipient["full_name"],
                "username": recipient["username"],
                "masked_phone": _mask_phone(recipient.get("phone_number")),
                "verified": True,
            },
        }

    @staticmethod
    def quote_transfer(current_user: dict, amount: float, currency: str) -> Dict[str, Any]:
        curr = currency.strip().upper()
        if curr not in ("USD", "ZWG"):
            raise ValueError("Unsupported currency. Use USD or ZWG.")
        dec_amt = to_money_decimal(amount)
        dec_fee = storage_service.calculate_p2p_fee(dec_amt, curr)
        dec_total = (dec_amt + dec_fee).quantize(Decimal("0.01"))

        wallet = storage_service.get_or_create_wallet(current_user["id"])
        avail_raw = wallet["usd_balance"] if curr == "USD" else wallet["zwg_balance"]
        avail = Decimal(str(avail_raw)).quantize(Decimal("0.01"))

        daily_limit = DAILY_P2P_LIMITS[curr]
        spent_today = storage_service.get_daily_p2p_total(current_user["id"], curr)
        remaining_limit = max(Decimal("0.00"), daily_limit - spent_today)

        return {
            "amount": float(dec_amt),
            "fee": float(dec_fee),
            "total_debit": float(dec_total),
            "currency": curr,
            "available_balance": float(avail),
            "sufficient_balance": avail >= dec_total,
            "daily_limit": float(daily_limit),
            "spent_today": float(spent_today),
            "remaining_daily_limit": float(remaining_limit),
            "within_daily_limit": dec_amt <= remaining_limit,
        }

    @staticmethod
    def send_money(current_user: dict, payload: SendMoneyPayload, ip_address: Optional[str] = None) -> Dict[str, Any]:
        user_id = current_user["id"]

        # 1. Resolve recipient first so HOT Vault can bind authorization to exact recipient
        recipient = storage_service.lookup_recipient(payload.recipient_query)
        if not recipient:
            return {"success": False, "status_code": 404, "detail": "Recipient account not found."}
        if recipient["id"] == user_id:
            return {"success": False, "status_code": 400, "detail": "You cannot transfer money to yourself."}
        recip_acct = recipient.get("hot_account_id") or f"HOT-{100000 + recipient['id']:06d}"

        # 2. HOT Vault Authorization (challenge-bound if vault_challenge_id supplied, else server-side PIN)
        bound_tx_ref = None
        if payload.vault_challenge_id:
            v_ok, bound_tx_ref, v_err = vault_service.verify_and_consume_challenge(
                user_id=user_id,
                challenge_id=payload.vault_challenge_id,
                action_type="P2P_SEND",
                recipient_account_id=recip_acct,
                amount=payload.amount,
                currency=payload.currency,
                description=payload.description or "",
                provided_payload_hash=payload.payload_hash,
                auth_method=payload.auth_method or "PIN",
                pin=payload.pin,
                key_id=payload.key_id,
                biometric_signature=payload.biometric_signature,
                ip_address=ip_address,
            )
            if not v_ok:
                return {"success": False, "status_code": 403, "detail": v_err or "HOT Vault authorization failed."}
        else:
            if not payload.pin:
                return {"success": False, "status_code": 403, "detail": "HOT Vault authorization or PIN is required."}
            pin_ok, pin_err = storage_service.verify_user_pin_with_lockout(user_id, payload.pin)
            if not pin_ok:
                storage_service.log_audit(
                    "P2P_TRANSFER_PIN_FAILED",
                    severity="WARNING",
                    user_id=user_id,
                    details={"reason": pin_err},
                    ip_address=ip_address,
                )
                return {"success": False, "status_code": 403, "detail": pin_err}

        # 3. Execute atomic transfer
        try:
            receipt = storage_service.execute_p2p_transfer_atomic(
                sender_id=user_id,
                recipient_id=recipient["id"],
                amount=payload.amount,
                currency=payload.currency,
                description=payload.description or "",
                idempotency_key=payload.idempotency_key,
                tx_reference=bound_tx_ref,
            )
            receipt["recipient_masked_phone"] = _mask_phone(receipt.pop("recipient_phone", None) or recipient.get("phone_number"))
        except ValueError as exc:
            return {"success": False, "status_code": 400, "detail": str(exc)}

        # 4. Record audit & tamper-evident ledger block (skip duplicate block on idempotent replay)
        if not receipt.get("idempotent_replay"):
            storage_service.log_audit(
                "P2P_TRANSFER_SENT",
                severity="INFO",
                user_id=user_id,
                details={
                    "reference": receipt["reference"],
                    "recipient_account_id": receipt["recipient_account_id"],
                    "amount": receipt["amount"],
                    "fee": receipt["fee"],
                    "currency": receipt["currency"],
                    "biometric_verified": bool(payload.biometric_verified),
                },
                ip_address=ip_address,
            )
            try:
                blockchain_service.add_transaction_block(
                    transaction_id=receipt["reference"],
                    category="TRANSFER_OUT",
                    target=receipt["recipient_account_id"],
                    amount=receipt["total_debited"],
                    currency=receipt["currency"],
                    status="SUCCESS",
                    user_id=user_id,
                )
            except Exception:
                pass

        return {"success": True, "receipt": receipt}

    @staticmethod
    def create_request(current_user: dict, payload: CreatePaymentRequestPayload, ip_address: Optional[str] = None) -> Dict[str, Any]:
        req = storage_service.create_payment_request(
            requester_user_id=current_user["id"],
            amount=payload.amount,
            currency=payload.currency,
            description=payload.description or "",
            expires_in_minutes=payload.expires_in_minutes,
        )
        storage_service.log_audit(
            "PAYMENT_REQUEST_CREATED",
            severity="INFO",
            user_id=current_user["id"],
            details={"request_id": req["request_id"], "amount": req["amount"], "currency": req["currency"]},
            ip_address=ip_address,
        )
        return req

    @staticmethod
    def get_request_details(current_user: dict, request_id: str) -> Optional[Dict[str, Any]]:
        req = storage_service.get_payment_request(request_id)
        if not req:
            return None
        curr = req["currency"].upper()
        fee = float(storage_service.calculate_p2p_fee(req["amount"], curr))
        return {
            "request_id": req["request_id"],
            "amount": req["amount"],
            "fee": fee,
            "total_debit": round(req["amount"] + fee, 2),
            "currency": curr,
            "description": req.get("description") or "",
            "status": req["status"],
            "expires_at": req["expires_at"],
            "created_at": req["created_at"],
            "completed_at": req.get("completed_at"),
            "transaction_id": req.get("transaction_id"),
            "is_own_request": req["requester_user_id"] == current_user["id"],
            "requester": {
                "full_name": req["requester_name"],
                "username": req["requester_username"],
                "hot_account_id": req["requester_account_id"],
                "masked_phone": _mask_phone(req.get("requester_phone")),
            },
            "payer": (
                {
                    "full_name": req["payer_name"],
                    "hot_account_id": req["payer_account_id"],
                }
                if req.get("payer_name")
                else None
            ),
        }

    @staticmethod
    def pay_request(current_user: dict, request_id: str, payload: PayRequestPayload, ip_address: Optional[str] = None) -> Dict[str, Any]:
        user_id = current_user["id"]

        req = storage_service.get_payment_request(request_id)
        if not req:
            return {"success": False, "status_code": 404, "detail": "Payment request not found."}
        if req["requester_user_id"] == user_id:
            return {"success": False, "status_code": 400, "detail": "You cannot pay your own payment request."}
        if req["status"] != "PENDING":
            return {"success": False, "status_code": 400, "detail": f"Payment request is {req['status'].lower()}."}

        bound_tx_ref = None
        if payload.vault_challenge_id:
            v_ok, bound_tx_ref, v_err = vault_service.verify_and_consume_challenge(
                user_id=user_id,
                challenge_id=payload.vault_challenge_id,
                action_type="PAY_REQUEST",
                recipient_account_id=req["requester_account_id"],
                amount=req["amount"],
                currency=req["currency"],
                description=req.get("description") or f"Payment Request {req['request_id']}",
                request_id=req["request_id"],
                provided_payload_hash=payload.payload_hash,
                auth_method=payload.auth_method or "PIN",
                pin=payload.pin,
                key_id=payload.key_id,
                biometric_signature=payload.biometric_signature,
                ip_address=ip_address,
            )
            if not v_ok:
                return {"success": False, "status_code": 403, "detail": v_err or "HOT Vault authorization failed."}
        else:
            if not payload.pin:
                return {"success": False, "status_code": 403, "detail": "HOT Vault authorization or PIN is required."}
            pin_ok, pin_err = storage_service.verify_user_pin_with_lockout(user_id, payload.pin)
            if not pin_ok:
                storage_service.log_audit(
                    "PAYMENT_REQUEST_PIN_FAILED",
                    severity="WARNING",
                    user_id=user_id,
                    details={"request_id": request_id, "reason": pin_err},
                    ip_address=ip_address,
                )
                return {"success": False, "status_code": 403, "detail": pin_err}

        try:
            receipt = storage_service.execute_p2p_transfer_atomic(
                sender_id=user_id,
                recipient_id=req["requester_user_id"],
                amount=req["amount"],
                currency=req["currency"],
                description=req.get("description") or f"Payment Request {req['request_id']}",
                idempotency_key=payload.idempotency_key,
                request_id=req["request_id"],
                tx_reference=bound_tx_ref,
            )
            receipt["recipient_masked_phone"] = _mask_phone(receipt.pop("recipient_phone", None) or req.get("requester_phone"))
        except ValueError as exc:
            return {"success": False, "status_code": 400, "detail": str(exc)}

        if not receipt.get("idempotent_replay"):
            storage_service.log_audit(
                "PAYMENT_REQUEST_PAID",
                severity="INFO",
                user_id=user_id,
                details={
                    "request_id": req["request_id"],
                    "reference": receipt["reference"],
                    "amount": receipt["amount"],
                    "currency": receipt["currency"],
                },
                ip_address=ip_address,
            )
            try:
                blockchain_service.add_transaction_block(
                    transaction_id=receipt["reference"],
                    category="TRANSFER_OUT",
                    target=receipt["recipient_account_id"],
                    amount=receipt["total_debited"],
                    currency=receipt["currency"],
                    status="SUCCESS",
                    user_id=user_id,
                )
            except Exception:
                pass

        return {"success": True, "receipt": receipt}
