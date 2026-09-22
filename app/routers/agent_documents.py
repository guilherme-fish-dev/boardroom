from __future__ import annotations

import io
import os
import sqlite3
from typing import Any

from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from pypdf import PdfReader

from app.chunking import chunk_text
from app.db import get_connection, get_setting
from app.embedding_client import get_embeddings
from app.vector_utils import pack_vector

router = APIRouter(prefix="/api/agents", tags=["agent_documents"])

ALLOWED_EXTENSIONS = {
    ".txt": "txt",
    ".md": "md",
    ".pdf": "pdf",
}


def _extract_text_from_file(content: bytes, ext: str) -> str:
    if ext in ("txt", "md"):
        try:
            return content.decode("utf-8")
        except UnicodeDecodeError:
            return content.decode("latin-1")
    elif ext == "pdf":
        reader = PdfReader(io.BytesIO(content))
        pages_text = [page.extract_text() or "" for page in reader.pages]
        return "\n\n".join(pages_text).strip()
    return ""


@router.get("/{agent_id}/documents")
def list_agent_documents(agent_id: int) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        agent = conn.execute("SELECT id FROM agents WHERE id = ?", (agent_id,)).fetchone()
        if not agent:
            raise HTTPException(status_code=404, detail="Agente não encontrado")

        rows = conn.execute(
            """
            SELECT d.id, d.agent_id, d.filename, d.file_type, d.file_size, d.created_at,
                   COUNT(c.id) AS chunk_count
            FROM agent_documents d
            LEFT JOIN agent_document_chunks c ON c.document_id = d.id
            WHERE d.agent_id = ?
            GROUP BY d.id
            ORDER BY d.id DESC
            """,
            (agent_id,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "agent_id": r["agent_id"],
                "filename": r["filename"],
                "file_type": r["file_type"],
                "file_size": r["file_size"],
                "chunk_count": r["chunk_count"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.post("/{agent_id}/documents", status_code=201)
def upload_agent_document(agent_id: int, file: UploadFile = File(...)) -> dict[str, Any]:
    filename = file.filename or "documento"
    _, ext = os.path.splitext(filename.lower())

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Formato de arquivo não suportado. Envie arquivos .txt, .md ou .pdf.",
        )

    file_type = ALLOWED_EXTENSIONS[ext]
    content = file.file.read()
    file_size = len(content)

    text = _extract_text_from_file(content, file_type).strip()
    if not text:
        raise HTTPException(
            status_code=400,
            detail="O documento enviado está vazio ou não possui texto legível.",
        )

    chunks = chunk_text(text)
    if not chunks:
        raise HTTPException(
            status_code=400,
            detail="Não foi possível gerar fragmentos de texto para este documento.",
        )

    conn = get_connection()
    try:
        agent = conn.execute("SELECT id FROM agents WHERE id = ?", (agent_id,)).fetchone()
        if not agent:
            raise HTTPException(status_code=404, detail="Agente não encontrado")

        base_url = get_setting(conn, "embedding_base_url") or "http://localhost:8080"
        model = get_setting(conn, "embedding_model") or "default"

        # Generate embeddings
        try:
            embeddings = get_embeddings(chunks, base_url=base_url, model=model)
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=f"Falha ao gerar embeddings: {e}",
            )

        cur = conn.execute(
            """
            INSERT INTO agent_documents (agent_id, filename, file_type, file_size)
            VALUES (?, ?, ?, ?)
            """,
            (agent_id, filename, file_type, file_size),
        )
        doc_id = cur.lastrowid

        for idx, (chunk_str, emb) in enumerate(zip(chunks, embeddings)):
            blob = pack_vector(emb)
            conn.execute(
                """
                INSERT INTO agent_document_chunks (document_id, agent_id, chunk_index, content, embedding, token_count)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (doc_id, agent_id, idx, chunk_str, blob, len(chunk_str) // 4),
            )
        conn.commit()

        row = conn.execute("SELECT created_at FROM agent_documents WHERE id = ?", (doc_id,)).fetchone()
        return {
            "id": doc_id,
            "agent_id": agent_id,
            "filename": filename,
            "file_type": file_type,
            "file_size": file_size,
            "chunk_count": len(chunks),
            "created_at": row["created_at"] if row else "",
        }
    finally:
        conn.close()


@router.delete("/{agent_id}/documents/{document_id}", status_code=204)
def delete_agent_document(agent_id: int, document_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id FROM agent_documents WHERE id = ? AND agent_id = ?",
            (document_id, agent_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Documento não encontrado")

        conn.execute("DELETE FROM agent_documents WHERE id = ?", (document_id,))
        conn.commit()
        return Response(status_code=204)
    finally:
        conn.close()
