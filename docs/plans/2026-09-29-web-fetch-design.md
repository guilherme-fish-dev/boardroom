# Web fetch para os agentes (estilo OpenCode)

Data: 2026-09-29
Status: Aprovado para implementação

## Contexto e motivação

Assim como na busca na internet (`web_search`), os agentes precisam de capacidade de acessar e ler o conteúdo de páginas específicas via URL (ex.: documentações, links compartilhados pelo usuário, ou páginas encontradas via busca).

A ferramenta é inspirada diretamente na implementação do `opencode` (`webfetch`), que funciona diretamente via requisições HTTP sem depender de chaves de API pagas ou serviços externos adicionais.

## Requisitos principais

1. **Sem API externa / Sem chave:** Requisição direta via HTTP usando `httpx`, com cabeçalhos realistas de navegador e tratamento para desafios Cloudflare (retry com `User-Agent: opencode`), além de conversão de HTML para texto limpo/Markdown.
2. **Ativação flexível por texto:** O agente aciona a ferramenta respondendo apenas `ACESSAR: <url>` (com suporte também a `FETCH: <url>` e `LER: <url>`).
3. **Persistência oculta no histórico:** O resultado do fetch é gravado em `messages` com `sender_type='system'`, `hidden=1`, `hidden_kind='fetch_result'`, ficando visível para todos os agentes subsequentes da conversa via `_build_history`.
4. **Prevenção de acessos duplicados (Cache):**
   - No prompt, os agentes são instruídos de que, se o conteúdo da URL já estiver presente no histórico da conversa, não devem acessar novamente.
   - No worker, antes de disparar uma requisição de rede para uma URL solicitada, verifica-se se já existe um `fetch_result` recente para a mesma URL nesta conversa, reutilizando o conteúdo salvo.
5. **Interface (Frontend):** Exibição na linha do tempo como um chip compacto (`🌐 Conteúdo de <url>`), evitando poluir o chat com textos extensos de páginas, exatamente no mesmo formato do chip de busca.

## Arquitetura e Componentes

### 1. `app/web_fetch.py`
- Função `web_fetch(url: str, *, timeout: float = 15.0, http_client: httpx.Client | None = None) -> str`
- Validação de formato da URL (`http://` ou `https://`).
- Cabeçalhos HTTP:
  - `User-Agent`: navegador padrão Chrome moderno no Windows.
  - `Accept`: `text/markdown;q=1.0, text/x-markdown;q=0.9, text/plain;q=0.8, text/html;q=0.7, */*;q=0.1`
  - `Accept-Language`: `en-US,en;q=0.9,pt-BR;q=0.8,pt;q=0.7`
- Fallback em caso de 403 com cabeçalho `cf-mitigated`: retry com `User-Agent: opencode`.
- Limite de resposta: máximo 5MB para evitar estouro de memória.
- Conversor de HTML para Markdown/texto estruturado:
  - Remove scripts, styles, iframes, tags de mídia pesadas.
  - Converte links, títulos e parágrafos em texto legível.
  - Limite seguro de caracteres (ex.: ~15.000 caracteres) com indicação de truncamento caso a página seja excessivamente longa.

### 2. `app/queue_worker.py`
- Adiciona constante de instruções `WEB_FETCH_INSTRUCTIONS`:
  - Ensina o modelo a usar `ACESSAR: <url>`.
  - Explica que se o conteúdo já foi trazido anteriormente no histórico, o modelo deve utilizá-lo sem acessar de novo.
- Regex: `FETCH_PATTERN = re.compile(r"^\s*(?:ACESSAR|FETCH|LER):\s*(https?://\S+)\s*$", re.IGNORECASE)`
- No loop de turnos do agente:
  - Trata `FETCH_PATTERN` de forma similar a `SEARCH_PATTERN`, com limite de até 3 requisições por turno.
  - Verifica cache da conversa antes de chamar `web_fetch(url)`.
  - Salva a mensagem como `hidden=1, hidden_kind='fetch_result'`.
  - Alimenta o histórico do modelo e solicita nova resposta.

### 3. `app/routers/messages.py` e `app/static/app.js`
- `_VISIBLE_MESSAGES_WHERE` inclui `hidden_kind IN ('search_result', 'fetch_result')`.
- `app.js` renderiza `fetch_result` usando componente de chip com ícone `🌐`.

## Plano de Testes
- Testes unitários para `web_fetch`: URL inválida, sucesso em HTML com conversão, timeout, erro HTTP, retry com User-Agent alternativo.
- Testes de integração em `test_queue_worker`: ciclo de fetch pelo agente, cache na mesma conversa, inclusão no histórico para agentes seguintes.
