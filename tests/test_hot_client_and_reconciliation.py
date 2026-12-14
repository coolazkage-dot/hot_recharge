"""
HOT V3 client resilience + money-safety tests.

Covers: spec headers/payloads, retries, failure classification (rejected / unavailable /
ambiguous), no mock fallback in live mode, UNCONFIRMED handling, reconciliation
(exactly-once refund), duplicate idempotency keys.
"""

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.config import config
from app.models.recharge import CarrierNetwork, RechargeRequest
from app.models.transaction import TransactionCategory, TransactionRecord, TransactionStatus
from app.services.hot_v3_client import (
    HotApiAmbiguousError,
    HotApiRejectedError,
    HotApiUnavailableError,
    HotV3ApiClient,
)
from app.services.reconciliation_service import ReconciliationService
from app.services.storage_service import StorageService
from app.viewmodels.recharge_viewmodel import RechargeViewModel
from app.viewmodels.zesa_viewmodel import ZesaViewModel

LIVE = "https://hot.example.test/api/v3"


def make_client(handler, attempts=3):
    calls = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request, len(calls))

    c = HotV3ApiClient(
        base_url=LIVE, api_key="test-key", simulated=False,
        transport=httpx.MockTransport(wrapped), sleep=lambda s: None,
    )
    c.max_attempts = attempts
    return c, calls


def airtime_req(key="idem-1"):
    return RechargeRequest(
        phone_number="0771234567", amount=1.0, currency="USD",
        network=CarrierNetwork.ECONET, idempotency_key=key,
    )


# ---------------------------------------------------------------- client
def test_spec_headers_and_airtime_payload_in_live_mode():
    def h(req, n):
        return httpx.Response(200, json={"success": True, "reference": "HOT-AIR-1", "pin": "1234-5678-9012", "new_balance": 4.0})

    c, calls = make_client(h)
    res = c.recharge_airtime(airtime_req())
    r = calls[0]
    assert r.headers["authorization"] == "Bearer test-key"
    assert r.headers["x-account-id"] == config.ACCOUNT_ID
    assert r.headers["x-app-identifier"] == config.APP_IDENTIFIER
    assert str(r.url) == f"{LIVE}/recharge/airtime"
    assert set(json.loads(r.content)) == {"phone_number", "amount", "currency", "network", "idempotency_key"}
    # Spec response is minimal; client fills the rest from the request
    assert res.reference == "HOT-AIR-1" and res.pin == "1234-5678-9012"
    assert res.recipient == "0771234567" and res.amount == 1.0


def test_bundle_and_zesa_payloads_match_spec():
    def h(req, n):
        if req.url.path.endswith("/recharge/bundle"):
            return httpx.Response(200, json={"success": True, "reference": "HOT-BND-1", "message": "Bundle activation successful"})
        return httpx.Response(200, json={
            "success": True, "reference": "HOT-ZESA-1", "meter_number": "04123456789",
            "customer_name": "Tendai Moyo", "token": "4912-3847-5928-1029-4820",
            "kwh_units": 66.7, "amount_paid": 10.0, "currency": "USD"})

    from app.models.zesa import ZesaPurchaseRequest
    c, calls = make_client(h)
    b = airtime_req("k-b"); b.bundle_id = "eco-daily-1gb"
    assert c.recharge_bundle(b).reference == "HOT-BND-1"
    assert set(json.loads(calls[0].content)) == {"phone_number", "amount", "currency", "bundle_id", "idempotency_key"}
    z = c.purchase_zesa_token(ZesaPurchaseRequest(
        meter_number="04123456789", amount=10, customer_phone="0771234567", idempotency_key="k-z"))
    assert z.token == "4912-3847-5928-1029-4820" and z.kwh_units == 66.7
    assert set(json.loads(calls[1].content)) == {"meter_number", "amount", "currency", "customer_phone", "idempotency_key"}


def test_get_retries_on_503_then_succeeds():
    def h(req, n):
        if n < 3:
            return httpx.Response(503, json={"detail": "busy"})
        return httpx.Response(200, json={"exists": False, "status": "NOT_FOUND"})

    c, calls = make_client(h)
    assert c.check_transaction("abc")["exists"] is False
    assert len(calls) == 3


def test_idempotent_post_retries_timeout_then_ambiguous():
    def h(req, n):
        raise httpx.ReadTimeout("slow", request=req)

    c, calls = make_client(h)
    with pytest.raises(HotApiAmbiguousError):
        c.recharge_airtime(airtime_req())
    assert len(calls) == 3  # same idempotency key, safe to repeat


