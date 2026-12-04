"""
Blockchain View — read-only inspection endpoints for the HOT Recharge chain.

Routes (all GET, no auth guards — coordinator adds auth after auth-implementer finishes):
  GET /api/app/blockchain/chain         → full chain as JSON list
  GET /api/app/blockchain/verify        → chain validation result
  GET /api/app/blockchain/latest        → latest block
  GET /api/app/blockchain/block/{index} → block by index
"""
import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.services.blockchain_service import blockchain_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/app/blockchain", tags=["blockchain"])


@router.get("/chain")
def get_chain() -> Any:
    """Return the full blockchain as a JSON list (oldest block first)."""
    try:
        chain = blockchain_service.get_chain()
        return JSONResponse(content={"success": True, "chain": chain, "length": len(chain)})
    except Exception as exc:
        logger.exception("Error fetching chain")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/verify")
def verify_chain() -> Any:
    """Validate every block's hash and linkage. Returns validation report."""
    try:
        result = blockchain_service.validate_chain()
        return JSONResponse(content={"success": True, **result})
    except Exception as exc:
        logger.exception("Error validating chain")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/latest")
def get_latest_block() -> Any:
    """Return the most recently mined block."""
    try:
        block = blockchain_service.get_latest_block()
        return JSONResponse(content={"success": True, "block": block})
    except Exception as exc:
        logger.exception("Error fetching latest block")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/block/{index}")
def get_block_by_index(index: int) -> Any:
    """Return a specific block by its index. 404 if not found."""
    try:
        block = blockchain_service.get_block_by_index(index)
        if block is None:
            raise HTTPException(status_code=404, detail=f"Block #{index} not found")
        return JSONResponse(content={"success": True, "block": block})
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Error fetching block #%d", index)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
