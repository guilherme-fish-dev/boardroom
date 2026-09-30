# Web Fetch Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Adicionar a tool de web fetch para os agentes, no estilo do opencode (HTTP direto, sem API key, conversão HTML para markdown), integrada ao sistema de histórico oculto e chips do Boardroom com cache anti-duplicação.

**Architecture:** Módulo dedicado `app/web_fetch.py` usando `httpx` e parser HTML padrão do Python. O `queue_worker` processa comandos `ACESSAR: <url>` / `FETCH: <url>` / `LER: <url>`, armazena o resultado em `messages` com `hidden=1, hidden_kind='fetch_result'`, reutiliza o cache na mesma conversa se a URL já tiver sido obtida, e o frontend exibe um chip visual `🌐 Conteúdo de <url>`.

**Tech Stack:** Python 3.11, FastAPI, SQLite, httpx, HTMLParser, pytest, Vanilla JS.

---

### Task 1: Módulo `app/web_fetch.py` e testes unitários

**Files:**
- Create: `app/web_fetch.py`
- Test: `tests/test_web_fetch.py`

**Step 1: Write the failing tests**
Criar `tests/test_web_fetch.py` testando:
1. `test_web_fetch_rejects_invalid_url`: URLs que não iniciam com `http://` ou `https://` levantam `ValueError`.
2. `test_web_fetch_html_to_markdown`: Requisição com sucesso retornando HTML converte corretamente para Markdown estruturado (títulos, links, listas, parágrafos), limpando `<script>` e `<style>`.
3. `test_web_fetch_text_or_markdown_direct`: Requisição que retorna `text/plain` ou `text/markdown` devolve o conteúdo diretamente.
4. `test_web_fetch_cloudflare_challenge_retry`: Se a resposta for 403 com header `cf-mitigated: challenge`, realiza retry com `User-Agent: opencode`.
5. `test_web_fetch_http_error`: Erros HTTP normais (como 404 ou 500) propagam `httpx.HTTPStatusError`.
6. `test_web_fetch_content_length_limit`: Resposta maior que o limite máximo (ex: 5MB) levanta `ValueError`.

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_web_fetch.py -v`
Expected: FAIL (módulo `app.web_fetch` não existe)

**Step 3: Write minimal implementation in `app/web_fetch.py`**
Implementar:
- `_HTMLToMarkdownParser` baseado em `html.parser.HTMLParser`.
- `html_to_markdown(html_content: str) -> str`.
- `web_fetch(url: str, *, timeout: float = 15.0, http_client: httpx.Client | None = None, max_chars: int = 15000) -> str`.
- Headers realistas do Chrome e fallback `User-Agent: opencode` em desafio Cloudflare.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_web_fetch.py -v`
Expected: PASS

**Step 5: Commit**
```bash
git add app/web_fetch.py tests/test_web_fetch.py
git commit -m "feat: adicionar modulo web_fetch no estilo opencode"
```

---

### Task 2: Suporte a `fetch_result` na API de mensagens e no Frontend

**Files:**
- Modify: `app/routers/messages.py`
- Modify: `app/static/app.js`
- Test: `tests/test_messages_api.py`

**Step 1: Write the failing test in `tests/test_messages_api.py`**
Testar que mensagens com `hidden=1` e `hidden_kind='fetch_result'` são retornadas em `GET /api/conversations/{id}/messages` (pois são exibidas como chips) enquanto outros tipos ocultos continuam filtrados.

**Step 2: Run test to verify it fails**
Run: `.venv\Scripts\pytest tests/test_messages_api.py -k test_fetch_result_visible_chip -v`
Expected: FAIL

