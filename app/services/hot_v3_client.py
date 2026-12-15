"""
HOT Recharge v3 API Client

Behaviour (see HOT_V3_API_SPEC.md):
- Auth headers: Authorization: Bearer <API_KEY>, X-Account-Id, X-App-Identifier.
- Simulated mode (HOT_SIMULATED_MODE=true): requests go in-process to the embedded
  simulator. No network is used and responses are marked simulated.
- Live mode (HOT_SIMULATED_MODE=false): requests go over HTTPS to HOT_API_BASE_URL.
  There is NO fallback to the simulator; a failure is reported as a failure.
- Retries with exponential backoff for requests that are safe to repeat
  (GETs, and POSTs that carry an idempotency key).
- Failures are classified so callers never guess about money:
    HotApiRejectedError    provider definitely refused  -> safe to refund
    HotApiUnavailableError request definitely not sent/processed -> safe to refund/queue
    HotApiAmbiguousError   request may have been processed -> DO NOT refund; reconcile
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

import httpx

from app.config import config
from app.models.payment import PaymentRequest, PaymentResponse
from app.models.recharge import CarrierNetwork, RechargeRequest, RechargeResponse
from app.models.stock import StockBalance
from app.models.user import UserLogin, UserRegistration
from app.models.zesa import (
    ZesaCustomerLookup,
    ZesaPurchaseRequest,
    ZesaPurchaseResponse,
)

logger = logging.getLogger(__name__)

_NOT_SENT_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
_MAYBE_SENT_ERRORS = (
    httpx.ReadTimeout,
    httpx.WriteTimeout,
    httpx.ReadError,
    httpx.WriteError,
    httpx.RemoteProtocolError,
)
_UNAVAILABLE_STATUS = {429, 503}  # provider says "try later": request was not processed
_AMBIGUOUS_STATUS = {500, 502, 504}  # gateway/server fault: outcome unknown


class HotApiError(Exception):
    """Base class for provider errors."""

    outcome_unknown = False

    def __init__(self, detail: str, status_code: Optional[int] = None, payload: Optional[dict] = None):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.payload = payload or {}


class HotApiRejectedError(HotApiError):
    """Provider processed the request and definitively refused it (4xx or success=false)."""


class HotApiUnavailableError(HotApiError):
    """Request was not delivered or the provider explicitly deferred it. Nothing was processed."""


class HotApiAmbiguousError(HotApiError):
    """Request may or may not have been processed (timeout after send, 5xx, bad body)."""

    outcome_unknown = True


def _safe_detail(resp: httpx.Response, default: str) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            for key in ("detail", "message", "error"):
                if isinstance(body.get(key), str) and body[key]:
                    return body[key][:300]
    except ValueError:
        pass
    return default


class HotV3ApiClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        simulated: Optional[bool] = None,
        transport: Optional[httpx.BaseTransport] = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.simulated: bool = config.SIMULATED_PROVIDER_MODE if simulated is None else simulated
        self.api_key = api_key or config.HOT_API_KEY
        self.timeout = config.API_TIMEOUT_SECONDS
        self.max_attempts = max(1, config.MAX_RETRY_ATTEMPTS)
        self.backoff = config.RETRY_BACKOFF_FACTOR
        self._transport = transport
        self._sleep = sleep
        self._client: Optional[httpx.Client] = None
        if self.simulated and transport is None:
            self.base_url = "http://hot-simulated/api/v3"
        else:
            self.base_url = (base_url or config.HOT_API_BASE_URL).rstrip("/")

    @property
    def is_simulated(self) -> bool:
        return self.simulated

    # ------------------------------------------------------------------ transport
    def _headers(self) -> Dict[str, str]:
        return {
            "X-Account-Id": config.ACCOUNT_ID,
            "X-App-Identifier": config.APP_IDENTIFIER,
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _get_client(self) -> httpx.Client:
        if self._client is not None and not self._client.is_closed:
            return self._client
        if self._transport is not None:
            self._client = httpx.Client(timeout=self.timeout, headers=self._headers(), transport=self._transport)
        elif self.simulated:
            from starlette.testclient import TestClient
            from app.services.mock_hot_server import mock_app

            self._client = TestClient(
                mock_app,
                base_url="http://hot-simulated",
                raise_server_exceptions=False,
                headers=self._headers(),
            )
        else:
            self._client = httpx.Client(timeout=self.timeout, headers=self._headers())
        return self._client

    def _delay(self, attempt: int, retry_after: Optional[str] = None) -> float:
        if retry_after and retry_after.isdigit():
            return min(float(retry_after), 10.0)
        return min(0.25 * (self.backoff ** (attempt - 1)), 5.0)

    def _request(
        self,
        method: str,
        endpoint: str,
        json: Optional[dict] = None,
        retry_safe: bool = False,
    ) -> Dict[str, Any]:
        """
        retry_safe: True when repeating the request cannot cause a double effect
        (all GETs, and POSTs carrying an idempotency key).
        """
        url = f"{self.base_url}{endpoint}"
        retry_safe = retry_safe or method.upper() == "GET"
        last_exc: Optional[HotApiError] = None

        for attempt in range(1, self.max_attempts + 1):
            retry_after: Optional[str] = None
            try:
                resp = self._get_client().request(method, url, json=json)
            except _NOT_SENT_ERRORS as exc:
                last_exc = HotApiUnavailableError(f"Provider unreachable ({type(exc).__name__}).")
            except _MAYBE_SENT_ERRORS as exc:
                last_exc = HotApiAmbiguousError(f"Provider did not answer in time ({type(exc).__name__}).")
                if not retry_safe:
                    raise last_exc from exc
            except httpx.HTTPError as exc:
                last_exc = HotApiAmbiguousError(f"Transport error ({type(exc).__name__}).")
                if not retry_safe:
                    raise last_exc from exc
            else:
                status = resp.status_code
                if 200 <= status < 300:
                    return self._parse_success(resp)
                if status in _UNAVAILABLE_STATUS:
                    retry_after = resp.headers.get("Retry-After")
                    last_exc = HotApiUnavailableError(
                        _safe_detail(resp, "Provider temporarily unavailable."), status_code=status
                    )
                elif status in _AMBIGUOUS_STATUS or status >= 500:
                    last_exc = HotApiAmbiguousError(
                        _safe_detail(resp, "Provider server error."), status_code=status
                    )
                    if not retry_safe:
                        raise last_exc
                elif status in (401, 403):
                    logger.error("HOT API rejected credentials (HTTP %s) for %s %s", status, method, endpoint)
                    raise HotApiRejectedError("Provider authentication failed.", status_code=status)
                else:
                    raise HotApiRejectedError(
                        _safe_detail(resp, "Provider rejected the request."), status_code=status
                    )

            if attempt < self.max_attempts:
                logger.warning(
                    "HOT API %s %s attempt %d/%d failed (%s); retrying",
                    method, endpoint, attempt, self.max_attempts, type(last_exc).__name__,
                )
                self._sleep(self._delay(attempt, retry_after))

        assert last_exc is not None
        raise last_exc

    @staticmethod
    def _parse_success(resp: httpx.Response) -> Dict[str, Any]:
        try:
            data = resp.json()
        except ValueError:
            raise HotApiAmbiguousError("Provider returned a non-JSON response.", status_code=resp.status_code)
        if not isinstance(data, dict):
            raise HotApiAmbiguousError("Provider returned an unexpected response shape.", status_code=resp.status_code)
        if data.get("success") is False:
            detail = next((data[k] for k in ("message", "detail", "error") if isinstance(data.get(k), str)), None)
            raise HotApiRejectedError(detail or "Provider reported failure.", status_code=resp.status_code, payload=data)
        return data

    # ------------------------------------------------------------------ payloads
    def _airtime_payload(self, req: RechargeRequest) -> dict:
        if self.simulated:
            return req.model_dump(mode="json")
        return {
            "phone_number": req.phone_number,
            "amount": req.amount,
            "currency": req.currency,
            "network": req.network.value,
            "idempotency_key": req.idempotency_key,
        }

    def _bundle_payload(self, req: RechargeRequest) -> dict:
        if self.simulated:
            return req.model_dump(mode="json")
        return {
            "phone_number": req.phone_number,
            "amount": req.amount,
            "currency": req.currency,
            "bundle_id": req.bundle_id,
            "idempotency_key": req.idempotency_key,
        }

    def _zesa_payload(self, req: ZesaPurchaseRequest) -> dict:
        if self.simulated:
            return req.model_dump(mode="json")
        return {
            "meter_number": req.meter_number,
            "amount": req.amount,
            "currency": req.currency,
            "customer_phone": req.customer_phone,
            "idempotency_key": req.idempotency_key,
        }

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------ endpoints
    def register_account(self, data: UserRegistration) -> Dict[str, Any]:
        body = data.model_dump() if self.simulated else {
            "account_id": data.account_id,
            "full_name": data.full_name,
            "email": data.email,
            "phone_number": data.phone_number,
            "password": data.password,
        }
        return self._request("POST", "/auth/register", json=body)

    def login_account(self, creds: UserLogin) -> Dict[str, Any]:
        return self._request("POST", "/auth/login", json=creds.model_dump())

    def fetch_stock_balance(self) -> StockBalance:
        data = self._request("GET", "/stock/balance")
        try:
            return StockBalance(
                usd_balance=data["usd_balance"],
                zwg_balance=data["zwg_balance"],
                last_updated=data.get("timestamp", ""),
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise HotApiAmbiguousError("Balance response missing required fields.") from exc

    def recharge_airtime(self, req: RechargeRequest) -> RechargeResponse:
        data = self._request(
            "POST", "/recharge/airtime", json=self._airtime_payload(req), retry_safe=bool(req.idempotency_key)
        )
        return self._to_recharge_response(data, req)

    def recharge_bundle(self, req: RechargeRequest) -> RechargeResponse:
        data = self._request(
            "POST", "/recharge/bundle", json=self._bundle_payload(req), retry_safe=bool(req.idempotency_key)
        )
        return self._to_recharge_response(data, req)

    def _to_recharge_response(self, data: Dict[str, Any], req: RechargeRequest) -> RechargeResponse:
        """The spec's responses are minimal; fill the rest from the request we made."""
        if not data.get("reference"):
            # Money may have moved but we have no reference: treat as unconfirmed.
            raise HotApiAmbiguousError("Provider success response had no reference.", payload=data)
        try:
            net = data.get("network") or req.network.value
            return RechargeResponse(
                success=True,
                reference=str(data["reference"]),
                network=CarrierNetwork(net) if net in CarrierNetwork._value2member_map_ else req.network,
                recipient=data.get("recipient", req.phone_number),
                amount=float(data.get("amount", req.amount)),
                currency=data.get("currency", req.currency),
                new_balance=float(data.get("new_balance", 0.0) or 0.0),
                discount_applied=float(data.get("discount_applied", 0.0) or 0.0),
                pin=data.get("pin"),
                message=data.get("message") or "Recharge successful",
                timestamp=data.get("timestamp") or self._now(),
            )
        except (ValueError, TypeError) as exc:
            raise HotApiAmbiguousError("Provider recharge response could not be parsed.", payload=data) from exc

    def lookup_zesa_meter(self, meter_number: str) -> ZesaCustomerLookup:
        data = self._request("GET", f"/zesa/lookup/{meter_number}")
        try:
            return ZesaCustomerLookup(**{k: v for k, v in data.items() if k in ZesaCustomerLookup.model_fields})
        except ValueError as exc:
            raise HotApiRejectedError("Provider returned an invalid meter record.") from exc

    def purchase_zesa_token(self, req: ZesaPurchaseRequest) -> ZesaPurchaseResponse:
        data = self._request(
            "POST", "/zesa/purchase", json=self._zesa_payload(req), retry_safe=bool(req.idempotency_key)
        )
        if not data.get("reference") or not data.get("token"):
            raise HotApiAmbiguousError("Provider ZESA response missing reference/token.", payload=data)
        try:
            return ZesaPurchaseResponse(
                success=True,
                reference=str(data["reference"]),
                meter_number=data.get("meter_number", req.meter_number),
                customer_name=data.get("customer_name") or req.customer_name or "Customer",
                token=str(data["token"]),
                kwh_units=float(data.get("kwh_units", 0.0)),
                amount_paid=float(data.get("amount_paid", req.amount)),
                currency=data.get("currency", req.currency),
                debt_deducted=float(data.get("debt_deducted", 0.0) or 0.0),
                rea_levy=float(data.get("rea_levy", 0.0) or 0.0),
                vat=float(data.get("vat", 0.0) or 0.0),
                message=data.get("message") or "ZESA token generated",
                timestamp=data.get("timestamp") or self._now(),
            )
        except (ValueError, TypeError) as exc:
            raise HotApiAmbiguousError("Provider ZESA response could not be parsed.", payload=data) from exc

    def pay_bill(self, req: PaymentRequest, biller_name: str = "") -> PaymentResponse:
        payload = req.model_dump(mode="json") if self.simulated else {
            "biller_id": req.biller_id,
            "account_reference": req.account_reference,
            "amount": req.amount,
            "currency": req.currency,
            "customer_phone": req.customer_phone,
            "idempotency_key": req.idempotency_key,
        }
        data = self._request("POST", "/payments/pay", json=payload, retry_safe=bool(req.idempotency_key))
        if not data.get("reference"):
            raise HotApiAmbiguousError("Provider payment response had no reference.", payload=data)
        try:
            return PaymentResponse(
                success=True,
                reference=str(data["reference"]),
                biller_id=data.get("biller_id", req.biller_id),
                biller_name=data.get("biller_name") or biller_name or req.biller_id,
                account_reference=data.get("account_reference", req.account_reference),
                amount=float(data.get("amount", req.amount)),
                currency=data.get("currency", req.currency),
                receipt_code=data.get("receipt_code"),
                message=data.get("message") or "Payment completed",
                timestamp=data.get("timestamp") or self._now(),
            )
        except (ValueError, TypeError) as exc:
            raise HotApiAmbiguousError("Provider payment response could not be parsed.", payload=data) from exc

    def check_transaction(self, idempotency_key: str) -> Dict[str, Any]:
        return self._request("GET", f"/transactions/check/{idempotency_key}")

    def close(self):
        if self._client and not self._client.is_closed:
            self._client.close()


hot_api_client = HotV3ApiClient()
