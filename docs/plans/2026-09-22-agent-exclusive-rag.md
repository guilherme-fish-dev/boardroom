# Agent Exclusive RAG Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement exclusive per-agent RAG in Boardroom, allowing users to upload knowledge documents (.md, .txt, .pdf) for each agent and automatically retrieving relevant chunks into the agent's system prompt during its turn.

**Architecture:** SQLite-native document and chunk storage with serialized embedding vectors in `boardroom.db`. Embeddings generated via OpenAI-compatible `/v1/embeddings` endpoint. Cosine similarity computed in Python at runtime for the active agent's chunks, with relevance thresholding and fallback resilience.

**Tech Stack:** Python 3.11, FastAPI, SQLite3, `httpx`, `pypdf`, Vanilla JS/HTML/CSS, `pytest`.

---

### Task 1: Database Schema and Settings for Agent Documents

**Files:**
- Modify: `app/db.py`
- Test: `tests/test_db.py`

**Step 1: Write the failing test**
Add test in `tests/test_db.py`:
```python
def test_agent_documents_tables_and_settings(db_conn):
    # Verify default settings
    assert get_setting(db_conn, "embedding_base_url") == "http://localhost:8080"
    assert get_setting(db_conn, "embedding_model") == ""

    # Verify agent_documents and agent_document_chunks tables exist
    db_conn.execute("INSERT INTO agents (name, persona_prompt, model_name) VALUES ('TestAgent', 'Prompt', 'model')")
    agent_id = db_conn.execute("SELECT id FROM agents WHERE name = 'TestAgent'").fetchone()[0]

    db_conn.execute(
        "INSERT INTO agent_documents (agent_id, filename, file_type, file_size) VALUES (?, ?, ?, ?)",
        (agent_id, "manual.md", "md", 1024),
    )
    doc_id = db_conn.execute("SELECT id FROM agent_documents WHERE agent_id = ?", (agent_id,)).fetchone()[0]

    db_conn.execute(
        "INSERT INTO agent_document_chunks (document_id, agent_id, chunk_index, content, embedding, token_count) VALUES (?, ?, ?, ?, ?, ?)",
        (doc_id, agent_id, 0, "Chunk content", b"fake_vec", 10),
    )
    chunk_row = db_conn.execute("SELECT chunk_index, content FROM agent_document_chunks WHERE document_id = ?", (doc_id,)).fetchone()
    assert chunk_row["chunk_index"] == 0
```

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_db.py -k test_agent_documents_tables_and_settings`
Expected: FAIL

**Step 3: Write minimal implementation**
In `app/db.py`:
- Add `agent_documents` and `agent_document_chunks` table definitions to `SCHEMA`.
- Add indices `idx_chunks_agent` and `idx_chunks_document`.
- Add `"embedding_base_url": "http://localhost:8080"` and `"embedding_model": ""` to `DEFAULT_SETTINGS`.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_db.py -k test_agent_documents_tables_and_settings`
Expected: PASS

**Step 5: Commit**
```bash
git add app/db.py tests/test_db.py
git commit -m "feat(db): add agent_documents and agent_document_chunks tables"
```

---

### Task 2: Vector Math & Cosine Similarity Utilities

**Files:**
- Create: `app/vector_utils.py`
- Create: `tests/test_vector_utils.py`

