"""Servidor MCP "registros": registra e lista alterações feitas pelo pipeline de correção.

Ferramentas:
  * registrar_alteracoes -> grava um registro na tabela `registros`
  * listar_alteracoes    -> consulta a tabela com filtros

Banco (variável REGISTROS_BANCO):
  * local    (padrão) SQLite dentro do projeto: pipeline_registros/registros.db,
             com cópia legível em pipeline_registros/REGISTROS.md. Nada para instalar.
  * postgres PostgreSQL em DATABASE_URL (requer `pip install "psycopg[binary]"`).

Uso:
    python mcp_server/server.py            # servidor MCP (stdio), iniciado pelo Claude Code
    python mcp_server/server.py --testar   # verifica o banco configurado e mostra onde ele está
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
for _fluxo in (sys.stdout, sys.stderr):
    try:
        _fluxo.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

try:
    from mcp.server.mcpserver import MCPServer as FastMCP  # mcp 2.x
except ImportError:
    try:
        from mcp.server.fastmcp import FastMCP  # mcp 1.x
    except ImportError:
        print("[registros] Pacote 'mcp' ausente. Instale com:\n"
              f"  pip install -r {Path(__file__).resolve().parent / 'requirements.txt'}", file=sys.stderr)
        sys.exit(1)

from banco_local import BancoLocal  # noqa: E402
from db import Banco, ErroValidacao, LIMITE_MAXIMO, LIMITE_PADRAO  # noqa: E402


def criar_banco():
    tipo = os.environ.get("REGISTROS_BANCO", "").strip().lower() or "local"
    if tipo in ("local", "sqlite"):
        return BancoLocal()
    if tipo in ("postgres", "postgresql"):
        return Banco()
    print(f"[registros] REGISTROS_BANCO={tipo!r} desconhecido; usando o banco local.", file=sys.stderr)
    return BancoLocal()


mcp = FastMCP("registros")
banco = criar_banco()


def _falha(exc: Exception) -> dict:
    """Qualquer erro vira uma resposta legível para o agente, em vez de derrubar a ferramenta."""
    if isinstance(exc, ErroValidacao):
        return {"ok": False, "erro": str(exc)}
    resposta = {"ok": False, "erro": f"{type(exc).__name__}: {exc}"}
    if isinstance(exc, ModuleNotFoundError):
        resposta["dica"] = 'Para usar PostgreSQL instale "psycopg[binary]" ou use REGISTROS_BANCO=local.'
    return resposta


@mcp.tool()
def registrar_alteracoes(
    problema: str,
    causa: str,
    risco: str,
    solucao: str,
    data: str | None = None,
) -> dict:
    """Registra uma alteração (correção de bug) na tabela Registros.

    Args:
        problema: Descrição do problema encontrado (o que acontecia e onde).
        causa: Causa raiz do problema, com caminho do arquivo e linha.
        risco: Severidade e impacto do problema / riscos residuais.
        solucao: O que foi alterado para resolver, com os arquivos alterados.
        data: Opcional. Data/hora ISO 8601 (ex.: 2026-12-20 ou 2026-12-20T14:30:00-03:00).
              Se omitida, usa o horário atual do banco.

    Returns:
        {"ok": True, "registro": {...}} com o `id` gerado, ou {"ok": False, "erro": "..."}.
    """
    try:
        registro = banco.inserir(problema, causa, risco, solucao, data)
    except Exception as exc:  # noqa: BLE001
        return _falha(exc)
    resposta = {"ok": True, "registro": registro}
    if isinstance(banco, BancoLocal):
        resposta["revisao"] = str(banco.arquivo_markdown)
    return resposta


@mcp.tool()
def listar_alteracoes(
    id: int | None = None,
    termo: str | None = None,
    problema: str | None = None,
    causa: str | None = None,
    risco: str | None = None,
    solucao: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    limite: int = LIMITE_PADRAO,
    ordem: str = "desc",
) -> dict:
    """Consulta a tabela Registros. Todos os filtros são opcionais e combinados com E (AND).

    Traduza o pedido do usuário para estes filtros. Exemplos:
      "últimos 5 registros"                  -> limite=5
      "registro 12"                          -> id=12
      "tudo sobre login"                     -> termo="login"
      "riscos críticos de dezembro de 2026"  -> risco="critica", data_inicio="2026-12-01", data_fim="2026-12-31"
      "os primeiros registros"               -> ordem="asc"

    Args:
        id: Retorna apenas o registro com este ID.
        termo: Busca o texto (sem diferenciar maiúsculas) em problema, causa, risco OU solucao.
        problema: Texto contido na coluna problema.
        causa: Texto contido na coluna causa.
        risco: Texto contido na coluna risco.
        solucao: Texto contido na coluna solucao.
        data_inicio: Data/hora mínima, ISO 8601 (inclusive).
        data_fim: Data/hora máxima, ISO 8601 (inclusive; só a data inclui o dia inteiro).
        limite: Quantidade máxima de registros (padrão 20, máximo 500).
        ordem: "desc" = mais recentes primeiro (padrão); "asc" = mais antigos primeiro.

    Returns:
        {"ok": True, "total": n, "registros": [...]} ou {"ok": False, "erro": "..."}.
    """
    try:
        registros = banco.listar(
            id=id, termo=termo, problema=problema, causa=causa, risco=risco,
            solucao=solucao, data_inicio=data_inicio, data_fim=data_fim,
            limite=limite, ordem=ordem,
        )
    except Exception as exc:  # noqa: BLE001
        return _falha(exc)
    return {"ok": True, "total": len(registros), "limite_maximo": LIMITE_MAXIMO,
            "registros": registros}


def testar() -> int:
    try:
        total = len(banco.listar(limite=LIMITE_MAXIMO))
        info = banco.descrever() if hasattr(banco, "descrever") else {"banco": "postgres"}
        resultado = {"ok": True, **info, "registros_encontrados": total}
    except Exception as exc:  # noqa: BLE001
        resultado = _falha(exc)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    if "--testar" in sys.argv[1:]:
        sys.exit(testar())
    mcp.run()