def test_post_without_idempotency_key_is_never_retried_after_timeout():
    def h(req, n):
        raise httpx.ReadTimeout("slow", request=req)

    c, calls = make_client(h)
    with pytest.raises(HotApiAmbiguousError):
        c.recharge_airtime(airtime_req(key=None))
    assert len(calls) == 1


def test_connect_error_is_unavailable_and_never_falls_back_to_mock():
    def h(req, n):
        raise httpx.ConnectError("down", request=req)

    c, calls = make_client(h)
    with pytest.raises(HotApiUnavailableError):
        c.fetch_stock_balance()
    assert len(calls) == 3 and all(str(x.url).startswith(LIVE) for x in calls)


def test_success_false_and_4xx_are_rejections_without_retry():
    c, calls = make_client(lambda r, n: httpx.Response(200, json={"success": False, "message": "Insufficient float"}))
    with pytest.raises(HotApiRejectedError, match="Insufficient float"):
        c.recharge_airtime(airtime_req())
    assert len(calls) == 1

    c, calls = make_client(lambda r, n: httpx.Response(400, json={"detail": "bad number"}))
    with pytest.raises(HotApiRejectedError, match="bad number"):
        c.recharge_airtime(airtime_req())
    assert len(calls) == 1


def test_auth_failure_does_not_leak_key():
    c, _ = make_client(lambda r, n: httpx.Response(401, json={"detail": "bad key test-key"}))
    with pytest.raises(HotApiRejectedError) as ei:
        c.fetch_stock_balance()
    assert "test-key" not in str(ei.value)


def test_500_on_post_is_ambiguous_and_missing_reference_is_ambiguous():
    c, calls = make_client(lambda r, n: httpx.Response(500, json={"detail": "boom"}))
    with pytest.raises(HotApiAmbiguousError):
        c.recharge_airtime(airtime_req(key=None))
    c, _ = make_client(lambda r, n: httpx.Response(200, json={"success": True}))
    with pytest.raises(HotApiAmbiguousError):
        c.recharge_airtime(airtime_req())


def test_simulated_mode_is_in_process_and_marked():
    c = HotV3ApiClient(simulated=True)
    assert c.is_simulated
    assert c.fetch_stock_balance().usd_balance >= 0


# ---------------------------------------------------------------- money safety
@pytest.fixture
def store(tmp_path):
    s = StorageService(str(tmp_path / "t.db"))
    uid = s.create_user("Test User", "tuser", "t@example.com", "x")
    return s, uid


class StubQueue:
    def __init__(self):
        self.enqueued = 0

    def enqueue_recharge(self, req, tx):
        self.enqueued += 1
        tx.status = TransactionStatus.OFFLINE_QUEUED
        return None

    enqueue_zesa = enqueue_recharge


def run_airtime(store, handler):
    s, uid = store
    client, _ = make_client(handler)
    q = StubQueue()
    vm = RechargeViewModel(storage=s, api_client=client, queue_service=q)
    vm.on_phone_number_changed("0771234567")
    vm.selected_amount = 2.0
    vm.selected_currency = "USD"
    res = vm.execute_airtime_recharge(user_id=uid, idempotency_key="k-1")
    return res, s, uid, q


def balance(s, uid):
    return s.get_or_create_wallet(uid)["usd_balance"]


def test_ambiguous_outcome_keeps_debit_and_marks_unconfirmed(store):
    def h(req, n):
        raise httpx.ReadTimeout("t", request=req)

    res, s, uid, q = run_airtime(store, h)
    assert res["success"] and res["pending"] and res["status"] == "UNCONFIRMED"
    assert balance(s, uid) == 13.0           # 15 - 2, NOT refunded
    assert q.enqueued == 0                   # not queued for replay
    assert s.get_transaction_by_idempotency("k-1").status == TransactionStatus.UNCONFIRMED


def test_rejected_refunds_and_fails(store):
    res, s, uid, q = run_airtime(store, lambda r, n: httpx.Response(400, json={"detail": "Invalid number"}))
    assert res == {"success": False, "error": "Invalid number"}
    assert balance(s, uid) == 15.0
    assert s.get_transaction_by_idempotency("k-1").status == TransactionStatus.FAILED


def test_unavailable_refunds_and_queues(store):
    def h(req, n):
        raise httpx.ConnectError("down", request=req)

    res, s, uid, q = run_airtime(store, h)
    assert res["offline_queued"] is True and q.enqueued == 1
    assert balance(s, uid) == 15.0