**Step 1: Write the failing test**
In `tests/test_vector_utils.py`:
```python
import pytest
from app.vector_utils import pack_vector, unpack_vector, cosine_similarity, rank_chunks

def test_pack_unpack_vector():
    vec = [0.1, 0.2, -0.5, 0.99]
    blob = pack_vector(vec)
    unpacked = unpack_vector(blob)
    assert len(unpacked) == len(vec)
    assert pytest.approx(unpacked[0], 0.0001) == 0.1
    assert pytest.approx(unpacked[2], 0.0001) == -0.5

def test_cosine_similarity():
    v1 = [1.0, 0.0, 0.0]
    v2 = [1.0, 0.0, 0.0]
    v3 = [0.0, 1.0, 0.0]
    assert pytest.approx(cosine_similarity(v1, v2), 0.0001) == 1.0
    assert pytest.approx(cosine_similarity(v1, v3), 0.0001) == 0.0

def test_rank_chunks():
    query_vec = [1.0, 0.0]
    chunks = [
        {"id": 1, "content": "C1", "embedding": pack_vector([1.0, 0.0])},
        {"id": 2, "content": "C2", "embedding": pack_vector([0.0, 1.0])},
        {"id": 3, "content": "C3", "embedding": pack_vector([0.7, 0.7])},
    ]
    ranked = rank_chunks(query_vec, chunks, threshold=0.5, top_k=2)
    assert len(ranked) == 2
    assert ranked[0]["id"] == 1
    assert ranked[1]["id"] == 3
```

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_vector_utils.py`
Expected: FAIL

**Step 3: Write minimal implementation**
In `app/vector_utils.py`:
- Implement `pack_vector(vec: list[float]) -> bytes` using `struct.pack` with `'f' * len(vec)`.
- Implement `unpack_vector(blob: bytes) -> list[float]` using `struct.unpack`.
- Implement `cosine_similarity(v1: list[float], v2: list[float]) -> float` using standard `math.sqrt`.
- Implement `rank_chunks(query_vec: list[float], chunks: list[dict], threshold: float = 0.4, top_k: int = 3) -> list[dict]`.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_vector_utils.py`
Expected: PASS

**Step 5: Commit**
```bash
git add app/vector_utils.py tests/test_vector_utils.py
git commit -m "feat(rag): add vector serialization, cosine similarity and ranking utilities"
```

---

### Task 3: Text Chunking with Overlap

**Files:**
- Create: `app/chunking.py`
- Create: `tests/test_chunking.py`

**Step 1: Write the failing test**
In `tests/test_chunking.py`:
```python
from app.chunking import chunk_text

def test_chunk_text_short():
    text = "Short text under chunk size."
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    assert chunks == [text]

def test_chunk_text_long_with_overlap():
    p1 = "Paragraph one with some detailed content. " * 5
    p2 = "Paragraph two with another specific topic. " * 5
    full_text = f"{p1}\n\n{p2}"
    chunks = chunk_text(full_text, chunk_size=150, overlap=30)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) > 0
```

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_chunking.py`
Expected: FAIL

**Step 3: Write minimal implementation**
In `app/chunking.py`:
- Implement robust character/paragraph aware chunking algorithm preserving sentence boundaries and overlapping by `overlap` characters.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_chunking.py`
Expected: PASS

**Step 5: Commit**
```bash
git add app/chunking.py tests/test_chunking.py
git commit -m "feat(rag): implement text chunking with overlap"
```

---

### Task 4: Embedding Client

**Files:**
- Create: `app/embedding_client.py`
- Create: `tests/test_embedding_client.py`

**Step 1: Write the failing test**
In `tests/test_embedding_client.py`:
- Use `unittest.mock` / `respx` or mock `httpx.AsyncClient.post` to simulate `/v1/embeddings`.
- Test successful generation of embeddings for single string and list of strings.
- Test graceful error handling when endpoint returns 500 or connection error.

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_embedding_client.py`
Expected: FAIL

**Step 3: Write minimal implementation**
In `app/embedding_client.py`:
- Implement `async def get_embeddings(texts: list[str], base_url: str, model: str) -> list[list[float]]`.
- Add retry/timeout config and clear logging.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_embedding_client.py`
Expected: PASS

**Step 5: Commit**
```bash
git add app/embedding_client.py tests/test_embedding_client.py
git commit -m "feat(rag): implement async embeddings client"
```

---

### Task 5: Agent Documents API (Upload, List, Delete)

**Files:**
- Create: `app/routers/agent_documents.py`
- Modify: `app/main.py`
- Create: `tests/test_agent_documents_api.py`

