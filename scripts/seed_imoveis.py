#!/usr/bin/env python3
"""
Seed script: Cadastra o time de negociação imobiliária (Imóveis) no Boardroom.
Lê docs/time-imoveis-negociacao.md, extrai o Prompt Base e cada agente,
cria os 3 agentes faltantes, atualiza o modelo de todos os 13 agentes para qwen3.8-flash-next-gyro-gyro-s,
cria a categoria 'Imóveis' e associa todos os 13 agentes a ela (além de criar o grupo 'Imóveis').
"""

import io
import os
import re
import sqlite3
import sys
from pathlib import Path

# Garante saída UTF-8 no Windows PowerShell
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEC_PATH = REPO_ROOT / "docs" / "time-imoveis-negociacao.md"
DB_PATH = Path(os.environ.get("BOARDROOM_DB_PATH", REPO_ROOT / "data" / "boardroom.db"))

TARGET_MODEL = "qwen3.8-flash-next-gyro-gyro-s"
CATEGORY_NAME = "Imóveis"
GROUP_NAME = "Imóveis"
GROUP_ICON = "🏠"

# Os 10 agentes existentes da categoria Financeiro que também compõem o time de imóveis
EXISTING_FINANCIAL_AGENTS = [
    "Getulio",
    "Leo",
    "Mansur",
    "Genesio",
    "Milton",
    "Ana",
    "Maike",
    "Gabriel",
    "Davi",
    "Alan",
]

# Os 3 novos agentes específicos de imóveis a serem cadastrados
NEW_AGENTS_METADATA = [
    {
        "section_id": "3.11",
        "name": "Analista de Comparáveis",
        "subtitle": "Pesquisa de preços reais de mercado e comparáveis na região via busca na web",
        "vision_capable": 0,
    },
    {
        "section_id": "3.12",
        "name": "Avaliador de Condição",
        "subtitle": "Avaliador de Condição do Imóvel — avaliação de estado e acabamento a partir de fotos",
        "vision_capable": 0,
    },
    {
        "section_id": "3.13",
        "name": "Verificador de Contrato",
        "subtitle": "Análise de contratos, laudos e documentos imobiliários via OCR/PDF",
        "vision_capable": 0,
    },
]


def load_spec() -> tuple[str, dict[str, str], str]:
    if not SPEC_PATH.exists():
        raise FileNotFoundError(f"Arquivo de especificação não encontrado: {SPEC_PATH}")
    content = SPEC_PATH.read_text(encoding="utf-8")

    # Extrai PROMPT BASE (seção 1)
    base_match = re.search(r"## 1\. PROMPT BASE.*?\n```\n(.*?)\n```", content, re.DOTALL)
    if not base_match:
        raise ValueError("Não foi possível extrair a seção 1 (PROMPT BASE)")
    prompt_base = base_match.group(1).strip()

    # Extrai blocos de cada agente na seção 3
    agent_blocks = {}
    pattern = re.compile(r"### (3\.\d+)[^\n]*\n\n```\n(.*?)\n```", re.DOTALL)
    for m in pattern.finditer(content):
        sec_id = m.group(1)
        block = m.group(2).strip()
        agent_blocks[sec_id] = block

    # Extrai Seção 5 (Formato da Recomendação Final)
    sec5_match = re.search(r"## 5\. FORMATO DA RECOMENDAÇÃO FINAL.*?\n```\n(.*?)\n```", content, re.DOTALL)
    sec5 = sec5_match.group(1).strip() if sec5_match else ""

    return prompt_base, agent_blocks, sec5


