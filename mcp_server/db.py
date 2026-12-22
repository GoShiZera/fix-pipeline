"""Acesso ao PostgreSQL para a tabela de registros de alterações.

Tabela `registros`: id (identidade, PK), problema, causa, risco, solucao, data.
A conexão usa a variável de ambiente DATABASE_URL, por exemplo:
    postgresql://usuario:senha@localhost:5432/fix_pipeline
"""
from __future__ import annotations

import os
from datetime import date, datetime
from typing import Any

DDL = """
CREATE TABLE IF NOT EXISTS registros (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    problema  TEXT        NOT NULL,
    causa     TEXT        NOT NULL,
    risco     TEXT        NOT NULL,
    solucao   TEXT        NOT NULL,
    data      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS registros_data_idx ON registros (data);
"""

SQL_INSERIR = """
INSERT INTO registros (problema, causa, risco, solucao, data)
VALUES (%s, %s, %s, %s, COALESCE(%s::timestamptz, now()))
RETURNING id, problema, causa, risco, solucao, data
"""

COLUNAS = ("id", "problema", "causa", "risco", "solucao", "data")
CAMPOS_TEXTO = ("problema", "causa", "risco", "solucao")
LIMITE_PADRAO = 20
LIMITE_MAXIMO = 500


class ErroValidacao(ValueError):
    """Parâmetro inválido recebido de uma ferramenta."""


# ---------------------------------------------------------------- validação

def _texto_obrigatorio(nome: str, valor: str | None) -> str:
    if valor is None or not str(valor).strip():
        raise ErroValidacao(f"O campo '{nome}' é obrigatório e não pode ser vazio.")
    return str(valor).strip()


def _data_iso(nome: str, valor: str | None) -> str | None:
    if valor is None or str(valor).strip() == "":
        return None
    valor = str(valor).strip()
    try:
        if len(valor) == 10:
            date.fromisoformat(valor)
        else:
            datetime.fromisoformat(valor)
    except ValueError as exc:
        raise ErroValidacao(
            f"'{nome}' deve estar no formato ISO 8601 (AAAA-MM-DD ou AAAA-MM-DDTHH:MM[:SS][+fuso]); "
            f"recebido: {valor!r}."
        ) from exc
    return valor


def validar_registro(problema: str, causa: str, risco: str, solucao: str,
                     data: str | None = None) -> tuple:
    return (
        _texto_obrigatorio("problema", problema),
        _texto_obrigatorio("causa", causa),
        _texto_obrigatorio("risco", risco),
        _texto_obrigatorio("solucao", solucao),
        _data_iso("data", data),
    )


def validar_ordem(ordem: str | None) -> str:
    ordem_sql = (ordem or "desc").strip().lower()
    if ordem_sql not in ("asc", "desc"):
        raise ErroValidacao("'ordem' deve ser 'asc' (mais antigos primeiro) ou 'desc' (mais recentes primeiro).")
    return ordem_sql


def validar_limite(limite: int | None) -> int:
    if limite is None:
        limite = LIMITE_PADRAO
    limite = int(limite)
    if limite < 1:
        raise ErroValidacao("'limite' deve ser maior ou igual a 1.")
    return min(limite, LIMITE_MAXIMO)


def montar_consulta(
    id: int | None = None,
    termo: str | None = None,
    problema: str | None = None,
    causa: str | None = None,
    risco: str | None = None,
    solucao: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    limite: int | None = LIMITE_PADRAO,
    ordem: str = "desc",
) -> tuple[str, list[Any]]:
    """Monta um SELECT parametrizado. Nomes de colunas vêm de listas fixas (sem injeção)."""
    condicoes: list[str] = []
    params: list[Any] = []

    if id is not None:
        condicoes.append("id = %s")
        params.append(int(id))

    if termo and termo.strip():
        padrao = f"%{_escapar_like(termo.strip())}%"
        condicoes.append("(" + " OR ".join(f"{c} ILIKE %s" for c in CAMPOS_TEXTO) + ")")
        params.extend([padrao] * len(CAMPOS_TEXTO))

    for coluna, valor in zip(CAMPOS_TEXTO, (problema, causa, risco, solucao)):
        if valor and valor.strip():
            condicoes.append(f"{coluna} ILIKE %s")
            params.append(f"%{_escapar_like(valor.strip())}%")

    inicio = _data_iso("data_inicio", data_inicio)
    fim = _data_iso("data_fim", data_fim)
    if inicio:
        condicoes.append("data >= %s::timestamptz")
        params.append(inicio)
    if fim:
        # Data sem hora em data_fim inclui o dia inteiro.
        if len(fim) == 10:
            condicoes.append("data < (%s::date + INTERVAL '1 day')")
        else:
            condicoes.append("data <= %s::timestamptz")
        params.append(fim)

    ordem_sql = validar_ordem(ordem)
    limite = validar_limite(limite)

    sql = f"SELECT {', '.join(COLUNAS)} FROM registros"
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += f" ORDER BY data {ordem_sql.upper()}, id {ordem_sql.upper()} LIMIT %s"
    params.append(limite)
    return sql, params


def _escapar_like(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def serializar(linha: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (datetime, date)) else v) for k, v in linha.items()}


# ---------------------------------------------------------------- banco

class Banco:
    """PostgreSQL (opcional). Conexão preguiçosa: psycopg só é importado quando o banco é realmente usado."""

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn or os.environ.get("DATABASE_URL")
        self._tabela_pronta = False

    def _conectar(self):
        if not self.dsn:
            raise RuntimeError(
                "DATABASE_URL não definida. Ex.: postgresql://usuario:senha@localhost:5432/fix_pipeline"
            )
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=10)
        if not self._tabela_pronta:
            with conn.cursor() as cur:
                cur.execute(DDL)
            conn.commit()
            self._tabela_pronta = True
        return conn

    def inserir(self, problema: str, causa: str, risco: str, solucao: str,
                data: str | None = None) -> dict:
        params = validar_registro(problema, causa, risco, solucao, data)
        with self._conectar() as conn, conn.cursor() as cur:
            cur.execute(SQL_INSERIR, params)
            linha = cur.fetchone()
        return serializar(linha)

    def listar(self, **filtros) -> list[dict]:
        sql, params = montar_consulta(**filtros)
        with self._conectar() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            linhas = cur.fetchall()
        return [serializar(l) for l in linhas]
