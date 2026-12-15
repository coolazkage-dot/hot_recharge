# HOT Recharge v3 API Contract Specification
**Version:** 3.0.0  
**Authentication Header:** `Authorization: Bearer <API_KEY>`  
**Client Identification:** `X-Account-Id: HOT-123456789`, `X-App-Identifier: HOT-123456789-1.0`  

---

## 1. Authentication
### `POST /api/v3/auth/register`
* **Request:** `{ "account_id": "HOT-123456789", "full_name": "...", "email": "...", "phone_number": "...", "password": "..." }`
* **Response:** `{ "success": true, "account_id": "...", "token": "jwt_...", "message": "User registered" }`

### `POST /api/v3/auth/login`
* **Request:** `{ "account_id": "HOT-123456789", "password": "..." }`
* **Response:** `{ "success": true, "token": "jwt_...", "full_name": "..." }`

---

## 2. Stock Balances
### `GET /api/v3/stock/balance`
* **Response:**
```json
{
  "success": true,
  "account_id": "HOT-123456789",
  "usd_balance": 5.00,
  "zwg_balance": 50.00,
  "timestamp": "2026-11-17T18:00:00Z"
}
```

---

## 3. Airtime & Data Bundles
### `POST /api/v3/recharge/airtime`
* **Request:** `{ "phone_number": "0771234567", "amount": 1.00, "currency": "USD", "network": "ECONET", "idempotency_key": "uuid" }`
* **Response:** `{ "success": true, "reference": "HOT-AIR-9923", "pin": "1234-5678-9012", "new_balance": 4.00 }`

### `POST /api/v3/recharge/bundle`
* **Request:** `{ "phone_number": "0771234567", "amount": 2.00, "currency": "USD", "bundle_id": "eco-daily-1gb", "idempotency_key": "uuid" }`
* **Response:** `{ "success": true, "reference": "HOT-BND-4819", "message": "Bundle activation successful" }`

---

## 4. ZESA Prepaid Electricity
### `GET /api/v3/zesa/lookup/{meter_number}`
* **Response:** `{ "success": true, "meter_number": "04123456789", "customer_name": "Tendai Moyo", "address": "...", "debt_amount": 0.00, "meter_status": "ACTIVE" }`

### `POST /api/v3/zesa/purchase`
* **Request:** `{ "meter_number": "04123456789", "amount": 10.00, "currency": "USD", "customer_phone": "0771234567", "idempotency_key": "uuid" }`
* **Response:**
```json
{
  "success": true,
  "reference": "HOT-ZESA-8821",
  "meter_number": "04123456789",
  "customer_name": "Tendai Moyo",
  "token": "4912-3847-5928-1029-4820",
  "kwh_units": 66.7,
  "amount_paid": 10.00,
  "currency": "USD"
}
```

---

## 5. Bill & Merchant Payments
### `GET /api/v3/payments/billers`
* **Response:** `{ "success": true, "billers": [ { "id": "city-harare", "name": "City of Harare Water & Rates", ... } ] }`

### `POST /api/v3/payments/pay`
* **Request:** `{ "biller_id": "city-harare", "account_reference": "104829301", "amount": 5.00, "currency": "USD", "customer_phone": "0771234567", "idempotency_key": "uuid" }`
* **Response:** `{ "success": true, "reference": "HOT-PAY-9102", "biller_id": "city-harare", "biller_name": "City of Harare Water & Rates", "account_reference": "104829301", "amount": 5.00, "currency": "USD", "receipt_code": "RCPT-A1B2C3" }`

---

## 6. Deduplication & Idempotency
### `GET /api/v3/transactions/check/{idempotency_key}`
* **Response:** `{ "exists": true, "status": "SUCCESS", "data": { ... } }`
