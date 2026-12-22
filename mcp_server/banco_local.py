"""Banco local (SQLite) para os registros de alterações: padrão do pipeline.

Não precisa de servidor, instalação nem configuração: o arquivo fica dentro do projeto.

    pipeline_registros/registros.db   -> banco SQLite (tabela `registros`)
    pipeline_registros/REGISTROS.md   -> cópia legível, regenerada a cada novo registro

O local pode ser trocado com a variável REGISTROS_ARQUIVO (caminho do .db).
Datas são gravadas no horário local da máquina, no formato "AAAA-MM-DD HH:MM:SS".
"""
from __future__ import annotations

import os
import sqlite3
import sys
import unicodedata
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from db import (CAMPOS_TEXTO, COLUNAS, _data_iso, _escapar_like, validar_limite,
                validar_ordem, validar_registro)

PASTA_PADRAO = "pipeline_registros"
FORMATO_DATA = "%Y-%m-%d %H:%M:%S"

DDL = """
CREATE TABLE IF NOT EXISTS registros (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    problema  TEXT NOT NULL,
    causa     TEXT NOT NULL,
    risco     TEXT NOT NULL,
    solucao   TEXT NOT NULL,
    data      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS registros_data_idx ON registros (data);
"""


def caminho_padrao() -> Path:
    configurado = os.environ.get("REGISTROS_ARQUIVO", "").strip()
    raiz = Path(__file__).resolve().parents[1]  # mcp_server/ fica na raiz do projeto
    if configurado:
        p = Path(configurado)
        return p if p.is_absolute() else raiz / p
    return raiz / PASTA_PADRAO / "registros.db"


def sem_acento(texto: Any) -> Any:
    """Minúsculas e sem acentos, para busca: 'Solução' -> 'solucao'."""
    if not isinstance(texto, str):
        return texto
    decomposto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def para_data_local(valor: str, fim_do_dia: bool = False) -> str:
    """ISO 8601 (com ou sem fuso) -> 'AAAA-MM-DD HH:MM:SS' no horário local."""
    if len(valor) == 10:
        d = date.fromisoformat(valor)
        dt = datetime(d.year, d.month, d.day) + (timedelta(days=1) if fim_do_dia else timedelta())
        return dt.strftime(FORMATO_DATA)
    dt = datetime.fromisoformat(valor)
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt.strftime(FORMATO_DATA)


def montar_consulta_local(
    id: int | None = None,
    termo: str | None = None,
    problema: str | None = None,
    causa: str | None = None,
    risco: str | None = None,
    solucao: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    limite: int | None = None,
    ordem: str = "desc",
) -> tuple[str, list[Any]]:
    """SELECT parametrizado para SQLite. Busca de texto ignora maiúsculas e acentos."""
    condicoes: list[str] = []
    params: list[Any] = []

    if id is not None:
        condicoes.append("id = ?")
        params.append(int(id))

    if termo and termo.strip():
        padrao = f"%{_escapar_like(sem_acento(termo.strip()))}%"
        condicoes.append("(" + " OR ".join(f"sem_acento({c}) LIKE ? ESCAPE '\\'" for c in CAMPOS_TEXTO) + ")")
        params.extend([padrao] * len(CAMPOS_TEXTO))

    for coluna, valor in zip(CAMPOS_TEXTO, (problema, causa, risco, solucao)):
        if valor and valor.strip():
            condicoes.append(f"sem_acento({coluna}) LIKE ? ESCAPE '\\'")
            params.append(f"%{_escapar_like(sem_acento(valor.strip()))}%")

    inicio = _data_iso("data_inicio", data_inicio)
    fim = _data_iso("data_fim", data_fim)
    if inicio:
        condicoes.append("data >= ?")
        params.append(para_data_local(inicio))
    if fim:
        if len(fim) == 10:  # só a data: inclui o dia inteiro
            condicoes.append("data < ?")
            params.append(para_data_local(fim, fim_do_dia=True))
        else:
            condicoes.append("data <= ?")
            params.append(para_data_local(fim))

    ordem_sql = validar_ordem(ordem).upper()
    sql = f"SELECT {', '.join(COLUNAS)} FROM registros"
    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += f" ORDER BY data {ordem_sql}, id {ordem_sql} LIMIT ?"
    params.append(validar_limite(limite))
    return sql, params


