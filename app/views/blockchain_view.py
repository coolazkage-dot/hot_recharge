"""
Blockchain View — Authenticated read-only inspection endpoints for the HOT Recharge chain.

Routes (all require valid authenticated session):
  GET /api/app/blockchain/chain         -> user-scoped chain (+ Genesis) as JSON list
  GET /api/app/blockchain/verify        -> chain integrity validation result
  GET /api/app/blockchain/latest        -> latest block for the user/chain
  GET /api/app/blockchain/block/{index} -> block by index (ownership verified)
"""

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.services.auth_service import require_auth
from app.services.blockchain_service import blockchain_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/app/blockchain", tags=["blockchain"])


@router.get("/chain")
def get_chain(request: Request) -> Any:
    """Return the authenticated user's blockchain entries (plus Genesis block)."""
    user = require_auth(request)
    try:
        chain = blockchain_service.get_chain(user_id=user["id"])
        return JSONResponse(content={"success": True, "chain": chain, "length": len(chain)})
    except Exception as exc:
        logger.exception("Error fetching blockchain")
        raise HTTPException(status_code=500, detail="Failed to retrieve audit ledger.") from exc


@router.get("/verify")
def verify_chain(request: Request) -> Any:
    """Validate every block's hash and linkage."""
    require_auth(request)
    try:
        result = blockchain_service.validate_chain()
        return JSONResponse(content={"success": True, **result})
    except Exception as exc:
        logger.exception("Error validating chain")
        raise HTTPException(status_code=500, detail="Failed to verify audit ledger.") from exc


@router.get("/latest")
def get_latest_block(request: Request) -> Any:
    """Return the latest block visible to the authenticated user."""
    user = require_auth(request)
    try:
        chain = blockchain_service.get_chain(user_id=user["id"])
        if not chain:
            raise HTTPException(status_code=404, detail="No blocks found.")
        return JSONResponse(content={"success": True, "block": chain[-1]})
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error fetching latest block")
        raise HTTPException(status_code=500, detail="Failed to retrieve latest block.") from exc


@router.get("/block/{index}")
def get_block_by_index(index: int, request: Request) -> Any:
    """Return a specific block by its index if owned by the user (or Genesis)."""
    user = require_auth(request)
    try:
        block = blockchain_service.get_block_by_index(index)
        if block is None:
            raise HTTPException(status_code=404, detail=f"Block #{index} not found")
        if block["block_index"] != 0 and block.get("user_id") not in (None, user["id"]):
            raise HTTPException(status_code=403, detail="Access denied to this ledger block.")
        return JSONResponse(content={"success": True, "block": block})
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error fetching block #%d", index)
        raise HTTPException(status_code=500, detail="Failed to retrieve block.") from exc
