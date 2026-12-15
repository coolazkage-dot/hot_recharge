"""
Mock HOT Recharge v3 API Server (Demonstration / Simulation Provider)
Conforms to HOT Recharge v3 API contracts for offline/local evaluation:
- /auth/register
- /auth/login
- /stock/balance
- /recharge/airtime
- /recharge/bundle
- /zesa/lookup
- /zesa/purchase
- /transactions/check/{idempotency_key}

NOTE: This server simulates MNO & ZETDC responses for demonstration and testing.
It does NOT execute real monetary transfers or live telecom/utility carrier calls.
"""

from datetime import datetime, timezone
import secrets
import threading
from typing import Any, Dict
import uuid

from fastapi import APIRouter, FastAPI, Header, HTTPException

from app.models.payment import CATALOG_BILLERS, PaymentRequest
from app.models.recharge import RechargeRequest
from app.models.user import UserLogin, UserRegistration
from app.models.zesa import ZesaPurchaseRequest, format_20_digit_token

mock_app = FastAPI(title="HOT Recharge v3 Simulated Provider API", version="3.0.0")
router = APIRouter()

_STATE_LOCK = threading.Lock()

# In-memory simulated provider state
MOCK_USERS: Dict[str, Dict[str, Any]] = {
    "HOT-123456789": {
        "password": "Password123!",
        "full_name": "CSZ Hackathon Finalist",
        "email": "finalist@csz.org.zw",
        "phone_number": "0771234567",
        "account_id": "HOT-123456789",
    }
}

MOCK_BALANCES: Dict[str, Dict[str, float]] = {
    "HOT-123456789": {
        "USD": 5.00,
        "ZWG": 50.00,
    }
}

MOCK_TRANSACTIONS: Dict[str, Dict[str, Any]] = {}

MOCK_METERS: Dict[str, Dict[str, Any]] = {
    "04123456789": {
        "customer_name": "Tendai Moyo",
        "address": "Stand 4092, Highfield, Harare",
        "debt_amount": 0.00,
        "meter_status": "ACTIVE",
    },
    "37198765432": {
        "customer_name": "Farai Chitepo",
        "address": "12 Samora Machel Ave, Harare",
        "debt_amount": 2.50,
        "meter_status": "ACTIVE",
    },
    "04223344556": {
        "customer_name": "Chipo Ndlovu",
        "address": "Plot 15, Helensvale, Borrowdale",
        "debt_amount": 0.00,
        "meter_status": "ACTIVE",
    },
}


def _get_or_init_account_balance(account_id: str) -> Dict[str, float]:
    if account_id not in MOCK_BALANCES:
        # Per-user simulated provider accounts are backed by user_wallets on the app side
        default_usd = 5.00 if account_id == "HOT-123456789" else 100000.00
        default_zwg = 50.00 if account_id == "HOT-123456789" else 1000000.00
        MOCK_BALANCES[account_id] = {"USD": default_usd, "ZWG": default_zwg}
    return MOCK_BALANCES[account_id]


@router.post("/auth/register")
def register(user: UserRegistration):
    with _STATE_LOCK:
        if user.account_id in MOCK_USERS:
            raise HTTPException(status_code=400, detail="Account ID already registered")
        safe_dump = user.model_dump()
        MOCK_USERS[user.account_id] = safe_dump
        MOCK_BALANCES[user.account_id] = {"USD": 5.00, "ZWG": 50.00}
        return {
            "success": True,
            "simulated": True,
            "account_id": user.account_id,
            "token": f"sim_tok_{uuid.uuid4().hex}",
            "message": "Simulated provider account registered",
        }


@router.post("/auth/login")
def login(creds: UserLogin):
    with _STATE_LOCK:
        user = MOCK_USERS.get(creds.account_id)
        if not user or user["password"] != creds.password:
            raise HTTPException(status_code=401, detail="Invalid Account ID or Password")
        return {
            "success": True,
            "simulated": True,
            "account_id": creds.account_id,
            "token": f"sim_tok_{uuid.uuid4().hex}",
            "full_name": user["full_name"],
            "message": "Authenticated with simulated provider",
        }


