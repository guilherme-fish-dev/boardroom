from typing import Literal

from fastapi import APIRouter, HTTPException

from app.db import get_connection, get_setting
from app.llm_client import list_models

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
def get_models(source: Literal["llm", "embedding"] = "llm") -> dict:
    conn = get_connection()
    try:
        base_url = get_setting(conn, "llama_swap_base_url")
        if source == "embedding":
            base_url = get_setting(conn, "embedding_base_url") or base_url
    finally:
        conn.close()

    try:
        models = list_models(base_url=base_url)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"não foi possível buscar modelos de {base_url}: {exc}",
        )

    return {"models": models}