def test_resubmitting_unconfirmed_key_does_not_double_charge(store):
    s, uid = store

    def h(req, n):
        raise httpx.ReadTimeout("t", request=req)

    client, calls = make_client(h)
    vm = RechargeViewModel(storage=s, api_client=client, queue_service=StubQueue())
    vm.on_phone_number_changed("0771234567"); vm.selected_amount = 2.0
    vm.execute_airtime_recharge(user_id=uid, idempotency_key="k-1")
    n_calls = len(calls)
    again = vm.execute_airtime_recharge(user_id=uid, idempotency_key="k-1")
    assert again["pending"] and again["duplicate_prevented"]
    assert len(calls) == n_calls and balance(s, uid) == 13.0


def make_unconfirmed(s, uid, age_seconds=0, key="k-u"):
    tx = TransactionRecord(
        user_id=uid, idempotency_key=key, category=TransactionCategory.AIRTIME,
        target_identifier="0771234567", amount=2.0, currency="USD",
        status=TransactionStatus.UNCONFIRMED,
        created_at=(datetime.now(timezone.utc) - timedelta(seconds=age_seconds)).isoformat(),
    )
    s.save_transaction(tx)
    s.debit_wallet_atomic(uid, 2.0, "USD")
    return tx


def recon(s, handler):
    client, _ = make_client(handler)
    return ReconciliationService(storage=s, client=client)


def test_reconcile_confirmed_success_no_refund(store):
    s, uid = store
    make_unconfirmed(s, uid)
    r = recon(s, lambda q, n: httpx.Response(200, json={
        "exists": True, "status": "SUCCESS", "data": {"reference": "HOT-AIR-9", "pin": "1111-2222-3333"}}))
    assert r.reconcile_unconfirmed()["SUCCESS"] == 1
    tx = s.get_transaction_by_idempotency("k-u")
    assert tx.status == TransactionStatus.SUCCESS and tx.external_reference == "HOT-AIR-9"
    assert tx.token_or_pin == "1111-2222-3333" and balance(s, uid) == 13.0


def test_reconcile_failed_refunds_exactly_once(store):
    s, uid = store
    make_unconfirmed(s, uid)
    r = recon(s, lambda q, n: httpx.Response(200, json={"exists": True, "status": "FAILED"}))
    r.reconcile_unconfirmed()
    r.reconcile_unconfirmed()   # second run must not refund again
    assert balance(s, uid) == 15.0
    assert s.get_transaction_by_idempotency("k-u").status == TransactionStatus.FAILED


def test_reconcile_not_found_waits_then_refunds_after_grace(store):
    s, uid = store
    make_unconfirmed(s, uid, age_seconds=5)
    nf = lambda q, n: httpx.Response(200, json={"exists": False, "status": "NOT_FOUND"})
    assert recon(s, nf).reconcile_unconfirmed()["WAITING"] == 1
    assert balance(s, uid) == 13.0
    s2, uid2 = store
    # age the record beyond grace
    with s._get_connection() as conn:
        conn.execute("UPDATE transactions SET created_at = ? WHERE idempotency_key = 'k-u'",
                     ((datetime.now(timezone.utc) - timedelta(seconds=config.RECONCILE_GRACE_SECONDS + 5)).isoformat(),))
    assert recon(s, nf).reconcile_unconfirmed()["FAILED"] == 1
    assert balance(s, uid) == 15.0


def test_reconcile_provider_down_leaves_unconfirmed(store):
    s, uid = store
    make_unconfirmed(s, uid, age_seconds=99999)

    def h(req, n):
        raise httpx.ConnectError("down", request=req)

    assert recon(s, h).reconcile_unconfirmed()["UNREACHABLE"] == 1
    assert s.get_transaction_by_idempotency("k-u").status == TransactionStatus.UNCONFIRMED
    assert balance(s, uid) == 13.0


def test_zesa_ambiguous_keeps_debit(store):
    s, uid = store

    def h(req, n):
        return httpx.Response(504, json={"detail": "gateway timeout"})

    client, _ = make_client(h)
    vm = ZesaViewModel(storage=s, api_client=client, queue_service=StubQueue())
    vm.verify_meter("04123456789") if hasattr(vm, "verify_meter") else None
    vm.meter_number = "04123456789"
    vm.customer_phone = "0771234567"
    vm.amount = 3.0
    vm.selected_amount = 3.0
    res = vm.purchase_token(user_id=uid, idempotency_key="z-1")
    assert res.get("pending") is True, res
    assert balance(s, uid) == 12.0