def gerar_markdown(registros: list[dict], arquivo_db: Path) -> str:
    agora = datetime.now().strftime(FORMATO_DATA)
    linhas = [
        "# Registros de alterações do pipeline",
        "",
        f"> Gerado automaticamente a partir de `{arquivo_db.name}` em {agora}. "
        "Não edite à mão: as alterações são sobrescritas a cada novo registro.",
        "",
        f"**Total de registros:** {len(registros)}",
        "",
    ]
    if registros:
        linhas += ["| ID | Data | Problema |", "|---|---|---|"]
        for r in registros:
            resumo = " ".join(r["problema"].split())
            resumo = (resumo[:90] + "…") if len(resumo) > 90 else resumo
            resumo = resumo.replace("|", "\\|")
            linhas.append(f"| [{r['id']}](#registro-{r['id']}) | {r['data']} | {resumo} |")
        linhas.append("")
    for r in registros:
        linhas += [
            "---", "",
            f"## Registro {r['id']}",
            "",
            f"**Data:** {r['data']}",
            "",
            "### Problema", "", r["problema"], "",
            "### Causa", "", r["causa"], "",
            "### Risco", "", r["risco"], "",
            "### Solução", "", r["solucao"], "",
        ]
    return "\n".join(linhas)


class BancoLocal:
    """Mesma interface do Banco PostgreSQL (inserir/listar), sobre SQLite."""

    tipo = "local"

    def __init__(self, arquivo: str | Path | None = None) -> None:
        self.arquivo = Path(arquivo) if arquivo else caminho_padrao()

    @property
    def arquivo_markdown(self) -> Path:
        return self.arquivo.with_name("REGISTROS.md")

    def _conectar(self) -> sqlite3.Connection:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.arquivo, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.create_function("sem_acento", 1, sem_acento, deterministic=True)
        conn.executescript(DDL)
        return conn

    def inserir(self, problema: str, causa: str, risco: str, solucao: str,
                data: str | None = None) -> dict:
        p, c, r, s, d = validar_registro(problema, causa, risco, solucao, data)
        data_local = para_data_local(d) if d else datetime.now().strftime(FORMATO_DATA)
        with closing(self._conectar()) as conn:
            with conn:  # transação
                cur = conn.execute(
                    "INSERT INTO registros (problema, causa, risco, solucao, data) VALUES (?, ?, ?, ?, ?)",
                    (p, c, r, s, data_local),
                )
            linha = conn.execute(f"SELECT {', '.join(COLUNAS)} FROM registros WHERE id = ?",
                                 (cur.lastrowid,)).fetchone()
        registro = dict(linha)
        try:
            self.exportar_markdown()
        except OSError as exc:  # o registro já está salvo; só a cópia legível falhou
            print(f"[registros] Não foi possível atualizar {self.arquivo_markdown}: {exc}", file=sys.stderr)
        return registro

    def listar(self, **filtros) -> list[dict]:
        sql, params = montar_consulta_local(**filtros)
        with closing(self._conectar()) as conn:
            return [dict(l) for l in conn.execute(sql, params).fetchall()]

    def exportar_markdown(self) -> Path:
        """Regenera REGISTROS.md com todos os registros (mais recentes primeiro)."""
        with closing(self._conectar()) as conn:
            todos = [dict(l) for l in conn.execute(
                f"SELECT {', '.join(COLUNAS)} FROM registros ORDER BY data DESC, id DESC").fetchall()]
        destino = self.arquivo_markdown
        temporario = destino.with_suffix(".md.tmp")
        temporario.write_text(gerar_markdown(todos, self.arquivo), encoding="utf-8")
        os.replace(temporario, destino)
        return destino

    def descrever(self) -> dict:
        return {"banco": "local (SQLite)", "arquivo": str(self.arquivo),
                "revisao": str(self.arquivo_markdown)}