**Step 3: Write implementation**
- Em `app/routers/messages.py`: atualizar `_VISIBLE_MESSAGES_WHERE` para incluir `hidden_kind IN ('search_result', 'fetch_result')`.
- Em `app/static/app.js`: atualizar `renderMessage` e `renderSearchChip` (ou renomear/generalizar para `renderActionChip`) para suportar `fetch_result` exibindo `🌐 Conteúdo de <url>`.
- Em `app/static/app.js`: filtrar `m.hidden_kind !== "search_result" && m.hidden_kind !== "fetch_result"` na lista de mensagens ocultas puras do painel lateral.

**Step 4: Run test to verify it passes**
Run: `.venv\Scripts\pytest tests/test_messages_api.py -v`
Expected: PASS

**Step 5: Commit**
```bash
git add app/routers/messages.py app/static/app.js tests/test_messages_api.py
git commit -m "feat: adicionar suporte a chip visual de fetch_result"
```

---

### Task 3: Integração no Queue Worker com Cache e Histórico Compartilhado

**Files:**
- Modify: `app/queue_worker.py`
- Test: `tests/test_queue_worker.py`

**Step 1: Write the failing tests in `tests/test_queue_worker.py`**
1. `test_agent_turn_web_fetch_success`: Agente emite `ACESSAR: https://example.com`, worker chama `web_fetch`, grava mensagem oculta com `hidden_kind='fetch_result'`, inclui no histórico e retorna resposta final.
2. `test_agent_turn_web_fetch_cache_reuse`: Quando o primeiro agente acessou uma URL e o segundo agente também emite `ACESSAR: https://example.com`, o worker reutiliza o conteúdo já salvo no histórico sem chamar `web_fetch` novamente pela rede.
3. `test_agent_turn_web_fetch_error_handling`: Falha na requisição web (ex: `web_fetch` lança erro) não falha o job; o erro é fornecido ao modelo para ele formular a resposta final.
4. `test_build_history_includes_fetch_results_for_next_agent`: `_build_history` inclui mensagens `fetch_result` para os próximos agentes, garantindo que o próximo agente tenha o conteúdo sem precisar refazer o fetch.

**Step 2: Run tests to verify they fail**
Run: `.venv\Scripts\pytest tests/test_queue_worker.py -k web_fetch -v`
Expected: FAIL

**Step 3: Write implementation in `app/queue_worker.py`**
1. Adicionar `WEB_FETCH_INSTRUCTIONS`:
   - Instrução sobre como usar `ACESSAR: <url>` (ou `FETCH: <url>`, `LER: <url>`).
   - Instrução explícita de que, se o conteúdo da URL já estiver no histórico, o modelo deve utilizá-lo sem repetir o acesso.
2. Adicionar regex `FETCH_PATTERN = re.compile(r"^\s*(?:ACESSAR|FETCH|LER):\s*(https?://\S+)\s*$", re.IGNORECASE)`.
3. No loop de turnos de `_process_agent_turn`:
   - Tratar detecção de `FETCH_PATTERN` de forma paralela/integrada com `SEARCH_PATTERN`.
   - Adicionar função auxiliar `_get_cached_fetch_result(conn, conversation_id, url)` para consultar o banco antes de chamar `web_fetch(url)`.
   - Inserir mensagem oculta `hidden=1, hidden_kind='fetch_result'`, com conteúdo estruturado `Conteúdo de "{url}":\n{results}`.
   - Alimentar histórico da chamada em memória e invocar o modelo para prosseguir.

**Step 4: Run tests to verify they pass**
Run: `.venv\Scripts\pytest tests/test_queue_worker.py -k web_fetch -v`
Expected: PASS

**Step 5: Commit**
```bash
git add app/queue_worker.py tests/test_queue_worker.py
git commit -m "feat: integrar web fetch no queue worker com cache e instrucoes"
```

---

### Task 4: Verificação Completa e Regressão

**Files:**
- All modified and existing tests

**Step 1: Executar suite completa de testes**
Run: `.venv\Scripts\pytest -v`
Expected: 240+ testes passando sem falhas.

**Step 2: Commit final e encerramento**
```bash
git status
```