**Step 1: Write the failing test**
In `tests/test_agent_documents_api.py`:
- Test POST `/api/agents/{agent_id}/documents` with `.txt`, `.md`, and `.pdf` files.
- Test GET `/api/agents/{agent_id}/documents` returning list of documents with chunk count and file size.
- Test DELETE `/api/agents/{agent_id}/documents/{document_id}` deleting document and cascading chunks.
- Test 404 for nonexistent agent or document.

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_agent_documents_api.py`
Expected: FAIL

**Step 3: Write minimal implementation**
In `app/routers/agent_documents.py`:
- Extract text according to MIME/extension (use `pypdf` for `.pdf`, utf-8 for `.txt`/`.md`).
- Chunk text via `chunk_text`.
- Call `get_embeddings` for chunks.
- Save to `agent_documents` and `agent_document_chunks` inside transaction.
- Include delete endpoint that removes records.
Mount router in `app/main.py`.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_agent_documents_api.py`
Expected: PASS

**Step 5: Commit**
```bash
git add app/routers/agent_documents.py app/main.py tests/test_agent_documents_api.py
git commit -m "feat(api): add endpoints for agent document upload, listing and deletion"
```

---

### Task 6: Queue Worker RAG Retrieval and System Prompt Injection

**Files:**
- Modify: `app/queue_worker.py`
- Modify: `tests/test_queue_worker.py`

**Step 1: Write the failing test**
In `tests/test_queue_worker.py`:
- Add test where an agent has chunks in `agent_document_chunks`.
- When an agent turn runs, verify `_build_history` or helper queries embeddings for the latest trigger message and injects relevant chunks into the system prompt.
- Verify that if no chunks match threshold, nothing is injected.
- Verify that if embedding server fails, the turn proceeds without raising an unhandled exception.

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_queue_worker.py -k test_rag`
Expected: FAIL

**Step 3: Write minimal implementation**
In `app/queue_worker.py`:
- Add helper `_retrieve_rag_context(conn, agent_id, query_text) -> str`.
- Call `get_embeddings` synchronously or with async runner for query text.
- Rank chunks with `rank_chunks`.
- In `_build_history`, if `rag_context` is found, append knowledge block to system instructions.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_queue_worker.py -k test_rag`
Expected: PASS

**Step 5: Commit**
```bash
git add app/queue_worker.py tests/test_queue_worker.py
git commit -m "feat(worker): integrate automatic RAG retrieval into agent turn"
```

---

### Task 7: Settings for Embeddings

**Files:**
- Modify: `app/routers/settings.py`
- Modify: `tests/test_settings_api.py`

**Step 1: Write the failing test**
In `tests/test_settings_api.py`:
- Test updating `embedding_base_url` and `embedding_model` via PUT `/api/settings`.
- Verify GET `/api/settings` includes both keys.

**Step 2: Run test and update implementation**
Run: `.venv\Scripts\pytest tests/test_settings_api.py`
Make sure `embedding_base_url` and `embedding_model` are allowed keys in `settings.py`.

**Step 3: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_settings_api.py`
Expected: PASS

**Step 4: Commit**
```bash
git add app/routers/settings.py tests/test_settings_api.py
git commit -m "feat(settings): allow configuring embedding_base_url and embedding_model"
```

---

### Task 8: Web UI - Agent Knowledge Management and Settings

**Files:**
- Modify: `static/index.html`
- Modify: `static/app.js`
- Modify: `static/style.css`

**Step 1: Implement UI changes**
- In `static/index.html`:
  - Add "Base de Conhecimento" tab/section in the Agent edit modal.
  - Add file input for `.txt, .md, .pdf` with upload button and progress indicator.
  - Add table/list showing uploaded documents (filename, size, chunks count, delete button).
  - In Settings modal, add inputs for `embedding_base_url` and `embedding_model`.
- In `static/app.js`:
  - Fetch documents when opening Agent modal.
  - Implement file upload handler with `FormData` to `/api/agents/{id}/documents`.
  - Implement delete document handler with confirmation.
  - Bind settings fields to settings save payload.
- In `static/style.css`:
  - Style the document list and upload area cleanly.

**Step 2: Manual / E2E Verification**
- Run test suite: `.venv\Scripts\pytest`
- Verify UI renders properly in browser and documents can be uploaded/deleted.

**Step 3: Commit**
```bash
git add static/index.html static/app.js static/style.css
git commit -m "feat(ui): add knowledge base management tab in agent modal and embedding settings"
```
