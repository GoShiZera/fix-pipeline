import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp_server"))
from banco_local import BancoLocal, caminho_padrao, para_data_local  # noqa: E402
from db import ErroValidacao  # noqa: E402


@pytest.fixture
def banco(tmp_path):
    return BancoLocal(tmp_path / "pipeline_registros" / "registros.db")


def registrar(banco, problema="Login falha", causa="auth.py:10", risco="alta",
              solucao="Normalizar e-mail", data=None):
    return banco.inserir(problema, causa, risco, solucao, data)


def test_cria_banco_e_pasta_no_primeiro_uso(banco):
    assert not banco.arquivo.exists()
    r = registrar(banco)
    assert banco.arquivo.is_file()
    assert r["id"] == 1 and r["problema"] == "Login falha"
    datetime.strptime(r["data"], "%Y-%m-%d %H:%M:%S")  # formato legível


def test_ids_auto_incrementais(banco):
    assert [registrar(banco)["id"] for _ in range(3)] == [1, 2, 3]


def test_arquivo_e_um_sqlite_comum(banco):
    registrar(banco)
    with sqlite3.connect(banco.arquivo) as conn:
        colunas = [c[1] for c in conn.execute("PRAGMA table_info(registros)")]
    assert colunas == ["id", "problema", "causa", "risco", "solucao", "data"]


def test_validacao_antes_de_gravar(banco):
    with pytest.raises(ErroValidacao):
        registrar(banco, causa="  ")
    with pytest.raises(ErroValidacao):
        banco.listar(ordem="lateral")


def test_listar_ordem_limite_e_id(banco):
    for i in range(5):
        registrar(banco, problema=f"bug {i}", data=f"2026-12-0{i + 1}T10:00:00")
    assert [r["problema"] for r in banco.listar(limite=2)] == ["bug 4", "bug 3"]
    assert [r["problema"] for r in banco.listar(limite=2, ordem="asc")] == ["bug 0", "bug 1"]
    assert banco.listar(id=3)[0]["problema"] == "bug 2"


def test_busca_ignora_maiusculas_e_acentos(banco):
    registrar(banco, solucao="Correção na validação do CPF")
    registrar(banco, problema="Outro", solucao="Ajuste de layout")
    assert len(banco.listar(termo="correcao")) == 1
    assert len(banco.listar(solucao="VALIDAÇÃO")) == 1
    assert len(banco.listar(termo="cpf", risco="alta")) == 1
    assert banco.listar(termo="inexistente") == []


def test_curingas_sao_literais(banco):
    registrar(banco, problema="100% de CPU")
    registrar(banco, problema="1000 de CPU")
    assert len(banco.listar(problema="100%")) == 1
    assert len(banco.listar(problema="_")) == 0


def test_filtro_por_periodo(banco):
    registrar(banco, problema="nov", data="2026-11-30T23:59:00")
    registrar(banco, problema="dez1", data="2026-12-01")
    registrar(banco, problema="dez31", data="2026-12-31T23:00:00")
    registrar(banco, problema="jan", data="2027-01-01T00:00:00")
    dezembro = banco.listar(data_inicio="2026-12-01", data_fim="2026-12-31", ordem="asc")
    assert [r["problema"] for r in dezembro] == ["dez1", "dez31"]


def test_data_com_fuso_e_convertida_para_horario_local():
    utc = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    esperado = utc.astimezone().replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    assert para_data_local(utc.isoformat()) == esperado
    assert para_data_local("2026-12-20", fim_do_dia=True) == "2026-12-21 00:00:00"


def test_markdown_de_revisao_atualizado_a_cada_registro(banco):
    registrar(banco, problema="Primeiro | com barra")
    md = banco.arquivo_markdown.read_text(encoding="utf-8")
    assert "**Total de registros:** 1" in md and "## Registro 1" in md
    assert "Primeiro \\| com barra" in md  # não quebra a tabela

    registrar(banco, problema="Segundo")
    md = banco.arquivo_markdown.read_text(encoding="utf-8")
    assert "**Total de registros:** 2" in md
    assert md.index("## Registro 2") < md.index("## Registro 1")  # mais recente primeiro
    for secao in ("### Problema", "### Causa", "### Risco", "### Solução"):
        assert secao in md


def test_caminho_padrao_dentro_do_projeto(monkeypatch, tmp_path):
    monkeypatch.delenv("REGISTROS_ARQUIVO", raising=False)
    raiz = Path(__file__).resolve().parents[1]
    assert caminho_padrao() == raiz / "pipeline_registros" / "registros.db"
    monkeypatch.setenv("REGISTROS_ARQUIVO", "outro/meu.db")
    assert caminho_padrao() == raiz / "outro" / "meu.db"
    monkeypatch.setenv("REGISTROS_ARQUIVO", str(tmp_path / "abs.db"))
    assert caminho_padrao() == tmp_path / "abs.db"