def run_seed():
    print(f"[Seed] Lendo especificação em: {SPEC_PATH}")
    prompt_base, agent_blocks, sec5 = load_spec()
    print(f"[Seed] Prompt base carregado ({len(prompt_base)} caracteres).")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        # 1. Categoria
        cur = conn.execute(
            "SELECT id FROM agent_categories WHERE name = ?", (CATEGORY_NAME,)
        )
        cat_row = cur.fetchone()
        if cat_row:
            category_id = cat_row["id"]
            print(f"[Seed] Categoria existente '{CATEGORY_NAME}' (ID {category_id})")
        else:
            cur = conn.execute(
                "INSERT INTO agent_categories (name) VALUES (?)", (CATEGORY_NAME,)
            )
            category_id = cur.lastrowid
            print(f"[Seed] Categoria criada '{CATEGORY_NAME}' (ID {category_id})")

        # 2. Grupo
        cur = conn.execute("SELECT id FROM groups WHERE name = ?", (GROUP_NAME,))
        group_row = cur.fetchone()
        if group_row:
            group_id = group_row["id"]
            conn.execute("UPDATE groups SET icon = ? WHERE id = ?", (GROUP_ICON, group_id))
            print(f"[Seed] Grupo existente '{GROUP_NAME}' (ID {group_id})")
        else:
            cur = conn.execute(
                "INSERT INTO groups (name, icon) VALUES (?, ?)", (GROUP_NAME, GROUP_ICON)
            )
            group_id = cur.lastrowid
            print(f"[Seed] Grupo criado '{GROUP_NAME}' (ID {group_id}) com ícone {GROUP_ICON}")

        # Garante conversa "Geral" para o grupo
        cur = conn.execute(
            "SELECT id FROM conversations WHERE group_id = ? AND name = 'Geral'", (group_id,)
        )
        if not cur.fetchone():
            conn.execute(
                "INSERT INTO conversations (group_id, name) VALUES (?, 'Geral')", (group_id,)
            )
            print(f"[Seed] Conversa 'Geral' criada para o grupo {group_id}")

        all_team_agent_ids = []

        # 3. Atualizar os 10 agentes existentes (sem alterar seus prompts principais, mas atualizando o model_name)
        print("\n--- Atualizando agentes existentes ---")
        for name in EXISTING_FINANCIAL_AGENTS:
            cur = conn.execute("SELECT id, model_name FROM agents WHERE name = ?", (name,))
            agent_row = cur.fetchone()
            if not agent_row:
                print(f"[Alerta] Agente existente '{name}' não foi encontrado no banco!")
                continue

            agent_id = agent_row["id"]
            conn.execute(
                "UPDATE agents SET model_name = ? WHERE id = ?",
                (TARGET_MODEL, agent_id),
            )
            print(f"[Seed] Agente existente '{name}' (ID {agent_id}) atualizado para modelo '{TARGET_MODEL}'")
            all_team_agent_ids.append(agent_id)

        # 4. Cadastrar / atualizar os 3 novos agentes específicos de imóveis
        print("\n--- Cadastrando novos agentes de imóveis ---")
        for meta in NEW_AGENTS_METADATA:
            sec_id = meta["section_id"]
            name = meta["name"]
            subtitle = meta["subtitle"]
            vision = meta.get("vision_capable", 0)

            if sec_id not in agent_blocks:
                print(f"[Aviso] Seção {sec_id} não encontrada para '{name}'!")
                continue

            agent_block = agent_blocks[sec_id]
            full_persona = f"{prompt_base}\n\n---\n\n{agent_block}"

            cur = conn.execute("SELECT id FROM agents WHERE name = ?", (name,))
            existing = cur.fetchone()
            if existing:
                agent_id = existing["id"]
                conn.execute(
                    """
                    UPDATE agents
                    SET persona_prompt = ?, subtitle = ?, model_name = ?, vision_capable = ?
                    WHERE id = ?
                    """,
                    (full_persona, subtitle, TARGET_MODEL, vision, agent_id),
                )
                print(f"[Seed] Agente novo atualizado: '{name}' (ID {agent_id}) com modelo '{TARGET_MODEL}'")
            else:
                cur = conn.execute(
                    """
                    INSERT INTO agents (name, persona_prompt, subtitle, model_name, vision_capable)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (name, full_persona, subtitle, TARGET_MODEL, vision),
                )
                agent_id = cur.lastrowid
                print(f"[Seed] Agente novo criado: '{name}' (ID {agent_id}) com modelo '{TARGET_MODEL}'")

            all_team_agent_ids.append(agent_id)

        # 5. Associar todos os 13 agentes à Categoria 'Imóveis' e ao Grupo 'Imóveis'
        print("\n--- Associando agentes à categoria e ao grupo ---")
        for agent_id in all_team_agent_ids:
            conn.execute(
                "INSERT OR IGNORE INTO agent_category_members (category_id, agent_id) VALUES (?, ?)",
                (category_id, agent_id),
            )
            conn.execute(
                "INSERT OR IGNORE INTO group_members (group_id, agent_id) VALUES (?, ?)",
                (group_id, agent_id),
            )

        conn.commit()
        print(f"\n[Sucesso] {len(all_team_agent_ids)} agentes configurados na categoria '{CATEGORY_NAME}' e grupo '{GROUP_NAME}' com modelo '{TARGET_MODEL}'!")

    finally:
        conn.close()


if __name__ == "__main__":
    run_seed()
