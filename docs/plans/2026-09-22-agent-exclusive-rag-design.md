# Design Doc: RAG Exclusivo por Agente no Boardroom

**Data:** 2026-09-22  
**Status:** Validado  
**Objetivo:** Permitir que cada agente no Boardroom possua uma base de conhecimento exclusiva (manuais, guias de prompt, documentações técnicas em PDF, Markdown ou TXT) indexada vetorialmente e consultada automaticamente a cada turno do agente.

---

## 1. Visão Geral e Arquitetura

O Boardroom é uma aplicação local serializada baseada em FastAPI, SQLite e LLMs locais (ou remotos via `/v1/chat/completions`). Para manter a premissa de zero dependências externas pesadas e execução robusta no Windows, o armazenamento vetorial e a recuperação semântica serão implementados utilizando **SQLite nativo** + cálculo de similaridade por cosseno em Python puro.

```mermaid
graph TD
    UI[Interface Web: Upload de PDF / MD / TXT] --> API[FastAPI /api/agents/:id/documents]
    API --> Chunk[Chunking com Overlap ~1000 chars]
    Chunk --> EmbAPI[Endpoint /v1/embeddings]
    EmbAPI --> DB[(SQLite: agent_documents & agent_document_chunks)]
    
    Sub[Novo Turno do Agente na Fila] --> Worker[Queue Worker]
    Worker --> QEmb[Gera Embedding da última mensagem do gatilho]
    QEmb --> VecFilter[Calcula Similaridade com Chunks do Agente]
    VecFilter --> Dedupe[Filtro de Relevância & Deduplicação]
    Dedupe --> Prompt[Injeta no System Prompt Efêmero]
    Prompt --> LLM[Chamada LLM /v1/chat/completions]
```

---

## 2. Modelo de Dados (`boardroom.db`)

### Configurações (`settings`)
- `embedding_base_url`: URL do endpoint OpenAI-compatível (ex: `http://localhost:8080`, herdado de `llama_swap_base_url` por padrão).
- `embedding_model`: Nome do modelo de embedding a ser invocado (ex: `nomic-embed-text`, `bge-m3`, `text-embedding-3-small`).

### Tabelas
```sql
CREATE TABLE IF NOT EXISTS agent_documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL, -- 'pdf', 'md', 'txt'
    file_size INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS agent_document_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL REFERENCES agent_documents(id) ON DELETE CASCADE,
    agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    embedding BLOB NOT NULL, -- Array de floats serializado (struct / JSON)
    token_count INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_chunks_agent ON agent_document_chunks(agent_id);
CREATE INDEX IF NOT EXISTS idx_chunks_document ON agent_document_chunks(document_id);
```

---

## 3. Pipeline de Ingestão e Embeddings

1. **Extração de Texto:**
   - `.md` e `.txt`: Leitura direta UTF-8 com fallback para Latin-1.
   - `.pdf`: Extração via `pypdf` / `fitz` (PyMuPDF), aproveitando bibliotecas já disponíveis no projeto.
2. **Chunking com Overlap:**
   - Janelas de ~1.000 a 1.500 caracteres (~250-300 tokens) com sobreposição de 15% (~150 a 200 caracteres), quebrando preferencialmente em parágrafos e pontuações.
3. **Geração dos Vetores (`app/embedding_client.py`):**
   - Requisição assíncrona HTTP para `{embedding_base_url}/v1/embeddings` via `httpx`.
   - Inserção em lote no banco `boardroom.db` em uma transação atômica.

---

## 4. Fluxo de Recuperação no Worker (`app/queue_worker.py`)

1. **Gatilho de Busca:**
   - A query vetorial é gerada a partir da mensagem que acionou o agente (última mensagem do usuário ou mensagem de outro agente com a menção).
2. **Similaridade por Cosseno:**
   - Realizada em Python carregando os vetores exclusivos de `agent_document_chunks WHERE agent_id = ?`.
   - Limiar de corte (*threshold*): similaridade $\ge 0.40$ para evitar ruído.
   - Limite de $K$: Top 3 a 5 chunks mais relevantes.
3. **Deduplicação de Contexto:**
   - Não reinjeta trechos que já foram recuperados no turno anterior imediato do mesmo agente na mesma conversa, preservando tokens de janela de contexto.
4. **Injeção no Prompt:**
   - Trechos recuperados são anexados ao `system prompt` antes do início do histórico de conversa, mantendo a conversa (`messages`) livre de poluição.

---

## 5. Interface Web e Resiliência

1. **Frontend:**
   - Nova seção no modal de Agente: upload de arquivos, listagem dos documentos anexados com quantidade de chunks e botão de exclusão.
   - Campos de configuração de embedding no modal de configurações globais.
2. **Tolerância a Falhas:**
   - Se o serviço de embeddings estiver offline, der timeout ou não estiver configurado, o worker registra um log de aviso e prossegue o turno do agente sem quebrar a reunião.
   - Transações com rollback em caso de falha de upload.

---

## 6. Estratégia de Testes

- **Testes Unitários:**
  - Extração de texto de arquivos e algoritmo de chunking com sobreposição.
  - Função matemática de similaridade por cosseno.
  - Serialização e desserialização de vetores de embedding.
- **Testes de API:**
  - Endpoints de upload, listagem e remoção de documentos por agente (mockando a chamada de embedding).
- **Testes de Integração:**
  - `queue_worker` recuperando e injetando chunks de conhecimento no turno de um agente.