@router.get("/stock/balance")
def get_balance(x_account_id: str = Header("HOT-123456789")):
    with _STATE_LOCK:
        balances = _get_or_init_account_balance(x_account_id)
        return {
            "success": True,
            "simulated": True,
            "account_id": x_account_id,
            "usd_balance": balances["USD"],
            "zwg_balance": balances["ZWG"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


@router.post("/recharge/airtime")
def recharge_airtime(req: RechargeRequest):
    with _STATE_LOCK:
        if req.idempotency_key and req.idempotency_key in MOCK_TRANSACTIONS:
            return MOCK_TRANSACTIONS[req.idempotency_key]

        balances = _get_or_init_account_balance(req.account_id)
        curr = req.currency.upper()
        if balances.get(curr, 0.0) < req.amount:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient {curr} float balance. Available: {balances.get(curr, 0.0):.2f}",
            )

        balances[curr] = round(balances[curr] - req.amount, 2)
        ref = f"HOT-AIR-{uuid.uuid4().hex[:8].upper()}"
        pin = "-".join(f"{1000 + secrets.randbelow(9000)}" for _ in range(3))

        response_data = {
            "success": True,
            "simulated": True,
            "reference": ref,
            "network": req.network.value,
            "recipient": req.phone_number,
            "amount": req.amount,
            "currency": curr,
            "new_balance": balances[curr],
            "discount_applied": round(req.amount * 0.03, 2),
            "pin": pin,
            "message": f"[DEMO] Recharged {curr} {req.amount:.2f} for {req.phone_number}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if req.idempotency_key:
            MOCK_TRANSACTIONS[req.idempotency_key] = response_data

        return response_data


@router.post("/recharge/bundle")
def recharge_bundle(req: RechargeRequest):
    with _STATE_LOCK:
        if req.idempotency_key and req.idempotency_key in MOCK_TRANSACTIONS:
            return MOCK_TRANSACTIONS[req.idempotency_key]

        balances = _get_or_init_account_balance(req.account_id)
        curr = req.currency.upper()
        if balances.get(curr, 0.0) < req.amount:
            raise HTTPException(status_code=400, detail=f"Insufficient {curr} balance")

        balances[curr] = round(balances[curr] - req.amount, 2)
        ref = f"HOT-BND-{uuid.uuid4().hex[:8].upper()}"

        response_data = {
            "success": True,
            "simulated": True,
            "reference": ref,
            "network": req.network.value,
            "recipient": req.phone_number,
            "amount": req.amount,
            "currency": curr,
            "bundle_id": req.bundle_id,
            "new_balance": balances[curr],
            "message": f"[DEMO] Bundle activation successful for {req.phone_number}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if req.idempotency_key:
            MOCK_TRANSACTIONS[req.idempotency_key] = response_data

        return response_data


@router.get("/zesa/lookup/{meter_number}")
def zesa_lookup(meter_number: str):
    if meter_number in MOCK_METERS:
        data = MOCK_METERS[meter_number]
        return {
            "success": True,
            "simulated": True,
            "meter_number": meter_number,
            "customer_name": data["customer_name"],
            "address": data["address"],
            "debt_amount": data["debt_amount"],
            "meter_status": data["meter_status"],
        }
    if len(meter_number) == 11 and meter_number.isdigit():
        return {
            "success": True,
            "simulated": True,
            "meter_number": meter_number,
            "customer_name": f"Valued Customer ({meter_number[-4:]})",
            "address": "Residential Meter, Zimbabwe",
            "debt_amount": 0.00,
            "meter_status": "ACTIVE",
        }
    raise HTTPException(status_code=404, detail="Invalid 11-digit ZESA Meter Number")


@router.post("/zesa/purchase")
def zesa_purchase(req: ZesaPurchaseRequest):
    with _STATE_LOCK:
        if req.idempotency_key and req.idempotency_key in MOCK_TRANSACTIONS:
            return MOCK_TRANSACTIONS[req.idempotency_key]

        balances = _get_or_init_account_balance(req.account_id)
        curr = req.currency.upper()
        if balances.get(curr, 0.0) < req.amount:
            raise HTTPException(status_code=400, detail=f"Insufficient {curr} float balance")

        balances[curr] = round(balances[curr] - req.amount, 2)
        ref = f"HOT-ZESA-{uuid.uuid4().hex[:8].upper()}"

        kwh = round((req.amount / 0.15), 1) if curr == "USD" else round((req.amount / 3.0), 1)
        raw_20_digits = "".join(str(secrets.randbelow(10)) for _ in range(20))
        formatted_token = format_20_digit_token(raw_20_digits)

        response_data = {
            "success": True,
            "simulated": True,
            "reference": ref,
            "meter_number": req.meter_number,
            "customer_name": req.customer_name or f"Customer {req.meter_number[-4:]}",
            "token": formatted_token,
            "kwh_units": kwh,
            "amount_paid": req.amount,
            "currency": curr,
            "debt_deducted": 0.00,
            "rea_levy": round(req.amount * 0.06, 2),
            "vat": 0.00,
            "message": f"[DEMO] ZESA Token generated for Meter {req.meter_number}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if req.idempotency_key:
            MOCK_TRANSACTIONS[req.idempotency_key] = response_data

        return response_data


@router.get("/payments/billers")
def list_billers():
    return {
        "success": True,
        "simulated": True,
        "billers": [b.model_dump() for b in CATALOG_BILLERS],
    }


@router.post("/payments/pay")
def pay_biller(req: PaymentRequest):
    with _STATE_LOCK:
        if req.idempotency_key and req.idempotency_key in MOCK_TRANSACTIONS:
            return MOCK_TRANSACTIONS[req.idempotency_key]

        biller = next((b for b in CATALOG_BILLERS if b.id == req.biller_id), None)
        if not biller:
            raise HTTPException(status_code=404, detail="Unknown biller or merchant ID")

        balances = _get_or_init_account_balance(req.account_id)
        curr = req.currency.upper()
        if balances.get(curr, 0.0) < req.amount:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient {curr} float balance. Available: {balances.get(curr, 0.0):.2f}",
            )

        balances[curr] = round(balances[curr] - req.amount, 2)
        ref = f"HOT-PAY-{uuid.uuid4().hex[:8].upper()}"
        receipt_code = f"RCPT-{uuid.uuid4().hex[:6].upper()}"

        response_data = {
            "success": True,
            "simulated": True,
            "reference": ref,
            "biller_id": biller.id,
            "biller_name": biller.name,
            "account_reference": req.account_reference,
            "amount": req.amount,
            "currency": curr,
            "receipt_code": receipt_code,
            "new_balance": balances[curr],
            "message": f"[DEMO] Paid {curr} {req.amount:.2f} to {biller.name} ({req.account_reference})",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        if req.idempotency_key:
            MOCK_TRANSACTIONS[req.idempotency_key] = response_data

        return response_data


@router.get("/transactions/check/{idempotency_key}")
def check_transaction_status(idempotency_key: str):
    with _STATE_LOCK:
        if idempotency_key in MOCK_TRANSACTIONS:
            return {
                "exists": True,
                "status": "SUCCESS",
                "simulated": True,
                "data": MOCK_TRANSACTIONS[idempotency_key],
            }
        return {
            "exists": False,
            "status": "NOT_FOUND",
        }


# Routes are exposed both relative (for mounting at /api/v3 in the host app, giving the
# documented /api/v3/... paths) and prefixed (direct use of mock_app, e.g. in tests/client).
mock_app.include_router(router)
mock_app.include_router(router, prefix="/api/v3")
